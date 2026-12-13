'use strict';

const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const updater = require('../updater.cjs');

test('parseVersion e compareVersions gestiscono beta e stable correttamente', () => {
  assert.equal(updater.getChannel('0.11.0-beta.1'), 'beta');
  assert.equal(updater.getChannel('1.0.0'), 'stable');
  assert.equal(updater.compareVersions('0.11.0-beta.2', '0.11.0-beta.1'), 1);
  assert.equal(updater.compareVersions('0.11.0', '0.11.0-beta.9'), 1);
  assert.equal(updater.compareVersions('0.11.0-beta.1', '0.11.0-beta.1'), 0);
  assert.equal(updater.compareVersions('0.10.3', '0.11.0-beta.1'), -1);
  assert.equal(updater.compareVersions('1.0.0-rc.1', '1.0.0-beta.3'), 1);
});

test('selectSetupAsset sceglie solo l installer coerente col canale', () => {
  const assets = [
    { name: 'assistente_pa_setup_v1.0.0.exe', browser_download_url: 'https://github.com/a/stable.exe', size: 100 },
    { name: 'assistente_pa_setup_beta_v1.0.1-beta.1.exe', browser_download_url: 'https://github.com/a/beta.exe', size: 120 },
    { name: 'notes.txt', browser_download_url: 'https://github.com/a/notes.txt', size: 10 },
  ];
  assert.equal(updater.selectSetupAsset(assets, 'beta')?.assetName, 'assistente_pa_setup_beta_v1.0.1-beta.1.exe');
  assert.equal(updater.selectSetupAsset(assets, 'stable')?.assetName, 'assistente_pa_setup_v1.0.0.exe');
});

test('fetchLatestRelease in canale beta seleziona la pre-release più recente', async () => {
  const fakeFetch = async () => ({
    ok: true,
    status: 200,
    json: async () => [
      {
        tag_name: 'v0.11.0-beta.1',
        draft: false,
        prerelease: true,
        assets: [{ name: 'assistente_pa_setup_beta_v0.14.0-beta.1.exe', browser_download_url: 'https://github.com/r/b1.exe' }],
      },
      {
        tag_name: 'v0.14.0-beta.3',
        draft: false,
        prerelease: true,
        html_url: 'https://github.com/Comune-di-Salo/AssistentePA/releases/tag/v0.14.0-beta.3',
        body: 'Novità beta 3',
        assets: [{ name: 'assistente_pa_setup_beta_v0.14.0-beta.3.exe', browser_download_url: 'https://github.com/r/b3.exe' }],
      },
      {
        tag_name: 'v0.14.0-beta.2',
        draft: false,
        prerelease: true,
        assets: [{ name: 'assistente_pa_setup_beta_v0.14.0-beta.2.exe', browser_download_url: 'https://github.com/r/b2.exe' }],
      },
    ],
  });

  const rel = await updater.fetchLatestRelease('0.14.0-beta.1', { fetch: fakeFetch });
  assert.equal(rel?.version, '0.14.0-beta.3');
  assert.equal(rel?.assetName, 'assistente_pa_setup_beta_v0.14.0-beta.3.exe');
  assert.equal(rel?.channel, 'beta');

  const upToDate = await updater.fetchLatestRelease('0.14.0-beta.3', { fetch: fakeFetch });
  assert.equal(upToDate, null);
});

test('fetchLatestRelease in canale stable ignora le pre-release', async () => {
  const fakeFetch = async () => ({
    ok: true,
    status: 200,
    json: async () => ({
      tag_name: 'v1.1.0',
      draft: false,
      prerelease: false,
      html_url: 'https://github.com/Comune-di-Salo/AssistentePA/releases/tag/v1.1.0',
      assets: [{ name: 'assistente_pa_setup_v1.1.0.exe', browser_download_url: 'https://github.com/r/s11.exe' }],
    }),
  });

  const rel = await updater.fetchLatestRelease('1.0.0', { fetch: fakeFetch });
  assert.equal(rel?.version, '1.1.0');
  assert.equal(rel?.channel, 'stable');
});

test('getInstallerArgs usa /SILENT con barra avanzamento, chiusura forzata e log', () => {
  const args = updater.getInstallerArgs('C:\\Temp\\assistente-pa-update.log');
  assert.ok(args.includes('/SILENT'));
  assert.ok(!args.includes('/VERYSILENT'));
  assert.ok(args.includes('/CLOSEAPPLICATIONS'));
  assert.ok(args.includes('/FORCECLOSEAPPLICATIONS'));
  assert.ok(args.includes('/LOG=C:\\Temp\\assistente-pa-update.log'));
});

test('installer.iss non usa taskkill /T in KillProcessesInDir (evita auto-terminazione updater)', () => {
  const issPath = path.resolve(__dirname, '..', '..', 'installer.iss');
  const iss = fs.readFileSync(issPath, 'utf8');
  const match = iss.match(/procedure KillProcessesInDir[\s\S]*?^end;/m);
  assert.ok(match, 'Procedura KillProcessesInDir non trovata in installer.iss');
  const body = match[0];
  assert.ok(body.includes('taskkill /F /PID'), 'KillProcessesInDir deve chiudere solo i singoli PID');
  assert.ok(!/taskkill[^\r\n]*\/T\b/i.test(body), 'KillProcessesInDir non deve mai usare /T');
});

test('installer.iss rimuove solo binari in {app}, preserva {userappdata} e applica guardie percorsi', () => {
  const issPath = path.resolve(__dirname, '..', '..', 'installer.iss');
  const iss = fs.readFileSync(issPath, 'utf8');

  const uninstDelMatch = iss.match(/\[UninstallDelete\][\s\S]*?(?=^\[|\Z)/m);
  assert.ok(uninstDelMatch, 'Sezione [UninstallDelete] non trovata in installer.iss');
  const uninstDelBody = uninstDelMatch[0];
  assert.ok(!/\{userappdata\}/i.test(uninstDelBody), '[UninstallDelete] non deve mai toccare {userappdata}');
  assert.ok(!/Type:\s*filesandordirs;\s*Name:\s*"\{app\}"\s*$/im.test(uninstDelBody), '[UninstallDelete] non deve usare filesandordirs generico su {app}');
  assert.ok(/Type:\s*dirifempty;\s*Name:\s*"\{app\}"/i.test(uninstDelBody), '[UninstallDelete] deve usare dirifempty su {app}');
  assert.ok(/Type:\s*filesandordirs;\s*Name:\s*"\{app\}\\resources\\bin\\pdfsuite-backend"/i.test(uninstDelBody), '[UninstallDelete] deve pulire la sottocartella binaria pdfsuite-backend');

  const stepMatch = iss.match(/procedure CurUninstallStepChanged[\s\S]*?^end;/m);
  assert.ok(stepMatch, 'Procedura CurUninstallStepChanged non trovata in installer.iss');
  const stepBody = stepMatch[0];
  assert.ok(!/\bDelTree\b/i.test(stepBody), 'CurUninstallStepChanged non deve chiamare DelTree');
  assert.ok(!/\{userappdata\}/i.test(stepBody), 'CurUninstallStepChanged non deve riferirsi a {userappdata}');
  assert.ok(stepBody.includes('IsForbiddenRootOrSystemDir'), 'CurUninstallStepChanged deve usare IsForbiddenRootOrSystemDir');

  assert.ok(iss.includes('function IsForbiddenRootOrSystemDir('), 'Funzione IsForbiddenRootOrSystemDir mancante in [Code]');
  assert.ok(iss.includes('function IsPathInsideAllowedDir('), 'Funzione IsPathInsideAllowedDir mancante in [Code]');

  const legacyMatch = iss.match(/procedure RemoveLegacyPdfSuite[\s\S]*?^end;/m);
  assert.ok(legacyMatch, 'Procedura RemoveLegacyPdfSuite non trovata in installer.iss');
  const legacyBody = legacyMatch[0];
  assert.ok(legacyBody.includes('IsForbiddenRootOrSystemDir'), 'RemoveLegacyPdfSuite deve validare LegacyDir con IsForbiddenRootOrSystemDir');
  assert.ok(legacyBody.includes('IsPathInsideAllowedDir'), 'RemoveLegacyPdfSuite deve validare LegacyDir/UninstExe con IsPathInsideAllowedDir');
});

test('evaluateVersionPolicy e checkVersionPolicy bloccano versioni inferiori a min_required_version', async () => {
  const localPol = { min_required_version: '0.15.0-beta.7', reason: 'Schema v2' };
  const blockedLocal = updater.evaluateVersionPolicy('0.15.0-beta.6', { localPolicy: localPol });
  assert.equal(blockedLocal.blocked, true);
  assert.equal(blockedLocal.minRequiredVersion, '0.15.0-beta.7');

  const okLocal = updater.evaluateVersionPolicy('0.15.0-beta.7', { localPolicy: localPol });
  assert.equal(okLocal.blocked, false);

  const fakeFetch = async (url) => {
    if (String(url).includes('version.json')) {
      return {
        ok: true,
        status: 200,
        json: async () => ({ min_required_version: '0.15.0-beta.8', reason: 'Fix critico SharePoint' }),
      };
    }
    return { ok: false, status: 404, json: async () => ({}) };
  };

  const remoteCheck = await updater.checkVersionPolicy('0.15.0-beta.7', {
    channel: 'beta',
    release: {
      assets: [{ name: 'version.json', browser_download_url: 'https://github.com/Comune-di-Salo/AssistentePA/releases/download/v0.15.0-beta.8/version.json' }],
    },
    localPolicy: localPol,
    fetch: fakeFetch,
  });
  assert.equal(remoteCheck.blocked, true);
  assert.equal(remoteCheck.minRequiredVersion, '0.15.0-beta.8');
  assert.equal(remoteCheck.source, 'github');
});

test('installer.iss usa chiusura rapida Get-Process e PrepareMainExeForReplace anti-lock code 5', () => {
  const issPath = path.resolve(__dirname, '..', '..', 'installer.iss');
  const iss = fs.readFileSync(issPath, 'utf8');

  const killMatch = iss.match(/procedure KillProcessesInDir[\s\S]*?^end;/m);
  assert.ok(killMatch, 'Procedura KillProcessesInDir non trovata in installer.iss');
  const killBody = killMatch[0];
  assert.ok(killBody.includes('Get-Process'), 'KillProcessesInDir deve usare Get-Process per evitare ritardi WMI');
  assert.ok(!killBody.includes('Get-CimInstance'), 'KillProcessesInDir non deve usare Get-CimInstance');
  assert.ok(killBody.includes('taskkill /F /PID'), 'KillProcessesInDir deve mantenere taskkill /F /PID');
  assert.ok(!/taskkill[^\r\n]*\/T\b/i.test(killBody), 'KillProcessesInDir non deve mai usare /T');

  const prepExeMatch = iss.match(/procedure PrepareMainExeForReplace[\s\S]*?^end;/m);
  assert.ok(prepExeMatch, 'Procedura PrepareMainExeForReplace non trovata in installer.iss');
  const prepExeBody = prepExeMatch[0];
  assert.ok(prepExeBody.includes('IsPathInsideAllowedDir'), 'PrepareMainExeForReplace deve verificare IsPathInsideAllowedDir');
  assert.ok(prepExeBody.includes('RenameFile'), 'PrepareMainExeForReplace deve spostare l exe con RenameFile');

  const prepInstallMatch = iss.match(/function PrepareToInstall[\s\S]*?^end;/m);
  assert.ok(prepInstallMatch, 'Funzione PrepareToInstall non trovata in installer.iss');
  assert.ok(prepInstallMatch[0].includes('PrepareMainExeForReplace'), 'PrepareToInstall deve chiamare PrepareMainExeForReplace');

  assert.ok(/Type:\s*files;\s*Name:\s*"\{app\}\\\*\.old"/i.test(iss), 'installer.iss deve pulire i residui *.old');
});
