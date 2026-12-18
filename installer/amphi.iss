; Installateur Windows d'Amphi (Inno Setup 6).
;   iscc installer\amphi.iss                  -> installer\out\AmphiSetup.exe
;   iscc /DVersion=1.2.0 installer\amphi.iss
; Construit par GitHub Actions à chaque tag vX.Y.Z (.github/workflows/release.yml).
;
; Installe Amphi pour le compte de l'utilisateur (sans droits administrateur) dans
; %LOCALAPPDATA%\Programs\Amphi, avec son propre environnement Python (venv), puis ajoute ce qui
; manque : Python, Ollama et le modèle de rédaction. Les notes vont dans Documents\Amphi.

#ifndef Version
  #define Version "0.0.0-dev"
#endif
#define Modele "gemma4:e2b"
#define PythonUrl "https://www.python.org/ftp/python/3.13.17/python-3.13.17-amd64.exe"
#define OllamaUrl "https://ollama.com/download/OllamaSetup.exe"

[Setup]
AppId={{FA607F7B-EA2D-43BA-A6B4-D737952B00B2}
AppName=Amphi
AppVersion={#Version}
AppVerName=Amphi {#Version}
AppPublisher=Miinja
AppPublisherURL=https://github.com/Miinja/amphi
AppSupportURL=https://github.com/Miinja/amphi/issues
AppUpdatesURL=https://github.com/Miinja/amphi/releases
DefaultDirName={localappdata}\Programs\Amphi
DisableDirPage=yes
DefaultGroupName=Amphi
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
OutputDir=out
OutputBaseFilename=AmphiSetup
SetupIconFile=..\amphi.ico
UninstallDisplayIcon={app}\amphi.ico
UninstallDisplayName=Amphi
WizardStyle=modern
Compression=lzma2/max
SolidCompression=yes
LicenseFile=..\LICENSE
ShowLanguageDialog=auto
CloseApplications=yes
; Amphi ouvert bloquerait la mise à jour de ses bibliothèques : demande de le fermer
AppMutex=AmphiOuvert

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"
Name: "french"; MessagesFile: "compiler:Languages\French.isl"

[CustomMessages]
english.Preparation=Setting up Amphi
english.PreparationDetail=This can take 10 to 30 minutes depending on your connection. You can do something else meanwhile.
english.EtapePython=Installing Python…
english.EtapeOllama=Installing Ollama…
english.EtapeVenv=Installing the transcription libraries…
english.EtapeModele=Downloading the writing model (about 5 GB)…
english.EtapeReglages=Creating your settings…
english.Echec=Something went wrong while %1.%n%nAmphi is installed, but may not work yet. Run the installer again, or open an issue on GitHub with this log:%n%2
english.ActionPython=installing Python
english.ActionOllama=installing Ollama
english.ActionVenv=installing the libraries
english.ActionModele=downloading the writing model
english.Telechargement=Downloading Python and Ollama…
english.Lancer=Start Amphi
english.Place=Amphi needs about 15 GB of free disk space (Ollama and the writing model), but only %1 GB are available.%n%nContinue anyway?
french.Preparation=Préparation d'Amphi
french.PreparationDetail=Ça peut prendre 10 à 30 minutes selon ta connexion. Tu peux faire autre chose en attendant.
french.EtapePython=Installation de Python…
french.EtapeOllama=Installation d'Ollama…
french.EtapeVenv=Installation des bibliothèques de transcription…
french.EtapeModele=Téléchargement du modèle de rédaction (environ 5 Go)…
french.EtapeReglages=Création de tes réglages…
french.Echec=Un problème est survenu pendant %1.%n%nAmphi est installé, mais risque de ne pas encore fonctionner. Relance l'installateur, ou ouvre une issue sur GitHub avec ce journal :%n%2
french.ActionPython=l'installation de Python
french.ActionOllama=l'installation d'Ollama
french.ActionVenv=l'installation des bibliothèques
french.ActionModele=le téléchargement du modèle de rédaction
french.Telechargement=Téléchargement de Python et d'Ollama…
french.Lancer=Lancer Amphi
french.Place=Amphi a besoin d'environ 15 Go libres sur le disque (Ollama et le modèle de rédaction), mais il n'en reste que %1.%n%nContinuer quand même ?

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[Files]
Source: "..\notes_cours\*.py"; DestDir: "{app}\notes_cours"; Flags: ignoreversion
Source: "..\config.yaml"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\config.local.exemple.yaml"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\requirements.txt"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\amphi.ico"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\LICENSE"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\README.md"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\README.fr.md"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\docs\*"; DestDir: "{app}\docs"; Flags: ignoreversion recursesubdirs
Source: "etape.ps1"; DestDir: "{app}\installer"; Flags: ignoreversion

[Icons]
Name: "{autoprograms}\Amphi"; Filename: "{app}\venv\Scripts\pythonw.exe"; Parameters: "-m notes_cours.fenetre"; WorkingDir: "{app}"; IconFilename: "{app}\amphi.ico"
Name: "{autodesktop}\Amphi"; Filename: "{app}\venv\Scripts\pythonw.exe"; Parameters: "-m notes_cours.fenetre"; WorkingDir: "{app}"; IconFilename: "{app}\amphi.ico"; Tasks: desktopicon

[Run]
Filename: "{app}\venv\Scripts\pythonw.exe"; Parameters: "-m notes_cours.fenetre"; WorkingDir: "{app}"; Description: "{cm:Lancer}"; Flags: nowait postinstall skipifsilent; Check: Reussi

[UninstallDelete]
; l'environnement Python et le cache ; tes réglages (config.local.yaml, reglages.yaml) et tes notes
; (Documents\Amphi) sont gardés
Type: filesandordirs; Name: "{app}\venv"
Type: filesandordirs; Name: "{app}\notes_cours\__pycache__"
Type: files; Name: "{app}\installation.log"

[Code]
var
  Telechargement: TDownloadWizardPage;
  Manque: Integer;  { 1 = Python manque, 2 = Ollama manque (additionnés) }
  Echoue: Boolean;

{ « Lancer Amphi » n'est proposé que si tout s'est bien installé }
function Reussi: Boolean;
begin
  Result := not Echoue;
end;

function Etape(const Nom, Options: String): Boolean;
var
  Code: Integer;
begin
  Result := Exec(ExpandConstant('{sys}\WindowsPowerShell\v1.0\powershell.exe'),
    '-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File "' + ExpandConstant('{tmp}\etape.ps1') +
    '" -Etape ' + Nom + ' -Venv "' + ExpandConstant('{app}\venv') + '" -App "' + ExpandConstant('{app}') +
    '" -Journal "' + ExpandConstant('{app}\installation.log') + '" -Modele "{#Modele}" ' + Options,
    '', SW_HIDE, ewWaitUntilTerminated, Code) and (Code = 0);
end;

procedure InitializeWizard;
begin
  Telechargement := CreateDownloadPage(CustomMessage('Telechargement'), CustomMessage('PreparationDetail'), nil);
end;

function NextButtonClick(CurPageID: Integer): Boolean;
var
  Code: Integer;
  Libre, Total: Int64;
begin
  Result := True;
  if CurPageID <> wpReady then
    exit;
  { ce qui manque déjà sur le PC : téléchargé ici, avec une barre de progression }
  ExtractTemporaryFile('etape.ps1');
  if not Exec(ExpandConstant('{sys}\WindowsPowerShell\v1.0\powershell.exe'),
      '-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File "' + ExpandConstant('{tmp}\etape.ps1') +
      '" -Etape verifier -Venv "' + ExpandConstant('{app}\venv') + '"', '', SW_HIDE, ewWaitUntilTerminated, Code) then
    Code := 3;
  Manque := Code;
  if Manque = 0 then
    exit;
  if ((Manque and 2) <> 0) and GetSpaceOnDisk64(ExpandConstant('{localappdata}'), Libre, Total) and
     (Libre div 1000000000 < 15) then
    if SuppressibleMsgBox(FmtMessage(CustomMessage('Place'), [IntToStr(Libre div 1000000000)]),
        mbConfirmation, MB_YESNO, IDYES) <> IDYES then begin
      Result := False;
      exit;
    end;
  Telechargement.Clear;
  if (Manque and 1) <> 0 then
    Telechargement.Add('{#PythonUrl}', 'python-setup.exe', '');
  if (Manque and 2) <> 0 then
    Telechargement.Add('{#OllamaUrl}', 'ollama-setup.exe', '');
  Telechargement.Show;
  try
    try
      Telechargement.Download;
    except
      if not Telechargement.AbortedByUser then
        SuppressibleMsgBox(AddPeriod(GetExceptionMessage), mbCriticalError, MB_OK, IDOK);
      Result := False;
    end;
  finally
    Telechargement.Hide;
  end;
end;

procedure CurStepChanged(CurStep: TSetupStep);
var
  Progression: TOutputProgressWizardPage;
  Rate: String;
begin
  if CurStep <> ssPostInstall then
    exit;
  Rate := '';
  Progression := CreateOutputProgressPage(CustomMessage('Preparation'), CustomMessage('PreparationDetail'));
  Progression.Show;
  try
    Progression.SetProgress(0, 5);
    if ((Manque and 1) <> 0) and (Rate = '') then begin
      Progression.SetText(CustomMessage('EtapePython'), '');
      if not Etape('python', '-Fichier "' + ExpandConstant('{tmp}\python-setup.exe') + '"') then
        Rate := CustomMessage('ActionPython');
    end;
    Progression.SetProgress(1, 5);
    if ((Manque and 2) <> 0) and (Rate = '') then begin
      Progression.SetText(CustomMessage('EtapeOllama'), '');
      if not Etape('ollama', '-Fichier "' + ExpandConstant('{tmp}\ollama-setup.exe') + '"') then
        Rate := CustomMessage('ActionOllama');
    end;
    Progression.SetProgress(2, 5);
    if Rate = '' then begin
      Progression.SetText(CustomMessage('EtapeVenv'), '');
      if not Etape('venv', '') then
        Rate := CustomMessage('ActionVenv');
    end;
    Progression.SetProgress(3, 5);
    if Rate = '' then begin
      Progression.SetText(CustomMessage('EtapeModele'), '');
      if not Etape('modele', '') then
        Rate := CustomMessage('ActionModele');
    end;
    Progression.SetProgress(4, 5);
    Progression.SetText(CustomMessage('EtapeReglages'), '');
    { premiers réglages : matières d'exemple, notes rangées dans Documents\Amphi (écrits en UTF-8) }
    Etape('reglages', '-Notes "' + ExpandConstant('{userdocs}\Amphi') + '" -Documents "' + ExpandConstant('{userdocs}') + '"');
    Progression.SetProgress(5, 5);
  finally
    Progression.Hide;
  end;
  Echoue := Rate <> '';
  if Echoue then
    SuppressibleMsgBox(FmtMessage(CustomMessage('Echec'), [Rate, ExpandConstant('{app}\installation.log')]),
      mbError, MB_OK, IDOK);
end;
