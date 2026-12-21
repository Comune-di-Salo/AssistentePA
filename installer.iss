; Installer Windows per Assistente PA (Inno Setup 6)
; Produce un unico file Setup .exe per-utente (senza permessi di amministratore),
; compatibile con aggiornamenti automatici silenziosi da GitHub Releases e con
; disinstallazione automatica della precedente versione "PDF Suite" dello stesso canale.

#ifndef MyAppVersion
  #define MyAppVersion "0.15.14-beta.2"
#endif

#ifndef AppChannel
  #define AppChannel "stable"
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
; Ripulisce i vecchi bundle frontend, moduli Python e residui .old prima di copiare la nuova versione,
; evitando residui JS/CSS o file obsoleti durante gli aggiornamenti in-place.
Type: files; Name: "{app}\*.old"
Type: filesandordirs; Name: "{app}\resources\bin\pdfsuite-backend\_internal\web"
Type: filesandordirs; Name: "{app}\resources\bin\pdfsuite-backend\_internal\engine"

[UninstallDelete]
; Alla disinstallazione rimuove ESCLUSIVAMENTE i file binari dell'applicazione dentro {app}
; (i file installati sono già rimossi tramite il log standard di Inno Setup; qui si ripuliscono
; solo le sottocartelle binarie note e {app} viene eliminata solo se vuota).
; NON tocca MAI %APPDATA% (config.json, prompt .md personalizzati, modelli) né cartelle utente/SharePoint/OneDrive.
Type: files; Name: "{app}\*.old"
Type: filesandordirs; Name: "{app}\resources\bin\pdfsuite-backend"
Type: filesandordirs; Name: "{app}\resources\ghostscript"
Type: dirifempty; Name: "{app}\resources\bin"
Type: dirifempty; Name: "{app}\resources"
Type: dirifempty; Name: "{app}"

[Files]
Source: "release\win-unpacked\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; AppUserModelID: "{#MyAppUserModelId}"; Tasks: startmenuicon
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; AppUserModelID: "{#MyAppUserModelId}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "{cm:LaunchProgram,{#StringChange(MyAppName, '&', '&&')}}"; Flags: nowait postinstall skipifsilent
Filename: "{app}\{#MyAppExeName}"; Flags: nowait skipifnotsilent

[Code]
function NormalizeDirForGuard(const DirPath: String): String;
var
  S: String;
begin
  S := Trim(DirPath);
  if S = '' then
  begin
    Result := '';
    Exit;
  end;
  StringChangeEx(S, '/', '\', True);
  S := RemoveBackslashUnlessRoot(S);
  Result := LowerCase(S);
end;

function HasPathTraversal(const DirPath: String): Boolean;
var
  S: String;
begin
  S := NormalizeDirForGuard(DirPath);
  Result :=
    (S = '..') or
    (Pos('\..\', S) > 0) or
    (Copy(S, 1, 3) = '..\') or
    ((Length(S) >= 3) and (Copy(S, Length(S) - 2, 3) = '\..'));
end;

function IsForbiddenRootOrSystemDir(const DirPath: String): Boolean;
var
  Norm: String;
  ProtectedDirs: array[0..11] of String;
  I: Integer;
begin
  Norm := NormalizeDirForGuard(DirPath);
  if (Norm = '') or (Length(Norm) <= 3) or HasPathTraversal(Norm) then
  begin
    Result := True;
    Exit;
  end;

  ProtectedDirs[0] := NormalizeDirForGuard(ExpandConstant('{win}'));
  ProtectedDirs[1] := NormalizeDirForGuard(ExpandConstant('{sys}'));
  ProtectedDirs[2] := NormalizeDirForGuard(ExpandConstant('{autopf}'));
  ProtectedDirs[3] := NormalizeDirForGuard(ExpandConstant('{commonpf}'));
  ProtectedDirs[4] := NormalizeDirForGuard(ExpandConstant('{userpf}'));
  ProtectedDirs[5] := NormalizeDirForGuard(ExpandConstant('{userappdata}'));
  ProtectedDirs[6] := NormalizeDirForGuard(ExpandConstant('{localappdata}'));
  ProtectedDirs[7] := NormalizeDirForGuard(ExpandConstant('{userdocs}'));
  ProtectedDirs[8] := NormalizeDirForGuard(ExpandConstant('{userdesktop}'));
  ProtectedDirs[9] := NormalizeDirForGuard(GetEnv('USERPROFILE'));
  ProtectedDirs[10] := NormalizeDirForGuard(GetEnv('APPDATA'));
  ProtectedDirs[11] := NormalizeDirForGuard(GetEnv('LOCALAPPDATA'));

  for I := 0 to 11 do
  begin
    if (ProtectedDirs[I] <> '') and (Norm = ProtectedDirs[I]) then
    begin
      Result := True;
      Exit;
    end;
  end;

  Result := False;
end;

function IsPathInsideAllowedDir(const CandidatePath, AllowedRoot: String): Boolean;
var
  CandNorm, RootNorm: String;
begin
  Result := False;
  if IsForbiddenRootOrSystemDir(AllowedRoot) then Exit;
  CandNorm := NormalizeDirForGuard(CandidatePath);
  RootNorm := NormalizeDirForGuard(AllowedRoot);
  if (CandNorm = '') or (RootNorm = '') or HasPathTraversal(CandNorm) then Exit;
  Result :=
    (CandNorm = RootNorm) or
    (Pos(AddBackslash(RootNorm), AddBackslash(CandNorm)) = 1);
end;

procedure KillProcessesInDir(TargetDir: String);
var
  SafeDir: String;
  PsParams: String;
  ResultCode: Integer;
begin
  if (TargetDir = '') or (not DirExists(TargetDir)) then Exit;
  // Query diretta con Get-Process (evita il ritardo WMI) per
  // chiudere SOLO i processi appartenenti alla cartella indicata, senza toccare
  // l'altro canale Stabile/Beta e senza usare /T su taskkill (evita di terminare
  // l'albero dello stesso installer lanciato dall'app Electron).
  SafeDir := AddBackslash(TargetDir);
  StringChangeEx(SafeDir, '''', '''''', True);
  PsParams :=
    '-NoProfile -NonInteractive -WindowStyle Hidden -Command "' +
    '$ErrorActionPreference = ''SilentlyContinue''; ' +
    '$dir = ''' + SafeDir + '''; ' +
    'for ($i = 0; $i -lt 8; $i++) { ' +
    '  $procs = @(Get-Process | Where-Object { ' +
    '    $_.Path -and $_.Path.StartsWith($dir, [System.StringComparison]::OrdinalIgnoreCase) ' +
    '  }); ' +
    '  if ($procs.Count -eq 0) { break }; ' +
    '  foreach ($p in $procs) { ' +
    '    Stop-Process -Id $p.Id -Force -ErrorAction SilentlyContinue; ' +
    '    & taskkill /F /PID $p.Id 2>$null | Out-Null ' +
    '  }; ' +
    '  Start-Sleep -Milliseconds 350 ' +
    '}"';
  Exec(ExpandConstant('{sys}\WindowsPowerShell\v1.0\powershell.exe'), PsParams, '', SW_HIDE, ewWaitUntilTerminated, ResultCode);
end;

procedure PrepareMainExeForReplace(TargetDir, ExeName: String);
var
  ExePath: String;
  OldPath: String;
  Attempt: Integer;
begin
  if (TargetDir = '') or (ExeName = '') then Exit;
  ExePath := AddBackslash(TargetDir) + ExeName;
  if not FileExists(ExePath) then Exit;
  if not IsPathInsideAllowedDir(ExePath, TargetDir) then Exit;
  OldPath := ExePath + '.old';
  if FileExists(OldPath) then
    DeleteFile(OldPath);
  // Su Windows servizi come PcaSvc possono trattenere brevemente un handle in sola lettura
  // sull'eseguibile appena chiuso: RenameFile sposta il file senza bloccare la copia del nuovo .exe.
  for Attempt := 1 to 20 do
  begin
    if RenameFile(ExePath, OldPath) then
    begin
      DeleteFile(OldPath);
      Exit;
    end;
    if (Attempt = 5) or (Attempt = 10) then
      KillProcessesInDir(TargetDir);
    Sleep(400);
  end;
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
  begin
    if (not IsForbiddenRootOrSystemDir(LegacyDir)) and
       (not IsPathInsideAllowedDir(LegacyDir, ExpandConstant('{userappdata}'))) and
       (Pos('pdf suite', LowerCase(ExtractFileName(RemoveBackslashUnlessRoot(LegacyDir)))) > 0) then
      KillProcessesInDir(LegacyDir)
    else
      LegacyDir := '';
  end;

  if (LegacyDir <> '') and RegQueryStringValue(RootKey, SubKey, 'UninstallString', UninstStr) then
  begin
    UninstExe := RemoveQuotes(Trim(UninstStr));
    if (UninstExe <> '') and FileExists(UninstExe) and
       (Pos('unins', LowerCase(ExtractFileName(UninstExe))) = 1) and
       (LowerCase(ExtractFileExt(UninstExe)) = '.exe') and
       IsPathInsideAllowedDir(ExtractFileDir(UninstExe), LegacyDir) then
    begin
      Exec(UninstExe, '/VERYSILENT /SUPPRESSMSGBOXES /NORESTART', '', SW_HIDE, ewWaitUntilTerminated, ResultCode);
      Sleep(800);
      if DirExists(LegacyDir) then
        RemoveDir(LegacyDir);
    end;
  end;
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
begin
  Result := '';
  RemoveLegacyPdfSuite();
  KillProcessesInDir(ExpandConstant('{app}'));
  PrepareMainExeForReplace(ExpandConstant('{app}'), ExpandConstant('{#MyAppExeName}'));
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  AppDir: String;
begin
  if CurUninstallStep = usUninstall then
  begin
    // Chiude eventuali processi residui Electron/Python di questo canale nella sola cartella di installazione.
    // %APPDATA%, config.json, modelli scaricati e cartelle SharePoint/OneDrive restano intatti.
    AppDir := ExpandConstant('{app}');
    if not IsForbiddenRootOrSystemDir(AppDir) then
    begin
      KillProcessesInDir(AppDir);
      Sleep(400);
    end;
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
