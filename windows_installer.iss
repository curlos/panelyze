; The Windows installer, "dist\Panelyze-Setup.exe": the one Windows download on GitHub Releases.
; Made by build_windows_app.ps1 with Inno Setup (free; "winget install JRSoftware.InnoSetup"), from the app it just built and tested ("dist\Panelyze").
; For each user, in %LOCALAPPDATA%\Programs\Panelyze like Ollama, so it needs no administrator password. It adds Panelyze to the Start menu (and the desktop if ticked), and to Settings → Apps to uninstall it.
; A new version installs over the old one (the same AppId). Uninstalling leaves the downloaded models (%LOCALAPPDATA%\Panelyze) and saved files (Documents\Panelyze): Settings → Storage's "Delete everything" deletes the models first.

; The version comes from build_windows_app.ps1 ("/DAppVersion=..."), which reads it from APP_VERSION in panelyze/default_settings.py.
#ifndef AppVersion
  #error Build it with build_windows_app.ps1, which passes the version.
#endif

[Setup]
; Never change it: it's how Windows knows a new version is the same app.
AppId={{6F1B6C1E-4C55-4D47-9C3A-2B8E5E6A9D31}
AppName=Panelyze
AppVersion={#AppVersion}
AppVerName=Panelyze {#AppVersion}
AppPublisherURL=https://github.com/curlos/panelyze
AppSupportURL=https://github.com/curlos/panelyze/issues
DefaultDirName={localappdata}\Programs\Panelyze
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=dist
OutputBaseFilename=Panelyze-Setup
SetupIconFile=assets\panelyze-icon.ico
UninstallDisplayIcon={app}\Panelyze.exe
; Its name in Settings → Apps (the version is shown next to it already).
UninstallDisplayName=Panelyze
WizardStyle=modern
Compression=lzma2
SolidCompression=yes
; An update closes the open Panelyze first, without offering to leave it open: its files can't be replaced while it runs, and a mix of old and new ones wouldn't start.
CloseApplications=force
LZMAUseSeparateProcess=yes

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[Files]
Source: "dist\Panelyze\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[InstallDelete]
; What an older version had and this one doesn't (e.g. a package that was removed), so it isn't loaded by mistake.
Type: filesandordirs; Name: "{app}\_internal"

[Icons]
Name: "{autoprograms}\Panelyze"; Filename: "{app}\Panelyze.exe"
Name: "{autodesktop}\Panelyze"; Filename: "{app}\Panelyze.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\Panelyze.exe"; Description: "{cm:LaunchProgram,Panelyze}"; Flags: nowait postinstall skipifsilent

[Messages]
; The uninstaller's own "Are you sure?" box says it: the downloaded models are kept (an update never asks this), and how to delete them first. No leaves everything as it is.
ConfirmUninstall=Your downloaded AI models (several GB) are kept, so installing %1 again doesn't download them again. Your saved files in Documents\Panelyze stay too.%n%nTo delete the models as well, click No, open %1, and use Settings > Storage > Delete everything first.%n%nUninstall %1 now?
