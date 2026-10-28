'use strict';

// Shell Electron: solo codice locale, nessun preload privilegiato esposto al renderer.
const { app, BrowserWindow, dialog, session } = require('electron');
const { spawn } = require('node:child_process');
const net = require('node:net');
const path = require('node:path');
const fs = require('node:fs');
const { randomBytes } = require('node:crypto');

let backend = null;
let win = null;
let shuttingDown = false;
const token = randomBytes(32).toString('hex');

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
  if (app.isPackaged) return path.join(process.resourcesPath, 'bin', 'pdfsuite-backend.exe');
  return path.resolve(__dirname, '..', 'dist', 'pdfsuite-backend.exe');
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
        signal: AbortSignal.timeout(2500)
      });
      if (r.ok && (await r.json()).ready) return;
      lastError = `HTTP ${r.status}`;
    } catch (e) { lastError = String(e); }
    await new Promise(resolve => setTimeout(resolve, 450));
  }
  throw new Error('Il motore locale non risponde. ' + lastError);
}

function stopBackend() {
  shuttingDown = true;
  if (backend && backend.exitCode === null && !backend.killed) backend.kill();
  backend = null;
}

function windowIcon() {
  const iconPath = app.isPackaged
    ? path.join(process.resourcesPath, 'icon.ico')
    : path.join(__dirname, 'build', 'icon.ico');
  return fs.existsSync(iconPath) ? iconPath : undefined;
}

async function launch() {
  const exe = backendFile();
  if (!fs.existsSync(exe)) throw new Error('Motore PDF non trovato: ' + exe);
  const port = await getFreePort();
  const base = 'http://127.0.0.1:' + port;
  const allowedURL = new URL(base);

  // Associa il token a tutte le chiamate API, comprese le miniature <img>.
  session.defaultSession.webRequest.onBeforeSendHeaders({urls: [base + '/*']}, (details, callback) => {
    callback({ requestHeaders: { ...details.requestHeaders, 'X-PDF-Suite-Token': token } });
  });

  backend = spawn(exe, [], {
    cwd: path.dirname(exe),
    env: {
      ...process.env,
      PDF_SUITE_PORT: String(port),
      PDF_SUITE_NO_BROWSER: '1',
      PDF_SUITE_AUTH_TOKEN: token
    },
    windowsHide: true,
    stdio: 'ignore'
  });
  backend.on('error', err => { if (!shuttingDown) dialog.showErrorBox('Errore PDF Suite', String(err)); });
  backend.on('exit', () => { if (!shuttingDown) app.quit(); });
  await waitForBackend(base);

  win = new BrowserWindow({
    width: 1440,
    height: 900,
    minWidth: 1020,
    minHeight: 670,
    show: false,
    autoHideMenuBar: true,
    backgroundColor: '#f6f7f5',
    icon: windowIcon(),
    webPreferences: {
      nodeIntegration: false,
      contextIsolation: true,
      sandbox: true,
      webSecurity: true,
      webviewTag: false
    }
  });
  win.once('ready-to-show', () => win && win.show());
  win.webContents.setWindowOpenHandler(() => ({action: 'deny'}));
  win.webContents.on('will-navigate', (event, destination) => {
    try {
      const u = new URL(destination);
      if (u.origin !== allowedURL.origin) event.preventDefault();
    } catch (_) { event.preventDefault(); }
  });
  await win.loadURL(base);
}

if (!app.requestSingleInstanceLock()) {
  app.quit();
} else {
  app.on('second-instance', () => { if (win) { if (win.isMinimized()) win.restore(); win.focus(); } });
  app.whenReady().then(launch).catch(err => {
    dialog.showErrorBox('Avvio PDF Suite non riuscito', String(err.message || err));
    app.quit();
  });
}
app.on('before-quit', stopBackend);
app.on('window-all-closed', () => app.quit());
