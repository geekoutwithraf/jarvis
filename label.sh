#!/bin/zsh
# Prints the login-item name from personal.py (LAUNCH_LABEL), used by restart.sh / stop.sh / install.sh.
cd "$(dirname "$0")"
.venv/bin/python -c "
try:
    from personal import LAUNCH_LABEL
except ImportError:
    from personal_example import LAUNCH_LABEL
print(LAUNCH_LABEL)" 2>/dev/null || echo com.jarvis.assistant
