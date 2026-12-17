"""The few things that differ between macOS and Windows, in one place.

Everything else in Jarvis (wake word, mic, Kokoro voice, Claude Code, Ollama, the HUD page) is the same
on both. Callers use these helpers instead of `open`, `afplay`, `say`, `screencapture` or `pkill`.
"""
from __future__ import annotations

import datetime as _dt
import os
import shutil
import subprocess
import sys
from pathlib import Path

IS_MAC = sys.platform == "darwin"
IS_WIN = sys.platform == "win32"
DEVICE = "PC" if IS_WIN else "Mac"          # used in spoken lines: "everything stays on this PC"
HERE = Path(__file__).resolve().parent
MIC_SETTINGS = ("change it in Settings > System > Sound > Input" if IS_WIN
                else "change it in System Settings > Sound > Input")
VENV_PY = HERE / ".venv" / ("Scripts/python.exe" if IS_WIN else "bin/python")
NO_WINDOW = 0x08000000 if IS_WIN else 0     # CREATE_NO_WINDOW: no console flashing up on Windows


def ftime(d: _dt.datetime | _dt.date | _dt.time, fmt: str) -> str:
    """strftime that understands %-I / %-d (no leading zero) on Windows too (there it's %#I)."""
    return d.strftime(fmt.replace("%-", "%#") if IS_WIN else fmt)


def now_str(fmt: str) -> str:
    return ftime(_dt.datetime.now(), fmt)


def posix(p: Path | str) -> str:
    """A path as Claude's Bash tool wants it: forward slashes (Git Bash on Windows eats backslashes)."""
    return Path(p).as_posix() if IS_WIN else str(p)


# ---------------------------------------------------------------- sounds
_MAC_SOUNDS = {"listen": "Tink", "followup": "Pop", "working": "Bottle", "done": "Glass", "error": "Basso"}
_WIN_SOUNDS = {"listen": "Speech On.wav", "followup": "Windows Notify Calendar.wav",
               "working": "Windows Navigation Start.wav", "done": "Windows Notify System Generic.wav",
               "error": "Windows Critical Stop.wav"}
_WIN_ALIAS = {"listen": "SystemAsterisk", "followup": "SystemAsterisk", "working": "SystemDefault",
              "done": "SystemAsterisk", "error": "SystemHand"}


def chime(kind: str) -> None:
    """Short system sound; never blocks."""
    if IS_MAC:
        subprocess.Popen(["afplay", f"/System/Library/Sounds/{_MAC_SOUNDS[kind]}.aiff"])
        return
    if IS_WIN:
        import winsound
        wav = Path(os.environ.get("WINDIR", r"C:\Windows")) / "Media" / _WIN_SOUNDS[kind]
        try:
            if wav.exists():
                winsound.PlaySound(str(wav), winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT)
            else:
                winsound.PlaySound(_WIN_ALIAS[kind], winsound.SND_ALIAS | winsound.SND_ASYNC)
        except RuntimeError:
            pass


# ---------------------------------------------------------------- opening things
def open_target(target: str) -> bool:
    """A website, file, folder or (Windows) app name, in its default app."""
    target = str(Path(target).expanduser()) if target.startswith("~") else target
    if IS_MAC:
        return subprocess.run(["open", target]).returncode == 0
    try:
        os.startfile(target)            # noqa: S606 - URLs, files, folders, registered app names
        return True
    except OSError:
        r = subprocess.run(["cmd", "/c", "start", "", target], creationflags=NO_WINDOW)
        return r.returncode == 0


def open_terminal(cwd: Path) -> None:
    if IS_MAC:
        subprocess.run(["open", "-a", "Terminal", str(cwd)])
    elif shutil.which("wt"):
        subprocess.Popen(["wt", "-d", str(cwd)])
    else:
        subprocess.Popen(["cmd", "/c", "start", "powershell", "-NoExit"], cwd=str(cwd), creationflags=NO_WINDOW)


def open_log(path: Path) -> None:
    if IS_MAC:
        subprocess.run(["open", "-a", "Console", str(path)])
    else:
        open_target(str(path))          # Notepad, or whatever opens .log files


def launch(cmd: list[str]) -> None:
    """Dashboard launch buttons (personal.py LAUNCHERS). No console window on Windows."""
    subprocess.Popen(cmd, creationflags=NO_WINDOW)


# ---------------------------------------------------------------- screen, notifications, voice fallback
def screenshot(path: Path) -> bool:
    """Silent screenshot of the main display."""
    if IS_MAC:
        r = subprocess.run(["screencapture", "-x", "-m", "-t", "png", str(path)], capture_output=True)
        return r.returncode == 0 and path.exists()
    try:
        import mss
        with mss.mss() as s:
            s.shot(mon=1, output=str(path))
        return path.exists()
    except Exception:  # noqa: BLE001
        return False


def notify(msg: str, title: str = "Jarvis") -> None:
    """A banner. macOS only for now; on Windows the reminder is spoken (tray balloons come with the tray icon)."""
    if IS_MAC:
        msg = msg.replace('"', "'").replace("\\", "")
        subprocess.Popen(["osascript", "-e", f'display notification "{msg}" with title "{title}"'])


_WIN_SAY = ("Add-Type -AssemblyName System.Speech; $s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
            "$s.Rate = 1; $s.Speak([Console]::In.ReadToEnd())")


def say_fallback(text: str, voice: str, rate: int) -> None:
    """The built-in system voice, used when Kokoro isn't available. Blocks until done."""
    if IS_MAC:
        subprocess.run(["say", "-v", voice, "-r", str(rate), text])
    elif IS_WIN:
        subprocess.run(["powershell", "-NoProfile", "-Command", _WIN_SAY], input=text, text=True,
                       encoding="utf-8", creationflags=NO_WINDOW)


# ---------------------------------------------------------------- processes
def kill_script(name: str) -> None:
    """Stop other copies of one of our scripts (e.g. "hud.py"), never this process."""
    if IS_MAC:
        subprocess.run(["pkill", "-f", name])
        return
    import psutil
    me = psutil.Process()
    # a venv python.exe on Windows is a launcher that runs the real Python as its child: skip our parents too
    mine = {me.pid, *(p.pid for p in me.parents())}
    for p in psutil.process_iter(["pid", "cmdline"]):
        try:
            if p.info["pid"] not in mine and any(name in a for a in (p.info["cmdline"] or [])):
                p.kill()
        except (psutil.Error, OSError):
            pass


def claude_bin() -> str:
    """Full path to the Claude Code CLI. Windows needs it: claude.cmd (npm) isn't found by name alone."""
    return shutil.which("claude") or "claude"


def ollama_start() -> bool:
    """Start Ollama in the background (no window, no focus). False = it isn't installed."""
    if IS_MAC and Path("/Applications/Ollama.app").exists():
        subprocess.Popen(["open", "-g", "/Applications/Ollama.app"])  # -g: don't steal focus
        return True
    app = Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Ollama" / "ollama app.exe"
    if app.exists():
        subprocess.Popen([str(app)], creationflags=NO_WINDOW)
    elif shutil.which("ollama"):
        subprocess.Popen(["ollama", "serve"], creationflags=NO_WINDOW,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    else:
        return False
    return True


# ---------------------------------------------------------------- Windows: the tray keeps Jarvis running
PYW = HERE / ".venv" / "Scripts" / "pythonw.exe"     # windowless Python (Windows)


def play_wav(path: Path) -> None:
    """Play a sound file and wait until it ends (voice training)."""
    if IS_MAC:
        subprocess.run(["afplay", str(path)], check=True)   # follows the current output device
    else:
        import winsound
        winsound.PlaySound(str(path), winsound.SND_FILENAME)


def stop_all() -> None:
    """Windows: stop the tray icon, Jarvis and its HUD (the tray first, so it doesn't restart Jarvis)."""
    for name in ("tray_win.py", "jarvis.py", "hud_win.py"):
        kill_script(name)


def start_tray() -> None:
    """Windows: start the tray icon, which starts Jarvis and keeps it running."""
    py = str(PYW if PYW.exists() else sys.executable)
    subprocess.Popen([py, "-X", "utf8", str(HERE / "tray_win.py")], cwd=str(HERE),
                     creationflags=0x00000008 | 0x00000200,   # DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, close_fds=True)


def stop_jarvis() -> None:
    """Pause Jarvis (voice training needs the mic to itself)."""
    if IS_MAC:
        subprocess.run([str(HERE / "stop.sh")], capture_output=True)
    else:
        stop_all()


def start_jarvis() -> None:
    if IS_MAC:
        subprocess.run([str(HERE / "restart.sh")], capture_output=True)
    else:
        stop_all()
        start_tray()
