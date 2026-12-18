# Étapes d'installation lancées par l'installateur Inno Setup (amphi.iss), fenêtre cachée.
#   -Etape verifier   : code de sortie = 1 si Python manque + 2 si Ollama manque
#   -Etape python     : installe Python (installateur déjà téléchargé : -Fichier)
#   -Etape ollama     : installe Ollama (-Fichier)
#   -Etape venv       : crée l'environnement Python d'Amphi (-Venv) et installe les bibliothèques
#   -Etape modele     : télécharge le modèle de rédaction
#   -Etape reglages   : premiers réglages (config.local.yaml), notes rangées dans -Notes
# Tout est écrit dans le journal (-Journal) ; code de sortie 0 = réussi.
param(
    [Parameter(Mandatory)][string]$Etape,
    [string]$Fichier = "",
    [string]$App = "",
    [string]$Journal = "$env:TEMP\amphi-installation.log",
    [string]$Modele = "gemma4:e2b",
    [string]$Venv = "$env:LOCALAPPDATA\Programs\Amphi\venv",
    [string]$Notes = "",
    [string]$Documents = ""
)
$ErrorActionPreference = "Stop"
$env:PYTHONUTF8 = "1"                           # journal lisible, même avec des accents dans le chemin
try { [Console]::OutputEncoding = New-Object Text.UTF8Encoding $false } catch {}
$env:PYTHON_MANAGER_AUTOMATIC_INSTALL = "false"  # « py -3.13 » ne doit rien installer tout seul
$venv = $Venv
$pythonExe = Join-Path $env:LOCALAPPDATA "Programs\Python\Python313\python.exe"
$ollamaExe = Join-Path $env:LOCALAPPDATA "Programs\Ollama\ollama.exe"

function Write-Journal($t) { Add-Content -Path $Journal -Value "$(Get-Date -Format 'HH:mm:ss') [$Etape] $t" -Encoding UTF8 }

function Update-Chemin {
    $env:Path = [Environment]::GetEnvironmentVariable("Path", "Machine") + ";" + [Environment]::GetEnvironmentVariable("Path", "User")
}

function Test-Python($exe, $avant) {
    # Le faux « python » du Microsoft Store ne répond pas : on vérifie qu'il marche vraiment (avec tkinter)
    $ErrorActionPreference = "Continue"
    # Trop récent = refusé : les bibliothèques (onnxruntime, av) n'existent pas encore pour Python 3.15
    $v = & $exe @avant -c "import sys, sysconfig, tkinter; print((3, 10) <= sys.version_info[:2] <= (3, 14) and sysconfig.get_platform() == 'win-amd64')" 2>$null
    $ErrorActionPreference = "Stop"
    return "$v".Trim() -eq "True"
}

function Get-Python {
    if ((Test-Path $pythonExe) -and (Test-Python $pythonExe @())) { return , @($pythonExe) }
    foreach ($c in @(@("py", "-3.13"), @("py", "-3.14"), @("py", "-3.12"), @("py", "-3.11"), @("py", "-3.10"), @("python"))) {
        if ((Get-Command $c[0] -ErrorAction SilentlyContinue) -and (Test-Python $c[0] @($c | Select-Object -Skip 1))) {
            return , $c
        }
    }
    return $null
}

function Test-Venv {
    # un environnement créé avec un Python trop récent (ou désinstallé depuis) est à refaire
    $py = Join-Path $venv "Scripts\python.exe"
    return (Test-Path $py) -and (Test-Python $py @())
}

function Get-Ollama {
    $c = Get-Command ollama -ErrorAction SilentlyContinue
    if ($c) { return $c.Source }
    if (Test-Path $ollamaExe) { return $ollamaExe }
    return $null
}

function Install-Programme([string]$exe, [string]$options) {
    # N'attend que l'installateur : « Start-Process -Wait » attend aussi ce qu'il lance, et Ollama s'ouvre
    # à la fin de son installation et reste ouvert (l'installation restait bloquée là)
    $p = Start-Process $exe -ArgumentList $options -PassThru
    $null = $p.Handle   # sans ça, ExitCode reste vide
    $p.WaitForExit()
    Update-Chemin
    return $p.ExitCode
}

function Test-Serveur {
    # pas « ollama list » : il lancerait lui-même Ollama, qui garderait la sortie ouverte
    try { $null = Invoke-WebRequest "http://127.0.0.1:11434/api/version" -UseBasicParsing -TimeoutSec 3; return $true }
    catch { return $false }
}

function Invoke-Journal([string]$exe, [string[]]$arguments) {
    # sortie du programme dans le journal ; renvoie son code de sortie
    $ErrorActionPreference = "Continue"
    & $exe @arguments 2>&1 | ForEach-Object { "$_" } | Where-Object { $_ -notmatch "\d+%" } | Add-Content -Path $Journal -Encoding UTF8
    $code = $LASTEXITCODE
    $ErrorActionPreference = "Stop"
    return $code
}

try {
    Update-Chemin
    switch ($Etape) {
        "verifier" {
            $code = 0
            if (-not (Test-Venv) -and -not (Get-Python)) { $code += 1 }
            if (-not (Get-Ollama)) { $code += 2 }
            Write-Journal "à installer : $code"
            exit $code
        }
        "python" {
            if (Get-Python) { exit 0 }
            Write-Journal "installation de Python"
            $code = Install-Programme $Fichier "/quiet InstallAllUsers=0 PrependPath=0 Include_launcher=0 Include_tcltk=1 Include_pip=1"
            if ($code -or -not (Get-Python)) { Write-Journal "échec (code $code)"; exit 1 }
        }
        "ollama" {
            if (Get-Ollama) { exit 0 }
            Write-Journal "installation d'Ollama"
            $code = Install-Programme $Fichier "/VERYSILENT /NORESTART /SUPPRESSMSGBOXES"
            if ($code -or -not (Get-Ollama)) { Write-Journal "échec (code $code)"; exit 1 }
        }
        "venv" {
            $py = Join-Path $venv "Scripts\python.exe"
            if (-not (Test-Venv)) {
                $c = Get-Python
                if (-not $c) { Write-Journal "Python 3.10 à 3.14 introuvable"; exit 1 }
                Write-Journal "environnement créé avec $c"
                if (Invoke-Journal $c[0] (@($c | Select-Object -Skip 1) + @("-m", "venv", "--clear", $venv))) { exit 1 }
            }
            Invoke-Journal $py @("-m", "pip", "install", "--upgrade", "pip") | Out-Null
            if (Invoke-Journal $py @("-m", "pip", "install", "-r", (Join-Path $App "requirements.txt"))) { exit 1 }
        }
        "modele" {
            $ollama = Get-Ollama
            if (-not $ollama) { Write-Journal "Ollama introuvable"; exit 1 }
            for ($i = 0; $i -lt 10 -and -not (Test-Serveur); $i++) { Start-Sleep -Seconds 1 }
            if (-not (Test-Serveur)) {   # le serveur d'Ollama doit tourner pour télécharger
                Write-Journal "démarrage d'Ollama"
                Start-Process $ollama -ArgumentList "serve" -WindowStyle Hidden
                for ($i = 0; $i -lt 30 -and -not (Test-Serveur); $i++) { Start-Sleep -Seconds 1 }
            }
            # coupure de réseau : un nouvel essai reprend le téléchargement là où il en était
            for ($i = 1; Invoke-Journal $ollama @("pull", $Modele); $i++) {
                if ($i -ge 3) { exit 1 }
                Write-Journal "téléchargement interrompu, nouvel essai"
                Start-Sleep -Seconds 5
            }
        }
        "reglages" {
            $local = Join-Path $App "config.local.yaml"
            if (Test-Path $local) { exit 0 }
            $texte = [IO.File]::ReadAllText((Join-Path $App "config.local.exemple.yaml"), [Text.Encoding]::UTF8)
            $texte += "`r`n# Où ranger les notes`r`noutput_root: '" + $Notes.Replace("'", "''") + "'`r`n"
            if ($Documents) { $texte += "`r`n# Où chercher les dossiers des matières`r`nracines: ['" + $Documents.Replace("'", "''") + "']`r`n" }
            # UTF-8 sans BOM : lu tel quel par Amphi, même avec des accents dans le chemin
            [IO.File]::WriteAllText($local, $texte, (New-Object Text.UTF8Encoding $false))
        }
        default { Write-Journal "étape inconnue"; exit 1 }
    }
    Write-Journal "ok"
    exit 0
}
catch {
    Write-Journal "erreur : $($_.Exception.Message)"
    exit 1
}
