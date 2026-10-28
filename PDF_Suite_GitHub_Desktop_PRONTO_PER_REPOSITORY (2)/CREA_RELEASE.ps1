# Prima release da avviare dopo che la build Actions su main risulta verde.
$ErrorActionPreference='Stop'
Set-Location -LiteralPath $PSScriptRoot
if (-not (Get-Command git -ErrorAction SilentlyContinue)) { throw 'Git non disponibile' }
& git tag -a v0.5.0 -m 'PDF Suite 0.5.0 - primo rilascio di prova'
if ($LASTEXITCODE -ne 0) { throw 'Tag non creato, forse esiste gia' }
& git push origin v0.5.0
if ($LASTEXITCODE -ne 0) { throw 'Push tag non riuscito' }
Write-Host 'Controlla GitHub Actions: al termine troverai l EXE nella sezione Releases.'
