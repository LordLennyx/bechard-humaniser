; ============================================================================
;  Bechard Humaniser - script d'installation Inno Setup
;  Lennyx IT
;
;  Compilation :
;      ISCC.exe build\setup.iss                  (compression maximale)
;      ISCC.exe /DRAPIDE build\setup.iss         (compression rapide, essais)
;
;  Le fichier "editeur.pub" n'est pas obligatoire pour compiler, mais sans lui
;  l'application refusera de demarrer chez le client : c'est ce fichier qui
;  porte la cle publique de l'editeur.  Voir "Outils editeur\GUIDE DE
;  LICENCE.md".
; ============================================================================

#define AppName        "Bechard Humaniser"
#define AppVersion     "1.0.0"
#define AppPublisher   "Lennyx IT"
#define AppExe         "Bechard Humaniser.exe"
#define SourceDir      "..\dist\Bechard Humaniser"

[Setup]
; Identifiant unique du produit : ne jamais le changer, c'est lui qui permet
; aux mises a jour de remplacer l'installation existante au lieu d'en creer
; une seconde a cote.
AppId={{7C4E1A92-3F8B-4D6E-9A15-BE2D0C7F4A31}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
AppPublisher={#AppPublisher}
DefaultDirName={autopf}\{#AppName}
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
; Les deux documents viennent de build\docs et non du dossier compile :
; PyInstaller 6 range toutes les donnees dans _internal, y compris celles
; destinees a l'utilisateur, et les y laisser reviendrait a les cacher.
LicenseFile=docs\CONDITIONS.txt
InfoAfterFile=docs\LISEZ-MOI.txt
OutputDir=..\dist
OutputBaseFilename=Bechard Humaniser Setup
SetupIconFile=bh.ico
WizardStyle=modern
; L'application est 64 bits et embarque des modeles compiles pour x64.
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
; Installation pour tous les utilisateurs par defaut, avec possibilite de
; choisir une installation personnelle si l'utilisateur n'est pas
; administrateur de sa machine.
PrivilegesRequired=admin
PrivilegesRequiredOverridesAllowed=dialog
; Place necessaire : ~1,1 Go de fichiers, dont 565 Mo de modeles.
ExtraDiskSpaceRequired=0
UninstallDisplayIcon={app}\{#AppExe}
UninstallDisplayName={#AppName}
ShowLanguageDialog=no

#ifdef RAPIDE
Compression=lzma2/fast
SolidCompression=no
#else
Compression=lzma2/max
SolidCompression=yes
#endif

[Languages]
Name: "francais"; MessagesFile: "compiler:Languages\French.isl"

[Tasks]
Name: "desktopicon"; Description: "Créer un raccourci sur le Bureau"; \
    GroupDescription: "Raccourcis :"

[Files]
; selftest.log est ecrit par "--selftest" pendant la mise au point, a cote de
; l'executable.  Sans cette exclusion il partait dans le paquet distribue - et
; il contient l'empreinte materielle de la machine de compilation, ce qui n'a
; rien a faire chez un client.
Source: "{#SourceDir}\*"; DestDir: "{app}"; Excludes: "selftest.log,editeur.pub.bak"; \
    Flags: ignoreversion recursesubdirs createallsubdirs
; Poses a la racine, la ou un client pensera a les chercher.
Source: "docs\LISEZ-MOI.txt";  DestDir: "{app}"; Flags: ignoreversion
Source: "docs\CONDITIONS.txt"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\{#AppName}"; Filename: "{app}\{#AppExe}"
Name: "{group}\Lisez-moi"; Filename: "{app}\LISEZ-MOI.txt"
Name: "{group}\Désinstaller {#AppName}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; \
    Tasks: desktopicon

[Run]
Filename: "{app}\{#AppExe}"; \
    Description: "Lancer {#AppName}"; \
    Flags: nowait postinstall skipifsilent

[UninstallDelete]
; Journaux de diagnostic ecrits a cote de l'executable : ils n'existent pas a
; l'installation, donc le desinstalleur ne les connait pas et laisserait le
; dossier derriere lui.
Type: files; Name: "{app}\selftest.log"
Type: dirifempty; Name: "{app}"

[Code]
// Inno verifie deja l'espace disque a partir de la taille des fichiers ; une
// verification maison ne ferait que dupliquer la sienne, en moins fiable.

procedure CurStepChanged(CurStep: TSetupStep);
var
  CheminCle: String;
begin
  if CurStep = ssPostInstall then
  begin
    CheminCle := ExpandConstant('{app}\editeur.pub');
    if not FileExists(CheminCle) then
      SuppressibleMsgBox(
        'Cette installation ne contient pas la clé publique de l''éditeur ' +
        '(fichier « editeur.pub »).' + #13#10#13#10 +
        'L''application s''installera correctement mais refusera de démarrer, ' +
        'faute de pouvoir vérifier une licence.' + #13#10#13#10 +
        'Si vous êtes l''éditeur : ouvrez le Générateur de clé de licence et ' +
        'utilisez « Installer la clé publique dans BH… » en désignant le ' +
        'dossier d''installation.',
        mbInformation, MB_OK, IDOK);
  end;
end;
