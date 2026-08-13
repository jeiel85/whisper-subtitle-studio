param(
    [string]$SourceDirectory = "output\WhisperSubtitleStudio",
    [string]$ScriptPath = "packaging\installer\WhisperSubtitleStudio.iss"
)

$ErrorActionPreference = "Stop"
if (!(Test-Path -LiteralPath $SourceDirectory)) { throw "Build output not found: $SourceDirectory" }
if (!(Test-Path -LiteralPath $ScriptPath)) { throw "Installer script not found: $ScriptPath" }

$compiler = Get-Command ISCC.exe -ErrorAction SilentlyContinue
if (!$compiler) {
    $candidate = "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe"
    if (Test-Path -LiteralPath $candidate) { $compiler = Get-Item -LiteralPath $candidate }
}
if (!$compiler) {
    $candidate = "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe"
    if (Test-Path -LiteralPath $candidate) { $compiler = Get-Item -LiteralPath $candidate }
}
if (!$compiler) { throw "Inno Setup 6 is required to create the installer (ISCC.exe was not found)." }

$compilerPath = if ($compiler -is [System.Management.Automation.CommandInfo]) { $compiler.Source } else { $compiler.FullName }
& $compilerPath (Resolve-Path $ScriptPath)
if ($LASTEXITCODE -ne 0) { throw "Inno Setup compilation failed with exit code $LASTEXITCODE" }
