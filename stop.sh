#!/bin/zsh
# Stop Jarvis until next login (or ./restart.sh).
cd "$(dirname "$0")"
LABEL=$(./label.sh)
launchctl bootout gui/$(id -u)/$LABEL 2>/dev/null
pkill -f "jarvis/hud.py"; pkill -f "live_wallpaper.py"
echo "Jarvis stopped. Start again from the menu bar icon (Start Jarvis) or ./restart.sh"
