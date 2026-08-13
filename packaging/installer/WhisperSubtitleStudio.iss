#define AppName "Whisper Subtitle Studio"
#define AppVersion "1.0.0"
[Setup]
AppName={#AppName}
AppVersion={#AppVersion}
DefaultDirName={autopf}\Whisper Subtitle Studio
DefaultGroupName=Whisper Subtitle Studio
OutputBaseFilename=WhisperSubtitleStudio-{#AppVersion}-Setup
OutputDir=..\..\output
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
UninstallDisplayIcon={app}\WhisperSubtitleStudio.exe
[Files]
Source: "..\..\output\WhisperSubtitleStudio\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion
[Icons]
Name: "{autoprograms}\Whisper Subtitle Studio"; Filename: "{app}\WhisperSubtitleStudio.exe"
Name: "{autodesktop}\Whisper Subtitle Studio"; Filename: "{app}\WhisperSubtitleStudio.exe"; Tasks: desktopicon
[Tasks]
Name: "desktopicon"; Description: "바탕 화면 바로 가기 만들기"; GroupDescription: "추가 바로 가기:"; Flags: unchecked
