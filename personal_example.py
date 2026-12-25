"""Everything about YOU lives here. Copy this file to personal.py and fill it in:

    cp personal_example.py personal.py

personal.py is in .gitignore, so your names, accounts and places never get committed.
If personal.py doesn't exist, Jarvis runs with these blank defaults.
"""

# ---- who Jarvis works for
OWNER = ""            # your first name, e.g. "Tony". Blank = Jarvis says "the user" in its instructions.
ADDRESS = "sir"       # how Jarvis addresses you out loud now and then ("sir", "ma'am", "boss", ...)

# ---- names the voice gets wrong
# SAY_AS: whole words respelled before speaking, e.g. {"Siobhan": "Shiv-awn"}
SAY_AS: dict[str, str] = {}
# PRONOUNCE: Kokoro's IPA for a word -> the IPA you want (advanced; leave empty if unsure)
PRONOUNCE: dict[str, str] = {}

# FIXED_REPLIES: what you say (lower case, no punctuation; a regular expression) -> the exact words Jarvis answers,
# e.g. {r"say (hello|hi) to everyone": "Hello everyone, and welcome."}
FIXED_REPLIES: dict[str, str] = {}
# REHEARSE: percent questions to have ready, e.g. ["What is fifteen percent of two hundred and forty dollars?"]
REHEARSE: list[str] = []

# Extra words Whisper should expect (names of people, projects, products you say often).
EXTRA_VOCAB = ""      # e.g. "Siobhan, Acme Corp, Supabase"

# ---- email (Claude's Gmail connector). Blank = Jarvis won't mention a specific address.
GMAIL_ADDRESS = ""

# Extra lines added to Claude's instructions (your own tools, house rules). Plain text, may be empty.
EXTRA_PROMPT = ""
# Extra tools Claude may run without asking, e.g. ["Bash(/path/to/my_tool.py status)"]
EXTRA_ALLOWED_TOOLS: list[str] = []
# Extra words that send a request to Claude instead of the local model (school, work, hobby words).
EXTRA_WORK_WORDS: list[str] = []

# ---- projects ("Hey Jarvis, in <project>, ...")
PROJECTS_ROOT = "~/Projects"   # the folder Claude Code works in by default
PROJECTS = {
    "projects": {"path": "~/Projects", "aliases": ["home", "main", "general", "everything"]},
    # "website": {"path": "~/Projects/my-website", "aliases": ["site", "web site"]},
}

# ---- morning briefing / evening debrief
# Open and merged pull requests to mention. Each entry: (gh account, "owner" or "owner/repo").
#   ("octocat", "octocat")          -> every repo octocat owns
#   ("octocat", "acme/website")     -> one repo
BRIEFING_GITHUB: list[tuple[str, str]] = []
# People whose emails always matter, e.g. "Pepper Potts (CEO) or Happy Hogan (security)". Blank = skip.
BRIEFING_PEOPLE = ""

# ---- HUD dashboard
DASH_LABEL = "JARVIS · Systems"         # line under the big dial
# Where the HUD opens: None = top-right of the main screen.
# Or ("big" | "small", [x, top, width, height]) in macOS screen points (Windows: screen pixels, top = from the top).
HUD_HOME = None
# Weather panel. Type your city with its state or country, like "Dallas, Texas" or "Paris, France".
# Jarvis finds the rest by itself: Fahrenheit in the US, Celsius elsewhere. To choose, add  "units": "celsius"
WEATHER = {"city": "New York, NY"}
# Launch buttons: two columns of (key, label, command). Commands run with no shell.
LAUNCHERS = [
    [("safari", "Safari", ["open", "-a", "Safari"]), ("mail", "Mail", ["open", "-a", "Mail"]),
     ("calendar", "Calendar", ["open", "-a", "Calendar"]), ("github", "GitHub", ["open", "https://github.com"])],
    [("projects", "Projects", ["open", "~/Projects"]), ("vscode", "VS Code", ["open", "-a", "Visual Studio Code"]),
     ("terminal", "Terminal", ["open", "-a", "Terminal"]), ("claude", "Claude", ["open", "https://claude.ai"])],
]
import sys as _sys
if _sys.platform == "win32":   # Windows: explorer opens websites, folders and app links in their default app
    LAUNCHERS = [
        [("browser", "Browser", ["explorer", "https://www.google.com"]),
         ("mail", "Mail", ["explorer", "https://mail.google.com"]),
         ("calendar", "Calendar", ["explorer", "outlookcal:"]),
         ("github", "GitHub", ["explorer", "https://github.com"])],
        [("projects", "Projects", ["explorer", "~/Projects"]), ("vscode", "VS Code", ["cmd", "/c", "code"]),
         ("terminal", "Terminal", ["cmd", "/c", "start", "powershell"]), ("claude", "Claude", ["explorer", "https://claude.ai"])],
    ]

# ---- wallpaper (wallpapers/dashboard_wallpaper.py)
WALLPAPER_DAY_WORD = None   # word under the date instead of the weekday, None = the real weekday
WALLPAPER_HIDE_LAUNCHERS: list[str] = []   # launcher keys to leave off the wallpaper
WALLPAPER_LOG = [           # the "System Log" panel on the wallpaper
    ("JARVIS", "Welcome back, sir. All systems online."),
    ("SYS", "Neural link established. Displays synced."),
    ("SYS", "Core output stable at 100%."),
    ("SEC", "Perimeter secure. No threats detected."),
    ("JARVIS", "All projects standing by."),
    ("NET", "Uplink encrypted. Latency nominal."),
    ("JARVIS", "Ready when you are, sir."),
]

# ---- login item name (launchd). Change only if you already installed under another name.
LAUNCH_LABEL = "com.jarvis.assistant"

# ---- business numbers in the morning briefing (read-only; see business.py)
# Put the keys in .env next to this file (it's in .gitignore), e.g.  MYSHOP_STRIPE_KEY=rk_live_...
# BUSINESSES = [{
#     "name": "My Shop",
#     "stripe_key_env": "MYSHOP_STRIPE_KEY",   # restricted Stripe key with read access to PaymentIntents
#     "cf_token_env": "MYSHOP_CF_TOKEN",       # Cloudflare API token: Account Analytics, Read
#     "cf_account": "<your Cloudflare account id>",
#     "host": "myshop.com",
# }]
BUSINESSES: list[dict] = []
BUSINESS_DEMO = False   # True = made-up numbers, handy when you record a video of your briefing
