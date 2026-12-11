"""Open a website, file, folder or app, for Claude on Windows (macOS uses `open`).

    python open_tool.py https://github.com
    python open_tool.py C:/Users/me/Projects
    python open_tool.py notepad
Prints OPENED <what> or FAILED <what>.
"""
import sys

import plat

if __name__ == "__main__":
    what = " ".join(sys.argv[1:]).strip()
    if not what:
        sys.exit("usage: open_tool.py <url | path | app name>")
    ok = plat.open_target(what)
    print(("OPENED " if ok else "FAILED ") + what)
    sys.exit(0 if ok else 1)
