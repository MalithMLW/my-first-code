#define AppVersion "1.0.0"
[Setup]
AppId={{7E12E9CA-7467-4F7A-A29B-986BF60EB176}
AppName=MediaPlayer
AppVersion={#AppVersion}
VersionInfoVersion={#AppVersion}.0
DefaultDirName={localappdata}\Programs\MediaPlayer
DefaultGroupName=MediaPlayer
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
DisableProgramGroupPage=yes
ChangesAssociations=yes
WizardStyle=modern
OutputDir=dist
OutputBaseFilename=MediaPlayerSetup
UninstallDisplayIcon={app}\MediaPlayer.exe
LicenseFile=build\mpv-license.txt
Compression=lzma2
SolidCompression=yes

[Tasks]
Name: "desktopicon"; Description: "Create a Desktop shortcut"; Flags: unchecked
Name: "associate"; Description: "Associate common video formats"; Flags: unchecked

[Files]
Source: "dist\MediaPlayer\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "build\mpv-license.txt"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\MediaPlayer"; Filename: "{app}\MediaPlayer.exe"
Name: "{userdesktop}\MediaPlayer"; Filename: "{app}\MediaPlayer.exe"; Tasks: desktopicon

[Registry]
Root: HKCU; Subkey: "Software\Classes\MediaPlayer.Stage1.Video"; ValueType: string; ValueName: ""; ValueData: "MediaPlayer video"; Flags: uninsdeletekey; Tasks: associate
Root: HKCU; Subkey: "Software\Classes\MediaPlayer.Stage1.Video\DefaultIcon"; ValueType: string; ValueName: ""; ValueData: """{app}\MediaPlayer.exe"",0"; Tasks: associate
Root: HKCU; Subkey: "Software\Classes\MediaPlayer.Stage1.Video\shell\open\command"; ValueType: string; ValueName: ""; ValueData: """{app}\MediaPlayer.exe"" ""%1"""; Tasks: associate
Root: HKCU; Subkey: "Software\MediaPlayer\Capabilities"; ValueType: string; ValueName: "ApplicationName"; ValueData: "MediaPlayer"; Flags: uninsdeletekey; Tasks: associate
Root: HKCU; Subkey: "Software\MediaPlayer\Capabilities"; ValueType: string; ValueName: "ApplicationDescription"; ValueData: "Play video files with libmpv"; Tasks: associate
Root: HKCU; Subkey: "Software\RegisteredApplications"; ValueType: string; ValueName: "MediaPlayer.Stage1"; ValueData: "Software\MediaPlayer\Capabilities"; Flags: uninsdeletevalue; Tasks: associate
Root: HKCU; Subkey: "Software\Classes\.mp4\OpenWithProgids"; ValueType: string; ValueData: ""; ValueName: "MediaPlayer.Stage1.Video"; Flags: uninsdeletevalue; Tasks: associate
Root: HKCU; Subkey: "Software\MediaPlayer\Capabilities\FileAssociations"; ValueType: string; ValueName: ".mp4"; ValueData: "MediaPlayer.Stage1.Video"; Tasks: associate
Root: HKCU; Subkey: "Software\Classes\.mkv\OpenWithProgids"; ValueType: string; ValueData: ""; ValueName: "MediaPlayer.Stage1.Video"; Flags: uninsdeletevalue; Tasks: associate
Root: HKCU; Subkey: "Software\MediaPlayer\Capabilities\FileAssociations"; ValueType: string; ValueName: ".mkv"; ValueData: "MediaPlayer.Stage1.Video"; Tasks: associate
Root: HKCU; Subkey: "Software\Classes\.avi\OpenWithProgids"; ValueType: string; ValueData: ""; ValueName: "MediaPlayer.Stage1.Video"; Flags: uninsdeletevalue; Tasks: associate
Root: HKCU; Subkey: "Software\MediaPlayer\Capabilities\FileAssociations"; ValueType: string; ValueName: ".avi"; ValueData: "MediaPlayer.Stage1.Video"; Tasks: associate
Root: HKCU; Subkey: "Software\Classes\.mov\OpenWithProgids"; ValueType: string; ValueData: ""; ValueName: "MediaPlayer.Stage1.Video"; Flags: uninsdeletevalue; Tasks: associate
Root: HKCU; Subkey: "Software\MediaPlayer\Capabilities\FileAssociations"; ValueType: string; ValueName: ".mov"; ValueData: "MediaPlayer.Stage1.Video"; Tasks: associate
Root: HKCU; Subkey: "Software\Classes\.webm\OpenWithProgids"; ValueType: string; ValueData: ""; ValueName: "MediaPlayer.Stage1.Video"; Flags: uninsdeletevalue; Tasks: associate
Root: HKCU; Subkey: "Software\MediaPlayer\Capabilities\FileAssociations"; ValueType: string; ValueName: ".webm"; ValueData: "MediaPlayer.Stage1.Video"; Tasks: associate
Root: HKCU; Subkey: "Software\Classes\.wmv\OpenWithProgids"; ValueType: string; ValueData: ""; ValueName: "MediaPlayer.Stage1.Video"; Flags: uninsdeletevalue; Tasks: associate
Root: HKCU; Subkey: "Software\MediaPlayer\Capabilities\FileAssociations"; ValueType: string; ValueName: ".wmv"; ValueData: "MediaPlayer.Stage1.Video"; Tasks: associate
Root: HKCU; Subkey: "Software\Classes\.m4v\OpenWithProgids"; ValueType: string; ValueData: ""; ValueName: "MediaPlayer.Stage1.Video"; Flags: uninsdeletevalue; Tasks: associate
Root: HKCU; Subkey: "Software\MediaPlayer\Capabilities\FileAssociations"; ValueType: string; ValueName: ".m4v"; ValueData: "MediaPlayer.Stage1.Video"; Tasks: associate

[Run]
Filename: "{app}\MediaPlayer.exe"; Description: "Launch MediaPlayer"; Flags: nowait postinstall skipifsilent
