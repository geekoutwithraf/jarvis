# Jarvis

**A voice assistant for your Mac that hands real work to Claude Code.**
Say "Hey Jarvis", ask for something, and it does it: checks your pull requests, fixes code, reads your email,
opens apps, briefs you in the morning. Then it tells you what it did, out loud, in a calm British voice.

Everything that listens and speaks runs on your Mac. Only the actual work goes to Claude Code (your own plan).

![Jarvis answering by voice: weekend weather, a reminder, the time](docs/demo.gif)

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
| "Hey Jarvis, what's the capital of Peru?" | answered by the local model: free, about a second, never leaves your Mac |
| "Hey Jarvis, brief me" | calendar, important email, yesterday's sales and site visits (optional), open pull requests, then your top three actions for today |
| "Hey Jarvis, what's my top three?" | the ranked list. Anything you ignore for 3 days goes first until you do it or kill it |
| "Hey Jarvis, done with number two" / "kill number three" | crosses it off, or drops it for good |
| "Hey Jarvis, debrief me" | what got done today across your projects, and what's on tomorrow |
| "Hey Jarvis, look at this" | takes a screenshot and answers about what's on your screen |
| "Hey Jarvis, remind me at 3 to call the dentist" | spoken reminder; "every weekday at 9 ..." repeats |
| "Hey Jarvis, remember that my sister's name is Maria" | saved to your profile, used from then on |
| "Hey Jarvis, private mode on" | everything stays on the Mac until you turn it off |
| "Hey Jarvis, think hard ..." | that one question goes to Claude's biggest model |
| "Hey Jarvis, stop" | cancels whatever it's doing |

### Safe by design
Claude Code can read, edit, build and commit on its own. Anything risky (push, merge, deploy, sending email
or texts, posting) is blocked until **you say yes out loud** to that exact action. Some things are never done
by voice, even with a yes: deleting files, force pushes, git reset, database migrations, `sudo`.
The lists are in `config.py` (`ALLOWED_TOOLS`, `DISALLOWED_TOOLS`, `NEVER_BY_VOICE`).
It never guesses a number: if a check fails, it says that part is unavailable.

## What you need

- A Mac with Apple Silicon (M1 or newer). **Mac only for now.**
- Python 3.13: `brew install python@3.13`
- [Claude Code](https://claude.com/claude-code), signed in. Jarvis uses your plan; each request it sends to
  Claude costs roughly what a short Claude Code message does. The HUD shows a 5-hour spend meter.
- Optional: [Ollama](https://ollama.com) for free local answers to simple questions.
- About 2 GB of disk for the models (more with Ollama).

## Install

```bash
git clone https://github.com/geekoutwithraf/jarvis.git
cd jarvis
./install.sh
```

The installer creates a Python environment, downloads the wake word and voice models, pulls the local model
if Ollama is installed, and sets Jarvis to start at login (skip that with `./install.sh --no-autostart`).
Allow the macOS permissions it asks for (Microphone is the one it can't work without), then say **"Hey Jarvis"**.

Then spend 5 minutes on **voice match** so it wakes for your voice only: `./train_voice.sh`.

## Make it yours

Two files hold everything personal. Both stay on your Mac (they're in `.gitignore`):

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

Use them as normal desktop pictures, or `./wallpapers/set_wallpapers.sh mark-gold`.
To render the dashboard with your own launchers and city: `python3.13 wallpapers/dashboard_wallpaper.py --set`
(needs Jarvis running and `pip install playwright`). `LIVE_WALLPAPER = True` in `config.py` animates it.

## Everyday use

- Menu bar icon: `◎` idle, `◉` busy, `P` private mode, `◌` not running. Show/hide the HUD, restart, stop.
- `./restart.sh` after changing settings. `./stop.sh` to stop until next login.
- Watch it live: `./stop.sh && ./run.sh`. Logs: `logs/YYYY-MM-DD.log` (conversation), `logs/console.log` (errors).
- Wakes by accident? Run `./train_voice.sh`. Misses you? Lower `WAKE_THRESHOLD` (or `VOICE_MATCH_THRESHOLD`) in `config.py`.

## Built with

[openWakeWord](https://github.com/dscripka/openWakeWord) · [mlx-whisper](https://github.com/ml-explore/mlx-examples) ·
[Kokoro](https://github.com/thewh1teagle/kokoro-onnx) · [Ollama](https://ollama.com) + Gemma ·
[Claude Code](https://claude.com/claude-code) · [pywebview](https://pywebview.flowrl.com) · [rumps](https://github.com/jaredks/rumps)

A fan project. Not affiliated with Marvel, Anthropic, Apple or Google.

## License

MIT. See [LICENSE](LICENSE).
