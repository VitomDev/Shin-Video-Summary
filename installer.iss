; Inno Setup 6 script. Built by build.ps1, which passes /DAppVersion and /DDistDir.
#ifndef DistDir
  #define DistDir "dist"
#endif
#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif

[Setup]
AppId={{9C41E7A2-3B5D-4F86-A1C0-5E2D7B9F4A13}
AppName=Destil Video
AppVersion={#AppVersion}
AppPublisher=VitomDev
AppPublisherURL=https://github.com/VitomDev/destil-video
DefaultDirName={localappdata}\Programs\Destil Video
DefaultGroupName=Destil Video
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputDir=dist
OutputBaseFilename=DestilVideo-Setup-{#AppVersion}
SetupIconFile=assets\icon.ico
UninstallDisplayIcon={app}\Destil Video.exe
LicenseFile=LICENSE
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
CloseApplications=yes

[Languages]
Name: "es"; MessagesFile: "compiler:Languages\Spanish.isl"
Name: "en"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[Files]
Source: "{#DistDir}\Destil Video\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\Destil Video"; Filename: "{app}\Destil Video.exe"
Name: "{autodesktop}\Destil Video"; Filename: "{app}\Destil Video.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\Destil Video.exe"; Description: "{cm:LaunchProgram,Destil Video}"; Flags: nowait postinstall skipifsilent
; In-app updates run the installer with /SILENT /UPDATE=1: open the app again when it finishes.
Filename: "{app}\Destil Video.exe"; Flags: nowait; Check: IsAppUpdate

[Code]
function IsAppUpdate: Boolean;
begin
  Result := ExpandConstant('{param:UPDATE|0}') = '1';
end;
