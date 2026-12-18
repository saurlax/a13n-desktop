#define AppName "a13n Desktop"
#define AppExe AppName + ".exe"

[Setup]
AppId=com.github.saurlax.a13n-desktop
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher=a13n
AppPublisherURL=https://github.com/saurlax/a13n-desktop
DefaultDirName={localappdata}\Programs\{#AppName}
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed={#AppArchitecture}
ArchitecturesInstallIn64BitMode={#AppArchitecture}
MinVersion=10.0.17763
UninstallDisplayIcon={app}\{#AppExe}
SetupIconFile={#SetupIcon}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
RestartApplications=no

[InstallDelete]
; Remove the previous private packages, including pre-split modules and old Qt metadata.
Type: filesandordirs; Name: "{app}\runtime\Lib\site-packages"; Check: HasDesktopPackages
Type: files; Name: "{app}\runtime\Lib\a13n-python.zip"

[Files]
Source: "{#BundleDir}\{#AppExe}"; DestDir: "{app}"; Flags: ignoreversion
Source: "{#BundleDir}\runtime\*"; DestDir: "{app}\runtime"; Excludes: "__pycache__,a13n-python.zip,a13n_bundle.pth,_a13n_bundle_imports.py"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "{#BytecodeDir}\*"; DestDir: "{code:BytecodeDirectory}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "{#CacheConfig}"; DestDir: "{app}\runtime\Lib\site-packages"; Flags: ignoreversion

[Icons]
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\{#AppExe}"; WorkingDir: "{app}"


[Code]
function HasDesktopPackages: Boolean;
begin
  Result := FileExists(ExpandConstant('{app}\{#AppExe}')) and
    (FileExists(ExpandConstant('{app}\runtime\Lib\site-packages\desktop.pth')) or
     FileExists(ExpandConstant('{app}\runtime\Lib\site-packages\a13n_desktop\cli.py')));
end;

function BytecodeDirectory(Param: String): String;
var
  LibraryPath: String;
begin
  LibraryPath := ExpandConstant('{app}\runtime\Lib');
  { Match CPython's pycache_prefix mirror, which omits the drive and root. }
  if (Length(LibraryPath) >= 2) and (LibraryPath[2] = ':') then
    Delete(LibraryPath, 1, 2);
  while (Length(LibraryPath) > 0) and (LibraryPath[1] = '\') do
    Delete(LibraryPath, 1, 1);
  Result := ExpandConstant('{localappdata}\a13n-desktop\a13n-desktop\Cache\pycache\') + LibraryPath;
end;
