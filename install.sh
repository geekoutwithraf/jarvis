#!/bin/zsh
# Jarvis installer for Apple Silicon Macs.  Usage:  ./install.sh  [--no-autostart]
# Safe to run again: it only adds what's missing.
set -e
cd "$(dirname "$0")"
DIR="$(pwd)"
say_step() { print -P "%F{cyan}==>%f $1"; }

# 1. checks
[[ "$(uname -m)" == "arm64" ]] || { echo "Jarvis needs an Apple Silicon Mac (M1 or newer)."; exit 1; }
PY=$(command -v python3.13 || echo /opt/homebrew/bin/python3.13)
[[ -x "$PY" ]] || { echo "Python 3.13 not found. Install it with:  brew install python@3.13"; exit 1; }
command -v claude >/dev/null || echo "Note: the Claude Code CLI ('claude') isn't on your PATH yet. Install it from https://claude.com/claude-code and sign in; Jarvis sends real work to it."
command -v ollama >/dev/null || echo "Note: Ollama isn't installed. It's optional (free local answers for simple questions): https://ollama.com"

# 2. Python packages
if [[ ! -d .venv ]]; then say_step "Creating .venv"; "$PY" -m venv .venv; fi
say_step "Installing Python packages"
.venv/bin/pip install -q --upgrade pip
.venv/bin/pip install -q -r requirements.txt

# 3. your settings
if [[ ! -f personal.py ]]; then
  cp personal_example.py personal.py
  say_step "Created personal.py: open it and put in your name, city and projects"
fi
[[ -f profile.md ]] || cp profile_example.md profile.md
mkdir -p logs models

# 4. models (downloaded once)
say_step "Wake word model (hey_jarvis)"
.venv/bin/python -c "import openwakeword.utils as u; u.download_models(['hey_jarvis'])" >/dev/null
for f in kokoro-v1.0.onnx voices-v1.0.bin; do
  if [[ ! -f models/$f ]]; then
    say_step "Downloading voice model $f"
    curl -L --fail -o models/$f "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/$f"
  fi
done
if command -v ollama >/dev/null; then say_step "Local model (gemma4:e4b)"; ollama pull gemma4:e4b || true; fi

# 5. start at login (two LaunchAgents: Jarvis and its menu bar icon)
if [[ "$1" != "--no-autostart" ]]; then
  LABEL=$(./label.sh)
  for t in jarvis jarvis.menubar; do
    name=$LABEL; [[ $t == jarvis.menubar ]] && name=$LABEL.menubar
    sed -e "s|__LABEL__|$LABEL|g" -e "s|__DIR__|$DIR|g" -e "s|__HOME__|$HOME|g" \
        launchd/$t.plist.template > ~/Library/LaunchAgents/$name.plist
    launchctl bootout gui/$(id -u)/$name 2>/dev/null || true
    launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/$name.plist
  done
  say_step "Jarvis starts now and at every login ($LABEL)"
fi

cat <<'EOF'

Done. When macOS asks, allow these for Python (System Settings > Privacy & Security):
  Microphone (required), Accessibility (operate other apps), Screen Recording ("look at my screen"),
  Calendars and Reminders (briefing), Contacts and Automation (texts).
Then say "Hey Jarvis".   Watch it in a Terminal instead:  ./stop.sh && ./run.sh
EOF
