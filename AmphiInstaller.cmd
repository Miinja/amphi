<# : partie cmd (PowerShell lit ces lignes comme un commentaire)
@echo off
setlocal
set "AMPHI_INSTALLEUR=%~f0"
title Amphi
powershell -NoProfile -ExecutionPolicy Bypass -Command "Invoke-Expression ([IO.File]::ReadAllText($env:AMPHI_INSTALLEUR, [Text.Encoding]::UTF8))"
echo.
pause
exit /b
#>
# Installateur d'Amphi, en un seul fichier. Double-clic suffit.
#   - Télécharge la dernière version d'Amphi dans Documents\Amphi (ou utilise le dossier où se trouve ce
#     fichier, s'il contient déjà Amphi).
#   - Installe ce qui manque : Python, Ollama, le modèle de rédaction, les bibliothèques, le raccourci.
# Sans droits administrateur. Relancé plus tard, il met Amphi à jour sans toucher aux notes ni aux réglages.
[Console]::OutputEncoding = [Text.Encoding]::UTF8
$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"   # sinon les téléchargements sont très lents
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

$depot = "Miinja/amphi"
$archive = "https://github.com/$depot/releases/latest/download/Amphi.zip"
$venv = Join-Path $env:LOCALAPPDATA "notes-auto\venv"
$py = Join-Path $venv "Scripts\python.exe"
$modele = "gemma4:e2b"
$pythonUrl = "https://www.python.org/ftp/python/3.13.17/python-3.13.17-amd64.exe"
$pythonExe = Join-Path $env:LOCALAPPDATA "Programs\Python\Python313\python.exe"
$ollamaUrl = "https://ollama.com/download/OllamaSetup.exe"
$ollamaExe = Join-Path $env:LOCALAPPDATA "Programs\Ollama\ollama.exe"

# Messages en français si Windows est en français, sinon en anglais
$fr = (Get-UICulture).Name -like "fr*"
function M($francais, $anglais) { if ($fr) { $francais } else { $anglais } }

function Write-Etape($t) { Write-Host "`n> $t" -ForegroundColor Cyan }

function Update-Chemin {
    $env:Path = [Environment]::GetEnvironmentVariable("Path", "Machine") + ";" + [Environment]::GetEnvironmentVariable("Path", "User")
}

function Get-Fichier($url, $nom) {
    $fichier = Join-Path $env:TEMP ([IO.Path]::GetFileName($url))
    Write-Host (M "Téléchargement de $nom..." "Downloading $nom...")
    Invoke-WebRequest $url -OutFile $fichier -UseBasicParsing
    return $fichier
}

function Install-Depuis($url, $nom, $arguments) {
    $fichier = Get-Fichier $url $nom
    Write-Host (M "Installation de $nom (une fenêtre peut s'ouvrir, laisse faire)..." "Installing $nom (a window may open, let it run)...")
    $p = Start-Process $fichier -ArgumentList $arguments -Wait -PassThru
    Remove-Item $fichier -ErrorAction SilentlyContinue
    if ($p.ExitCode) { throw (M "L'installation de $nom a échoué (code $($p.ExitCode))." "Installing $nom failed (code $($p.ExitCode)).") }
    Update-Chemin
}

function Test-Python($exe, $avant) {
    # Le faux « python » du Microsoft Store ne répond pas : on vérifie qu'il marche vraiment
    $ErrorActionPreference = "Continue"
    $v = & $exe @avant -c "import sys, tkinter; print(sys.version_info >= (3, 10))" 2>$null
    $ErrorActionPreference = "Stop"
    return "$v".Trim() -eq "True"
}

function Get-Python {
    if ((Test-Path $pythonExe) -and (Test-Python $pythonExe @())) { return , @($pythonExe) }
    foreach ($c in @(@("py", "-3"), @("python"))) {
        if ((Get-Command $c[0] -ErrorAction SilentlyContinue) -and (Test-Python $c[0] @($c | Select-Object -Skip 1))) {
            return , $c
        }
    }
    return $null
}

function Get-Ollama {
    $c = Get-Command ollama -ErrorAction SilentlyContinue
    if ($c) { return $c.Source }
    if (Test-Path $ollamaExe) { return $ollamaExe }
    return $null
}

try {
    Write-Host (M "Installation d'Amphi. Compte 15 à 45 minutes selon ta connexion (environ 12 Go à télécharger)." "Installing Amphi. Allow 15 to 45 minutes depending on your connection (about 12 GB to download).")

    # 1. Amphi lui-même
    $ici = Split-Path -Parent $env:AMPHI_INSTALLEUR
    if (Test-Path (Join-Path $ici "notes_cours")) {
        $app = $ici   # lancé depuis un dossier Amphi (code téléchargé à la main ou cloné)
    }
    else {
        Write-Etape "Amphi"
        $app = Join-Path ([Environment]::GetFolderPath("MyDocuments")) "Amphi"
        $zip = Get-Fichier $archive (M "la dernière version d'Amphi" "the latest version of Amphi")
        $tmp = Join-Path $env:TEMP "amphi-maj"
        Remove-Item $tmp -Recurse -Force -ErrorAction SilentlyContinue
        Expand-Archive $zip $tmp -Force
        New-Item -ItemType Directory -Force $app | Out-Null
        # remplace le code ; tes notes (cours), config.local.yaml et reglages.yaml ne sont pas dans l'archive
        Copy-Item (Join-Path $tmp "*") $app -Recurse -Force
        Remove-Item $zip, $tmp -Recurse -Force -ErrorAction SilentlyContinue
        Write-Host (M "Amphi est dans $app" "Amphi is in $app")
    }

    # 2. Python et les bibliothèques
    if (-not (Test-Path $py)) {
        Write-Etape "Python"
        $c = Get-Python
        if (-not $c) {
            Install-Depuis $pythonUrl "Python 3.13" "/quiet InstallAllUsers=0 PrependPath=1 Include_launcher=1 Include_tcltk=1 Include_pip=1"
            $c = Get-Python
            if (-not $c) { throw (M "Python vient d'être installé mais ne répond pas : redémarre le PC et relance l'installateur." "Python was just installed but does not respond: restart your PC and run the installer again.") }
        }
        & $c[0] @($c | Select-Object -Skip 1) -m venv $venv
        if ($LASTEXITCODE) { throw (M "Création de l'environnement Python impossible." "Could not create the Python environment.") }
    }
    Write-Etape (M "Bibliothèques" "Libraries")
    & $py -m pip install --quiet --upgrade pip
    & $py -m pip install --quiet -r (Join-Path $app "requirements.txt")
    if ($LASTEXITCODE) { throw (M "L'installation des bibliothèques a échoué. Vérifie ta connexion et relance." "Installing the libraries failed. Check your connection and try again.") }

    # 3. Ollama et le modèle de rédaction
    Write-Etape (M "Ollama et le modèle $modele" "Ollama and the $modele model")
    $ollama = Get-Ollama
    if (-not $ollama) {
        Install-Depuis $ollamaUrl "Ollama" "/VERYSILENT /NORESTART /SUPPRESSMSGBOXES"
        $ollama = Get-Ollama
        if (-not $ollama) { throw (M "Ollama vient d'être installé mais reste introuvable : redémarre le PC et relance l'installateur." "Ollama was just installed but can't be found: restart your PC and run the installer again.") }
    }
    $ErrorActionPreference = "Continue"
    & $ollama list *> $null
    if ($LASTEXITCODE) {   # le serveur d'Ollama doit tourner pour télécharger le modèle
        Start-Process $ollama -ArgumentList "serve" -WindowStyle Hidden
        for ($i = 0; $i -lt 30; $i++) {
            Start-Sleep -Seconds 1
            & $ollama list *> $null
            if (-not $LASTEXITCODE) { break }
        }
    }
    & $ollama pull $modele
    $code = $LASTEXITCODE
    $ErrorActionPreference = "Stop"
    if ($code) { throw (M "Téléchargement du modèle impossible. Ouvre Ollama, puis relance l'installateur." "Could not download the model. Open Ollama, then run the installer again.") }

    # 4. Réglages et raccourci
    Write-Etape (M "Réglages et raccourci" "Settings and shortcut")
    $local = Join-Path $app "config.local.yaml"
    $nouveau = -not (Test-Path $local)
    if ($nouveau) { Copy-Item (Join-Path $app "config.local.exemple.yaml") $local }
    $r = (New-Object -ComObject WScript.Shell).CreateShortcut((Join-Path ([Environment]::GetFolderPath("Desktop")) "Amphi.lnk"))
    $r.TargetPath = Join-Path $venv "Scripts\pythonw.exe"
    $r.Arguments = "-m notes_cours.fenetre"
    $r.WorkingDirectory = $app
    $r.IconLocation = Join-Path $app "amphi.ico"
    $r.Save()

    Write-Host (M "`nC'est prêt : lance Amphi depuis le Bureau." "`nAll set: start Amphi from your desktop.") -ForegroundColor Green
    if ($nouveau) {
        Write-Host (M "Ouvre ⚙ Paramètres → Matières pour ajouter tes cours." "Open ⚙ Settings → Subjects to add your classes.")
    }
}
catch {
    Write-Host "`n$($_.Exception.Message)" -ForegroundColor Red
    exit 1
}
