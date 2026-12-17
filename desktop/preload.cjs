'use strict';

// Preload minimo con contextIsolation + sandbox: espone al renderer solo le
// informazioni di versione/canale e i comandi controllati di aggiornamento.
const { contextBridge, ipcRenderer } = require('electron');

contextBridge.exposeInMainWorld('pdfSuiteDesktop', {
  getAppInfo: () => ipcRenderer.invoke('pdfsuite:get-app-info'),
  checkForUpdates: () => ipcRenderer.invoke('pdfsuite:check-updates'),
  installUpdate: () => ipcRenderer.invoke('pdfsuite:install-update'),
  uninstallApp: () => ipcRenderer.invoke('pdfsuite:uninstall-app'),
  openExternal: (url) => ipcRenderer.invoke('pdfsuite:open-external', url),
  selectFolder: (defaultPathOrOpts) => ipcRenderer.invoke('pdfsuite:select-folder', defaultPathOrOpts),
  openFolder: (targetPath) => ipcRenderer.invoke('pdfsuite:open-folder', targetPath),
  showItemInFolder: (targetPath) => ipcRenderer.invoke('pdfsuite:show-in-folder', targetPath),
  saveFile: (options) => ipcRenderer.invoke('pdfsuite:save-file', options),
  onUpdateState: (listener) => {
    if (typeof listener !== 'function') return () => {};
    const wrapped = (_event, state) => listener(state);
    ipcRenderer.on('pdfsuite:update-state', wrapped);
    return () => ipcRenderer.removeListener('pdfsuite:update-state', wrapped);
  },
});
