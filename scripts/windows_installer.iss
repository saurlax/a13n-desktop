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

[Files]
Source: "{#BundleDir}\{#AppExe}"; DestDir: "{app}"; Flags: ignoreversion
Source: "{#BundleDir}\runtime\*"; DestDir: "{app}\runtime"; Excludes: "__pycache__"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "{#CacheConfig}"; DestDir: "{app}\runtime\Lib\site-packages"; Flags: ignoreversion

[Icons]
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\{#AppExe}"; WorkingDir: "{app}"
