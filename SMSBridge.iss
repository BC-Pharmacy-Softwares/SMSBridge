#define AppName "SMSBridge"
#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif

[Setup]
AppId={{5A626E0F-55C2-4942-AA9C-DABEBBD4B1BB}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher=PharmAid
AppPublisherURL=https://pharmaid.ca
DefaultDirName={autopf}\PharmAid\{#AppName}
DefaultGroupName=PharmAid\{#AppName}
DisableProgramGroupPage=yes
OutputDir=dist
OutputBaseFilename=SMSBridgeSetup-{#AppVersion}
SetupIconFile=assets\icon.ico
Compression=lzma2/ultra64
SolidCompression=yes
WizardStyle=modern
PrivilegesRequired=admin
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
UninstallDisplayIcon={app}\SMSBridge.exe

[Tasks]
Name: "desktopicon"; Description: "Create a &desktop shortcut"; Flags: checkedonce

[Files]
Source: "dist\SMSBridge\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\{#AppName}"; Filename: "{app}\SMSBridge.exe"
Name: "{commondesktop}\{#AppName}"; Filename: "{app}\SMSBridge.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\SMSBridge.exe"; Description: "Launch {#AppName}"; Flags: nowait postinstall skipifsilent
