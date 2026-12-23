; Inno Setup script for lmath — built by build.bat (do not run by hand).
#ifndef AppVersion
  #define AppVersion "1.4.0-beta.1"
#endif

[Setup]
AppId={{B68437DF-F6AE-4614-9BD5-93CF4003EDE6}
AppName=lmath
AppVersion={#AppVersion}
AppVerName=lmath {#AppVersion}
AppPublisher=lmath
DefaultDirName={autopf}\lmath
DefaultGroupName=lmath
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputDir=..\releases
OutputBaseFilename=lmath-{#AppVersion}-setup
SetupIconFile=..\icons\lmath.ico
UninstallDisplayIcon={app}\lmath.exe
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
ArchitecturesInstallIn64BitMode=x64compatible

[Types]
Name: "full"; Description: "Both: lmath and lmath Remote"
Name: "app"; Description: "lmath only (the full program, works offline)"
Name: "remote"; Description: "lmath Remote only (a small client for a lmath server)"
Name: "custom"; Description: "Choose what to install"; Flags: iscustom

[Components]
Name: "app"; Description: "lmath: the full program (works offline)"; Types: full app custom
Name: "remote"; Description: "lmath Remote: small client that uses a lmath server (needs its address and a key)"; Types: full remote custom

[Tasks]
Name: "desktopicon"; Description: "Create a &desktop shortcut"; Flags: unchecked

[Files]
Source: "..\dist\lmath\*"; DestDir: "{app}"; Components: app; Flags: recursesubdirs ignoreversion createallsubdirs
Source: "..\dist\remote\lmath-remote.exe"; DestDir: "{app}"; Components: remote; Flags: ignoreversion

[Icons]
Name: "{autoprograms}\lmath"; Filename: "{app}\lmath.exe"; WorkingDir: "{app}"; Components: app
Name: "{autoprograms}\lmath Remote"; Filename: "{app}\lmath-remote.exe"; Components: remote
Name: "{autodesktop}\lmath"; Filename: "{app}\lmath.exe"; WorkingDir: "{app}"; Tasks: desktopicon; Components: app
Name: "{autodesktop}\lmath Remote"; Filename: "{app}\lmath-remote.exe"; Tasks: desktopicon; Components: remote

[Run]
Filename: "{app}\lmath.exe"; Description: "Start lmath now"; Flags: nowait postinstall skipifsilent; Components: app
Filename: "{app}\lmath-remote.exe"; Description: "Start lmath Remote now"; Flags: nowait postinstall skipifsilent; Check: OnlyRemote

[UninstallDelete]
Type: filesandordirs; Name: "{app}\data"

[Code]
function OnlyRemote: Boolean;
begin
  Result := WizardIsComponentSelected('remote') and not WizardIsComponentSelected('app');
end;
