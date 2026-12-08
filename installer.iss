; Installer Windows per PDF Suite Desktop (Inno Setup 6)
; Produce un unico file Setup .exe per-utente (senza permessi di amministratore),
; compatibile con aggiornamenti automatici silenziosi da GitHub Releases.

#ifndef MyAppVersion
  #define MyAppVersion "0.12.0-beta.6"
#endif

#ifndef AppChannel
  #define AppChannel "beta"
#endif

#if AppChannel == "beta"
  #define MyAppName "PDF Suite Beta"
  #define MyAppId "{{E7B4A2D1-8C35-4F9A-B612-91D4E8C0A5B7}"
  #define MyOutputBaseFilename "pdf_suite_setup_beta_v" + MyAppVersion
  #define MyIconFile "desktop\build\icon_beta.ico"
#else
  #define MyAppName "PDF Suite"
  #define MyAppId "{{5A9C1E38-2D47-4B81-9F63-0E4B7C2D8A19}"
  #define MyOutputBaseFilename "pdf_suite_setup_v" + MyAppVersion
  #define MyIconFile "desktop\build\icon.ico"
#endif

#define MyAppPublisher "Comune di Salò"
#define MyAppURL "https://github.com/Comune-di-Salo/PDF-Suite-Desktop"
#define MyAppExeName "PDF Suite.exe"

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

[Files]
Source: "release\win-unpacked\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: startmenuicon
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "{cm:LaunchProgram,{#StringChange(MyAppName, '&', '&&')}}"; Flags: nowait postinstall skipifsilent
Filename: "{app}\{#MyAppExeName}"; Flags: nowait skipifnotsilent

[Code]
function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  AppDir: String;
  SafeDir: String;
  PsParams: String;
  ResultCode: Integer;
begin
  Result := '';
  AppDir := AddBackslash(ExpandConstant('{app}'));
  if DirExists(AppDir) then
  begin
    { Inno Setup è 32-bit: Get-CimInstance Win32_Process legge ExecutablePath
      anche dei processi Electron/Python a 64-bit, chiudendo SOLO i processi
      appartenenti alla cartella di questo canale (senza toccare Stabile/Beta
      aperti in parallelo) e attendendo la loro effettiva terminazione. }
    SafeDir := AppDir;
    StringChangeEx(SafeDir, '''', '''''', True);
    PsParams :=
      '-NoProfile -NonInteractive -WindowStyle Hidden -Command "' +
      '$dir = ''' + SafeDir + '''; ' +
      'for ($i = 0; $i -lt 5; $i++) { ' +
      '  $procs = @(Get-CimInstance Win32_Process -ErrorAction SilentlyContinue | Where-Object { ' +
      '    $_.ExecutablePath -and $_.ExecutablePath.StartsWith($dir, [System.StringComparison]::OrdinalIgnoreCase) ' +
      '  }); ' +
      '  if ($procs.Count -eq 0) { break }; ' +
      '  foreach ($p in $procs) { Stop-Process -Id $p.ProcessId -Force -ErrorAction SilentlyContinue }; ' +
      '  Start-Sleep -Milliseconds 600 ' +
      '}"';
    Exec(ExpandConstant('{sys}\WindowsPowerShell\v1.0\powershell.exe'), PsParams, '', SW_HIDE, ewWaitUntilTerminated, ResultCode);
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
