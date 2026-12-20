[Setup]
AppId=app.hermesdrive.desktop
AppName=Hermes Drive
AppVersion={#Version}
AppPublisher=Hermes Drive contributors
AppPublisherURL=https://github.com/vatagaapps/hermes-drive
DefaultDirName={localappdata}\Programs\Hermes Drive
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
DisableProgramGroupPage=yes
OutputDir=..\dist\windows
OutputBaseFilename=Hermes-Drive-v{#Version}-windows-x64-setup
SetupIconFile=..\build\Hermes.ico
UninstallDisplayIcon={app}\Hermes Drive.exe
Compression=lzma2/fast
SolidCompression=yes
WizardStyle=modern
LicenseFile=..\LICENSE
[Files]
Source: "..\dist\Hermes Drive\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
[Icons]
Name: "{userprograms}\Hermes Drive"; Filename: "{app}\Hermes Drive.exe"
[Run]
Filename: "{app}\Hermes Drive.exe"; Description: "Open Hermes Drive"; Flags: nowait postinstall skipifsilent
[Code]
function InitializeSetup(): Boolean;
var
  Dir: String;
begin
  Result := True;
  if not FileExists(ExpandConstant('{sys}\OpenSSH\ssh-keyscan.exe')) then
    SuppressibleMsgBox('Enable OpenSSH Client in Windows Optional Features before connecting to a server.', mbInformation, MB_OK, IDOK);
  if not (RegQueryStringValue(HKLM32, 'SOFTWARE\WinFsp', 'InstallDir', Dir) or
          RegQueryStringValue(HKLM64, 'SOFTWARE\WinFsp', 'InstallDir', Dir)) or
     not FileExists(AddBackslash(Dir) + 'bin\winfsp-x64.dll') then
    SuppressibleMsgBox('WinFsp is required for drive letters in Explorer. Download it from https://winfsp.dev/rel/ or continue to browse and transfer files without mounting.', mbInformation, MB_OK, IDOK);
end;
