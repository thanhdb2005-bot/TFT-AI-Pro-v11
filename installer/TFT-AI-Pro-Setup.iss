; Inno Setup 6 Script — Tao bo cai dat Windows chuan (Next -> Next -> Finish)
; Truoc khi bien dich file .iss nay, hay chay 8-Dong-goi-EXE.bat de tao dist\TFT-AI-Pro-v11-Full.exe

#define MyAppName "TFT-AI-Pro v11 (Vanguard-Safe)"
#define MyAppVersion "11.0.0"
#define MyAppPublisher "TFT-AI-Pro"
#define MyAppExeName "TFT-AI-Pro-v11-Full.exe"

[Setup]
AppId={{8D6B2A1E-5B74-4F91-9A3C-7E12C4B0911F}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
DefaultDirName={localappdata}\Programs\TFT-AI-Pro
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
OutputDir=..\dist
OutputBaseFilename=TFT-AI-Pro-v11-Setup
Compression=lzma2/ultra64
SolidCompression=yes
WizardStyle=modern
PrivilegesRequired=lowest

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "Tao bieu tuong ngoai man hinh Desktop"; GroupDescription: "Tuy chon:"; Flags: unchecked

[Files]
Source: "..\dist\{#MyAppExeName}"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"
Name: "{group}\TFT-AI-Pro (Mui ten HUD + Giong noi)"; Filename: "{app}\{#MyAppExeName}"; Parameters: "--platform windows --mode advisor --profile vanguard_safe_pro --dry-run"
Name: "{group}\Can chinh toa do (10 diem)"; Filename: "{app}\{#MyAppExeName}"; Parameters: "--calibrate"
Name: "{group}\Dan API Key tu Clipboard"; Filename: "{app}\{#MyAppExeName}"; Parameters: "--paste-key"
Name: "{group}\Go cai dat TFT-AI-Pro"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "Mo {#MyAppName} ngay bay gio"; Flags: nowait postinstall skipifsilent
