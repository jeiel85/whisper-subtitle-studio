param(
    [string]$ApplicationDirectory = "output\WhisperSubtitleStudio",
    [Parameter(Mandatory)]
    [string]$MediaFile,
    [switch]$Transcribe,
    [switch]$LocalTranslation
)

$ErrorActionPreference = "Stop"
$appDirectory = (Resolve-Path -LiteralPath $ApplicationDirectory).Path
$exe = Join-Path $appDirectory "WhisperSubtitleStudio.exe"
if (!(Test-Path -LiteralPath $exe)) { throw "Packaged executable not found: $exe" }
$media = (Resolve-Path -LiteralPath $MediaFile).Path
$profile = Join-Path ([IO.Path]::GetTempPath()) ("wss-clean-profile-" + [guid]::NewGuid())
New-Item -ItemType Directory -Path $profile | Out-Null

function Start-IsolatedProcess([string]$Arguments) {
    $info = [Diagnostics.ProcessStartInfo]::new()
    $info.FileName = $exe
    $info.Arguments = $Arguments
    $info.UseShellExecute = $false
    $info.Environment["LOCALAPPDATA"] = $profile
    return [Diagnostics.Process]::Start($info)
}

function Wait-IsolatedProcess([Diagnostics.Process]$Process, [string]$Name, [int]$TimeoutSeconds = 180) {
    $limit = [DateTime]::UtcNow.AddSeconds($TimeoutSeconds)
    while (!$Process.HasExited -and [DateTime]::UtcNow -lt $limit) {
        Start-Sleep -Milliseconds 250
        $Process.Refresh()
    }
    if (!$Process.HasExited) {
        Stop-Process -Id $Process.Id -Force
        throw "$Name timed out after $TimeoutSeconds seconds."
    }
    if ($Process.ExitCode -ne 0) { throw "$Name failed with exit code $($Process.ExitCode)." }
}

try {
    $gui = Start-IsolatedProcess ""
    $limit = [DateTime]::UtcNow.AddSeconds(20)
    while ($gui.MainWindowHandle -eq 0 -and !$gui.HasExited -and [DateTime]::UtcNow -lt $limit) {
        Start-Sleep -Milliseconds 200
        $gui.Refresh()
    }
    if ($gui.HasExited -or $gui.MainWindowHandle -eq 0 -or !$gui.Responding) {
        throw "Packaged GUI did not open a responsive main window in an isolated profile."
    }
    Stop-Process -Id $gui.Id -Force
    $gui.WaitForExit()

    $probe = Start-IsolatedProcess ('probe "' + $media + '"')
    Wait-IsolatedProcess $probe "Packaged probe"
    if (!(Get-ChildItem -LiteralPath $profile -Recurse -Filter ffprobe.exe -ErrorAction SilentlyContinue)) {
        throw "Managed FFmpeg was not installed into the isolated profile."
    }

    if ($Transcribe) {
        $out = Join-Path $profile "transcribe-output"
        $job = Start-IsolatedProcess ('transcribe "' + $media + '" --model tiny --language en --device cpu --output-dir "' + $out + '"')
        Wait-IsolatedProcess $job "Packaged transcription" 300
        if (!(Get-ChildItem -LiteralPath $out -Filter "*.en.srt" -ErrorAction SilentlyContinue)) {
            throw "Packaged transcription did not produce a source-language SRT."
        }
    }
    if ($LocalTranslation) {
        $translation = Start-IsolatedProcess "prepare --local-translation"
        Wait-IsolatedProcess $translation "Packaged local translation runtime" 600
    }
    Write-Host "Clean-profile packaged application verification passed."
}
finally {
    if (Test-Path -LiteralPath $profile) { Remove-Item -LiteralPath $profile -Recurse -Force }
}
