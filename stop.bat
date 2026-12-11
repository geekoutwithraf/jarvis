@echo off
rem Stop Jarvis, its HUD and the tray icon. Start again with restart.bat (or at the next login).
cd /d "%~dp0"
".venv\Scripts\python.exe" -X utf8 -c "import plat; plat.stop_all()"
echo Jarvis stopped. Start it again with restart.bat
