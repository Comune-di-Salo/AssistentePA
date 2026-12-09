; Installer Windows per Assistente PA (Inno Setup 6)
; Produce un unico file Setup .exe per-utente (senza permessi di amministratore),
; compatibile con aggiornamenti automatici silenziosi da GitHub Releases e con
; disinstallazione automatica della precedente versione "PDF Suite" dello stesso canale.

#ifndef MyAppVersion
  #define MyAppVersion "0.15.0-beta.7"
#endif

#ifndef AppChannel
  #define AppChannel "beta"
#endif

#if AppChannel == "beta"
  #define MyAppName "Assistente PA Beta"
  #define MyAppId "{{A4F91C2E-7D3B-4E8A-9C15-3B8E7F2D4A91}"
  #define LegacyAppIdRaw "{E7B4A2D1-8C35-4F9A-B612-91D4E8C0A5B7}"
  #define MyAppUserModelId "it.comunesalo.assistantepa.beta"
  #define MyOutputBaseFilename "assistente_pa_setup_beta_v" + MyAppVersion
  #define MyIconFile "desktop\build\icon_beta.ico"
  #define MyAppExeName "Assistente PA Beta.exe"
#else
  #define MyAppName "Assistente PA"
  #define MyAppId "{{8C2E6F1A-5B94-4D72-A831-6F4C9E1B3D27}"
  #define LegacyAppIdRaw "{5A9C1E38-2D47-4B81-9F63-0E4B7C2D8A19}"
  #define MyAppUserModelId "it.comunesalo.assistantepa"
  #define MyOutputBaseFilename "assistente_pa_setup_v" + MyAppVersion
  #define MyIconFile "desktop\build\icon.ico"
  #define MyAppExeName "Assistente PA.exe"
#endif

#define MyAppPublisher "Comune di Salò"
#define MyAppURL "https://github.com/Comune-di-Salo/AssistentePA"

[Setup]
AppId={#MyAppId}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
AppPublisherURL={#MyAppURL}
AppSupportURL={#MyAppURL}
AppUpdatesURL={#MyAppURL}/releases
DefaultDirName={autopf}\{#MyAppName}
UninstallDisplayIcon={app}\{#MyAppExeName}
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
DisableProgramGroupPage=yes
; Installazione per-utente di default: consente aggiornamenti automatici silenziosi senza UAC,
; pur lasciando la scelta amministrativa tramite finestra di dialogo.
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
CloseApplications=force
CloseApplicationsFilter=*.exe
RestartApplications=no
ChangesAssociations=yes
OutputDir=releases
OutputBaseFilename={#MyOutputBaseFilename}
SetupIconFile={#MyIconFile}
SolidCompression=yes
Compression=lzma2/normal
WizardStyle=modern

[Languages]
Name: "italian"; MessagesFile: "compiler:Languages\Italian.isl"
Name: "english"; MessagesFile: "compiler:Default.isl"

[CustomMessages]
italian.CreateStartMenuIcon=Crea un collegamento nel menu Start
english.CreateStartMenuIcon=Create a Start Menu shortcut
italian.TaskbarTip=Suggerimento: per fissare l'app sulla barra delle applicazioni o su Start, fai clic destro sull'icona nel menu Start o sul Desktop e scegli "Aggiungi alla barra delle applicazioni" / "Aggiungi a Start".
english.TaskbarTip=Tip: to pin the app to the taskbar or Start, right-click its Start Menu or Desktop shortcut and choose "Pin to taskbar" / "Pin to Start".

[Tasks]
Name: "startmenuicon"; Description: "{cm:CreateStartMenuIcon}"; GroupDescription: "{cm:AdditionalIcons}"
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[InstallDelete]
; Ripulisce i vecchi bundle frontend e moduli Python prima di copiare la nuova versione,
; evitando residui JS/CSS o file obsoleti durante gli aggiornamenti in-place.
Type: filesandordirs; Name: "{app}\resources\bin\pdfsuite-backend\_internal\web"
Type: filesandordirs; Name: "{app}\resources\bin\pdfsuite-backend\_internal\engine"

[UninstallDelete]
; Alla disinstallazione completa rimuove anche la cartella dati locale del canale
; (config.json con chiavi API e preferenze, prompt .md personalizzati, cache Electron
; e tutti i modelli AI/OCR scaricati), senza toccare l'altro canale Stabile/Beta né i PDF utente.
Type: filesandordirs; Name: "{userappdata}\{#MyAppName}"
Type: filesandordirs; Name: "{app}"

[Files]
Source: "release\win-unpacked\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; AppUserModelID: "{#MyAppUserModelId}"; Tasks: startmenuicon
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; AppUserModelID: "{#MyAppUserModelId}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "{cm:LaunchProgram,{#StringChange(MyAppName, '&', '&&')}}"; Flags: nowait postinstall skipifsilent
Filename: "{app}\{#MyAppExeName}"; Flags: nowait skipifnotsilent

[Code]
procedure KillProcessesInDir(TargetDir: String);
var
  SafeDir: String;
  PsParams: String;
  ResultCode: Integer;
begin
  if (TargetDir = '') or (not DirExists(TargetDir)) then Exit;
  { Inno Setup è 32-bit: Get-CimInstance Win32_Process legge ExecutablePath
    anche dei processi Electron/Python a 64-bit, chiudendo SOLO i processi
    appartenenti alla cartella indicata (senza toccare l'altro canale Stabile/Beta
    e senza usare /T, che durante un aggiornamento in-app ucciderebbe l'albero
    dello stesso installer lanciato come figlio dell'app Electron). }
  SafeDir := AddBackslash(TargetDir);
  StringChangeEx(SafeDir, '''', '''''', True);
  PsParams :=
    '-NoProfile -NonInteractive -WindowStyle Hidden -Command "' +
    '$dir = ''' + SafeDir + '''; ' +
    'for ($i = 0; $i -lt 10; $i++) { ' +
    '  $procs = @(Get-CimInstance Win32_Process -ErrorAction SilentlyContinue | Where-Object { ' +
    '    $_.ExecutablePath -and $_.ExecutablePath.StartsWith($dir, [System.StringComparison]::OrdinalIgnoreCase) ' +
    '  }); ' +
    '  if ($procs.Count -eq 0) { break }; ' +
    '  foreach ($p in $procs) { ' +
    '    Stop-Process -Id $p.ProcessId -Force -ErrorAction SilentlyContinue; ' +
    '    & taskkill /F /PID $p.ProcessId 2>$null | Out-Null ' +
    '  }; ' +
    '  Start-Sleep -Milliseconds 600 ' +
    '}"';
  Exec(ExpandConstant('{sys}\WindowsPowerShell\v1.0\powershell.exe'), PsParams, '', SW_HIDE, ewWaitUntilTerminated, ResultCode);
end;

procedure RemoveLegacyPdfSuite();
var
  SubKey: String;
  RootKey: Integer;
  LegacyDir: String;
  UninstStr: String;
  UninstExe: String;
  ResultCode: Integer;
begin
  { Disinstalla automaticamente la precedente installazione "PDF Suite" (o "PDF Suite Beta")
    dello stesso canale, evitando la convivenza dei due nomi sul PC dell'utente. }
  SubKey := 'Software\Microsoft\Windows\CurrentVersion\Uninstall\{#LegacyAppIdRaw}_is1';
  RootKey := HKEY_CURRENT_USER;
  if not RegKeyExists(RootKey, SubKey) then
  begin
    if IsAdminInstallMode and RegKeyExists(HKEY_LOCAL_MACHINE, SubKey) then
      RootKey := HKEY_LOCAL_MACHINE
    else
      Exit;
  end;

  if RegQueryStringValue(RootKey, SubKey, 'InstallLocation', LegacyDir) then
    KillProcessesInDir(LegacyDir);

  if RegQueryStringValue(RootKey, SubKey, 'UninstallString', UninstStr) then
  begin
    UninstExe := RemoveQuotes(Trim(UninstStr));
    if (UninstExe <> '') and FileExists(UninstExe) then
    begin
      Exec(UninstExe, '/VERYSILENT /SUPPRESSMSGBOXES /NORESTART', '', SW_HIDE, ewWaitUntilTerminated, ResultCode);
      Sleep(800);
      if (LegacyDir <> '') and DirExists(LegacyDir) then
        RemoveDir(LegacyDir);
    end;
  end;
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
begin
  Result := '';
  RemoveLegacyPdfSuite();
  KillProcessesInDir(ExpandConstant('{app}'));
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  UserDataDir: String;
begin
  if CurUninstallStep = usUninstall then
  begin
    { Chiude eventuali processi residui Electron/Python di questo canale prima di eliminare file e modelli }
    KillProcessesInDir(ExpandConstant('{app}'));
    Sleep(400);
  end
  else if CurUninstallStep = usPostUninstall then
  begin
    UserDataDir := ExpandConstant('{userappdata}\{#MyAppName}');
    if DirExists(UserDataDir) then
      DelTree(UserDataDir, True, True, True);
  end;
end;

procedure CurPageChanged(CurPageID: Integer);
begin
  if CurPageID = wpFinished then
  begin
    WizardForm.FinishedLabel.Caption :=
      WizardForm.FinishedLabel.Caption + #13#10#13#10 +
      ExpandConstant('{cm:TaskbarTip}');
    WizardForm.FinishedLabel.AutoSize := True;
    WizardForm.RunList.Top :=
      WizardForm.FinishedLabel.Top + WizardForm.FinishedLabel.Height + ScaleY(16);
  end;
end;
