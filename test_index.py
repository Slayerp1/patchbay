import time

import pytest

import index
import pr_helper as p
import results


@pytest.fixture
def ix():
    calls = []

    def load(label, language):
        calls.append((label, language))
        if language == "Go":
            raise OSError("offline")
        return "me", [(f"{language or 'any'}/r", n, "T") for n in range(100)]
    i = index.Index(load)
    i.calls = calls
    i.update()
    yield i
    results._db().execute("DROP TABLE IF EXISTS cache")


def test_names_and_places():
    assert index.name(" PY ") == "Python" and index.name("Zig") == "zig"
    assert index.spot(["Help Wanted"], "js") == "help wanted|javascript" and index.spot([], "") == "good first issue|"
    assert index.spot(["bug"], "python") is None and index.spot(["good first issue", "bug"], "") is None
    assert index.spot(["good first issue"], "pyth") is None


def test_list_comes_from_this_computer(ix):
    me, found = ix.find(("good first issue",), "python", "", 20, {"Python/r#0"})
    assert me == "me" and len(found) == 20 and ("Python/r", 0) not in found and ("Python/r", 20) in found


def test_asks_github_when_the_list_cannot_answer(ix):
    label = ("good first issue",)
    assert ix.find(label, "python", "security", 20, set()) is None
    assert ix.find(("bug",), "python", "", 20, set()) is None
    assert ix.find(label, "go", "", 20, set()) is None  # its download failed
    assert ix.find(label, "python", "", 20, {f"Python/r#{n}" for n in range(81)}) is None  # only 19 left
    ix.when[index.spot(label, "python")] = time.time() - index.USABLE - 1
    assert ix.find(label, "python", "", 20, set()) is None


def test_only_due_lists_are_updated_and_the_index_survives_a_restart(ix):
    n = len(ix.calls)
    ix.update()
    assert ix.calls[n:] == [("good first issue", "Go"), ("help wanted", "Go")]
    again = index.Index(ix.load)
    again.restore()
    assert again.find((), "rust", "", 20, set())[0] == "me"


def test_hidden_projects_stay_out(ix):
    index.store.put(hidden=["Python/r"])
    assert ix.find((), "python", "", 20, set()) is None
    index.store.put(hidden=[])


def test_more_than_50_open_pull_requests_are_still_read(monkeypatch):
    asked = []

    def fake(q, *a, **v):
        asked.append(v.get("c"))
        n = 0 if len(asked) == 1 else 50
        return {"repository": {"pullRequests": {"totalCount": 80, "pageInfo": {"endCursor": "X"}, "nodes": list(range(n, min(80, n + 50)))}}}
    monkeypatch.setattr(p, "graphql", fake)
    assert p.fetch("a/b", 1)["pullRequests"]["nodes"] == list(range(80)) and asked == [None, "X"]
