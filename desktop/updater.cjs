'use strict';

const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const { spawn } = require('node:child_process');

const GITHUB_REPO = 'Comune-di-Salo/AssistentePA';
const GITHUB_REPO_URL = `https://github.com/${GITHUB_REPO}`;
const GITHUB_RELEASES_PAGE_URL = `${GITHUB_REPO_URL}/releases`;
const GITHUB_LATEST_RELEASE_API = `https://api.github.com/repos/${GITHUB_REPO}/releases/latest`;
const GITHUB_ALL_RELEASES_API = `https://api.github.com/repos/${GITHUB_REPO}/releases?per_page=30`;

const PRERELEASE_RANK = { alpha: 1, a: 1, beta: 2, b: 2, rc: 3 };

// Soglia una tantum: solo le installazioni strettamente inferiori a questa versione
// (es. v0.15.11 o precedenti alla nuova logica on-demand) ricevono l'obbligo di
// aggiornamento quando è disponibile una nuova release sul proprio canale.
// Per versioni >= soglia tutti gli aggiornamenti successivi restano normali/opzionali.
const REQUIRED_UPDATE_BELOW_VERSION = '0.15.14-beta.1';

function parseVersion(raw) {
  const cleaned = String(raw || '').trim().replace(/^v/i, '');
  const match = cleaned.match(
    /^(\d+)\.(\d+)\.(\d+)(?:-(alpha|beta|rc|a|b)\.?(\d+)?)?$/i
  );
  if (!match) return null;
  const preType = match[4] ? match[4].toLowerCase() : null;
  const preNum = match[5] !== undefined ? Number(match[5]) : 0;
  return {
    raw: cleaned,
    major: Number(match[1]),
    minor: Number(match[2]),
    patch: Number(match[3]),
    isPrerelease: Boolean(preType),
    preRank: preType ? (PRERELEASE_RANK[preType] || 0) : Infinity,
    preNum,
  };
}

function compareVersions(aRaw, bRaw) {
  const a = typeof aRaw === 'string' ? parseVersion(aRaw) : aRaw;
  const b = typeof bRaw === 'string' ? parseVersion(bRaw) : bRaw;
  if (!a || !b) return 0;
  for (const key of ['major', 'minor', 'patch']) {
    if (a[key] !== b[key]) return a[key] > b[key] ? 1 : -1;
  }
  if (a.isPrerelease !== b.isPrerelease) {
    return a.isPrerelease ? -1 : 1;
  }
  if (a.preRank !== b.preRank) return a.preRank > b.preRank ? 1 : -1;
  if (a.preNum !== b.preNum) return a.preNum > b.preNum ? 1 : -1;
  return 0;
}

function getChannel(version) {
  const parsed = parseVersion(version);
  return parsed && parsed.isPrerelease ? 'beta' : 'stable';
}

function getDisplayName(version) {
  return getChannel(version) === 'beta' ? 'Assistente PA Beta' : 'Assistente PA';
}

function getReleasesUrl(version) {
  return getChannel(version) === 'beta'
    ? GITHUB_RELEASES_PAGE_URL
    : `${GITHUB_REPO_URL}/releases/latest`;
}

function selectSetupAsset(assets, channel) {
  const list = Array.isArray(assets) ? assets : [];
  for (const asset of list) {
    const name = String(asset?.name || '');
    const lower = name.toLowerCase();
    const url = asset?.browser_download_url;
    if (!url || !lower.endsWith('.exe')) continue;
    const isBetaAsset = lower.includes('beta');
    if (channel === 'beta' && isBetaAsset) {
      return { downloadUrl: url, assetName: name, size: Number(asset?.size || 0) };
    }
    if (channel === 'stable' && lower.includes('setup') && !isBetaAsset) {
      return { downloadUrl: url, assetName: name, size: Number(asset?.size || 0) };
    }
  }
  if (channel === 'stable') {
    for (const asset of list) {
      const name = String(asset?.name || '');
      const lower = name.toLowerCase();
      const url = asset?.browser_download_url;
      if (url && lower.endsWith('.exe') && !lower.includes('beta')) {
        return { downloadUrl: url, assetName: name, size: Number(asset?.size || 0) };
      }
    }
  }
  return null;
}

async function fetchLatestRelease(currentVersion, options = {}) {
  const current = parseVersion(currentVersion);
  if (!current) throw new Error(`Versione locale non valida: ${currentVersion}`);
  const channel = options.channel || getChannel(currentVersion);
  const fetchImpl = options.fetch || globalThis.fetch;
  const headers = {
    Accept: 'application/vnd.github+json',
    'User-Agent': `AssistentePA/${current.raw}`,
  };

  if (channel === 'beta') {
    const resp = await fetchImpl(GITHUB_ALL_RELEASES_API, {
      headers,
      signal: AbortSignal.timeout(8000),
    });
    if (!resp.ok) throw new Error(`GitHub API HTTP ${resp.status}`);
    const releases = await resp.json();
    let bestVersion = current;
    let bestCandidate = null;
    for (const release of Array.isArray(releases) ? releases : []) {
      if (release.draft || !release.prerelease) continue;
      const remoteStr = String(release.tag_name || '').trim().replace(/^v/i, '');
      const remote = parseVersion(remoteStr);
      if (!remote || compareVersions(remote, bestVersion) <= 0) continue;
      const selected = selectSetupAsset(release.assets, 'beta');
      if (selected) {
        bestVersion = remote;
        bestCandidate = {
          version: remote.raw,
          tag: release.tag_name,
          channel: 'beta',
          releaseUrl: release.html_url || GITHUB_RELEASES_PAGE_URL,
          notes: String(release.body || ''),
          assets: Array.isArray(release.assets) ? release.assets : [],
          ...selected,
        };
      }
    }
    return bestCandidate;
  }

  const resp = await fetchImpl(GITHUB_LATEST_RELEASE_API, {
    headers,
    signal: AbortSignal.timeout(8000),
  });
  if (resp.status === 404) return null;
  if (!resp.ok) throw new Error(`GitHub API HTTP ${resp.status}`);
  const data = await resp.json();
  if (data.draft || data.prerelease) return null;
  const remoteStr = String(data.tag_name || '').trim().replace(/^v/i, '');
  const remote = parseVersion(remoteStr);
  if (!remote || remote.isPrerelease || compareVersions(remote, current) <= 0) {
    return null;
  }
  const selected = selectSetupAsset(data.assets, 'stable');
  if (!selected) return null;
  return {
    version: remote.raw,
    tag: data.tag_name,
    channel: 'stable',
    releaseUrl: data.html_url || `${GITHUB_REPO_URL}/releases/latest`,
    notes: String(data.body || ''),
    assets: Array.isArray(data.assets) ? data.assets : [],
    ...selected,
  };
}

function safeAssetFilename(assetName) {
  const base = path.basename(String(assetName || 'assistente_pa_setup.exe'));
  const clean = base.replace(/[^A-Za-z0-9._-]/g, '_');
  return clean.toLowerCase().endsWith('.exe') ? clean : `${clean}.exe`;
}

async function downloadInstaller(downloadUrl, assetName, currentVersion, onProgress) {
  const parsedUrl = new URL(downloadUrl);
  if (parsedUrl.protocol !== 'https:' || !/(^|\.)github(usercontent)?\.com$/i.test(parsedUrl.hostname)) {
    throw new Error('URL di download non autorizzato');
  }
  const safeName = safeAssetFilename(assetName);
  const finalPath = path.join(os.tmpdir(), safeName);
  const partPath = `${finalPath}.part`;

  try {
    const resp = await fetch(downloadUrl, {
      headers: { 'User-Agent': `AssistentePA/${currentVersion}` },
      redirect: 'follow',
      signal: AbortSignal.timeout(600000),
    });
    if (!resp.ok || !resp.body) {
      throw new Error(`Download non riuscito (HTTP ${resp.status})`);
    }
    const total = Number(resp.headers.get('content-length') || 0);
    let downloaded = 0;
    const out = fs.createWriteStream(partPath);
    const reader = resp.body.getReader();
    try {
      while (true) {
        const { done, value } = await reader.read();
        if (done) break;
        if (value && value.length) {
          if (!out.write(Buffer.from(value))) {
            await new Promise((resolve, reject) => {
              const onDrain = () => {
                out.off('error', onError);
                resolve();
              };
              const onError = (err) => {
                out.off('drain', onDrain);
                reject(err);
              };
              out.once('drain', onDrain);
              out.once('error', onError);
            });
          }
          downloaded += value.length;
          if (typeof onProgress === 'function') {
            const percent = total > 0 ? Math.min(100, Math.round((downloaded / total) * 100)) : null;
            onProgress({ downloaded, total, percent });
          }
        }
      }
      await new Promise((resolve, reject) => {
        out.once('error', reject);
        out.end(resolve);
      });
    } catch (err) {
      out.destroy();
      throw err;
    }
    fs.renameSync(partPath, finalPath);
    return finalPath;
  } catch (err) {
    try {
      if (fs.existsSync(partPath)) fs.unlinkSync(partPath);
    } catch (_) {
      // ignora errore pulizia file temporaneo
    }
    throw err;
  }
}

function getInstallerArgs(logPath) {
  const args = [
    '/SILENT',
    '/NORESTART',
    '/CLOSEAPPLICATIONS',
    '/FORCECLOSEAPPLICATIONS',
  ];
  if (logPath) {
    args.push(`/LOG=${logPath}`);
  }
  return args;
}

function launchSilentInstaller(installerPath) {
  const logPath = path.join(os.tmpdir(), 'assistente-pa-update.log');
  const args = getInstallerArgs(logPath);
  // Lancio diretto dell'installer Inno Setup (senza wrapper PowerShell e con
  // windowsHide: false) così la barra /SILENT è visibile e il processo resta
  // staccato in modo affidabile quando Electron si chiude.
  const child = spawn(installerPath, args, {
    detached: true,
    stdio: 'ignore',
    windowsHide: false,
  });
  child.unref();
}

function readLocalVersionPolicy() {
  const candidates = [];
  if (process.resourcesPath) {
    candidates.push(path.join(process.resourcesPath, 'version.json'));
  }
  candidates.push(path.resolve(__dirname, '..', 'version.json'));
  for (const filePath of candidates) {
    try {
      if (!fs.existsSync(filePath)) continue;
      const parsed = JSON.parse(fs.readFileSync(filePath, 'utf8'));
      if (parsed && typeof parsed === 'object') {
        return parsed;
      }
    } catch (_) {
      // ignora file non leggibile o corrotto
    }
  }
  return null;
}

function isAllowedGithubDownloadUrl(rawUrl) {
  try {
    const parsedUrl = new URL(String(rawUrl || ''));
    return (
      parsedUrl.protocol === 'https:' &&
      /(^|\.)github(usercontent)?\.com$/i.test(parsedUrl.hostname)
    );
  } catch (_) {
    return false;
  }
}

async function fetchRemoteVersionPolicy(options = {}) {
  const fetchImpl = options.fetch || globalThis.fetch;
  if (typeof fetchImpl !== 'function') return null;

  const channel = options.channel || getChannel(options.currentVersion);
  const branch = channel === 'beta' ? 'dev' : 'main';
  const headers = {
    Accept: 'application/json',
    'User-Agent': `AssistentePA/${options.currentVersion || '0.0.0'}`,
  };

  const candidates = [];
  const assets = Array.isArray(options.release?.assets) ? options.release.assets : [];
  const versionAsset = assets.find((a) => String(a?.name || '').trim().toLowerCase() === 'version.json');
  if (versionAsset && isAllowedGithubDownloadUrl(versionAsset.browser_download_url)) {
    candidates.push(versionAsset.browser_download_url);
  }
  candidates.push(`https://raw.githubusercontent.com/${GITHUB_REPO}/${branch}/version.json`);

  for (const targetUrl of candidates) {
    try {
      const resp = await fetchImpl(targetUrl, {
        headers,
        redirect: 'follow',
        signal: AbortSignal.timeout(5000),
      });
      if (!resp.ok) continue;
      const data = await resp.json();
      if (data && typeof data === 'object') {
        return data;
      }
    } catch (_) {
      // fallback al candidato successivo o null se offline
    }
  }
  return null;
}

function _extractMinVersion(policyObj) {
  if (!policyObj || typeof policyObj !== 'object') return { version: null, reason: '' };
  const raw = String(policyObj.min_required_version || policyObj.minRequiredVersion || '')
    .trim()
    .replace(/^v/i, '');
  const parsed = parseVersion(raw);
  if (!parsed) return { version: null, reason: '' };
  return {
    version: parsed.raw,
    reason: String(policyObj.reason || '').trim(),
  };
}

function evaluateVersionPolicy(currentVersion, { remotePolicy = null, localPolicy = null } = {}) {
  const currentParsed = parseVersion(currentVersion);
  const current = currentParsed ? currentParsed.raw : String(currentVersion || '').trim().replace(/^v/i, '');
  const localInfo = _extractMinVersion(localPolicy);
  const remoteInfo = _extractMinVersion(remotePolicy);

  let minRequiredVersion = localInfo.version;
  let reason = localInfo.reason;
  let source = localInfo.version ? 'local' : '';

  if (remoteInfo.version) {
    if (!minRequiredVersion || compareVersions(remoteInfo.version, minRequiredVersion) > 0) {
      minRequiredVersion = remoteInfo.version;
      reason = remoteInfo.reason || reason;
      source = 'github';
    } else if (compareVersions(remoteInfo.version, minRequiredVersion) === 0 && remoteInfo.reason && !reason) {
      reason = remoteInfo.reason;
    }
  }

  const blocked = Boolean(
    currentParsed && minRequiredVersion && compareVersions(currentParsed, minRequiredVersion) < 0
  );

  return {
    currentVersion: current,
    minRequiredVersion,
    blocked,
    reason,
    source: source || 'local',
  };
}

async function checkVersionPolicy(currentVersion, options = {}) {
  const localPolicy = options.localPolicy !== undefined ? options.localPolicy : readLocalVersionPolicy();
  const remotePolicy =
    options.remotePolicy !== undefined
      ? options.remotePolicy
      : await fetchRemoteVersionPolicy({
          currentVersion,
          channel: options.channel || getChannel(currentVersion),
          release: options.release,
          fetch: options.fetch,
        });
  return evaluateVersionPolicy(currentVersion, { remotePolicy, localPolicy });
}

function isUpdateMandatory(
  currentVersion,
  { release = null, policy = null, requiredBelowVersion = REQUIRED_UPDATE_BELOW_VERSION } = {}
) {
  // Salvaguardia offline/nessuna release: senza una nuova versione effettivamente
  // rilevata dal canale corrente, l'aggiornamento non è mai bloccante.
  if (!release) return false;

  const currentParsed = parseVersion(currentVersion);
  if (!currentParsed) return false;

  // Flag opzionale esplicito (disattivato di default).
  if (release.mandatory === true || policy?.mandatory === true) {
    return true;
  }

  const thresholds = [];
  const defaultThreshold = parseVersion(requiredBelowVersion);
  if (defaultThreshold) thresholds.push(defaultThreshold);
  const policyThreshold = parseVersion(policy?.minRequiredVersion || policy?.min_required_version);
  if (policyThreshold) thresholds.push(policyThreshold);
  if (thresholds.length === 0) return false;

  let effectiveThreshold = thresholds[0];
  for (let i = 1; i < thresholds.length; i++) {
    if (compareVersions(thresholds[i], effectiveThreshold) > 0) {
      effectiveThreshold = thresholds[i];
    }
  }
  return compareVersions(currentParsed, effectiveThreshold) < 0;
}

function findUninstaller(execPath) {
  if (!execPath) return null;
  const candidate = path.join(path.dirname(execPath), 'unins000.exe');
  return fs.existsSync(candidate) ? candidate : null;
}

function launchUninstaller(uninstallerPath) {
  const child = spawn(uninstallerPath, [], {
    detached: true,
    stdio: 'ignore',
    windowsHide: false,
  });
  child.unref();
}

module.exports = {
  GITHUB_REPO,
  GITHUB_REPO_URL,
  GITHUB_RELEASES_PAGE_URL,
  REQUIRED_UPDATE_BELOW_VERSION,
  parseVersion,
  compareVersions,
  getChannel,
  getDisplayName,
  getReleasesUrl,
  selectSetupAsset,
  fetchLatestRelease,
  downloadInstaller,
  getInstallerArgs,
  launchSilentInstaller,
  findUninstaller,
  launchUninstaller,
  readLocalVersionPolicy,
  fetchRemoteVersionPolicy,
  evaluateVersionPolicy,
  checkVersionPolicy,
  isUpdateMandatory,
};
