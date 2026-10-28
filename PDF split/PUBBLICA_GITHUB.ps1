# Avvia da PowerShell nella cartella del progetto, con Git e GitHub CLI gia' installati.
# Il repository viene creato PRIVATO sull'account emadista04.
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
if (-not (Get-Command git -ErrorAction SilentlyContinue)) { throw 'Git non trovato. Installa Git for Windows dal sito ufficiale.' }
if (-not (Get-Command gh -ErrorAction SilentlyContinue)) { throw 'GitHub CLI (gh) non trovato. Installa GitHub CLI dal sito ufficiale.' }
& gh auth status
if ($LASTEXITCODE -ne 0) { throw 'Prima esegui gh auth login e completa il login nel browser.' }
$login = (& gh api user --jq .login).Trim()
if ($login -ne 'emadista04') { throw "Account GitHub errato ($login). Usa l'account personale emadista04." }
if (-not (Test-Path '.git')) { & git init -b main }
& git add -A
if ($LASTEXITCODE -ne 0) { throw 'git add non riuscito' }
& git diff --cached --quiet
if ($LASTEXITCODE -ne 0) { & git commit -m 'PDF Suite: app React Electron e build EXE Windows' }
if ($LASTEXITCODE -ne 0) { throw 'Commit non creato. Configura nome/email Git e riprova.' }
& gh repo view 'emadista04/PDF-Suite-Desktop' --json name --jq .name 2>$null
$exists = $LASTEXITCODE -eq 0
if (-not $exists) {
    & gh repo create 'PDF-Suite-Desktop' --private --source . --remote origin --push
} else {
    & git remote get-url origin 2>$null
    if ($LASTEXITCODE -ne 0) { & git remote add origin 'https://github.com/emadista04/PDF-Suite-Desktop.git' }
    & git push -u origin main
}
if ($LASTEXITCODE -ne 0) { throw 'Pubblicazione non riuscita. Controlla i permessi GitHub.' }
Write-Host 'Repository: https://github.com/emadista04/PDF-Suite-Desktop'
Write-Host 'GitHub Actions creera automaticamente l EXE. Controlla la scheda Actions.'
