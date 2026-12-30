import threading
import time

import pytest

import app
import engine
import github
import pr_helper as p
import results

KEY = (("bug",), "", "", 20)


@pytest.fixture
def fake(monkeypatch):
    """Searches give a#1, then a#2 and so on. Clear .gate to hold them halfway, after the first check."""
    results.clear()
    monkeypatch.setattr(github, "remaining", None)

    class Fake:
        calls, gate = [], threading.Event()

    def search(labels, language, keywords, limit, skip, progress):
        Fake.calls.append((tuple(labels or ()), language))
        n = len(Fake.calls)
        progress.on_list([(f"a#{n}", "One"), (f"b#{n}", "Two")])
        first, second = {"issue": f"a#{n}", "free": True}, {"issue": f"b#{n}", "free": False}
        progress.on_check(first)
        assert Fake.gate.wait(5)
        progress.check_wanted()
        progress.on_check(second)
        return [first, second], 0
    Fake.calls = []
    Fake.gate = threading.Event()
    Fake.gate.set()
    monkeypatch.setattr(app, "engine", engine.Engine(search))
    yield Fake
    Fake.gate.set()
    results.clear()
    app.store.put(searches=[])


def free(out):
    return [i["issue"] for i in out["free"]]


def test_next_batch_is_ready_and_saved_only_when_shown(fake):
    assert free(app.find(KEY)) == ["a#1"]
    app.engine.ready[KEY].wait()
    assert results.seen() == {"a#1", "b#1"} and len(fake.calls) == 2
    assert free(app.find(KEY)) == ["a#2"]


def test_changing_a_filter_starts_the_search_and_the_click_joins_it(fake):
    fake.gate.clear()
    app.engine.touch(KEY)
    out = []
    click = threading.Thread(target=lambda: out.append(app.find(KEY, run=7)))
    click.start()
    while not (now := app.engine.progress(7, 0)) or now["at"] < 2:
        time.sleep(0.01)
    # The unfinished issue is listed without a result, so it cannot be shown as free.
    assert [(i["issue"], i["result"] and i["result"]["free"]) for i in now["items"]] == [("a#1", True), ("b#1", None)]
    assert not now["done"] and app.engine.progress(6, 0) is None
    fake.gate.set()
    click.join(5)
    assert free(out[0]) == ["a#1"]


def test_half_typed_filter_is_stopped(fake):
    fake.gate.clear()
    old = app.engine.touch((("bug",), "pyth", "", 20))
    new = app.engine.touch((("bug",), "python", "", 20))
    fake.gate.set()
    with pytest.raises(RuntimeError):
        old.wait()
    new.wait()
    assert old.key not in app.engine.ready and len(old.checked) == 1 and new.usable()


def test_old_results_are_never_used(fake, monkeypatch):
    app.engine.prepare(KEY).wait()
    monkeypatch.setattr(engine, "FRESH", -1)
    assert free(app.find(KEY)) == ["a#2"]


def test_prepared_issues_the_ai_already_showed_are_skipped(fake):
    app.engine.prepare(KEY).wait()
    results.save([{"issue": "a#1", "free": True}, {"issue": "b#1", "free": False}])
    assert free(app.find(KEY)) == ["a#2"]


def test_failed_search_is_reported_and_tried_again(fake):
    def broken(*a):
        raise OSError("offline")
    good, app.engine.find = app.engine.find, broken
    app.engine.prepare(KEY)
    with pytest.raises(OSError):
        app.engine.ready[KEY].wait()
    with pytest.raises(OSError):
        app.find(KEY)
    app.engine.find = good
    assert free(app.find(KEY)) == ["a#1"]


def test_does_not_search_ahead_when_the_allowance_is_low(fake, monkeypatch):
    monkeypatch.setattr(github, "remaining", engine.RESERVE - 1)
    assert app.engine.touch(KEY) is None and not fake.calls
    assert free(app.find(KEY)) == ["a#1"]  # pressing the button still works


def test_renews_only_while_in_use(fake, monkeypatch):
    app.engine.remember(KEY)
    app.engine.touch(KEY).wait()
    monkeypatch.setattr(engine, "RENEW", -1)
    app.engine.renew()
    assert len(fake.calls) == 2
    app.engine.used -= engine.ACTIVE + 1
    app.engine.renew()
    assert len(fake.calls) == 2


def test_last_searches_are_prepared_at_the_next_start(fake):
    other = (("help wanted",), "go", "", 20)
    for k in (KEY, other, KEY):
        app.engine.remember(k)
    assert app.engine.usual() == [KEY, other]
    again = engine.Engine(app.engine.find)
    again.open()
    assert set(again.ready) == {KEY, other} and all(s.done for s in again.ready.values())
    app.store.put(searches=["broken"])
    assert again.usual() == [(("good first issue",), "", "", 20)]


def test_only_a_few_searches_are_kept(fake):
    for i in range(engine.MOST + 3):
        app.engine.prepare((("bug",), str(i), "", 20)).wait()
    assert len(app.engine.ready) == engine.MOST


ASK = {"rule": "ask-first", "badge": "Ask first", "quote": "Ask."}
STOP = {"rule": "no-prs", "badge": "No outside pull requests", "quote": "Closed."}


def test_rules_are_downloaded_once_a_day(fake, monkeypatch):
    monkeypatch.setattr(p, "graphql", lambda *a, **k: {"viewer": {"login": "me"}, "search": {
        "pageInfo": {"hasNextPage": False, "endCursor": ""}, "nodes": [{"number": 1, "title": "T", "repository": {"nameWithOwner": "r/r"}}]}})
    monkeypatch.setattr(p, "whoami", lambda: ("me", 0))
    asked = []

    def inspect(repo, n, me, with_rules):
        asked.append(with_rules)
        return p.with_rules({"issue": "r/r#1", "blockers": []}, [ASK] if with_rules else [], with_rules)
    monkeypatch.setattr(p, "inspect", inspect)
    for _ in range(2):
        r = p.search_issues(None, "", "", 20, False)[0][0]
        assert r["rules"] == [ASK] and r["free"] and r["has_guide"]
    assert asked == [True, False]


@pytest.mark.parametrize("saved,now", [([STOP], []), ([ASK], [STOP])])
def test_closed_projects_are_never_free_even_with_saved_rules(fake, monkeypatch, saved, now):
    results.save_rules({"r/r": {"rules": saved, "has_guide": True}})
    monkeypatch.setattr(p, "graphql", lambda *a, **k: {"viewer": {"login": "me"}, "search": {
        "pageInfo": {"hasNextPage": False, "endCursor": ""}, "nodes": [{"number": 1, "title": "T", "repository": {"nameWithOwner": "r/r"}}]}})
    monkeypatch.setattr(p, "whoami", lambda: ("me", 0))
    monkeypatch.setattr(p, "inspect", lambda *a: p.with_rules({"issue": "r/r#1", "title": "T", "blockers": []}, now, False))
    out = p.report(*p.search_issues(None, "", "", 20, False))
    assert not out["free"] and out["taken"] == 1 and out["no_outside_prs"] == 1
