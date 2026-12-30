import subprocess
import sys
from pathlib import Path

import app
import results

def test_cache_round_trip():
    results.cache("k", {"x": 1})
    c = results.cache("k")
    assert c["data"] == {"x": 1} and 0 <= c["age"] < 5 and results.cache("none") is None

def test_everything_can_load_at_once():
    """The window, tray and warm-up all need the tools right after start. That once deadlocked."""
    code = ("import threading, app\n"
            "bad = []\n"
            "def go(f):\n"
            "    try: f()\n"
            "    except BaseException as e: bad.append(repr(e))\n"
            "ts = [threading.Thread(target=go, args=(f,)) for f in (app.tools, app.work, app.modules, app.Api().saved) * 4]\n"
            "[t.start() for t in ts]; [t.join(20) for t in ts]\n"
            "print(bad, any(t.is_alive() for t in ts))")
    for _ in range(3):
        r = subprocess.run([sys.executable, "-c", code], cwd=Path(__file__).parent, capture_output=True, text=True, timeout=60)
        assert r.stdout.strip() == "[] False", r.stdout + r.stderr
