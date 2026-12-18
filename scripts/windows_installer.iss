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
Source: "{#BundleDir}\runtime\*"; DestDir: "{app}\runtime"; Excludes: "__pycache__,*.pyc,a13n-python.zip,a13n_bundle.pth,_a13n_bundle_imports.py"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "{#CacheConfig}"; DestDir: "{app}\runtime\Lib\site-packages"; Flags: ignoreversion

[Icons]
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\{#AppExe}"; WorkingDir: "{app}"


[UninstallDelete]
Type: filesandordirs; Name: "{code:BytecodeDirectory}"

[Code]
function HasDesktopPackages: Boolean;
begin
  Result := FileExists(ExpandConstant('{app}\{#AppExe}')) and
    (FileExists(ExpandConstant('{app}\runtime\Lib\site-packages\desktop.pth')) or
     FileExists(ExpandConstant('{app}\runtime\Lib\site-packages\a13n_desktop\cli.py')));
end;

function CachePrefix: String;
begin
  Result := ExpandConstant('{localappdata}\{#CacheSubdir}');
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
  Result := CachePrefix + '\' + LibraryPath;
end;


procedure CurStepChanged(CurStep: TSetupStep);
var
  RuntimePath, Params: String;
  ResultCode: Integer;
begin
  if CurStep <> ssPostInstall then
    Exit;

  WizardForm.StatusLabel.Caption := 'Preparing Python bytecode cache...';
  RuntimePath := ExpandConstant('{app}\runtime');
  Params := '-IS -X ' + AddQuotes('pycache_prefix=' + CachePrefix) +
    ' -m compileall -q -f --invalidation-mode timestamp' +
    ' -x "[\\/](tests|__pycache__)[\\/]" ' + AddQuotes(RuntimePath + '\Lib');
  if not Exec(RuntimePath + '\python.exe', Params, RuntimePath, SW_HIDE,
    ewWaitUntilTerminated, ResultCode) then
    Log('Could not start Python bytecode compilation: ' + SysErrorMessage(ResultCode))
  else if ResultCode <> 0 then
    Log(Format('Python bytecode compilation exited with code %d. Missing caches will be created on demand.', [ResultCode]))
  else
    Log('Prepared the Python bytecode cache.');
end;
