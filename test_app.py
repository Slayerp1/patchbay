import subprocess
import sys
from pathlib import Path

import app
import results

KEY = (("bug",), "", "", 20)

def fake(monkeypatch, names):
    calls = []
    def search(labels, language, keywords, limit, skip):
        calls.append(labels)
        return [{"issue": n, "free": True} for n in names[len(calls) - 1]], 0
    monkeypatch.setattr(app.tools(), "search_issues", search)
    return calls

def test_next_batch_is_ready_and_saved_only_when_shown(monkeypatch):
    results.clear()
    calls = fake(monkeypatch, [["a#1"], ["a#2"], ["a#3"]])
    assert [i["issue"] for i in app.find(KEY)["free"]] == ["a#1"]
    app.ahead.job.result()
    assert results.seen() == {"a#1"} and len(calls) == 2
    assert [i["issue"] for i in app.find(KEY)["free"]] == ["a#2"]
    results.clear()

def test_prepared_batch_is_not_used_when_wrong_old_or_already_seen(monkeypatch):
    results.clear()
    fake(monkeypatch, [["a#1"]] * 9)
    app.ahead.prepare(KEY); app.ahead.job.result()
    assert app.ahead.take((("other",), "", "", 20)) is None
    app.ahead.prepare(KEY); app.ahead.job.result()
    results.save([{"issue": "a#1", "free": True}])
    assert app.ahead.take(KEY) is None
    results.clear()
    app.ahead.prepare(KEY); app.ahead.job.result()
    monkeypatch.setattr(app.Ahead, "FRESH", -1)
    assert app.ahead.take(KEY) is None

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
