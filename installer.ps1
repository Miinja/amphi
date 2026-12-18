# Installe Amphi : Python, Ollama, le modèle de rédaction, les bibliothèques et le raccourci.
# Peut être relancé sans risque : ce qui est déjà là n'est pas refait.
$ErrorActionPreference = "Stop"
$venv = Join-Path $env:LOCALAPPDATA "notes-auto\venv"
$py = Join-Path $venv "Scripts\python.exe"
$modele = "gemma4:e2b"

function Write-Etape($t) { Write-Host "`n> $t" -ForegroundColor Cyan }
function Update-Chemin {
    $env:Path = [Environment]::GetEnvironmentVariable("Path", "Machine") + ";" + [Environment]::GetEnvironmentVariable("Path", "User")
}
function Install-Appli($id, $nom, $site) {
    if (-not (Get-Command winget -ErrorAction SilentlyContinue)) {
        throw "$nom manque et winget n'est pas disponible. Installe $nom depuis $site, puis relance."
    }
    Write-Host "Installation de $nom..."
    winget install --id $id -e --source winget
    Update-Chemin
}
function Get-Python {
    # Le faux « python » du Microsoft Store ne répond pas : on vérifie la version
    foreach ($c in @(@("py", "-3"), @("python"))) {
        if (Get-Command $c[0] -ErrorAction SilentlyContinue) {
            $reste = @($c | Select-Object -Skip 1)
            $ErrorActionPreference = "Continue"
            $v = & $c[0] @reste -c "import sys; print(sys.version_info >= (3, 10))" 2>$null
            $ErrorActionPreference = "Stop"
            if ("$v".Trim() -eq "True") { return , $c }
        }
    }
    return $null
}

try {
    Write-Host "Installation d'Amphi. Compte 10 à 30 minutes selon ta connexion (environ 10 Go à télécharger)."

    if (-not (Test-Path $py)) {
        Write-Etape "Python"
        $c = Get-Python
        if (-not $c) {
            Install-Appli "Python.Python.3.13" "Python" "https://www.python.org/downloads/"
            $c = Get-Python
            if (-not $c) { throw "Python vient d'être installé : ferme cette fenêtre et relance Installer.cmd." }
        }
        $reste = @($c | Select-Object -Skip 1)
        & $c[0] @reste -m venv $venv
        if ($LASTEXITCODE) { throw "Création de l'environnement Python impossible." }
    }

    Write-Etape "Bibliothèques"
    & $py -m pip install --quiet --upgrade pip
    & $py -m pip install --quiet -r (Join-Path $PSScriptRoot "requirements.txt")
    if ($LASTEXITCODE) { throw "L'installation des bibliothèques a échoué. Vérifie ta connexion et relance." }

    Write-Etape "Ollama et le modèle $modele"
    if (-not (Get-Command ollama -ErrorAction SilentlyContinue)) {
        Install-Appli "Ollama.Ollama" "Ollama" "https://ollama.com/download"
        if (-not (Get-Command ollama -ErrorAction SilentlyContinue)) { throw "Ollama vient d'être installé : ferme cette fenêtre et relance Installer.cmd." }
    }
    ollama pull $modele
    if ($LASTEXITCODE) { throw "Téléchargement du modèle impossible. Ouvre Ollama, puis relance." }

    Write-Etape "Réglages et raccourci"
    $local = Join-Path $PSScriptRoot "config.local.yaml"
    $nouveau = -not (Test-Path $local)
    if ($nouveau) { Copy-Item (Join-Path $PSScriptRoot "config.local.exemple.yaml") $local }
    $lnk = Join-Path ([Environment]::GetFolderPath("Desktop")) "Amphi.lnk"
    if (-not (Test-Path $lnk)) {
        $r = (New-Object -ComObject WScript.Shell).CreateShortcut($lnk)
        $r.TargetPath = Join-Path $venv "Scripts\pythonw.exe"
        $r.Arguments = "-m notes_cours.fenetre"
        $r.WorkingDirectory = $PSScriptRoot
        $r.IconLocation = Join-Path $PSScriptRoot "amphi.ico"
        $r.Save()
    }

    Write-Host "`nC'est prêt : lance Amphi depuis le Bureau." -ForegroundColor Green
    if ($nouveau) {
        Write-Host "Avant, mets tes matières dans le fichier qui s'ouvre, puis enregistre-le."
        Start-Process notepad.exe "`"$local`""
    }
}
catch {
    Write-Host "`n$($_.Exception.Message)" -ForegroundColor Red
    exit 1
}
