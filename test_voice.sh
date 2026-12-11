#!/bin/zsh
# Count how often other voices would wake Jarvis.  See test_voice.py.
cd "$(dirname "$0")"
exec .venv/bin/python test_voice.py "$@"
