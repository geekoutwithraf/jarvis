"""Text people through the Messages app.

  messages_tool.py find "Mom"                   look up a contact's phone numbers / emails (safe)
  messages_tool.py send "Mom" "text here"       send an iMessage/SMS  (needs JARVIS_CONFIRMED=1)

"send" refuses to run unless JARVIS_CONFIRMED=1 is set, which Jarvis only allows after you
says "yes" out loud. Needs macOS permission for Python to use Contacts and control Messages.
"""

from __future__ import annotations

import os
import re
import subprocess
import sys


def q(s: str) -> str:
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"') + '"'


def osa(script: str) -> str:
    r = subprocess.run(["osascript", "-e", script], capture_output=True, text=True, timeout=45)
    if r.returncode:
        err = r.stderr.strip()
        if "-1743" in err or "not allowed" in err.lower() or "-10004" in err:
            sys.exit("BLOCKED: macOS hasn't allowed Jarvis to use Contacts/Messages yet. You must click OK on the "
                     "permission popup (or enable Python under Privacy & Security > Automation / Contacts).")
        sys.exit(f"ERROR: {err}")
    return r.stdout.strip()


def find(name: str) -> list[tuple[str, str]]:
    """[(full name, handle)] for contacts whose name or nickname contains `name`."""
    out = osa(f'''tell application "Contacts"
        set res to ""
        set ppl to (every person whose name contains {q(name)} or nickname contains {q(name)})
        repeat with p in ppl
            repeat with ph in phones of p
                set res to res & (name of p) & "\t" & (value of ph) & "\t" & (label of ph) & linefeed
            end repeat
            repeat with em in emails of p
                set res to res & (name of p) & "\t" & (value of em) & "\temail" & linefeed
            end repeat
        end repeat
        return res
    end tell''')
    rows = [line.split("\t") for line in out.splitlines() if "\t" in line]
    return [(r[0], r[1], r[2] if len(r) > 2 else "") for r in rows]


def send(to: str, text: str) -> None:
    handle = to
    if not re.search(r"[@\d]{5,}|@", to):  # a name, not a number/email: resolve it
        hits = find(to)
        if not hits:
            sys.exit(f'NOT FOUND: no contact named "{to}". Ask for the number.')
        exact = [h for h in hits if h[0].strip().lower() == to.strip().lower()]
        hits = exact or hits
        names = {h[0] for h in hits}
        if len(names) > 1:
            sys.exit(f"AMBIGUOUS: {', '.join(sorted(names))}. Ask which one.")
        # prefer mobile / iPhone numbers, then any phone, then email
        rank = lambda h: (0 if re.search(r"mobile|iphone|cell", h[2], re.I) else 1 if h[2] != "email" else 2)
        handle = sorted(hits, key=rank)[0][1]
    osa(f'''tell application "Messages"
        set svc to 1st account whose service type = iMessage
        send {q(text)} to participant {q(handle)} of svc
    end tell''')
    print(f"SENT to {to} ({handle}): {text}")


if __name__ == "__main__":
    a = sys.argv[1:]
    if len(a) >= 2 and a[0] == "find":
        hits = find(" ".join(a[1:]))
        print("\n".join(f"{n}: {h} ({lbl.strip('_$!<>')})" for n, h, lbl in hits) or "NOT FOUND")
    elif len(a) >= 3 and a[0] == "send":
        if os.environ.get("JARVIS_CONFIRMED") != "1":
            sys.exit("NEEDS CONFIRMATION: put this exact command, prefixed with JARVIS_CONFIRMED=1, on a CONFIRM line.")
        send(a[1], " ".join(a[2:]))
    else:
        sys.exit(__doc__)
