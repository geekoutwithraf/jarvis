# Jarvis installer for Windows 10/11.  Usage (PowerShell, in the jarvis folder):
#   powershell -ExecutionPolicy Bypass -File .\install.ps1
#   add -NoAutostart to skip starting Jarvis now and at every login
# Safe to run again: it only adds what's missing.
param([switch]$NoAutostart)
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
function Step($m) { Write-Host "==> $m" -ForegroundColor Cyan }

# 1. checks
$py = $null
if (Get-Command py -ErrorAction SilentlyContinue) {
    & py -3.13 -c "import sys" 2>$null
    if ($LASTEXITCODE -eq 0) { $py = @("py", "-3.13") }
}
if (-not $py -and (Get-Command python -ErrorAction SilentlyContinue)) {
    $v = & python -c "import sys; print(f'{sys.version_info[0]}.{sys.version_info[1]}')"
    if ($v -eq "3.13") { $py = @("python") }
}
if (-not $py) {
    Write-Host "Python 3.13 not found. Install it with:  winget install Python.Python.3.13   (then open a new PowerShell)"
    exit 1
}
if (-not (Get-Command claude -ErrorAction SilentlyContinue)) {
    Write-Host "Note: the Claude Code CLI ('claude') isn't on your PATH yet. Install it from https://claude.com/claude-code and sign in; Jarvis sends real work to it."
}
$ollama = Get-Command ollama -ErrorAction SilentlyContinue
if (-not $ollama) {
    Write-Host "Note: Ollama isn't installed. It's optional (free local answers for simple questions): https://ollama.com"
}

# 2. Python packages
if (-not (Test-Path .venv)) {
    Step "Creating .venv"
    if ($py.Count -gt 1) { & $py[0] $py[1] -m venv .venv } else { & $py[0] -m venv .venv }
}
$vpy = ".\.venv\Scripts\python.exe"
Step "Installing Python packages (a few minutes the first time)"
& $vpy -m pip install -q --upgrade pip
& $vpy -m pip install -q -r requirements.txt
if ($LASTEXITCODE -ne 0) { Write-Host "pip install failed"; exit 1 }

# 3. your settings
if (-not (Test-Path personal.py)) {
    Copy-Item personal_example.py personal.py
    Step "Created personal.py: open it and put in your name, city and projects"
}
if (-not (Test-Path profile.md)) { Copy-Item profile_example.md profile.md }
New-Item -ItemType Directory -Force logs, models | Out-Null

# 4. models (downloaded once)
Step "Wake word model (hey_jarvis)"
& $vpy -c "import openwakeword.utils as u; u.download_models(['hey_jarvis'])" | Out-Null
foreach ($f in @("kokoro-v1.0.onnx", "voices-v1.0.bin")) {
    if (-not (Test-Path "models\$f")) {
        Step "Downloading voice model $f"
        $ProgressPreference = "SilentlyContinue"
        Invoke-WebRequest -Uri "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/$f" -OutFile "models\$f"
    }
}
Step "Speech-to-text models (Whisper)"
& $vpy -X utf8 -c "import stt, numpy as np, config as C; [stt.transcribe(np.zeros(16000, dtype=np.float32), m) for m in {C.WHISPER_MODEL, C.FAST_STT_MODEL, C.WAKE_CHECK_MODEL}]"
if ($ollama) { Step "Local model (gemma4:e4b)"; & ollama pull gemma4:e4b }

# 5. start at login: a shortcut in the Startup folder runs the tray icon, which runs Jarvis
if (-not $NoAutostart) {
    $startup = [Environment]::GetFolderPath("Startup")
    $lnk = (New-Object -ComObject WScript.Shell).CreateShortcut("$startup\Jarvis.lnk")
    $lnk.TargetPath = (Resolve-Path ".venv\Scripts\pythonw.exe").Path
    $lnk.Arguments = "-X utf8 `"$PSScriptRoot\tray_win.py`""
    $lnk.WorkingDirectory = $PSScriptRoot
    $lnk.Description = "Jarvis voice assistant"
    $lnk.Save()
    & $vpy -X utf8 -c "import plat; plat.start_jarvis()"
    Step "Jarvis starts now and at every login (tray icon: the ring by the clock)"
}

Write-Host ""
if ($NoAutostart) {
    Write-Host "Done. Start Jarvis with:  .\run.bat   (allow the microphone if Windows asks)"
} else {
    Write-Host "Done. Allow the microphone if Windows asks, then say 'Hey Jarvis'."
    Write-Host "Stop: stop.bat or the tray icon. Restart: restart.bat. Watch it live: stop.bat, then run.bat"
}
Write-Host "Make it wake for your voice only (about 5 minutes): .\train_voice.bat"
