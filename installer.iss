; Inno Setup 6 script. Built by build.ps1, which passes /DAppVersion and /DDistDir.
#ifndef DistDir
  #define DistDir "dist"
#endif
#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif
#define AppName "Shin Video Summary"
#define AppExe "Shin.exe"

[Setup]
AppId={{A6C3C9C1-FDCF-4B01-95DC-C811955E23F2}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher=VitomDev
AppPublisherURL=https://github.com/VitomDev/Shin-Video-Summary
; Per-user install: no admin prompt, and updates need no elevation.
PrivilegesRequired=lowest
DefaultDirName={localappdata}\Programs\{#AppName}
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
DisableDirPage=auto
OutputDir=dist
OutputBaseFilename=ShinSetup
LicenseFile=LICENSE
SetupIconFile=assets\icon.ico
UninstallDisplayIcon={app}\{#AppExe}
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0.17763
CloseApplications=yes

[Languages]
Name: "es"; MessagesFile: "compiler:Languages\Spanish.isl"
Name: "en"; MessagesFile: "compiler:Default.isl"

[Messages]
; Shown above the license on the wizard's license page.
es.LicenseLabel3=Shin Video Summary es gratis y de código abierto. Si pagaste por ella, te estafaron: la descarga oficial solo está en github.com/VitomDev. Lee la licencia y acéptala para continuar.
en.LicenseLabel3=Shin Video Summary is free and open source. If you paid for it, you were scammed: the official download is only at github.com/VitomDev. Please read the license below and accept it to continue.

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[Files]
Source: "{#DistDir}\Shin\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\{#AppName}"; Filename: "{app}\{#AppExe}"; AppUserModelID: "VitomDev.ShinVideoSummary"
Name: "{group}\{cm:UninstallProgram,{#AppName}}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; AppUserModelID: "VitomDev.ShinVideoSummary"; Tasks: desktopicon

[Run]
Filename: "{app}\{#AppExe}"; Description: "{cm:LaunchProgram,{#AppName}}"; Flags: nowait postinstall skipifsilent
; Silent installs and upgrades (Vitool Box, or the app's own Update now) start the app again.
Filename: "{app}\{#AppExe}"; Flags: nowait; Check: WizardSilent

[UninstallDelete]
; Settings, history and log; the yt-dlp kept up to date by the app.
Type: filesandordirs; Name: "{userappdata}\{#AppName}"
Type: filesandordirs; Name: "{localappdata}\{#AppName}"
