; CTML installer. Build with build.ps1.
#define App "CTML"
#define Exe "CTML.exe"
; the app's first name; kept as its identity so installing over it upgrades instead of duplicating
#define Id "iDevice Screen Extender"

[Setup]
AppId={#Id}
AppName={#App}
AppVersion=0.1
DefaultDirName={autopf}\{#App}
DisableProgramGroupPage=yes
DisableDirPage=auto
PrivilegesRequired=admin
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
; a 32-bit setup would start 32-bit PowerShell, which has no pnputil, so the driver step fails
SetupArchitecture=x64
AppMutex=Local\iDeviceScreenExtender
OutputDir=dist
OutputBaseFilename=CTML-Setup
SetupIconFile=app.ico
UninstallDisplayIcon={app}\{#Exe}
Compression=lzma2/ultra64
SolidCompression=yes
WizardStyle=modern

[Tasks]
Name: autostart; Description: "Start automatically when Windows starts"
Name: desktopicon; Description: "Create a Desktop shortcut"

[Files]
Source: "build\app\CTML\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion
Source: "drivers\install-vdd.ps1"; DestDir: "{app}\drivers"; Flags: ignoreversion
Source: "drivers\uninstall-vdd.ps1"; DestDir: "{app}\drivers"; Flags: ignoreversion
Source: "drivers\vdd_settings.xml"; DestDir: "{app}\drivers"; Flags: ignoreversion
Source: "drivers\vdd-26.12.3\extracted\*"; DestDir: "{app}\drivers\vdd-26.12.3\extracted"; Flags: ignoreversion

; kept so Repair/Uninstall works after the downloaded installer is gone
Source: "{srcexe}"; DestDir: "{app}"; DestName: "Setup.exe"; Flags: external ignoreversion; Check: NotRunningInstalledCopy

; left over from the old name
[InstallDelete]
Type: files; Name: "{app}\iDeviceScreenExtender.exe"
Type: files; Name: "{autoprograms}\{#Id}.lnk"
Type: files; Name: "{autoprograms}\Repair or uninstall {#Id}.lnk"
Type: files; Name: "{autodesktop}\{#Id}.lnk"
Type: files; Name: "{commonstartup}\{#Id}.lnk"

[UninstallDelete]
Type: files; Name: "{app}\driver-install.log"

[Icons]
Name: "{autoprograms}\Repair or uninstall {#App}"; Filename: "{app}\Setup.exe"
Name: "{autoprograms}\{#App}"; Filename: "{app}\{#Exe}"
Name: "{autodesktop}\{#App}"; Filename: "{app}\{#Exe}"; Tasks: desktopicon
Name: "{commonstartup}\{#App}"; Filename: "{app}\{#Exe}"; Tasks: autostart

[Run]
Filename: "{app}\{#Exe}"; Description: "Start {#App} now"; Flags: postinstall nowait skipifsilent runasoriginaluser

[UninstallRun]
Filename: "{sys}\WindowsPowerShell\v1.0\powershell.exe"; Parameters: "-NoProfile -ExecutionPolicy Bypass -File ""{app}\drivers\uninstall-vdd.ps1"""; Flags: 64bit runhidden waituntilterminated; RunOnceId: "driver"

[Code]
const
  UninstallKey = 'SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\{#Id}_is1';

function NotRunningInstalledCopy: Boolean;
begin
  Result := CompareText(ExpandConstant('{srcexe}'), ExpandConstant('{app}\Setup.exe')) <> 0;
end;

function InitializeSetup: Boolean;
var
  Uninstaller: String;
  Choice, Code: Integer;
begin
  Result := True;
  if not RegQueryStringValue(HKLM, UninstallKey, 'UninstallString', Uninstaller) then exit;
  Choice := SuppressibleTaskDialogMsgBox('{#App} is already installed.',
    'Repair puts the app and its display driver back in order.', mbConfirmation,
    MB_YESNOCANCEL, ['Repair', 'Uninstall'], 0, IDYES);
  Result := Choice = IDYES;
  { no wait: this exe must have closed before the uninstaller can delete it }
  if Choice = IDNO then
    Exec(RemoveQuotes(Uninstaller), '', '', SW_SHOWNORMAL, ewNoWait, Code);
end;

function PowerShell(Args: String): Integer;
begin
  if not Exec(ExpandConstant('{cmd}'), '/c powershell.exe -NoProfile -ExecutionPolicy Bypass ' + Args,
              '', SW_HIDE, ewWaitUntilTerminated, Result) then
    Result := -1;
end;

procedure CurStepChanged(CurStep: TSetupStep);
var
  Log: String;
  Code: Integer;
begin
  if CurStep <> ssPostInstall then exit;

  { Inno marks apps as not modifiable; give Settings > Apps a Modify button that opens Repair }
  RegWriteStringValue(HKLM, UninstallKey, 'ModifyPath', '"' + ExpandConstant('{app}\Setup.exe') + '"');
  RegWriteDWordValue(HKLM, UninstallKey, 'NoModify', 0);

  WizardForm.StatusLabel.Caption := 'Installing the virtual display driver...';
  Log := ExpandConstant('{app}\driver-install.log');
  if PowerShell('-File "' + ExpandConstant('{app}\drivers\install-vdd.ps1') + '" > "' + Log + '" 2>&1') <> 0 then
    SuppressibleMsgBox('The display driver could not be installed, so the extra screen will not work.'
      + #13#10#13#10 + 'Please send this file to whoever gave you the installer:' + #13#10 + Log,
      mbError, MB_OK, IDOK);

  { Apple's device service listens on 27015; without it the phone is invisible to Windows. }
  if PowerShell('-Command "try { (New-Object Net.Sockets.TcpClient).Connect(''127.0.0.1'', 27015) } catch { exit 1 }"') <> 0 then
    if SuppressibleMsgBox('One more free program is needed so Windows can see your iPhone or iPad: Apple Devices.'
      + #13#10#13#10 + 'Open its page in the Microsoft Store now? (If you already have iTunes or Apple Devices, choose No.)',
      mbConfirmation, MB_YESNO, IDNO) = IDYES then
      ShellExec('open', 'ms-windows-store://pdp/?productid=9NP83LWLPZ9K', '', '', SW_SHOWNORMAL, ewNoWait, Code);
end;
