# Installe Amphi : Python, Ollama, le modèle de rédaction, les bibliothèques et le raccourci.
# Sans droits administrateur (tout s'installe pour ton compte). Peut être relancé sans risque :
# ce qui est déjà là n'est pas refait.
[Console]::OutputEncoding = [Text.Encoding]::UTF8   # accents lisibles dans la fenêtre
$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"   # sinon Invoke-WebRequest télécharge très lentement
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
$venv = Join-Path $env:LOCALAPPDATA "notes-auto\venv"
$py = Join-Path $venv "Scripts\python.exe"
$modele = "gemma4:e2b"
$pythonUrl = "https://www.python.org/ftp/python/3.13.17/python-3.13.17-amd64.exe"
$pythonExe = Join-Path $env:LOCALAPPDATA "Programs\Python\Python313\python.exe"
$ollamaUrl = "https://ollama.com/download/OllamaSetup.exe"
$ollamaExe = Join-Path $env:LOCALAPPDATA "Programs\Ollama\ollama.exe"

function Write-Etape($t) { Write-Host "`n> $t" -ForegroundColor Cyan }

function Update-Chemin {
    $env:Path = [Environment]::GetEnvironmentVariable("Path", "Machine") + ";" + [Environment]::GetEnvironmentVariable("Path", "User")
}

function Install-Depuis($url, $nom, $arguments) {
    $fichier = Join-Path $env:TEMP ([IO.Path]::GetFileName($url))
    Write-Host "Téléchargement de $nom..."
    Invoke-WebRequest $url -OutFile $fichier -UseBasicParsing
    Write-Host "Installation de $nom (une fenêtre peut s'ouvrir, laisse faire)..."
    $p = Start-Process $fichier -ArgumentList $arguments -Wait -PassThru
    Remove-Item $fichier -ErrorAction SilentlyContinue
    if ($p.ExitCode) { throw "L'installation de $nom a échoué (code $($p.ExitCode))." }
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
    Write-Host "Installation d'Amphi. Compte 15 à 45 minutes selon ta connexion (environ 12 Go à télécharger)."

    if (-not (Test-Path $py)) {
        Write-Etape "Python"
        $c = Get-Python
        if (-not $c) {
            Install-Depuis $pythonUrl "Python 3.13" "/quiet InstallAllUsers=0 PrependPath=1 Include_launcher=1 Include_tcltk=1 Include_pip=1"
            $c = Get-Python
            if (-not $c) { throw "Python vient d'être installé mais ne répond pas : redémarre le PC et relance Installer.cmd." }
        }
        & $c[0] @($c | Select-Object -Skip 1) -m venv $venv
        if ($LASTEXITCODE) { throw "Création de l'environnement Python impossible." }
    }

    Write-Etape "Bibliothèques"
    & $py -m pip install --quiet --upgrade pip
    & $py -m pip install --quiet -r (Join-Path $PSScriptRoot "requirements.txt")
    if ($LASTEXITCODE) { throw "L'installation des bibliothèques a échoué. Vérifie ta connexion et relance." }

    Write-Etape "Ollama et le modèle $modele"
    $ollama = Get-Ollama
    if (-not $ollama) {
        Install-Depuis $ollamaUrl "Ollama" "/VERYSILENT /NORESTART /SUPPRESSMSGBOXES"
        $ollama = Get-Ollama
        if (-not $ollama) { throw "Ollama vient d'être installé mais reste introuvable : redémarre le PC et relance Installer.cmd." }
    }
    # Le serveur d'Ollama doit tourner pour télécharger le modèle
    $ErrorActionPreference = "Continue"
    & $ollama list *> $null
    if ($LASTEXITCODE) {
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
    if ($code) { throw "Téléchargement du modèle impossible. Ouvre Ollama, puis relance Installer.cmd." }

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
