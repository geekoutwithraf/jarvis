@echo off
rem Start Jarvis on Windows. Ctrl+C or close this window to stop.
cd /d "%~dp0"
set PYTHONUTF8=1
set ELECTRON_RUN_AS_NODE=
".venv\Scripts\python.exe" -X utf8 jarvis.py
