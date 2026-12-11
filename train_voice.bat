@echo off
rem Voice match: record about 5 minutes so "Hey Jarvis" wakes for your voice only. See train_voice.py.
cd /d "%~dp0"
set PYTHONUTF8=1
".venv\Scripts\python.exe" -X utf8 train_voice.py
pause
