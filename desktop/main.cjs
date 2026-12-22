'use strict';

// Shell Electron: codice locale, preload minimo per versione e aggiornamenti GitHub.
const { app, BrowserWindow, dialog, ipcMain, session, shell } = require('electron');
const { spawn } = require('node:child_process');
const net = require('node:net');
const path = require('node:path');
const fs = require('node:fs');
const { randomBytes } = require('node:crypto');

const updater = require('./updater.cjs');

let backend = null;
let backendBaseUrl = null;
let win = null;
let updateCheckTimer = null;
let updatePollInterval = null;
let lastUpdateCheckAt = 0;
let shuttingDown = false;
let shutdownBackupStarted = false;
let updateBusy = false;
let availableRelease = null;
const token = randomBytes(32).toString('hex');

const UPDATE_POLL_INTERVAL_MS = 20 * 60 * 1000; // 20 minuti
const FOCUS_UPDATE_CHECK_MIN_GAP_MS = 2 * 60 * 1000; // evita raffiche su alt-tab rapidi

const APP_VERSION = app.getVersion();
const APP_CHANNEL = updater.getChannel(APP_VERSION);
const APP_DISPLAY_NAME = updater.getDisplayName(APP_VERSION);
const APP_USER_MODEL_ID =
  APP_CHANNEL === 'beta' ? 'it.comunesalo.assistantepa.beta' : 'it.comunesalo.assistantepa';
const WINDOW_TITLE =
  APP_CHANNEL === 'beta'
    ? `Assistente PA [BETA] — v${APP_VERSION}`
    : `Assistente PA — v${APP_VERSION}`;

// Separa profilo, AppUserModelID taskbar e single-instance lock tra Beta e Stabile
// così le due versioni possono essere installate, fissate sulla taskbar e tenute aperte insieme.
if (process.platform === 'win32') {
  app.setAppUserModelId(APP_USER_MODEL_ID);
}
app.setName(APP_DISPLAY_NAME);
app.setPath('userData', path.join(app.getPath('appData'), APP_DISPLAY_NAME));

let updateState = {
  status: 'idle', // idle | checking | available | up-to-date | downloading | installing | error
  currentVersion: APP_VERSION,
  channel: APP_CHANNEL,
  remoteVersion: null,
  minRequiredVersion: null,
  minRequiredReason: '',
  updateRequired: false,
  releaseUrl: updater.getReleasesUrl(APP_VERSION),
  notes: '',
  progress: null,
  message: '',
};

function getActiveWindow() {
  return win && !win.isDestroyed() ? win : null;
}

function clearUpdateCheckTimer() {
  if (updateCheckTimer) {
    clearTimeout(updateCheckTimer);
    updateCheckTimer = null;
  }
  if (updatePollInterval) {
    clearInterval(updatePollInterval);
    updatePollInterval = null;
  }
}

function publishUpdateState(patch) {
  updateState = { ...updateState, ...patch };
  const activeWin = getActiveWindow();
  if (activeWin && activeWin.webContents && !activeWin.webContents.isDestroyed()) {
    activeWin.webContents.send('pdfsuite:update-state', updateState);
  }
  return updateState;
}

function getFreePort() {
  return new Promise((resolve, reject) => {
    const srv = net.createServer();
    srv.once('error', reject);
    srv.listen(0, '127.0.0.1', () => {
      const port = srv.address().port;
      srv.close(() => resolve(port));
    });
  });
}

function backendFile() {
  if (app.isPackaged) {
    return path.join(process.resourcesPath, 'bin', 'pdfsuite-backend', 'pdfsuite-backend.exe');
  }
  return path.resolve(__dirname, '..', 'dist', 'pdfsuite-backend', 'pdfsuite-backend.exe');
}

async function waitForBackend(url, timeoutMs = 90000) {
  const start = Date.now();
  let lastError = '';
  while (Date.now() - start < timeoutMs) {
    if (!backend || backend.exitCode !== null || backend.killed) {
      throw new Error('Il motore PDF si è chiuso prima di avviarsi.');
    }
    try {
      const r = await fetch(url + '/api/health', {
        headers: { 'X-PDF-Suite-Token': token },
        signal: AbortSignal.timeout(2500),
      });
      if (r.ok && (await r.json()).ready) return;
      lastError = `HTTP ${r.status}`;
    } catch (e) {
      lastError = String(e);
    }
    await new Promise((resolve) => setTimeout(resolve, 450));
  }
  throw new Error('Il motore locale non risponde. ' + lastError);
}

function stopBackend() {
  shuttingDown = true;
  if (backend && backend.exitCode === null && !backend.killed) {
    const pid = backend.pid;
    try {
      backend.kill();
    } catch (_) {
      // ignora
    }
    if (process.platform === 'win32' && pid) {
      try {
        const killer = spawn('taskkill', ['/F', '/T', '/PID', String(pid)], {
          windowsHide: true,
          stdio: 'ignore',
        });
        killer.unref();
      } catch (_) {
        // ignora
      }
    }
  }
  backend = null;
}

async function triggerShutdownBackup(timeoutMs = 3500) {
  if (shutdownBackupStarted) return;
  shutdownBackupStarted = true;
  if (!backendBaseUrl || !backend || backend.exitCode !== null || backend.killed) return;
  try {
    await fetch(backendBaseUrl + '/api/calendar/backup/shutdown', {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'X-PDF-Suite-Token': token,
      },
      body: '{}',
      signal: AbortSignal.timeout(timeoutMs),
    });
  } catch (_) {
    // non bloccante alla chiusura dell'applicazione
  }
}

async function stopBackendAsync(timeoutMs = 2500) {
  shuttingDown = true;
  const proc = backend;
  backend = null;
  if (!proc || proc.exitCode !== null) return;
  const pid = proc.pid;
  await new Promise((resolve) => {
    let settled = false;
    const finish = () => {
      if (!settled) {
        settled = true;
        resolve();
      }
    };
    const timer = setTimeout(finish, timeoutMs);
    proc.once('exit', () => {
      clearTimeout(timer);
      finish();
    });
    try {
      proc.kill();
    } catch (_) {
      // ignora
    }
    if (process.platform === 'win32' && pid) {
      try {
        const killer = spawn('taskkill', ['/F', '/T', '/PID', String(pid)], {
          windowsHide: true,
          stdio: 'ignore',
        });
        killer.once('exit', () => {
          setTimeout(() => {
            clearTimeout(timer);
            finish();
          }, 250);
        });
      } catch (_) {
        // ignora
      }
    }
  });
}

function windowIcon() {
  const iconName = APP_CHANNEL === 'beta' ? 'icon_beta.ico' : 'icon.ico';
  const candidates = app.isPackaged
    ? [
        path.join(process.resourcesPath, iconName),
        path.join(process.resourcesPath, 'icon.ico'),
      ]
    : [
        path.join(__dirname, 'build', iconName),
        path.join(__dirname, 'build', 'icon.ico'),
      ];
  return candidates.find((p) => fs.existsSync(p));
}

async function notifyBackendVersionPolicy(policy) {
  if (!backendBaseUrl || !policy || !policy.minRequiredVersion) return;
  try {
    await fetch(backendBaseUrl + '/api/startup/remote-version-policy', {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'X-PDF-Suite-Token': token,
      },
      body: JSON.stringify({
        minRequiredVersion: policy.minRequiredVersion,
        reason: policy.reason || '',
        source: policy.source || 'github',
      }),
      signal: AbortSignal.timeout(2500),
    });
  } catch (_) {
    // non bloccante se il backend sta chiudendosi
  }
}

async function checkUpdates({ promptUser = false } = {}) {
  if (updateBusy) return updateState;
  updateBusy = true;
  lastUpdateCheckAt = Date.now();
  publishUpdateState({
    status: 'checking',
    progress: null,
    message: 'Controllo aggiornamenti su GitHub in corso…',
  });
  let release = null;
  let releaseError = null;
  try {
    release = await updater.fetchLatestRelease(APP_VERSION, { channel: APP_CHANNEL });
  } catch (err) {
    releaseError = err;
  }

  let policy = null;
  if (!releaseError) {
    try {
      policy = await updater.checkVersionPolicy(APP_VERSION, { channel: APP_CHANNEL, release });
      await notifyBackendVersionPolicy(policy);
    } catch (_) {
      policy = null;
    }
  }

  const isMandatory = release
    ? updater.isUpdateMandatory(APP_VERSION, { release, policy })
    : false;
  const effectiveMinVersion =
    policy?.minRequiredVersion || updater.REQUIRED_UPDATE_BELOW_VERSION || null;

  const policyPatch = {
    minRequiredVersion: effectiveMinVersion,
    minRequiredReason: policy?.reason || '',
    updateRequired: isMandatory,
  };

  try {
    if (release) {
      availableRelease = release;
      publishUpdateState({
        status: 'available',
        remoteVersion: release.version,
        releaseUrl: release.releaseUrl,
        notes: release.notes || '',
        progress: null,
        ...policyPatch,
        message: isMandatory
          ? `Aggiornamento obbligatorio disponibile: v${release.version} (versione attuale: v${APP_VERSION}).`
          : `È disponibile la versione v${release.version} (attuale: v${APP_VERSION}).`,
      });
      // Per gli aggiornamenti obbligatori non mostriamo il dialog nativo chiudibile
      // con "Più tardi": il renderer mostra subito il modale bloccante dedicato.
      const activeWin = getActiveWindow();
      if (promptUser && !isMandatory && !shuttingDown && activeWin) {
        const answer = await dialog.showMessageBox(activeWin, {
          type: 'info',
          buttons: ['Aggiorna ora', 'Più tardi'],
          defaultId: 0,
          cancelId: 1,
          title: `Aggiornamento disponibile — ${APP_DISPLAY_NAME}`,
          message: `È disponibile una nuova versione: v${release.version}`,
          detail:
            `Versione installata: v${APP_VERSION} (canale ${APP_CHANNEL === 'beta' ? 'Beta' : 'Stabile'}).\n` +
            "Vuoi scaricare e installare l'aggiornamento automaticamente ora?",
        });
        updateBusy = false;
        if (answer.response === 0) {
          return installAvailableUpdate();
        }
        return updateState;
      }
    } else if (releaseError) {
      // Salvaguardia offline: in caso di errore rete/timeout non blocchiamo mai l'app.
      publishUpdateState({
        status: 'error',
        progress: null,
        minRequiredVersion: policy?.minRequiredVersion || null,
        minRequiredReason: policy?.reason || '',
        updateRequired: false,
        message: 'Impossibile verificare gli aggiornamenti (offline o GitHub non raggiungibile).',
      });
    } else {
      availableRelease = null;
      publishUpdateState({
        status: 'up-to-date',
        remoteVersion: null,
        progress: null,
        ...policyPatch,
        updateRequired: false,
        message: `Applicazione aggiornata all'ultima versione disponibile (v${APP_VERSION}).`,
      });
    }
  } finally {
    updateBusy = false;
  }
  return updateState;
}

async function installAvailableUpdate() {
  if (updateBusy) return updateState;
  if (!availableRelease) {
    await checkUpdates({ promptUser: false });
  }
  if (!availableRelease) return updateState;

  updateBusy = true;
  const target = availableRelease;
  publishUpdateState({
    status: 'downloading',
    remoteVersion: target.version,
    progress: 0,
    message: `Download versione v${target.version} in corso…`,
  });
  try {
    const installerPath = await updater.downloadInstaller(
      target.downloadUrl,
      target.assetName,
      APP_VERSION,
      ({ percent }) => {
        publishUpdateState({
          status: 'downloading',
          progress: percent,
          message:
            percent !== null
              ? `Download versione v${target.version}: ${percent}%`
              : `Download versione v${target.version} in corso…`,
        });
      }
    );
    publishUpdateState({
      status: 'installing',
      progress: 100,
      message: `Chiusura motore locale e avvio installazione v${target.version}…`,
    });
    await triggerShutdownBackup(3000);
    await stopBackendAsync();
    clearUpdateCheckTimer();
    BrowserWindow.getAllWindows().forEach((w) => {
      if (!w.isDestroyed()) w.destroy();
    });
    win = null;
    updater.launchSilentInstaller(installerPath);
    setTimeout(() => app.exit(0), 50);
    return updateState;
  } catch (err) {
    publishUpdateState({
      status: 'error',
      progress: null,
      message: `Aggiornamento non riuscito: ${err instanceof Error ? err.message : String(err)}`,
    });
    return updateState;
  } finally {
    updateBusy = false;
  }
}

function registerIpc() {
  ipcMain.handle('pdfsuite:get-app-info', () => ({
    version: APP_VERSION,
    channel: APP_CHANNEL,
    displayName: APP_DISPLAY_NAME,
    repoUrl: updater.GITHUB_REPO_URL,
    releasesUrl: updater.getReleasesUrl(APP_VERSION),
    isPackaged: app.isPackaged,
    canUninstall: app.isPackaged && Boolean(updater.findUninstaller(process.execPath)),
    updateState,
  }));

  ipcMain.handle('pdfsuite:check-updates', () => checkUpdates({ promptUser: false }));
  ipcMain.handle('pdfsuite:install-update', () => installAvailableUpdate());

  ipcMain.handle('pdfsuite:uninstall-app', async () => {
    if (!app.isPackaged) {
      return { started: false, message: 'Disponibile solo nella versione installata tramite setup Windows.' };
    }
    const uninstaller = updater.findUninstaller(process.execPath);
    if (!uninstaller) {
      return { started: false, message: 'Programma di disinstallazione non trovato nella cartella di installazione.' };
    }
    const uninstallDialogOpts = {
      type: 'warning',
      buttons: ['Disinstalla', 'Annulla'],
      defaultId: 1,
      cancelId: 1,
      title: `Disinstalla ${APP_DISPLAY_NAME}`,
      message: `Vuoi disinstallare completamente ${APP_DISPLAY_NAME}?`,
      detail: "L'applicazione verrà chiusa e saranno rimossi esclusivamente i file eseguibili del programma. Le impostazioni locali, le chiavi API, i modelli scaricati e tutte le cartelle di lavoro/SharePoint/OneDrive (inclusi i file del Calendario e i tuoi PDF) non saranno toccati.",
    };
    const activeWin = getActiveWindow();
    const confirm = activeWin
      ? await dialog.showMessageBox(activeWin, uninstallDialogOpts)
      : await dialog.showMessageBox(uninstallDialogOpts);
    if (confirm.response !== 0) return { started: false, cancelled: true };
    await triggerShutdownBackup(3000);
    stopBackend();
    updater.launchUninstaller(uninstaller);
    app.quit();
    return { started: true };
  });

  ipcMain.handle('pdfsuite:open-external', async (_event, targetUrl) => {
    try {
      const parsed = new URL(String(targetUrl || ''));
      const allowedGithub =
        parsed.hostname === 'github.com' &&
        (parsed.pathname.startsWith('/Comune-di-Salo/AssistentePA') ||
          parsed.pathname.startsWith('/Comune-di-Salo/PDF-Suite-Desktop'));
      const allowedHuggingFace =
        parsed.hostname === 'huggingface.co' &&
        (parsed.pathname.startsWith('/rizzoaiacademy/rizzo-pii-0.3B') ||
          parsed.pathname.startsWith('/rizzoaiacademy/rizzo-ocr') ||
          parsed.pathname.startsWith('/PaddlePaddle/PP-OCRv6_small_det_onnx') ||
          parsed.pathname.startsWith('/PaddlePaddle/PP-OCRv6_small_rec_onnx') ||
          parsed.pathname.startsWith('/PaddlePaddle/SLANet_plus_onnx'));
      if (parsed.protocol === 'https:' && (allowedGithub || allowedHuggingFace)) {
        await shell.openExternal(parsed.toString());
        return true;
      }
    } catch (_) {
      // ignora URL non validi
    }
    return false;
  });

  ipcMain.handle('pdfsuite:select-folder', async (_event, defaultPathOrOpts) => {
    try {
      const isObj = defaultPathOrOpts && typeof defaultPathOrOpts === 'object';
      const title =
        isObj && typeof defaultPathOrOpts.title === 'string' && defaultPathOrOpts.title.trim()
          ? defaultPathOrOpts.title.trim()
          : 'Seleziona la cartella SharePoint del Calendario';
      const candidate = String(
        isObj ? defaultPathOrOpts.defaultPath || '' : defaultPathOrOpts || ''
      ).trim();
      const opts = {
        title,
        properties: ['openDirectory', 'createDirectory'],
      };
      if (candidate && fs.existsSync(candidate)) {
        opts.defaultPath = candidate;
      }
      const activeWin = getActiveWindow();
      const res = activeWin
        ? await dialog.showOpenDialog(activeWin, opts)
        : await dialog.showOpenDialog(opts);
      if (res.canceled || !res.filePaths || !res.filePaths.length) {
        return { cancelled: true, path: '' };
      }
      return { cancelled: false, path: res.filePaths[0] };
    } catch (err) {
      return { cancelled: true, path: '', error: String(err && err.message ? err.message : err) };
    }
  });

  ipcMain.handle('pdfsuite:open-folder', async (_event, targetPath) => {
    try {
      const p = String(targetPath || '').trim();
      if (p && fs.existsSync(p) && fs.statSync(p).isDirectory()) {
        await shell.openPath(p);
        return true;
      }
    } catch (_) {
      // ignora
    }
    return false;
  });

  ipcMain.handle('pdfsuite:show-in-folder', async (_event, targetPath) => {
    try {
      const p = String(targetPath || '').trim();
      if (!p) return false;
      if (fs.existsSync(p)) {
        if (fs.statSync(p).isDirectory()) {
          await shell.openPath(p);
        } else {
          shell.showItemInFolder(p);
        }
        return true;
      }
      const parent = path.dirname(p);
      if (parent && parent !== p && fs.existsSync(parent) && fs.statSync(parent).isDirectory()) {
        await shell.openPath(parent);
        return true;
      }
    } catch (_) {
      // ignora
    }
    return false;
  });

  ipcMain.handle('pdfsuite:save-file', async (_event, payload) => {
    try {
      const opts = payload && typeof payload === 'object' ? payload : {};
      const defaultPath = String(opts.defaultPath || opts.filename || 'documento_OCR.pdf').trim();
      const filters = Array.isArray(opts.filters) && opts.filters.length
        ? opts.filters
        : [
            { name: 'Documenti PDF', extensions: ['pdf'] },
            { name: 'Documenti Word', extensions: ['docx'] },
          ];
      const base64Data = String(opts.base64Data || '').trim();
      if (!base64Data) {
        return { cancelled: true, path: '', error: 'Nessun contenuto da salvare.' };
      }
      const saveOpts = {
        title: String(opts.title || 'Salva documento elaborato'),
        defaultPath,
        filters,
      };
      const activeWin = getActiveWindow();
      const res = activeWin
        ? await dialog.showSaveDialog(activeWin, saveOpts)
        : await dialog.showSaveDialog(saveOpts);
      if (res.canceled || !res.filePath) {
        return { cancelled: true, path: '' };
      }
      fs.writeFileSync(res.filePath, Buffer.from(base64Data, 'base64'));
      return { cancelled: false, path: res.filePath };
    } catch (err) {
      return { cancelled: true, path: '', error: String(err && err.message ? err.message : err) };
    }
  });
}

async function launch() {
  const exe = backendFile();
  if (!fs.existsSync(exe)) throw new Error('Motore PDF non trovato: ' + exe);
  const port = await getFreePort();
  const base = 'http://127.0.0.1:' + port;
  backendBaseUrl = base;
  const allowedURL = new URL(base);
  const gsRoot = app.isPackaged
    ? path.join(process.resourcesPath, 'ghostscript')
    : path.resolve(__dirname, '..', 'dist', 'ghostscript');
  const gsBin = path.join(gsRoot, 'bin', 'gswin64c.exe');
  const gsIcc = path.join(gsRoot, 'iccprofiles', 'srgb.icc');

  // Associa il token a tutte le chiamate API, comprese le miniature <img>.
  session.defaultSession.webRequest.onBeforeSendHeaders({ urls: [base + '/*'] }, (details, callback) => {
    callback({ requestHeaders: { ...details.requestHeaders, 'X-PDF-Suite-Token': token } });
  });

  backend = spawn(exe, [], {
    cwd: path.dirname(exe),
    env: {
      ...process.env,
      PDF_SUITE_PORT: String(port),
      PDF_SUITE_NO_BROWSER: '1',
      PDF_SUITE_AUTH_TOKEN: token,
      PDF_SUITE_APP_VERSION: APP_VERSION,
      ASSISTENTE_PA_APP_VERSION: APP_VERSION,
      ASSISTENTE_PA_APP_DIR: app.isPackaged ? path.dirname(process.execPath) : path.resolve(__dirname, '..'),
      ...(fs.existsSync(gsBin) ? { PDF_SUITE_GS_BIN: gsBin } : {}),
      ...(fs.existsSync(gsIcc) ? { PDF_SUITE_GS_ICC: gsIcc } : {}),
    },
    windowsHide: true,
    stdio: 'ignore',
  });
  backend.on('error', (err) => {
    if (!shuttingDown) dialog.showErrorBox('Errore Assistente PA', String(err));
  });
  backend.on('exit', () => {
    if (!shuttingDown) app.quit();
  });

  win = new BrowserWindow({
    width: 1440,
    height: 900,
    minWidth: 1020,
    minHeight: 670,
    show: false,
    autoHideMenuBar: true,
    backgroundColor: '#f6f7f5',
    title: WINDOW_TITLE,
    icon: windowIcon(),
    webPreferences: {
      preload: path.join(__dirname, 'preload.cjs'),
      nodeIntegration: false,
      contextIsolation: true,
      sandbox: true,
      webSecurity: true,
      webviewTag: false,
    },
  });
  const currentWin = win;
  currentWin.on('closed', () => {
    clearUpdateCheckTimer();
    if (win === currentWin) win = null;
  });
  currentWin.once('ready-to-show', () => {
    if (currentWin.isDestroyed()) return;
    currentWin.maximize();
    currentWin.show();
  });
  if (currentWin.webContents && !currentWin.webContents.isDestroyed()) {
    currentWin.webContents.on('page-title-updated', (event) => {
      event.preventDefault();
      if (!currentWin.isDestroyed()) currentWin.setTitle(WINDOW_TITLE);
    });
    currentWin.webContents.setWindowOpenHandler(() => ({ action: 'deny' }));
    currentWin.webContents.on('will-navigate', (event, destination) => {
      try {
        const u = new URL(destination);
        if (u.origin !== allowedURL.origin) event.preventDefault();
      } catch (_) {
        event.preventDefault();
      }
    });
  }

  const isBeta = APP_CHANNEL === 'beta';
  const accent = isBeta ? '#d97706' : '#147b73';
  const badgeHtml = isBeta
    ? `<div class="beta">VERSIONE BETA · v${APP_VERSION}</div>`
    : `<div class="ver">v${APP_VERSION}</div>`;
  const splash = `<!DOCTYPE html><html lang="it"><head><meta charset="UTF-8"><style>
  body{margin:0;background:#f6f7f5;color:#182b35;min-height:100vh;display:grid;place-items:center;
  font-family:Segoe UI,Arial,sans-serif}main{text-align:center;max-width:360px}
  .icon{background:${accent};color:#fff;border-radius:22px;width:80px;height:80px;margin:0 auto 18px;
  display:grid;place-items:center;font-size:37px}h1{font-size:23px;margin:10px 0 6px}
  .beta{display:inline-block;background:#fef3c7;color:#b45309;border:1px solid #f59e0b;border-radius:99px;
  padding:4px 12px;font-size:11px;font-weight:800;letter-spacing:.8px;margin-bottom:8px}
  .ver{color:#677d73;font-size:12px;font-weight:700;margin-bottom:8px}
  p{color:#677d73;font-size:14px;margin:6px 0}.track{background:#d8e9dd;border-radius:9px;height:5px;overflow:hidden;margin-top:24px}
  .bar{background:${accent};width:40%;height:100%;animation:move 1.4s ease-in-out infinite alternate}
  @keyframes move{from{transform:translateX(0)}to{transform:translateX(150%)}}
  </style></head><body><main><div class="icon"><svg width="42" height="42" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M2 8.5c2.2.8 5 .9 8 .5M2 14.5l2.5.4M22 8.5c-2.2.8-3.6.7-5 0-2-1.2-4.2-.8-6.2.8L7.5 11.8c-.7.7-.4 1.9.6 2 1 .1 2.2-.6 3.4-1.6l4 3.5c.8.7-.2 2-1.2 1.3l-1-.8c.7.9-.3 2.2-1.3 1.4l-.8-.7c.7.9-.3 2.2-1.4 1.3M22 14.5l-4.5.7"/></svg></div><h1>${APP_DISPLAY_NAME}</h1>${badgeHtml}
  <p>Preparazione del motore locale…</p><div class="track"><div class="bar"></div></div>
  </main></body></html>`;

  if (shuttingDown || currentWin.isDestroyed()) return;
  await currentWin.loadURL('data:text/html;charset=utf-8,' + encodeURIComponent(splash));
  await waitForBackend(base);
  if (shuttingDown || currentWin.isDestroyed()) return;
  await currentWin.loadURL(base);
  if (shuttingDown || currentWin.isDestroyed()) return;
  currentWin.setTitle(WINDOW_TITLE);

  // Controllo aggiornamenti in background all'avvio, polling periodico (20 min)
  // e ricontrollo al ritorno in focus della finestra (solo eseguibile installato).
  if (app.isPackaged && !shuttingDown && !currentWin.isDestroyed()) {
    clearUpdateCheckTimer();
    updateCheckTimer = setTimeout(() => {
      updateCheckTimer = null;
      if (shuttingDown || !getActiveWindow()) return;
      checkUpdates({ promptUser: true }).catch(() => {});
    }, 1500);
    updatePollInterval = setInterval(() => {
      if (shuttingDown || !getActiveWindow() || updateBusy) return;
      checkUpdates({ promptUser: false }).catch(() => {});
    }, UPDATE_POLL_INTERVAL_MS);
    currentWin.on('focus', () => {
      if (shuttingDown || !getActiveWindow() || updateBusy) return;
      if (Date.now() - lastUpdateCheckAt < FOCUS_UPDATE_CHECK_MIN_GAP_MS) return;
      checkUpdates({ promptUser: false }).catch(() => {});
    });
  }
}

if (!app.requestSingleInstanceLock()) {
  app.quit();
} else {
  app.on('second-instance', () => {
    const activeWin = getActiveWindow();
    if (activeWin) {
      if (activeWin.isMinimized()) activeWin.restore();
      activeWin.focus();
    }
  });
  app.whenReady()
    .then(() => {
      registerIpc();
      return launch();
    })
    .catch((err) => {
      if (!shuttingDown) {
        dialog.showErrorBox('Avvio Assistente PA non riuscito', String(err.message || err));
      }
      app.quit();
    });
}
app.on('before-quit', (event) => {
  clearUpdateCheckTimer();
  if (!shutdownBackupStarted && backendBaseUrl && backend && backend.exitCode === null && !backend.killed) {
    event.preventDefault();
    triggerShutdownBackup(3500).finally(() => {
      stopBackend();
      app.quit();
    });
    return;
  }
  stopBackend();
});
app.on('window-all-closed', () => app.quit());
