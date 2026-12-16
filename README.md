# Jarvis

**A voice assistant for your Mac or Windows PC that hands real work to Claude Code.**
Say "Hey Jarvis", ask for something, and it does it: checks your pull requests, fixes code, reads your email,
opens apps, briefs you in the morning. Then it tells you what it did, out loud, in a calm British voice.

Everything that listens and speaks runs on your computer. Only the actual work goes to Claude Code (your own plan).

**On a Mac:**

![Jarvis on a Mac answering by voice: the weekend weather, then a reminder](docs/demo.gif)

**On Windows:**

![Jarvis dashboard on Windows 11, with the circuit background](docs/windows.png)

**[Read the full guide](GUIDE.md)**: every command, how to train Jarvis to know you, and how to connect your business.

```
"Hey Jarvis"  ->  wake word (openWakeWord, local)  ->  you talk  ->  Whisper (local speech to text)
              ->  Claude Code in your project  or  a small local model for simple questions
              ->  spoken answer (Kokoro voice, local)  +  a hologram HUD on screen
```

## What it can do

| Say | What happens |
|---|---|
| "Hey Jarvis, in the website, how many pull requests are open?" | switches project, asks Claude Code |
| "Hey Jarvis, now fix the header too" | keeps going in the same conversation |
| "Hey Jarvis, merge pull request 12" | does the checks, then asks you "Merge PR twelve into main? Say yes or no." |
| "Hey Jarvis, what's the capital of Peru?" | answered by the local model: free, about a second, never leaves your computer |
| "Hey Jarvis, brief me" | calendar, important email, yesterday's sales and site visits (optional), open pull requests, then your top three actions for today |
| "Hey Jarvis, what's my top three?" | the ranked list. Anything you ignore for 3 days goes first until you do it or kill it |
| "Hey Jarvis, done with number two" / "kill number three" | crosses it off, or drops it for good |
| "Hey Jarvis, debrief me" | what got done today across your projects, and what's on tomorrow |
| "Hey Jarvis, look at this" | takes a screenshot and answers about what's on your screen |
| "Hey Jarvis, remind me at 3 to call the dentist" | spoken reminder; "every weekday at 9 ..." repeats |
| "Hey Jarvis, remember that my sister's name is Maria" | saved to your profile, used from then on |
| "Hey Jarvis, private mode on" | everything stays on your computer until you turn it off |
| "Hey Jarvis, think hard ..." | that one question goes to Claude's biggest model |
| "Hey Jarvis, stop" | cancels whatever it's doing |

### Safe by design
Claude Code can read, edit, build and commit on its own. Anything risky (push, merge, deploy, sending email
or texts, posting) is blocked until **you say yes out loud** to that exact action. Some things are never done
by voice, even with a yes: deleting files, force pushes, git reset, database migrations, `sudo`.
The lists are in `config.py` (`ALLOWED_TOOLS`, `DISALLOWED_TOOLS`, `NEVER_BY_VOICE`).
It never guesses a number: if a check fails, it says that part is unavailable.

## What you need

- **Mac**: Apple Silicon (M1 or newer). Python 3.13: `brew install python@3.13`
- **Windows**: Windows 10 or 11, a microphone and speakers. Python 3.13: `winget install Python.Python.3.13`.
  An Nvidia graphics card makes speech to text more accurate (it needs NVIDIA's CUDA 12 and cuDNN 9);
  without one Jarvis uses a smaller model on the processor.
- [Claude Code](https://claude.com/claude-code), signed in. Jarvis uses your plan; each request it sends to
  Claude costs roughly what a short Claude Code message does. The HUD shows a 5-hour spend meter.
- Optional: [Ollama](https://ollama.com) for free local answers to simple questions.
- About 2 GB of disk for the models (more with Ollama).

## Install

**Easiest:** [download jarvis.zip](https://github.com/geekoutwithraf/jarvis/releases/latest/download/jarvis.zip), unzip it, open Terminal (Mac) or PowerShell (Windows)
in the `jarvis` folder, and run the install line for your system below (skip the `git clone` and `cd` lines).
If you use git, clone it instead:

**Mac** (Terminal):

```bash
git clone https://github.com/geekoutwithraf/jarvis.git
cd jarvis
./install.sh
```

Allow the macOS permissions it asks for (Microphone is the one it can't work without).

**Windows** (PowerShell). No git? Use [jarvis.zip](https://github.com/geekoutwithraf/jarvis/releases/latest/download/jarvis.zip) from above instead.

```powershell
git clone https://github.com/geekoutwithraf/jarvis.git
cd jarvis
powershell -ExecutionPolicy Bypass -File .\install.ps1
```

If Windows asks, allow Python to use the microphone (Settings > Privacy & security > Microphone).

Both installers create a Python environment, download the wake word and voice models, pull the local model
if Ollama is installed, and set Jarvis to start at login (skip that with `./install.sh --no-autostart`
or `install.ps1 -NoAutostart`). Then say **"Hey Jarvis"**.

Then spend 5 minutes on **voice match** so it wakes for your voice only: `./train_voice.sh` on a Mac,
double-click `train_voice.bat` on Windows.

### Mac and Windows: what differs

| | Mac | Windows |
|---|---|---|
| Speech to text | mlx-whisper (Apple GPU) | faster-whisper (Nvidia GPU, or the processor) |
| Icon | menu bar | system tray (bottom right, by the clock) |
| Calendar in the briefing | yes (Calendar app) | not yet |
| Texting, operating other apps by menu | yes | not yet |
| Live animated wallpaper | yes | no |
| Full-screen Jarvis on an iPad | yes | not tested |
| Everything else (Claude Code, local model, voice, HUD, reminders, "look at this", voice match) | yes | yes |

## Make it yours

Two files hold everything personal. Both stay on your computer (they're in `.gitignore`):

- **`personal.py`**: your name, how Jarvis addresses you, names it mispronounces, your projects and their
  spoken nicknames, your GitHub accounts for the briefing, your city for the weather, the dashboard's launch
  buttons. Start from the comments in `personal_example.py`.
- **`profile.md`**: who you are, your people, your accounts and house rules, in plain words. Both brains read
  it. "Hey Jarvis, remember that ..." adds to it.

Behaviour settings (voice, wake sensitivity, models, the HUD look) are in `config.py`.

The [guide](GUIDE.md#training-jarvis-to-know-you) walks through training it step by step: names it mishears,
wake word sensitivity for your room, house rules, and correcting it out loud.

## Desktop backgrounds

`wallpapers/` has hologram HUD backgrounds in three colours (cyan, gold, red), sized for a MacBook, a portrait
screen and an ultrawide:

- `wallpapers/single/`: one picture per screen.
- `wallpapers/span/`: one design across three screens (`preview_*.png` shows the whole span).
- `wallpapers/dashboard/`: the Jarvis dashboard as a background (sample weather and stats).

Use them as normal desktop pictures, or on a Mac `./wallpapers/set_wallpapers.sh mark-gold`.
To render the dashboard with your own launchers and city: `python3.13 wallpapers/dashboard_wallpaper.py --set`
(needs Jarvis running and `pip install playwright`). `LIVE_WALLPAPER = True` in `config.py` animates it (Mac only).

## On an iPad

Open Jarvis full screen on an iPad on the same Wi-Fi and talk to it hands-free: "Hey Jarvis". The Mac does the
thinking; the iPad is the face, the ears and the voice. **See-through** puts the dashboard over the iPad's back camera.
[Set it up in three steps](GUIDE.md#on-your-ipad-full-screen). Already have Jarvis? Run `git pull`, then `./restart.sh`.
Tested on an iPad Pro (M5).

## Everyday use

- Mac menu bar icon: `◎` idle, `◉` busy, `P` private mode, `◌` not running. Show/hide the HUD, restart, stop.
- Windows tray icon: a ring by the clock. Cyan idle, white busy, amber private mode, gray stopped.
  Right-click it for the HUD, private mode, today's log, restart and stop. It also restarts Jarvis if it crashes.
- After changing settings: `./restart.sh` (Mac) or `restart.bat` (Windows). To stop until next login:
  `./stop.sh` or `stop.bat`.
- Watch it live: `./stop.sh && ./run.sh` (Mac), or `stop.bat` then `run.bat` (Windows).
  Logs: `logs/YYYY-MM-DD.log` (conversation), `logs/console.log` (errors).
- Wakes by accident? Run voice training (`./train_voice.sh` or `train_voice.bat`). Misses you? Lower
  `WAKE_THRESHOLD` (or `VOICE_MATCH_THRESHOLD`) in `config.py`.

## Built with

[openWakeWord](https://github.com/dscripka/openWakeWord) · [mlx-whisper](https://github.com/ml-explore/mlx-examples) ·
[faster-whisper](https://github.com/SYSTRAN/faster-whisper) ·
[Kokoro](https://github.com/thewh1teagle/kokoro-onnx) · [Ollama](https://ollama.com) + Gemma ·
[Claude Code](https://claude.com/claude-code) · [pywebview](https://pywebview.flowrl.com) · [rumps](https://github.com/jaredks/rumps) ·
[pystray](https://github.com/moses-palmer/pystray)

A fan project. Not affiliated with Marvel, Anthropic, Apple, Microsoft or Google.

## License

MIT. See [LICENSE](LICENSE).
