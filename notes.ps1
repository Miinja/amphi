# Lanceur de notes-auto.  Exemples :
#   .\notes.ps1 nouvelle sibd "C:\chemin\enregistrement.m4a"
#   .\notes.ps1 regenerer sibd 2026-12-07
#   .\notes.ps1 matieres
# L'environnement Python est installé hors de OneDrive (dans %LOCALAPPDATA%\notes-auto\venv)
# pour ne pas synchroniser des milliers de fichiers.
$ErrorActionPreference = "Stop"
$venv = Join-Path $env:LOCALAPPDATA "notes-auto\venv"
$py = Join-Path $venv "Scripts\python.exe"
if (-not (Test-Path $py)) {
    Write-Host "Installation de l'environnement Python (une seule fois)..."
    python -m venv $venv
    & $py -m pip install --upgrade pip
    & $py -m pip install -r (Join-Path $PSScriptRoot "requirements.txt")
}
$env:PYTHONPATH = $PSScriptRoot
$env:PYTHONIOENCODING = "utf-8"
$env:HF_HUB_DISABLE_SYMLINKS_WARNING = "1"
$ErrorActionPreference = "Continue"   # PowerShell 5 traite sinon les avertissements Python comme des erreurs
& $py -m notes_cours @args
exit $LASTEXITCODE
