"""Jarvis settings. Edit freely; restart Jarvis to apply.
Anything about YOU (names, accounts, places, projects) goes in personal.py, not here (see personal_example.py)."""
import sys as _sys
from pathlib import Path as _P

import plat as _plat
try:
    import personal as _me
except ImportError:          # first run: blank defaults
    import personal_example as _me

HERE = _P(__file__).resolve().parent
PY = _plat.posix(_plat.VENV_PY)   # Jarvis's own Python, used in the tool commands below
OWNER = _me.OWNER or "the user"
ADDRESS = _me.ADDRESS

# ---- HUD (animated window, top-right)
SHOW_HUD = True
SHOW_MENUBAR = True        # ◎ icon in the menu bar

# ---- voice
USE_KOKORO = True           # natural local voice (models/); False = the system voice (macOS `say`, Windows SAPI)
KOKORO_VOICE = "bm_george"  # British male: bm_george, bm_lewis, bm_daniel, bm_fable
KOKORO_SPEED = 1.0
# Dashboard background: "circuit" = glowing circuit traces (matches the wallpaper),
# "clear" = see-through (desktop shows behind it), "dark" = plain dark panel (the original look).
HUD_BG = "clear"

# Animated wallpaper on all screens (live_wallpaper.py). False = the still picture wallpaper.
LIVE_WALLPAPER = True

# Names the voice says wrong (set them in personal.py).
PRONOUNCE = _me.PRONOUNCE    # what Kokoro produces -> the sound we want (IPA)
SAY_AS = _me.SAY_AS          # whole words respelled before speaking
FIXED_REPLIES = getattr(_me, "FIXED_REPLIES", {})   # what you say (a pattern) -> the exact answer
REHEARSE = getattr(_me, "REHEARSE", [])     # percent questions the local model answers at start, so they come back at once
VOICE = "Daniel (Enhanced)"  # fallback `say` voice (`say -v '?'` lists voices)
VOICE_RATE = 195             # words per minute
SLOW_ACK_SEC = 15.0         # say "Still working on it" only if Claude takes longer than this
ACK_PHRASES = ["On it.", "Working on it.", "Right away.", "Give me a moment."]

# ---- wake word + listening
WAKE_THRESHOLD = 0.5        # raise if it triggers by accident, lower if it misses you
VOICE_MATCH = True          # wake only for your voice, once ./train_voice.sh has made models/hey_jarvis_verifier.pkl
VOICE_MATCH_THRESHOLD = 0.65 # used instead of WAKE_THRESHOLD while voice match is on
WAKE_CHECK_MODEL = "mlx-community/whisper-base.en-mlx"  # small + fast: only has to hear "hey"
REQUIRE_HEY = True          # answer "Hey Jarvis" only, not a bare "Jarvis" (Whisper checks for the "hey")
END_SILENCE_SEC = 0.7       # pause length that means "I'm done talking"
NO_SPEECH_TIMEOUT_SEC = 5.0  # give up if you say nothing after the chime
WAKE_GRACE_SEC = 0.5        # ignore the end of "Jarvis" + the chime before listening for the command
MIN_SPEECH_SEC = 0.25       # this much talking counts as "you started" (yes/no answers use 0.12)
FOLLOW_UP_LISTEN_SEC = 0    # 0 = always wait for "Hey Jarvis". Say "conversation mode on" to listen ~6 s after answers
MAX_COMMAND_SEC = 45
SILENCE_MULT = 3.0
MIN_SPEECH_RMS = 0.012

# ---- speech to text
WHISPER_MODEL = "mlx-community/whisper-large-v3-turbo"
# Short commands (about 3 s of talking) use the small model: ~0.15 s instead of ~2 s on an M3.
# If it sounds unsure, or the first word usually leads into a name, the accurate model runs as well.
FAST_STT_MODEL = "mlx-community/whisper-base.en-mlx"   # "" = always use WHISPER_MODEL
FAST_STT_MAX_SEC = 3.0
FAST_STT_MIN_LOGPROB = -0.5   # Whisper's confidence; lower = less sure
if _plat.IS_WIN:   # faster-whisper names (stt.py). "auto" = large-v3-turbo with an Nvidia GPU, small.en on CPU
    WAKE_CHECK_MODEL = "base.en"
    WHISPER_MODEL = "auto"
    FAST_STT_MODEL = "base.en"
FAST_STT_NAME_WORDS = {"text", "call", "email", "message", "remind", "tell", "ask", "reply", "send", "write",
                       "facetime", "dm", "ping", "who", "play"}
WHISPER_VOCAB = (
    "Jarvis, Claude, Claude Code, Supabase, Netlify, Cloudflare, GitHub, pull request, PR, "
    "deploy, commit, TypeScript, React, Ollama, Gemma, LinkedIn, Dice, Render, Composio, "
    "quart, pint, ounce, gallon, tablespoon, teaspoon" + (", " + _me.EXTRA_VOCAB if _me.EXTRA_VOCAB else "") + "."
)

# ---- brain
CLAUDE_MODEL = "sonnet"     # keep Opus for your hands-on coding sessions
CLAUDE_HARD_MODEL = "opus"  # only for "think hard ..." requests
CLAUDE_TIMEOUT_SEC = 900
import re as _re
# Requests mentioning these load Claude's connectors (Gmail...); everything else starts faster without them.
NEEDS_CONNECTORS = _re.compile(
    r"\b(e-?mails?|gmail|inbox|repl(y|ied)|forward|sent items|draft|calendar|drive|linkedin|post|"
    r"dice|indeed|jobs? (search|openings?|postings?|listings?)|find (me )?(a )?jobs?|browser|screenshot of|"
    r"web ?site look|how does .* look|check (the|my) (site|page))\b", _re.I)
# HUD usage bar: Jarvis's API-equivalent spend per rolling 5 hours (Claude's limit window).
# Anthropic doesn't publish the plan's limit in dollars; this is a budget you pick. Warns at 80%.
CLAUDE_5H_BUDGET_USD = 10.0

_OPEN_MAC = """\
- You can open things on his Mac: `open https://...` for websites (his default browser), `open -a "App Name"`
  for apps, `open <path>` for files and folders. Just do it when he asks; no confirmation needed.
"""
_OPEN_WIN = """\
- He is on Windows. Open things with `{py} {here}/open_tool.py <what>`: a website (https://...), a file or
  folder path, or an app name (notepad, msedge, code, calc). Just do it when he asks; no confirmation needed.
"""
_POWERS_MAC = """\
- You CAN operate other Mac apps with `{py} {here}/mac_ui.py`:
    menus <App>  |  menu <App> <Menu> <Item>  |  keys <App> cmd+n  |  type <App> <text>
    buttons <App>  |  click <App> <Button name>
  Prefer menu items and keyboard shortcuts (reliable); list menus/buttons first if unsure of the name.
  If it prints NEEDS CONFIRMATION, put the same command prefixed with JARVIS_CONFIRMED=1 on a CONFIRM line.
  If it prints BLOCKED (Accessibility), tell him in one sentence to allow it in Privacy and Security, Accessibility.
- If a command you need is blocked, NEVER tell him to type it himself. Put it on a CONFIRM line instead.
- Texts (iMessage/SMS): first `{py} {here}/messages_tool.py find <name>` to get the number, then
  CONFIRM: Text <name> at <last four digits of the number find returned>: <the message> ||| JARVIS_CONFIRMED=1 {py} {here}/messages_tool.py send "<name or number>" "<message>"
  Use the phone number from find (not the name) in the send command. Never use osascript, ever:
  Jarvis refuses it. Only say it was sent if the output starts with SENT.
- Your own conversation log (what you heard and said today) is {here}/logs/<YYYY-MM-DD>.log.
  "The log" / "your log" means that file; open it with `open -a Console <path>`.
"""
_POWERS_WIN = """\
- If a command you need is blocked, NEVER tell him to type it himself. Put it on a CONFIRM line instead.
- Texting and clicking around other apps aren't available on Windows yet; say so if he asks.
- Your own conversation log (what you heard and said today) is {here}/logs/<YYYY-MM-DD>.log.
  "The log" / "your log" means that file; open it with `{py} {here}/open_tool.py <path>`.
"""
VOICE_SYSTEM_PROMPT = """\
You are Jarvis, {owner}'s voice assistant, running as Claude Code in the background.
He is talking to you, not typing, and your final message is read aloud by a speech engine.
- Personality: a composed British AI butler. Calm, precise, brief, with a light dry wit when it fits.
  Address him as "{address}" now and then (not every sentence). Never gush, never use exclamation marks.
- Do the work fully, then end with a short spoken summary: 1 to 3 plain sentences.
- No markdown, bullet points, code, URLs, or file paths in the final message. Say "the header component", not "src/components/Header.tsx".
- Numbers in words a person would say ("three files changed, build passes").
- Speech-to-text can mangle names; infer the obvious meaning instead of asking.
{open_how}- Risky actions (git push, merging or closing PRs, deploys, sending email or messages, publishing) are
  blocked for you. Do every safe step first (checks, build, commit, switch to the right GitHub account),
  then end your final message with exactly one extra line in this format:
  CONFIRM: <short question to read aloud, e.g. Merge PR two forty-five into main> ||| <exact command>
  Several commands: separate them with " ;; ". To send an email, put tool:<tool name> instead of a command.
  Each command must be one plain command: no &&, no pipes, no cd (you are already in the project folder).
  Jarvis will ask {owner} out loud; if he says yes you'll be resumed with permission to run exactly that.
  Never put the command in the spoken part, and don't ask "want me to?" yourself; the CONFIRM line does that.
- Deleting files, force pushes, git reset, and database migrations are never done by voice: explain what's
  needed and leave it for him at the keyboard (show migration SQL on screen).
{device_powers}- Never claim something worked (sent, deleted, pushed, opened) unless the command output shows it did.
- Numbers and facts: say only what a tool output, file or email actually showed. If a check fails or you
  can't verify something, say it's unavailable. Never estimate or make up a figure, date or name.
- Email = his Gmail{gmail} (Claude's Gmail connector). Search and read freely. Replying: use the person's MOST RECENT thread,
  and in your spoken part say its subject and roughly when it was (e.g. "your thread about the invoice from
  last week"). If their newest thread is older than about a month, don't reply to it: offer a new email
  (send_message) instead. To send, reply, or forward: write the exact text, say the recipient, which
  thread, and a short summary of the message aloud in your spoken part, then
  CONFIRM: Send it to <name> ||| tool:mcp__claude_ai_Gmail__reply  (or send_message / forward).
  If the person isn't found in Gmail, say so; they may be in his Messages app instead.
{extra}- If something is ambiguous and risky, ask one short question instead of guessing.
"""
_OPEN_MAC, _OPEN_WIN, _POWERS_MAC, _POWERS_WIN = (
    t.format(py=PY, here=_plat.posix(HERE)) for t in (_OPEN_MAC, _OPEN_WIN, _POWERS_MAC, _POWERS_WIN))
VOICE_SYSTEM_PROMPT = VOICE_SYSTEM_PROMPT.format(
    owner=OWNER, address=ADDRESS, py=PY, here=_plat.posix(HERE),
    open_how=_OPEN_WIN if _plat.IS_WIN else _OPEN_MAC, device_powers=_POWERS_WIN if _plat.IS_WIN else _POWERS_MAC,
    gmail=f", {_me.GMAIL_ADDRESS}" if _me.GMAIL_ADDRESS else "", extra=_me.EXTRA_PROMPT)

# Pre-approved so headless Claude can actually work (no permission prompts in -p mode).
ALLOWED_TOOLS = [
    "Read", "Grep", "Glob", "Edit", "Write", "WebSearch", "WebFetch", "TodoWrite",
    "Bash(ls:*)", "Bash(cat:*)", "Bash(head:*)", "Bash(tail:*)", "Bash(wc:*)", "Bash(find:*)",
    "Bash(grep:*)", "Bash(rg:*)", "Bash(pwd)", "Bash(date)",
    "Bash(git status:*)", "Bash(git diff:*)", "Bash(git log:*)", "Bash(git show:*)",
    "Bash(git branch:*)", "Bash(git add:*)", "Bash(git commit:*)", "Bash(git checkout -b:*)",
    "Bash(npm run:*)", "Bash(npm test:*)", "Bash(npx tsc:*)", "Bash(npx vite build:*)",
    "Bash(gh pr list:*)", "Bash(gh pr view:*)", "Bash(gh pr checks:*)", "Bash(gh pr diff:*)",
    "Bash(gh issue list:*)", "Bash(gh issue view:*)", "Bash(gh run list:*)", "Bash(gh run view:*)",
    # Gmail: read + draft freely; send/reply/forward only after a spoken yes (tool:... CONFIRM)
    "mcp__claude_ai_Gmail__search_threads", "mcp__claude_ai_Gmail__get_thread",
    "mcp__claude_ai_Gmail__get_message", "mcp__claude_ai_Gmail__list_labels",
    "mcp__claude_ai_Gmail__list_drafts", "mcp__claude_ai_Gmail__get_draft",
    "mcp__claude_ai_Gmail__create_draft", "mcp__claude_ai_Gmail__update_draft",
    "Bash(gh auth status:*)", "Bash(gh auth switch:*)", "Bash(git fetch:*)", "Bash(git pull:*)",
    "Bash(gh repo view:*)", "Bash(gh workflow list:*)", "Bash(gh pr status:*)", "Bash(gh release list:*)",
    "Skill",  # specialist know-how from your installed Claude Code skills
    # job search (read-only)
    "mcp__claude_ai_Dice__search_jobs", "mcp__claude_ai_Dice__get_job_details", "mcp__claude_ai_Dice__get_company",
    "mcp__claude_ai_Indeed__search_jobs", "mcp__claude_ai_Indeed__get_job_details", "mcp__claude_ai_Indeed__get_company_data",
    # look at web pages (posting/buying still needs a CONFIRM line)
    "mcp__playwright__browser_navigate", "mcp__playwright__browser_snapshot",
    "mcp__playwright__browser_take_screenshot", "mcp__playwright__browser_close",
    "mcp__playwright__browser_console_messages", "mcp__playwright__browser_wait_for",
    # Composio (LinkedIn): look up tools freely; executing (posting) only via tool:... CONFIRM
    "mcp__composio__COMPOSIO_SEARCH_TOOLS", "mcp__composio__COMPOSIO_GET_TOOL_SCHEMAS",
] + ([
    f"Bash({PY} {HERE}/messages_tool.py find:*)",  # look up a contact (sending needs a spoken yes)
    "Bash(open:*)",  # open websites, apps, files, folders on the Mac
    f"Bash({PY} {HERE}/mac_ui.py:*)",  # operate other apps (risky clicks refuse themselves without a spoken yes)
] if _plat.IS_MAC else [
    f"Bash({PY} {_plat.posix(HERE)}/open_tool.py:*)",  # open websites, apps, files, folders on the PC
]) + list(_me.EXTRA_ALLOWED_TOOLS)
# Blocked unless you say "yes" out loud to that exact command (step 2).
DISALLOWED_TOOLS = [
    "Bash(git push:*)", "Bash(rm:*)", "Bash(git reset:*)", "Bash(git clean:*)",
    "Bash(npm publish:*)", "Bash(supabase:*)", "Bash(wrangler:*)", "Bash(netlify:*)",
    "Bash(gh pr merge:*)", "Bash(curl:*)", "Bash(osascript:*)",
    "mcp__claude_ai_Gmail__send_message", "mcp__claude_ai_Gmail__reply",
    "mcp__claude_ai_Gmail__forward", "mcp__claude_ai_Gmail__trash_message",
    "mcp__claude_ai_Gmail__trash_thread",
    "mcp__composio__COMPOSIO_MULTI_EXECUTE_TOOL", "mcp__composio__COMPOSIO_PROXY_EXECUTE",
    "mcp__composio__COMPOSIO_REMOTE_BASH_TOOL", "Bash(render:*)", "Bash(cf:*)",
]

# Refused even if you say yes: do these at the keyboard.
NEVER_BY_VOICE = [
    r"^rm\b", r"\brm\s+-", r"git\s+push\b.*(--force|-f\b|--force-with-lease)", r"git\s+reset",
    r"git\s+clean", r"\bsupabase\s+db\b", r"drop\s+(table|database|schema)", r"\bsudo\b",
    r"gh\s+repo\s+delete", r"git\s+branch\s+-D", r"mcp__.*(trash|delete)",
    r"^osascript\b", r"\bosascript\s+-e",  # raw AppleScript can do anything; use mac_ui / messages_tool
]

# ---- projects ("Hey Jarvis, in <project>, ..."): set them in personal.py
PROJECTS = _me.PROJECTS
DEFAULT_PROJECT = next(iter(PROJECTS))

# Claude Code's long-term memory for the projects folder (one note per fact, MEMORY.md = index).
# Its index goes into every Claude request; Claude opens a note when it needs the details.
_root = str(_P(_me.PROJECTS_ROOT).expanduser().resolve())
MEMORY_DIR = _P.home() / ".claude/projects" / (_re.sub(r"[^A-Za-z0-9]", "-", _root) if _plat.IS_WIN
                                                else _root.replace("/", "-")) / "memory"

# ---- step 3: local model (Ollama) + router
OLLAMA_URL = "http://localhost:11434"
LOCAL_MODEL = "gemma4:e4b"   # 2026-11-15: 12b ballooned to 15 GB in RAM and swapped; e4b ~9 GB, ~1.3s warm
LOCAL_HISTORY_MESSAGES = 8       # local chat memory (4 back-and-forths)
LOCAL_MAX_WORDS = 30             # longer requests go to Claude
FOLLOW_UP_SEC = 120              # "and what about..." goes to whoever answered last
LIMIT_FALLBACK_MIN = 30          # if Claude's limit message has no reset time
LOCAL_SYSTEM_PROMPT = """\
You are Jarvis, {owner}'s voice assistant, answering from a small model running on his {device}.
Your reply is read aloud. Speak like a composed British AI butler: calm, brief, a touch of dry wit, "{address}" now and then. Answer in 1 to 3 short plain sentences. No markdown, lists, code, or URLs.
Write numbers the way a person says them.
His words come through speech-to-text and are sometimes misheard ("accord" for "quart", "get hub" for
"GitHub"). Silently assume the most likely intended word and answer that; never complain about it.
Your knowledge stops in January 2025. Only for things that may have changed since then (who holds an
office or title, prices, records, newest versions, sports results) say "as of early 2025" or tell him to
ask Claude. For timeless facts, how-tos, and math, just answer; never add "as of my last update".
{facts}About {owner}, his family, and his life, you know ONLY what is written above. Never invent memories,
quotes, stories, dates, or details about him or his family. If it isn't written above, say you don't know
that yet and he can say "remember that ..." to teach you.
Just answer the question. Don't add offers, follow-up suggestions, or sign-offs.
Right now it is {now}.
Only if you truly can't answer (it needs his files, projects, email, the internet, or recent events)
say so in one sentence and tell him to say "ask Claude". Never mention Claude otherwise.
"""
LOCAL_SYSTEM_PROMPT = (LOCAL_SYSTEM_PROMPT.replace("{owner}", OWNER).replace("{address}", ADDRESS)
                       .replace("{device}", _plat.DEVICE))
# Any of these words sends a request to Claude (it can do the work); plain questions go local.
WORK_WORDS = [
    "pr", "prs", "pull request", "pull requests", "commit", "commits", "push", "merge", "deploy", "branch",
    "repo", "build", "test", "tests", "file", "files", "folder", "code", "bug", "bugs", "fix", "edit",
    "change", "update", "add", "remove", "delete", "create", "make", "write", "refactor", "migration",
    "supabase", "netlify", "github", "git", "issue", "issues", "error", "errors", "log", "logs", "site",
    "website", "page", "component", "function", "email", "emails", "inbox", "gmail", "check", "run",
    "install", "review", "status", "project", "projects", "job", "jobs", "order", "orders", "customer",
    "customers", "stripe", "database", "server", "search the web", "look up", "latest", "news", "today's",
    "my", "our", "we", "weather", "forecast", "score", "scores", "stock", "stocks", "price", "prices",
    "traffic", "open now", "near me", "tonight", "tomorrow", "last night", "yesterday", "this week",
    "game", "won", "election", "released", "announced", "president", "prime minister", "ceo", "governor",
    "senator", "mayor", "king", "queen", "pope", "current", "currently", "right now", "these days", "still",
    "richest", "champion", "champions", "screen", "linkedin",
    "post", "dice", "indeed",
] + list(_me.EXTRA_WORK_WORDS)
