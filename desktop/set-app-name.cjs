'use strict';
const fs = require('node:fs');
const path = require('node:path');

const file = path.join(__dirname, 'package.json');
const pkg = JSON.parse(fs.readFileSync(file, 'utf8'));
const baseName = (process.env.APP_NAME || 'Assistente PA').trim().replace(/\s+/g, ' ');
if (
  !baseName ||
  baseName.length > 50 ||
  /[<>:"\\\\|?*\x00-\x1F]/.test(baseName) ||
  baseName.includes('/') ||
  /[. ]$/.test(baseName) ||
  /^(CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])$/i.test(baseName)
) {
  throw new Error('Nome applicazione non valido per Windows.');
}

const isBeta = /-(alpha|beta|rc)/i.test(String(pkg.version || ''));
const effectiveName = isBeta && !/\bbeta$/i.test(baseName) ? `${baseName} Beta` : baseName;
pkg.productName = effectiveName;
pkg.build.productName = effectiveName;
pkg.build.appId = isBeta ? 'it.comunesalo.assistantepa.beta' : 'it.comunesalo.assistantepa';
pkg.build.win.icon = isBeta ? 'build/icon_beta.ico' : 'build/icon.ico';
fs.writeFileSync(file, JSON.stringify(pkg, null, 2) + '\n');
console.log(
  `Configurato app=${effectiveName}, version=${pkg.version}, channel=${isBeta ? 'beta' : 'stable'}, appId=${pkg.build.appId}, icon=${pkg.build.win.icon}`
);
