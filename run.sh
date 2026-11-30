#!/bin/zsh
# Start Jarvis. Ctrl+C to stop.
cd "$(dirname "$0")"
unset ELECTRON_RUN_AS_NODE
exec .venv/bin/python jarvis.py
