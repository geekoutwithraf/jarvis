@echo off
rem Count how often other voices would wake Jarvis.  See test_voice.py.
cd /d "%~dp0"
set PYTHONUTF8=1
".venv\Scripts\python.exe" -X utf8 test_voice.py %*
pause
