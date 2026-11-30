"""Let Jarvis operate other Mac apps: menus, keyboard shortcuts, typing, clicking buttons.

Usage (Claude calls these through Bash):
  mac_ui.py menus  "Claude"                         list the app's menu bar items (to find the right one)
  mac_ui.py menu   "Claude" "File" "New Chat"        click a menu item
  mac_ui.py keys   "Claude" "cmd+n"                  bring the app forward and press a shortcut
  mac_ui.py type   "Claude" "hello there"            type text into the focused field
  mac_ui.py buttons "Claude"                        list button names in the front window
  mac_ui.py click  "Claude" "New chat"               click a button by its name

Risky clicks/keys (send, delete, buy, pay, post, submit, publish, transfer, sign out, Enter after
typing a message...) are refused unless the command starts with JARVIS_CONFIRMED=1, which Jarvis
only allows after you say "yes" out loud.
Needs: System Settings > Privacy & Security > Accessibility > allow the app running Jarvis.
"""

from __future__ import annotations

import os
import re
import subprocess
import sys

RISKY = re.compile(r"\b(send|delete|remove|trash|erase|buy|purchase|pay|checkout|order|post|publish|"
                   r"submit|transfer|sign ?out|log ?out|unsubscribe|empty|confirm|approve|merge|deploy|"
                   r"share|reply|forward|shut ?down|restart|force quit|quit|sleep|lock screen)\b", re.I)
CONFIRMED = os.environ.get("JARVIS_CONFIRMED") == "1"

KEYMAP = {"enter": "return", "return": "return", "tab": "tab", "esc": "escape", "escape": "escape",
          "space": "space", "delete": "delete", "up": "up arrow", "down": "down arrow",
          "left": "left arrow", "right": "right arrow"}
KEYCODES = {"return": 36, "tab": 48, "escape": 53, "space": 49, "delete": 51,
            "up arrow": 126, "down arrow": 125, "left arrow": 123, "right arrow": 124}
MODS = {"cmd": "command down", "command": "command down", "shift": "shift down",
        "opt": "option down", "option": "option down", "alt": "option down",
        "ctrl": "control down", "control": "control down"}


def q(s: str) -> str:
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"') + '"'


def osa(script: str) -> str:
    r = subprocess.run(["osascript", "-e", script], capture_output=True, text=True, timeout=30)
    if r.returncode:
        err = r.stderr.strip()
        if "assistive access" in err or "not allowed" in err or "-25211" in err or "-1719" in err:
            sys.exit("BLOCKED: macOS Accessibility permission is off for Jarvis. You must enable it once in "
                     "System Settings > Privacy & Security > Accessibility.")
        sys.exit(f"ERROR: {err}")
    return r.stdout.strip()


def guard(*words: str) -> None:
    hit = next((w for w in words if RISKY.search(w)), None)
    if hit and not CONFIRMED:
        sys.exit(f'NEEDS CONFIRMATION: "{hit}" is a risky action. Put this exact command, prefixed with '
                 f"JARVIS_CONFIRMED=1, on a CONFIRM line.")


def activate(app: str) -> None:
    osa(f"tell application {q(app)} to activate")
    osa("delay 0.4")


def main(argv: list[str]) -> None:
    if len(argv) < 2:
        sys.exit(__doc__)
    cmd, app, rest = argv[0], argv[1], argv[2:]

    if cmd == "menus":
        activate(app)
        out = osa(f'''tell application "System Events" to tell process {q(app)}
            set out to ""
            set n to count of menu bar items of menu bar 1
            repeat with i from 1 to n
                set mb to menu bar item i of menu bar 1
                set out to out & (name of mb) & ": "
                try
                    set names to name of menu items of menu 1 of mb
                    repeat with nm in names
                        if nm is not missing value then set out to out & nm & " | "
                    end repeat
                end try
                set out to out & linefeed
            end repeat
            return out
        end tell''')
        print(out.replace("missing value | ", ""))
    elif cmd == "menu":
        guard(*rest)
        activate(app)
        path = rest
        ref = f"menu item {q(path[-1])} of menu {q(path[0])} of menu bar item {q(path[0])} of menu bar 1"
        if len(path) == 3:
            ref = (f"menu item {q(path[2])} of menu 1 of menu item {q(path[1])} of menu {q(path[0])} "
                   f"of menu bar item {q(path[0])} of menu bar 1")
        osa(f'tell application "System Events" to tell process {q(app)} to click {ref}')
        print(f"clicked menu {' > '.join(path)} in {app}")
    elif cmd == "keys":
        combo = rest[0].lower().replace(" ", "")
        parts = combo.split("+")
        key, mods = parts[-1], [MODS[m] for m in parts[:-1] if m in MODS]
        if key in ("enter", "return") and not mods:
            guard("send")  # Enter usually sends whatever was typed
        activate(app)
        using = f" using {{{', '.join(mods)}}}" if mods else ""
        k = KEYMAP.get(key, key)
        action = f"key code {KEYCODES[k]}" if k in KEYCODES else f"keystroke {q(k)}"
        osa(f'tell application "System Events" to {action}{using}')
        print(f"pressed {rest[0]} in {app}")
    elif cmd == "type":
        activate(app)
        osa(f'tell application "System Events" to keystroke {q(" ".join(rest))}')
        print(f"typed {len(' '.join(rest))} characters in {app} (not sent)")
    elif cmd == "buttons":
        activate(app)
        print(osa(f'''tell application "System Events" to tell process {q(app)}
            set out to {{}}
            repeat with b in (every button of entire contents of front window)
                try
                    set n to name of b
                    if n is missing value or n is "" then set n to description of b
                    set end of out to n
                end try
            end repeat
            return out
        end tell'''))
    elif cmd == "click":
        name = " ".join(rest)
        guard(name)
        activate(app)
        osa(f'''tell application "System Events" to tell process {q(app)}
            set hits to (every button of entire contents of front window whose name is {q(name)} or description is {q(name)})
            if hits is {{}} then error "No button named {name.replace('"', "")}"
            click item 1 of hits
        end tell''')
        print(f'clicked "{name}" in {app}')
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
