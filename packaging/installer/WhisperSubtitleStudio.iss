#define AppName "Whisper Subtitle Studio"
#define AppVersion "0.1.0"
[Setup]
AppName={#AppName}
AppVersion={#AppVersion}
DefaultDirName={autopf}\Whisper Subtitle Studio
OutputBaseFilename=WhisperSubtitleStudio-{#AppVersion}-Setup
Compression=lzma2
SolidCompression=yes
[Files]
Source: "..\..\output\WhisperSubtitleStudio\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion
[Icons]
Name: "{autoprograms}\Whisper Subtitle Studio"; Filename: "{app}\WhisperSubtitleStudio.exe"
