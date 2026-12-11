@echo off
rem Restart Jarvis in the background (tray icon + Jarvis + HUD). No console window stays open.
rem To watch it live in this window instead: stop.bat, then run.bat
cd /d "%~dp0"
".venv\Scripts\python.exe" -X utf8 -c "import plat; plat.start_jarvis()"
echo Jarvis is starting. Look for the ring icon in the tray.
