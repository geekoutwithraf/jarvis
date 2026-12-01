#!/bin/zsh
# Voice match: record ~5 minutes so "Hey Jarvis" wakes for your voice only.  See train_voice.py.
cd "$(dirname "$0")"
exec .venv/bin/python train_voice.py
