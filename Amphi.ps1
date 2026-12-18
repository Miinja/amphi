# Amphi — lanceur avec menu.
#   Double-clic sur le raccourci : menu.
#   Glisser-déposer un enregistrement sur le raccourci : traitement direct.
$Fichiers = @($args | Where-Object { $_ })   # fichiers glissés sur le raccourci

$Host.UI.RawUI.WindowTitle = "Amphi"
$notes = Join-Path $PSScriptRoot "notes.ps1"
$sortie = Join-Path $PSScriptRoot "cours"
$formatsAudio = "Enregistrements|*.m4a;*.mp3;*.wav;*.aac;*.ogg;*.opus;*.flac;*.wma;*.mp4;*.webm|Tous les fichiers|*.*"

function Invoke-Amphi { & $notes @args }

function Select-Audio {
    Add-Type -AssemblyName System.Windows.Forms
    $d = New-Object System.Windows.Forms.OpenFileDialog
    $d.Title = "Choisis l'enregistrement du cours"
    $d.Filter = $formatsAudio
    $d.Multiselect = $true
    $rec = Get-ChildItem $env:USERPROFILE -Directory -Filter "OneDrive*" | ForEach-Object { Join-Path $_.FullName "Enregistrements" } | Where-Object { Test-Path $_ } | Select-Object -First 1
    if ($rec) { $d.InitialDirectory = $rec }
    if ($d.ShowDialog() -eq "OK") { return $d.FileNames }
    return @()
}

function Start-Traitement([string[]]$audios) {
    foreach ($a in $audios) {
        Write-Host "`n=== $([IO.Path]::GetFileName($a)) ===" -ForegroundColor Cyan
        $mat = Read-Host "Matière (Entrée = trouvée dans le planning NetYParéo)"
        if ($mat) { Invoke-Amphi nouvelle $mat "$a" } else { Invoke-Amphi nouvelle "$a" }
    }
}

function Open-Index {
    $idx = Join-Path $sortie "index.md"
    if (Test-Path $idx) { Start-Process $idx } else { Start-Process $sortie -ErrorAction SilentlyContinue; Write-Host "Pas encore de séance." }
}

if ($Fichiers) {
    Start-Traitement $Fichiers
    Write-Host "`nTerminé." -ForegroundColor Green
    Open-Index
    Read-Host "Entrée pour fermer"
    exit
}

while ($true) {
    Clear-Host
    Write-Host "  AMPHI — notes de cours`n" -ForegroundColor Cyan
    Write-Host "  1. Traiter un enregistrement"
    Write-Host "  2. Refaire les notes d'une séance (support arrivé après coup...)"
    Write-Host "  3. Voir les cours du jour (NetYParéo)"
    Write-Host "  4. Ouvrir mes notes"
    Write-Host "  5. Matières et dossiers"
    Write-Host "  0. Quitter`n"
    $c = Read-Host "Choix"
    switch ($c) {
        "1" {
            $audios = Select-Audio
            if ($audios) { Start-Traitement $audios }
        }
        "2" {
            Invoke-Amphi matieres
            $mat = Read-Host "`nMatière (clé, ex. sibd)"
            $date = Read-Host "Date de la séance (AAAA-MM-JJ)"
            $re = Read-Host "Refaire aussi la transcription ? (o/N)"
            if ($re -match "^[oOyY]") { Invoke-Amphi regenerer $mat $date --chercher --retranscrire }
            else { Invoke-Amphi regenerer $mat $date --chercher }
        }
        "3" {
            $date = Read-Host "Date (Entrée = aujourd'hui, sinon AAAA-MM-JJ)"
            if ($date) { Invoke-Amphi planning --date $date } else { Invoke-Amphi planning }
        }
        "4" { Open-Index; continue }
        "5" { Invoke-Amphi matieres }
        "0" { exit }
        default { continue }
    }
    Read-Host "`nEntrée pour revenir au menu"
}
