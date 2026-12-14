; Inno Setup-script voor Schoonschip. Wordt gebouwd door GitHub Actions.
#ifndef Versie
  #define Versie "1.1"
#endif

[Setup]
AppId={{5C3A9E21-7B4D-4E8A-9F11-EDC0A1977ABC}
AppName=Schoonschip
AppVersion={#Versie}
AppPublisher=Endless (Joris Zuijdervliet)
AppPublisherURL=https://github.com/Endless1977/Schoonship
DefaultDirName={localappdata}\Programs\Schoonschip
DefaultGroupName=Schoonschip
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputDir=..\..\dist
OutputBaseFilename=Schoonschip-Setup-{#Versie}
SetupIconFile=wapen.ico
UninstallDisplayIcon={app}\Schoonschip.exe
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes

[Languages]
Name: "nl"; MessagesFile: "compiler:Languages\Dutch.isl"

[Tasks]
Name: "bureaublad"; Description: "Snelkoppeling op het bureaublad"; GroupDescription: "Snelkoppelingen:"
Name: "thunderbird"; Description: "Thunderbird installeren (via winget, als je het nog niet hebt)"; GroupDescription: "Extra:"; Flags: unchecked

[Files]
Source: "..\..\dist\Schoonschip\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion
Source: "..\..\dist\bw\bw.exe"; DestDir: "{app}\bw"; Flags: ignoreversion

[Icons]
Name: "{group}\Schoonschip"; Filename: "{app}\Schoonschip.exe"; IconFilename: "{app}\Schoonschip.exe"
Name: "{group}\Schoonschip verwijderen"; Filename: "{uninstallexe}"
Name: "{userdesktop}\Schoonschip"; Filename: "{app}\Schoonschip.exe"; Tasks: bureaublad

[Run]
Filename: "winget"; Parameters: "install -e --id Mozilla.Thunderbird --accept-package-agreements --accept-source-agreements"; StatusMsg: "Thunderbird installeren..."; Flags: runhidden waituntilterminated; Tasks: thunderbird
Filename: "{app}\Schoonschip.exe"; Description: "Schoonschip nu starten"; Flags: postinstall nowait skipifsilent

; Je instellingen en scanresultaten (%APPDATA%\Schoonschip) blijven bij verwijderen bewaard.
