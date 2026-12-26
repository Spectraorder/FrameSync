; FrameSync Player installer / updater (Inno Setup 6). Built by build.py:  ISCC /DMyAppVersion=x.y.z installer.iss
; One package for both cases: installs if FrameSync Player is not installed, otherwise updates the
; existing copy in place (found via its uninstall registry entry, or where its shortcut points).
#ifndef MyAppVersion
  #define MyAppVersion "1.0.0"
#endif
#ifndef DistDir
  #define DistDir "dist\FrameSyncPlayer"
#endif
#ifndef MyAppName
  #define MyAppName "FrameSync Player"
#endif
#ifndef AppGuid
  ; never change: identifies the installed app so new versions update it in place
  #define AppGuid "6C1B7D5E-3F2A-4E8B-9A41-2D7C5E9B1A30"
#endif
#ifndef OutputName
  #define OutputName "FrameSyncPlayer-Setup"
#endif
#define MyAppExe "FrameSyncPlayer.exe"
#define ProgId "FrameSyncPlayer.Video"

[Setup]
AppId={{{#AppGuid}}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppVerName={#MyAppName} {#MyAppVersion}
AppPublisher=FrameSync
; existing installation (registry, or where its shortcut points) -> update in place
DefaultDirName={code:DefaultDir}
UsePreviousAppDir=yes
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
; per-user install, no admin needed; always the same mode so updates land on the existing copy
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=commandline
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
OutputDir=installer
OutputBaseFilename={#OutputName}-{#MyAppVersion}
SetupIconFile={#SourcePath}\icon.ico
UninstallDisplayIcon={app}\{#MyAppExe}
UninstallDisplayName={#MyAppName}
WizardStyle=modern
ShowLanguageDialog=auto
; updates follow Windows too, not the language of the first install
UsePreviousLanguage=no
Compression=lzma2/ultra64
SolidCompression=yes
ChangesAssociations=yes
; a running player is closed before its files are replaced
CloseApplications=yes
RestartApplications=no

[Languages]
; follows the language of Windows
Name: "en"; MessagesFile: "compiler:Default.isl"
Name: "zh"; MessagesFile: "{#SourcePath}\vendor\ChineseSimplified.isl"

[CustomMessages]
en.AssocTask=Add to the "Open with" menu of video files
en.AssocGroup=File associations:
zh.AssocTask=添加到视频文件的“打开方式”菜单
zh.AssocGroup=文件关联:

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"
Name: "openwith"; Description: "{cm:AssocTask}"; GroupDescription: "{cm:AssocGroup}"

[InstallDelete]
; updating: remove the previous version's runtime files first so nothing stale is left behind
; (only in a folder that really holds FrameSync Player)
Type: filesandordirs; Name: "{app}\_internal"; Check: IsOurFolder

[Files]
Source: "{#DistDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\{#MyAppName}"; Filename: "{app}\{#MyAppExe}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExe}"; Tasks: desktopicon

[Registry]
; ProgId used by "Open with" (does not take over the default player)
Root: HKA; Subkey: "Software\Classes\{#ProgId}"; ValueType: string; ValueName: ""; ValueData: "Video ({#MyAppName})"; Flags: uninsdeletekey; Tasks: openwith
Root: HKA; Subkey: "Software\Classes\{#ProgId}\DefaultIcon"; ValueType: string; ValueName: ""; ValueData: "{app}\{#MyAppExe},0"; Tasks: openwith
Root: HKA; Subkey: "Software\Classes\{#ProgId}\shell\open\command"; ValueType: string; ValueName: ""; ValueData: """{app}\{#MyAppExe}"" ""%1"""; Tasks: openwith
Root: HKA; Subkey: "Software\Classes\Applications\{#MyAppExe}\shell\open\command"; ValueType: string; ValueName: ""; ValueData: """{app}\{#MyAppExe}"" ""%1"""; Flags: uninsdeletekey; Tasks: openwith
#define Assoc(ext) 'Root: HKA; Subkey: "Software\Classes\.' + ext + '\OpenWithProgids"; ValueType: string; ValueName: "' + ProgId + '"; ValueData: ""; Flags: uninsdeletevalue; Tasks: openwith'
#emit Assoc("mp4")
#emit Assoc("mkv")
#emit Assoc("avi")
#emit Assoc("mov")
#emit Assoc("wmv")
#emit Assoc("flv")
#emit Assoc("webm")
#emit Assoc("m4v")
#emit Assoc("ts")
#emit Assoc("m2ts")
#emit Assoc("mts")
#emit Assoc("mpg")
#emit Assoc("mpeg")
#emit Assoc("rmvb")

[Run]
Filename: "{app}\{#MyAppExe}"; Description: "{cm:LaunchProgram,{#MyAppName}}"; Flags: nowait postinstall skipifsilent
; the player updated itself and asked to be opened again
Filename: "{app}\{#MyAppExe}"; Flags: nowait; Check: ShouldRelaunch

[Code]
var
  PrevDir: String;

function ShortcutTarget(const Lnk: String): String;
var
  Shell, Sc: Variant;
begin
  Result := '';
  if not FileExists(Lnk) then
    exit;
  try
    Shell := CreateOleObject('WScript.Shell');
    Sc := Shell.CreateShortcut(Lnk);
    Result := Sc.TargetPath;
  except
    Result := '';
  end;
end;

function RegisteredDir(): String;
var
  Key: String;
begin
  Result := '';
  Key := 'Software\Microsoft\Windows\CurrentVersion\Uninstall\{{#AppGuid}}_is1';
  if not RegQueryStringValue(HKCU, Key, 'Inno Setup: App Path', Result) then
    if not RegQueryStringValue(HKLM64, Key, 'Inno Setup: App Path', Result) then
      RegQueryStringValue(HKLM32, Key, 'Inno Setup: App Path', Result);
end;

function FindPrevious(): String;
var
  T: String;
begin
  Result := RegisteredDir();
  if (Result <> '') and FileExists(AddBackslash(Result) + '{#MyAppExe}') then
    exit;
  Result := '';
  { registry entry missing: follow the shortcuts an earlier install created }
  T := ShortcutTarget(ExpandConstant('{userprograms}\{#MyAppName}.lnk'));
  if T = '' then
    T := ShortcutTarget(ExpandConstant('{userdesktop}\{#MyAppName}.lnk'));
  if T = '' then
    T := ShortcutTarget(ExpandConstant('{commonprograms}\{#MyAppName}.lnk'));
  if (T <> '') and FileExists(T) and (CompareText(ExtractFileName(T), '{#MyAppExe}') = 0) then
    Result := ExtractFileDir(T);
end;

function InitializeSetup(): Boolean;
begin
  PrevDir := FindPrevious();
  if PrevDir <> '' then
    Log('Existing installation found: ' + PrevDir + ' -> updating in place')
  else
    Log('No existing installation found -> fresh install');
  Result := True;
end;

function DefaultDir(Param: String): String;
begin
  if PrevDir <> '' then
    Result := PrevDir
  else
    Result := ExpandConstant('{autopf}\{#MyAppName}');
end;

function ShouldSkipPage(PageID: Integer): Boolean;
begin
  { updating: no need to ask where to install }
  Result := (PageID = wpSelectDir) and (PrevDir <> '');
end;

function ShouldRelaunch(): Boolean;
begin
  Result := WizardSilent() and (ExpandConstant('{param:RELAUNCH|0}') = '1');
end;

function IsOurFolder(): Boolean;
begin
  Result := FileExists(ExpandConstant('{app}\{#MyAppExe}'));
end;
