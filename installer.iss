; Inno Setup 6 script. Built by build.ps1, which passes /DAppVersion.
#ifndef DistDir
  #define DistDir "dist"
#endif
#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif

[Setup]
AppId={{6F2B8D1E-4C7A-4B9E-9E21-7D3A5C1F0B42}
AppName=Resumidor
AppVersion={#AppVersion}
AppPublisher=VitomDev
DefaultDirName={localappdata}\Programs\Resumidor
DefaultGroupName=Resumidor
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputDir=dist
OutputBaseFilename=Resumidor-Setup-{#AppVersion}
SetupIconFile=assets\icon.ico
UninstallDisplayIcon={app}\Resumidor.exe
LicenseFile=LICENSE
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible

[Languages]
Name: "es"; MessagesFile: "compiler:Languages\Spanish.isl"
Name: "en"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[Files]
Source: "{#DistDir}\Resumidor\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "LICENSE"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{autoprograms}\Resumidor"; Filename: "{app}\Resumidor.exe"
Name: "{autodesktop}\Resumidor"; Filename: "{app}\Resumidor.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\Resumidor.exe"; Description: "{cm:LaunchProgram,Resumidor}"; Flags: nowait postinstall skipifsilent
