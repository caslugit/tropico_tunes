#define MyAppName "Trópico Tunes"
#define MyAppVersion "1.0.0"
#define MyAppPublisher "TRÓPICO"
#define MyAppExeName "TropicoTunes.exe"
#ifndef MySourceDir
  #define MySourceDir "..\dist\TropicoTunes"
#endif

[Setup]
AppId={{A9B97E7A-8629-4EC6-B111-7E1A732C9A90}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
DefaultDirName={localappdata}\Programs\Tropico Tunes
DefaultGroupName=Trópico Tunes
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputDir=..\release
OutputBaseFilename=Instalar-Tropico-Tunes
Compression=lzma2/ultra64
SolidCompression=yes
WizardStyle=modern
SetupIconFile=TropicoTunes.ico
UninstallDisplayIcon={app}\{#MyAppExeName}
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
CloseApplications=yes
RestartApplications=no

[Languages]
Name: "brazilianportuguese"; MessagesFile: "compiler:Languages\BrazilianPortuguese.isl"

[Tasks]
Name: "desktopicon"; Description: "Criar um atalho na Área de Trabalho"; GroupDescription: "Atalhos:"; Flags: checkedonce

[Files]
Source: "{#MySourceDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\Trópico Tunes"; Filename: "{app}\{#MyAppExeName}"; WorkingDir: "{app}"
Name: "{autodesktop}\Trópico Tunes"; Filename: "{app}\{#MyAppExeName}"; WorkingDir: "{app}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "Abrir o Trópico Tunes"; Flags: nowait postinstall skipifsilent
