'use strict';

const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const { spawn } = require('node:child_process');

const GITHUB_REPO = 'Comune-di-Salo/PDF-Suite-Desktop';
const GITHUB_REPO_URL = `https://github.com/${GITHUB_REPO}`;
const GITHUB_RELEASES_PAGE_URL = `${GITHUB_REPO_URL}/releases`;
const GITHUB_LATEST_RELEASE_API = `https://api.github.com/repos/${GITHUB_REPO}/releases/latest`;
const GITHUB_ALL_RELEASES_API = `https://api.github.com/repos/${GITHUB_REPO}/releases?per_page=20`;

const PRERELEASE_RANK = { alpha: 1, a: 1, beta: 2, b: 2, rc: 3 };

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
  return getChannel(version) === 'beta' ? 'PDF Suite Beta' : 'PDF Suite';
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
    'User-Agent': `PDFSuiteDesktop/${current.raw}`,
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
    ...selected,
  };
}

function safeAssetFilename(assetName) {
  const base = path.basename(String(assetName || 'pdf_suite_setup.exe'));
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
      headers: { 'User-Agent': `PDFSuiteDesktop/${currentVersion}` },
      redirect: 'follow',
      signal: AbortSignal.timeout(180000),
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
          out.write(Buffer.from(value));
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
  const logPath = path.join(os.tmpdir(), 'pdfsuite-update.log');
  const args = getInstallerArgs(logPath);

  if (process.platform === 'win32') {
    // Attende 2 secondi prima di avviare Inno Setup così Electron e il backend
    // Python rilasciano completamente tutti i lock sui file in _internal/.
    // I percorsi vengono passati via env per evitare problemi con spazi o accenti.
    const psExe = path.join(
      process.env.SystemRoot || 'C:\\Windows',
      'System32',
      'WindowsPowerShell',
      'v1.0',
      'powershell.exe'
    );
    const script =
      'Start-Sleep -Seconds 2; ' +
      'Start-Process -FilePath $env:PDF_SUITE_UPDATER_EXE -ArgumentList @(' +
      "'/SILENT','/NORESTART','/CLOSEAPPLICATIONS','/FORCECLOSEAPPLICATIONS',('/LOG=' + $env:PDF_SUITE_UPDATER_LOG)" +
      ')';
    const child = spawn(
      fs.existsSync(psExe) ? psExe : 'powershell.exe',
      ['-NoProfile', '-NonInteractive', '-WindowStyle', 'Hidden', '-Command', script],
      {
        detached: true,
        stdio: 'ignore',
        windowsHide: true,
        env: {
          ...process.env,
          PDF_SUITE_UPDATER_EXE: installerPath,
          PDF_SUITE_UPDATER_LOG: logPath,
        },
      }
    );
    child.unref();
    return;
  }

  const child = spawn(installerPath, args, {
    detached: true,
    stdio: 'ignore',
    windowsHide: false,
  });
  child.unref();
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
};
