"""Compare local models on speed + answer quality. Usage: .venv/bin/python bench_local.py model1 model2 ..."""
import json
import sys
import time
import urllib.request

import config as C
import plat as P

QUESTIONS = [
    "What year is your training knowledge from? Just the year.",
    "Who won the 2024 US presidential election?",
    "How many ounces are in a quart?",
    "Explain what a webhook is.",
    "How do I center a div in CSS?",
    "What's a good substitute for buttermilk?",
    "Tell me a joke.",
    "What is 17 times 23?",
]
SYSTEM = C.LOCAL_SYSTEM_PROMPT.format(now=P.now_str("%A, %B %-d, %Y"), facts="")


def ask(model: str, q: str) -> tuple[str, float]:
    body = {"model": model, "stream": False, "keep_alive": "10m", "think": False,
            "options": {"num_predict": 220, "temperature": 0.4},
            "messages": [{"role": "system", "content": SYSTEM}, {"role": "user", "content": q}]}
    t = time.time()
    req = urllib.request.Request(f"{C.OLLAMA_URL}/api/chat", json.dumps(body).encode(),
                                 {"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=180) as r:
        out = json.loads(r.read())["message"]["content"].strip()
    return out, time.time() - t


for model in sys.argv[1:]:
    ask(model, "Say ready.")  # load into memory first
    times = []
    print(f"\n=== {model}")
    for q in QUESTIONS:
        a, s = ask(model, q)
        times.append(s)
        print(f"{s:4.1f}s  {q}\n       {a}")
    print(f"--- average {sum(times)/len(times):.1f}s")
