; Installer recipe. Built by tools/build.py, which passes the version and the model's file name and size.
#define App "Resume Details Extractor"
#define Exe "ResumeDetailsExtractor.exe"
#define Data "{localappdata}\ResumeDetailsExtractor"

[Setup]
AppId={{7C0E1B7A-52C5-4E0E-9B7B-6E0B3B7C41D2}
AppName={#App}
AppVersion={#Version}
AppPublisher={#App}
VersionInfoVersion={#Version}
DefaultDirName={autopf}\{#App}
DefaultGroupName={#App}
DisableProgramGroupPage=yes
OutputDir=..\release
OutputBaseFilename=ResumeDetailsExtractor-{#Version}-Setup
SetupIconFile=..\assets\app.ico
UninstallDisplayIcon={app}\{#Exe}
UninstallDisplayName={#App}
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0.17763
; Installing for everyone (administrator) also adds the firewall rule. Installing for one user needs no administrator.
PrivilegesRequired=admin
PrivilegesRequiredOverridesAllowed=dialog commandline
CloseApplications=yes
RestartApplications=no
SetupLogging=no
#ifdef Sign
SignTool=signer
SignedUninstaller=yes
#endif

[Languages]
Name: "en"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; Flags: unchecked

[InstallDelete]
; An update replaces the whole program folder, so no old library is left behind. The user's data is somewhere else and is kept.
Type: filesandordirs; Name: "{app}\_internal"
Type: filesandordirs; Name: "{app}\licences"

[Files]
Source: "..\dist\ResumeDetailsExtractor\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "..\assets\app.ico"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\build\licences\*"; DestDir: "{app}\licences"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "..\USER_GUIDE.md"; DestDir: "{app}"; DestName: "User guide.txt"; Flags: ignoreversion
Source: "{src}\{#Model}"; DestDir: "{app}\models"; Flags: external ignoreversion; ExternalSize: {#ModelSize}; Check: ModelBeside

[Icons]
Name: "{autoprograms}\{#App}"; Filename: "{app}\{#Exe}"
Name: "{autodesktop}\{#App}"; Filename: "{app}\{#Exe}"; Tasks: desktopicon

[Registry]
; No crash reports are made for this program, because they could contain personal details.
Root: HKA; Subkey: "Software\Microsoft\Windows\Windows Error Reporting\ExcludedApplications"; ValueType: dword; ValueName: "{#Exe}"; ValueData: 1; Flags: uninsdeletevalue

[Run]
Filename: "{sys}\netsh.exe"; Parameters: "advfirewall firewall delete rule name=""{#App} (block)"""; Flags: runhidden; Check: IsAdminInstallMode
Filename: "{sys}\netsh.exe"; Parameters: "advfirewall firewall add rule name=""{#App} (block)"" dir=out action=block profile=any program=""{app}\{#Exe}"""; Flags: runhidden; Check: IsAdminInstallMode; StatusMsg: "Blocking internet access for the app..."
Filename: "{sys}\netsh.exe"; Parameters: "advfirewall firewall add rule name=""{#App} (block)"" dir=in action=block profile=any program=""{app}\{#Exe}"""; Flags: runhidden; Check: IsAdminInstallMode
Filename: "{app}\{#Exe}"; Description: "Open {#App}"; Flags: postinstall nowait skipifsilent

[UninstallRun]
Filename: "{sys}\netsh.exe"; Parameters: "advfirewall firewall delete rule name=""{#App} (block)"""; Flags: runhidden; RunOnceId: "fw"; Check: IsAdminInstallMode

[UninstallDelete]
Type: filesandordirs; Name: "{app}\models"
Type: dirifempty; Name: "{app}"

[Code]
function IsProcessorFeaturePresent(Feature: DWORD): BOOL; external 'IsProcessorFeaturePresent@kernel32.dll stdcall';
function DeleteAppContainerProfile(Name: String): Longint; external 'DeleteAppContainerProfile@userenv.dll stdcall uninstallonly delayload';

{ The AI model is optional. Without it the app uses Quick mode, which needs no model and no graphics card. }
function CanRunModel: Boolean;
begin
  Result := IsProcessorFeaturePresent(40); { AVX2, which most processors made since 2015 have }
end;

function ModelFound: Boolean;
begin
  Result := FileExists(ExpandConstant('{src}\{#Model}'));
end;

function ModelBeside: Boolean;
begin
  Result := ModelFound and CanRunModel;
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  Size: Int64;
begin
  Result := '';
  if ModelBeside and FileSize64(ExpandConstant('{src}\{#Model}'), Size) and (Size <> {#ModelSize}) then
    Result := 'The AI model file "{#Model}" beside this installer is not complete. Copy it again, or remove it to install without the AI. Then run the installer again.';
end;

function UpdateReadyMemo(Space, NewLine, MemoUserInfoInfo, MemoDirInfo, MemoTypeInfo, MemoComponentsInfo, MemoGroupInfo, MemoTasksInfo: String): String;
begin
  Result := MemoDirInfo + NewLine + NewLine;
  if MemoTasksInfo <> '' then
    Result := Result + MemoTasksInfo + NewLine + NewLine;
  Result := Result + 'AI model (optional):' + NewLine + Space;
  if ModelBeside then
    Result := Result + 'Will be installed (about 3 GB). It is used on PCs with a graphics card.'
  else if ModelFound then
    Result := Result + 'Skipped: this PC''s processor cannot run it. The app will use Quick mode.'
  else if FileExists(ExpandConstant('{app}\models\{#Model}')) then
    Result := Result + 'Already installed.'
  else
    Result := Result + 'Not included. The app will use Quick mode, which works on any PC.' + NewLine + Space + 'To add it later, put the model file beside this installer and run it again.';
end;

procedure CurUninstallStepChanged(Step: TUninstallStep);
var
  I: Integer;
begin
  if (Step = usUninstall) and DirExists(ExpandConstant('{#Data}')) then
    if SuppressibleMsgBox('Do you also want to delete your data in this app?' + #13#10 + #13#10 +
        'Yes: every batch, edit and setting is deleted for good, together with the key that protects it.' + #13#10 +
        'No: your data stays on this PC, still encrypted, and is there again if you reinstall.' + #13#10 + #13#10 +
        'Your original resumes and saved Excel files are not touched either way.', mbConfirmation, MB_YESNO or MB_DEFBUTTON2, IDNO) = IDYES then begin
      DeleteFile(ExpandConstant('{#Data}\key.bin')); { the key first: without it nothing left over can be read }
      DelTree(ExpandConstant('{#Data}'), True, True, True);
      for I := 0 to 7 do
        DeleteAppContainerProfile('ResumeDetailsExtractor.Helper' + IntToStr(I));
    end;
end;
