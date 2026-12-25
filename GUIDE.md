# The Jarvis guide

Everything Jarvis can do, every command it understands, and how to train it to know you.
New here? Install first (see the [README](README.md)), then come back.
It works the same on a Mac and on Windows; the few differences are marked **Mac** or **Windows**.

- [How it works](#how-it-works)
- [Everything you can say](#everything-you-can-say)
- [Training Jarvis to know you](#training-jarvis-to-know-you)
- [Your morning: briefing, top three, business numbers](#your-morning)
- [Safety: what it will and won't do](#safety)
- [Settings worth knowing](#settings-worth-knowing)
- [Troubleshooting](#troubleshooting)

---

## How it works

```
You: "Hey Jarvis"  ->  wake word heard (openWakeWord, on your computer)
                   ->  chime, you talk, Whisper turns it into text (on your computer)
                   ->  Jarvis decides who answers:
                         simple questions        -> small local model (Ollama), free, about a second
                         real work / your files  -> Claude Code, in the project you're working on
                         built-in commands       -> Jarvis itself (time, calendar, reminders, your list...)
                   ->  the answer is spoken (Kokoro voice, on your computer) and shown on the HUD
```

Only the requests that need Claude leave your computer, and they go through your own Claude Code login.
Everything Jarvis hears and says is written to `logs/YYYY-MM-DD.log`, so you can always check what it understood.

---

## Everything you can say

Start every request with **"Hey Jarvis"**. Natural wording works; these are examples, not exact phrases.

### Work (Claude Code)
| Say | What happens |
|---|---|
| "In the website, how many pull requests are open?" | switches to that project, asks Claude Code there |
| "Now fix the header too" | continues the same conversation in that project |
| "Switch to the website" | changes project without asking anything |
| "Where am I?" | says which project you're in |
| "New conversation" | starts that project's Claude chat fresh |
| "Merge pull request 12" | does the safe checks, then asks you out loud before merging |
| "Think hard about why the build is slow" | that one request goes to Claude's biggest model |
| "Ask Claude what the weather API returns" | forces Claude even for a simple question |
| "Look at this" / "What's on my screen?" | takes a screenshot and answers about it |
| "Open a terminal" | opens Terminal (Mac) or Windows Terminal / PowerShell in the current project folder |
| "Stop" / "Cancel" | stops whatever Claude is doing |

### Your day
| Say | What happens |
|---|---|
| "Brief me" | calendar, important email, pull requests, business numbers, then your **top three** for today |
| "What's my top three?" / "What should I work on today?" | reads today's list (no Claude needed) |
| "Done with number two" / "I finished the invoice one" | crosses it off |
| "Kill number three" / "Drop the newsletter one" | removes it for good |
| "Debrief me" / "What did I get done today?" | what you shipped today, and what's on tomorrow |
| "What's on my calendar?" / "What's my day tomorrow?" | read straight from the Mac Calendar app (**Mac** only for now) |
| "Remind me at 3 to call Sam" / "Remind me in 20 minutes to check the oven" | spoken reminder |
| "Every weekday at 9, check my pull requests" | a recurring task, run as if you'd said it |
| "What's scheduled?" / "Cancel the reminder about Sam" / "Move my briefing to 7" | manage reminders |

### Email, texts, apps
| Say | What happens |
|---|---|
| "Any email from Sam this week?" | searches your Gmail (via Claude's Gmail connector) |
| "Reply to Sam and say Thursday works" | writes it, reads you a summary, asks "Send it?" |
| "Text Mom that I'm on my way" | finds the number, reads it back, asks before sending (**Mac**: Messages) |
| "Open Safari" / "Open Notepad" / "Open github.com" | opens apps and sites |
| "Make a new note in Notes" | operates other Mac apps through their menus and shortcuts (**Mac** only for now) |

### Quick questions (local model, free, private)
| Say | What happens |
|---|---|
| "What's the capital of Peru?" | answered by the local model in about a second |
| "Quick question, how many ounces in a cup?" | forces the local model |
| "Who's my sister?" | answered from your profile, locally |
| "What time is it?" | instant |

### Controlling Jarvis
| Say | What happens |
|---|---|
| "Private mode on" / "Private mode off" | nothing leaves your computer while it's on (no Claude, no file changes) |
| "Go quiet" / "Wake up" | stops listening for anything but "wake up" |
| "Conversation mode on" / "off" | keeps listening a few seconds after each answer, so you can skip "Hey Jarvis" |
| "Use voice two" (one to four: George, Lewis, Daniel, Fable) | changes the voice and saves it |
| "Maximize" / "Minimize" | big dashboard or small HUD |
| "Which microphone are you using?" | names the input device |
| "Status" / "Which brain are you using?" | private mode, Claude limit, current project |
| "How much have you used?" | Claude usage today and in the last five hours |
| "Show the log" | opens today's conversation log |

### On your iPad, full screen
Your Mac does the thinking; the iPad is the face, the ears and the voice. Both must be on the same Wi-Fi.
Tested on an iPad Pro (M5) with a Mac. Not tested on other tablets, or with Windows (it needs `openssl` there).

1. On the Mac, in the jarvis folder, copy your private link. It has your code in it, so don't share it or film it:
   ```
   echo "https://$(scutil --get LocalHostName).local:8767/#k=$(cat .remote_token)" | pbcopy
   ```
2. Open it in Safari on the iPad. Safari warns that the connection is not private, because your Mac made its own
   certificate. Check that the address is your Mac's, then tap **Show Details**, **visit this website**.
3. Tap **Start Jarvis**, allow the microphone, and say "Hey Jarvis, what time is it?"

If Safari can't find the server, use the Mac's number in place of its name:
```
echo "https://$(ipconfig getifaddr $(route -n get default | awk '/interface/{print $2}')):8767/#k=$(cat .remote_token)" | pbcopy
```

Good to know:
- While the page is open, the Mac's microphone is off and the Mac stays awake. Closing a MacBook's lid can still put it to sleep.
- The iPad sends sound to your Mac the whole time the page is open, so it can catch "Hey Jarvis". Close it for private talks.
- Voice match doesn't cover the iPad: anyone who says "Hey Jarvis" to it gets an answer. Risky things still ask for a yes.
- **See-through** shows the iPad's back camera behind the dashboard. The picture stays on the iPad.
- For your own look, add `hud/ipad_bg.jpg` (wallpaper) and `hud/ipad_logo.png` (logo). For different words under the
  dial on the iPad only, add `IPAD_LABEL = "YOUR NAME · Systems"` to `personal.py` and restart.
- Not working? `logs/console.log` has lines that start with `iPad`.

### From a Shortcut on your iPhone or iPad
An Apple Shortcut can send text to `http://<your-computer>.local:8766/ask` with the header `X-Jarvis-Key` set to the
contents of `.remote_token` (created on first run). The reply comes back as text. Use `/ask.wav` to get it in Jarvis's
own voice. Same safety rules: risky things come back as a question, and you send "yes" as the next request.
On Windows, allow Python through the firewall (private networks) when asked.

---

## Training Jarvis to know you

Jarvis doesn't need a training run. It learns from two files and from what you tell it, and gets better every
time you correct it. Do these in order; the first three take about fifteen minutes and make the biggest difference, and voice match takes five more.

### 1. Tell it who you are (`personal.py`)
Created by the installer from `personal_example.py`. Fill in:
- `OWNER` and `ADDRESS`: your first name, and how it addresses you ("sir", "boss", your name).
- `PROJECTS`: your project folders, each with **aliases**, the ways speech-to-text might mishear the name.
  If you say "Nexus" and the log shows "next us", add "next us" as an alias.
- `WEATHER` and `LAUNCHERS`: your city (just its name, like "Dallas, Texas") and the dashboard buttons.
- `BRIEFING_GITHUB` and `BRIEFING_PEOPLE`: which pull requests and whose emails the briefing checks.

Then run `./restart.sh` (Mac) or `restart.bat` (Windows).

### 2. Write your profile (`profile.md`)
Plain words, read on every request. Sections marked **LOCAL** also go to the small local model, so keep those short.
- **About me**: name, what you do, your city.
- **People**: one line per person ("Sam: my business partner, Sam Lee, sam@example.com").
  Add `answer exactly: "..."` to make Jarvis repeat a set reply word for word.
- **Accounts**: which email, GitHub account, and so on to use for what.
- **Projects**: what each project is, its live site, anything Claude should know.
- **How to use my tools**: your house rules ("always open a pull request, never push to main").

### 3. Teach it by talking
- **"Hey Jarvis, remember that my sister's name is Maria."** Saved under *Remembered* in `profile.md`.
- **Correct it.** If the local model gets something wrong, start your next sentence with "Actually...":
  "Actually, Maria lives in Denver." The correction is saved and the wrong answer is forgotten.
- **Use the list.** Say "done" or "kill" for each item in your top three. Jarvis carries over what you skip and
  puts anything ignored for 3 days first, so the list it gives you reflects what you actually do.

### 4. Teach it names it mishears or mispronounces
- **Hearing:** add names, products and jargon you say often to `EXTRA_VOCAB` in `personal.py`
  (e.g. `"Siobhan, Supabase, Kubernetes"`). Whisper then expects those words.
- **Speaking:** if the voice says a name wrong, respell it in `SAY_AS`: `{"Siobhan": "Shiv-awn"}`.
  For fine control, `PRONOUNCE` maps the voice's sounds to the ones you want (advanced; IPA).
- Check `logs/YYYY-MM-DD.log` after a day of use: every "heard:" line shows exactly what it understood.
  Anything it keeps getting wrong goes into `EXTRA_VOCAB` or a project's aliases.

### 5. Voice match: wake for your voice only (5 minutes)
Run `./train_voice.sh` in Terminal (Mac), or double-click `train_voice.bat` (Windows). You say "Hey Jarvis" 15 times after a beep, then read 10 short sentences.
Jarvis also makes its own "not you" examples (other built-in voices, and its own voice, saying "Hey Jarvis"),
trains a small voice check on top of the wake word, tests it on takes it didn't train on, and restarts.
After that, the TV, a video, other people, or Jarvis's own voice saying "Hey Jarvis" shouldn't wake it.
- Your recordings stay in `voice/` on your computer. Re-run it after changing mic or room.
- Misses you sometimes? Lower `VOICE_MATCH_THRESHOLD` in `config.py` (0.65 -> 0.5), or re-record somewhere quieter.
- Turn it off with `VOICE_MATCH = False`.

### 6. Tune the wake word to your room
- Wakes up by accident (TV, other people)? Raise `WAKE_THRESHOLD` in `config.py` (0.5 -> 0.6 or 0.7).
- Misses you? Lower it (0.5 -> 0.4), move the mic closer, or pick a better mic (Mac: System Settings > Sound > Input; Windows: Settings > System > Sound > Input).
- `REQUIRE_HEY = True` makes it answer "Hey Jarvis" only, not a bare "Jarvis" (fewer false wakes).
- `END_SILENCE_SEC` is how long a pause means you're done talking. Raise it if Jarvis cuts you off mid-sentence.

### 7. Give it your own tools and rules
- `EXTRA_PROMPT`: extra instructions for Claude, in plain text ("my invoices are in ~/Documents/Invoices").
- `EXTRA_ALLOWED_TOOLS`: commands Claude may run without asking, e.g. `"Bash(/path/to/my_script.py status)"`.
- `EXTRA_WORK_WORDS`: words that should always go to Claude instead of the local model ("homework", "client").

### 8. Connect your business (optional)
Add your shop to `BUSINESSES` in `personal.py` and your keys to `.env` (both stay on your computer). The briefing
then starts with yesterday's sales, the month so far against last month, and site visits. Details below.

---

## Your morning

### The briefing
"Brief me", or let the default schedule run it every morning at 8 ("move my briefing to 7" to change it).
In order: your calendar, important unread email (plus anyone in `BRIEFING_PEOPLE`), business numbers, open pull
requests, and then **your top three actions for today**, ranked:
1. Anything broken, or blocking money, customers or a client.
2. Something that's working and deserves more of your time.
3. A slow leak worth fixing.

### The accountability loop
The top three are saved (`actions.json`, on your computer only) and come back tomorrow if you didn't finish them.
Anything still open after **3 days** goes first in every briefing, with how long it has waited, until you say
"done with number one" or "kill number one". The HUD shows today's list above the conversation.

### Business numbers
Read-only: Jarvis can look, never change anything.
1. **Stripe**: in the Stripe dashboard, Developers > API keys > Create restricted key, with **PaymentIntents: Read**
   and nothing else. Put it in `.env` as `MYSHOP_STRIPE_KEY=rk_live_...`.
2. **Site visits** (if your site uses Cloudflare Web Analytics): create a Cloudflare API token with
   **Account Analytics: Read**, put it in `.env` as `MYSHOP_CF_TOKEN=...`, and note your account id.
3. In `personal.py`:
   ```python
   BUSINESSES = [{"name": "My Shop", "stripe_key_env": "MYSHOP_STRIPE_KEY",
                  "cf_token_env": "MYSHOP_CF_TOKEN", "cf_account": "<account id>", "host": "myshop.com"}]
   ```
4. Test it: `.venv/bin/python business.py`, then `./restart.sh`
   (Windows: `.venv\Scripts\python business.py`, then `restart.bat`).

Jarvis never guesses a number. If Stripe or Cloudflare doesn't answer, the briefing says that part is unavailable.
Recording a video? Set `BUSINESS_DEMO = True` and the briefing reads made-up numbers instead of your real ones.

---

## Safety

Claude Code can read, edit, build and commit on its own. These are blocked until **you say yes out loud** to
that exact action: git push, merging or closing pull requests, deploys, sending email or texts, posting.
Jarvis reads the action back ("Merge PR twelve into main? Say yes or no."), and anything other than a clear
yes cancels it or changes the plan.

Never done by voice, even with a yes: deleting files, force pushes, `git reset`, database migrations, `sudo`.
Those are left for you at the keyboard. The lists live in `config.py` (`ALLOWED_TOOLS`, `DISALLOWED_TOOLS`,
`NEVER_BY_VOICE`), so you can read exactly what it may do.

Private things never leave your computer: `personal.py`, `profile.md`, `.env`, `actions.json`, `schedule.json` and
your logs are all in `.gitignore`.

---

## Settings worth knowing

All in `config.py`; run `./restart.sh` (Mac) or `restart.bat` (Windows) after changing one.

| Setting | Default | What it does |
|---|---|---|
| `CLAUDE_MODEL` | `"sonnet"` | model for normal requests |
| `CLAUDE_HARD_MODEL` | `"opus"` | model for "think hard" |
| `LOCAL_MODEL` | `"gemma4:e4b"` | the local model (Ollama) for quick questions |
| `KOKORO_VOICE` | `"bm_george"` | the voice (or say "use voice two") |
| `WAKE_THRESHOLD` | `0.5` | wake word sensitivity |
| `VOICE_MATCH` / `VOICE_MATCH_THRESHOLD` | `True` / `0.65` | wake for your voice only (after voice training) |
| `CLAUDE_5H_BUDGET_USD` | `10.0` | the HUD's five-hour spend meter; warns at 80% |
| `SHOW_HUD` / `SHOW_MENUBAR` | `True` | the on-screen HUD and the Mac menu bar icon (Windows uses the tray icon) |
| `LIVE_WALLPAPER` | `True` | animated dashboard desktop background (**Mac** only) |

---

## Troubleshooting

| Problem | Fix |
|---|---|
| Never hears "Hey Jarvis" | Mac: System Settings > Privacy & Security > Microphone: allow Python. Windows: Settings > Privacy & security > Microphone: turn on "Let desktop apps access your microphone". Then lower `WAKE_THRESHOLD`. |
| Wakes up on its own | Run voice training (`./train_voice.sh` or `train_voice.bat`). Or raise `WAKE_THRESHOLD`; keep `REQUIRE_HEY = True`. |
| Hears the wrong words | Check the log, add the words to `EXTRA_VOCAB` or the project's aliases. |
| Says a name wrong | Add it to `SAY_AS`. |
| "Calendar: not available" | Mac: Privacy & Security > Calendars: allow Python. Windows: the calendar isn't connected yet. |
| Can't operate other apps | Mac: Privacy & Security > Accessibility: allow Python. |
| "Look at this" fails | Mac: Privacy & Security > Screen Recording: allow Python. |
| Claude limit reached | Jarvis switches to the local model and tells you when Claude is back. |
| No tray icon (Windows) | Run `restart.bat`. Check the clock area's hidden icons (the ^ arrow). |
| Speech to text is slow (Windows) | Without an Nvidia card it uses a smaller model on the processor. In `config.py`, under `if _plat.IS_WIN:`, set `WHISPER_MODEL = "base.en"` for speed, or install NVIDIA's CUDA 12 and cuDNN 9 for the big model. |
| Anything else | Watch it live: `./stop.sh && ./run.sh` (Mac) or `stop.bat` then `run.bat` (Windows). Errors are in `logs/console.log`. |
