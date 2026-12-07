'use strict';
const fs = require('node:fs');
const path = require('node:path');

const file = path.join(__dirname, 'package.json');
const pkg = JSON.parse(fs.readFileSync(file, 'utf8'));
const name = (process.env.APP_NAME || 'PDF Suite').trim().replace(/\s+/g, ' ');
if (
  !name ||
  name.length > 55 ||
  /[<>:"\\\\|?*\x00-\x1F]/.test(name) ||
  name.includes('/') ||
  /[. ]$/.test(name) ||
  /^(CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])$/i.test(name)
) {
  throw new Error('Nome applicazione non valido per Windows.');
}

const isBeta = /-(alpha|beta|rc)/i.test(String(pkg.version || ''));
pkg.productName = name;
pkg.build.productName = name;
pkg.build.win.icon = isBeta ? 'build/icon_beta.ico' : 'build/icon.ico';
fs.writeFileSync(file, JSON.stringify(pkg, null, 2) + '\n');
console.log(
  `Configurato app=${name}, version=${pkg.version}, channel=${isBeta ? 'beta' : 'stable'}, icon=${pkg.build.win.icon}`
);
