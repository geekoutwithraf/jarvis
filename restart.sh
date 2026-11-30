#!/bin/zsh
# Restart Jarvis (background service + HUD). No Terminal window.
# To watch it live instead: ./stop.sh && ./run.sh
cd "$(dirname "$0")"
LABEL=$(./label.sh)
launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/$LABEL.plist 2>/dev/null
launchctl kickstart -k gui/$(id -u)/$LABEL
