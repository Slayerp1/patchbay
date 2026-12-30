import subprocess
import pytest
from mcp.server.mcpserver.exceptions import ToolError
import work as w

def run(cwd, *a): subprocess.run(["git", *a], cwd=cwd, check=True, capture_output=True)

@pytest.fixture
def code(tmp_path, monkeypatch):
    """A real clone with a real local 'GitHub' to push to."""
    up, folder = tmp_path / "up", tmp_path / "clone"
    up.mkdir(); run(up, "init", "-q", "-b", "main"); (up / "a.txt").write_text("one\n")
    run(up, "add", "."); run(up, "-c", "user.name=x", "-c", "user.email=x@x", "commit", "-qm", "first")
    run(tmp_path, "clone", "-q", str(up), str(folder)); run(folder, "config", "user.name", "me"); run(folder, "config", "user.email", "1+me@users.noreply.github.com")
    run(folder, "checkout", "-qb", "fix-7")
    w.db().execute("DELETE FROM work")
    w.db().execute("INSERT INTO work VALUES(?,'o/r',7,'issue','fix-7','main','','','','','open',1)", (str(folder),))
    sent, real = [], w.git
    def git(f, *a, **k):
        return real(f, *[str(up) if str(x).startswith("https://github.com/") else x for x in a], **k)
    monkeypatch.setattr(w, "git", git)
    monkeypatch.setattr(w, "me", lambda: {"login": "me", "email": "e"})
    monkeypatch.setattr(w, "fork_of", lambda repo, login: "me/r")
    monkeypatch.setattr(w, "rest", lambda m, p, d=None, *a: sent.append((m, p, d)) or {"html_url": "https://github.com/o/r/pull/9"})
    return type("C", (), dict(folder=folder, f=str(folder), up=up, sent=sent, row=lambda self=None: w.item(str(folder))))

def test_publish_pushes_and_opens(code):
    (code.folder / "a.txt").write_text("two\n"); (code.folder / "new.txt").write_text("n\n")
    w.draft_pull_request(code.f, "Fix it", "Fixes #7")
    assert not code.sent and "fix-7" not in subprocess.run(["git", "branch"], cwd=code.up, capture_output=True, text=True).stdout
    s = w.snapshot(code.row())
    assert s["files"] == ["a.txt", "new.txt"]
    r = w.publish(code.f, s["tree"], "Fix it", "Fixes #7", True)
    assert r == {"url": "https://github.com/o/r/pull/9", "opened": True}
    assert code.sent == [("POST", "/repos/o/r/pulls", {"title": "Fix it", "body": "Fixes #7", "head": "me:fix-7", "base": "main"})]
    log = subprocess.run(["git", "log", "-1", "--format=%s %ae", "fix-7"], cwd=code.up, capture_output=True, text=True).stdout
    assert log == "Fix it 1+me@users.noreply.github.com\n"
    (code.folder / "a.txt").write_text("three\n")  # a later push updates the same pull request
    assert not w.publish(code.f, w.snapshot(code.row())["tree"], "More", "", True)["opened"] and len(code.sent) == 1

def test_push_only(code):
    (code.folder / "a.txt").write_text("two\n")
    assert w.publish(code.f, w.snapshot(code.row())["tree"], "t", "", False)["url"].endswith("me/r/tree/fix-7") and not code.sent

def test_code_that_changed_after_review_is_refused(code):
    (code.folder / "a.txt").write_text("two\n"); tree = w.snapshot(code.row())["tree"]
    (code.folder / "a.txt").write_text("evil\n")
    with pytest.raises(ToolError, match="changed after"):
        w.publish(code.f, tree, "t", "", True)
    assert not code.sent

@pytest.mark.parametrize("name,text", [(".env", "A=1"), ("k/id_rsa", "x"), ("c.txt", "t = ghp_" + "a" * 36), ("c.txt", "-----BEGIN RSA PRIVATE KEY-----")])
@pytest.mark.parametrize("committed", [False, True])
def test_secrets_are_refused(code, name, text, committed):
    p = code.folder / name; p.parent.mkdir(exist_ok=True); p.write_text(text)
    if committed: run(code.folder, "add", "-A"); run(code.folder, "commit", "-qm", "x")
    with pytest.raises(ToolError, match="Not published"):
        w.publish(code.f, w.snapshot(code.row())["tree"], "t", "", True)
    assert not code.sent

def test_secret_removed_in_a_later_commit_is_still_refused(code):
    (code.folder / "c.txt").write_text("ghp_" + "a" * 36); run(code.folder, "add", "-A"); run(code.folder, "commit", "-qm", "x")
    (code.folder / "c.txt").write_text("clean")
    with pytest.raises(ToolError, match="access key"):
        w.publish(code.f, w.snapshot(code.row())["tree"], "t", "", True)

def test_env_example_is_fine():
    assert not w.SECRET_FILE.search(".env.example") and w.SECRET_FILE.search("x/.env.local")

def test_review_leaves_staging_alone(code):
    (code.folder / "n.txt").write_text("x"); w.snapshot(code.row())
    assert subprocess.run(["git", "status", "--porcelain"], cwd=code.folder, capture_output=True, text=True).stdout == "?? n.txt\n"

def test_nothing_to_publish(code):
    with pytest.raises(ToolError, match="no changes"):
        w.draft_pull_request(code.f, "t", "b")

def test_comment_draft_goes_out_once(monkeypatch):
    sent = []
    monkeypatch.setattr(w, "rest", lambda *a: sent.append(a) or {"html_url": "u"})
    d = w.draft_comment("a/b", 1, "hello")["draft"]
    assert not sent and w.waiting()["comments"][0]["text"] == "hello"
    assert w.post_comment("a/b", 1, "hello!", d) == "u"
    with pytest.raises(ToolError, match="already"):
        w.post_comment("a/b", 1, "hello!", d)
    assert len(sent) == 1
    with pytest.raises(ToolError, match="access key"):
        w.post_comment("a/b", 1, "ghp_" + "a" * 36)

def test_failed_comment_stays_a_draft(monkeypatch):
    def fail(*a): raise ToolError("no")
    monkeypatch.setattr(w, "rest", fail)
    d = w.draft_comment("a/b", 2, "x")["draft"]
    with pytest.raises(ToolError): w.post_comment("a/b", 2, "x", d)
    assert any(c["id"] == d for c in w.waiting()["comments"])

def test_inbox_merges_replies_and_notifications(monkeypatch):
    say = lambda who, at, body="hi", kind="User": {"body": body, "createdAt": at, "author": {"login": who, "__typename": kind}}
    pr = lambda n, *c: {"number": n, "title": f"t{n}", "url": f"u{n}", "state": "OPEN", "repository": {"nameWithOwner": "a/b"},
                        "comments": {"nodes": list(c)}, "reviews": {"nodes": []}}
    monkeypatch.setattr(w, "graphql", lambda *a, **k: {"viewer": {"login": "me", "pullRequests": {"nodes": [
        pr(1, say("bob", "2026-01-02", "<!-- x -->please fix")), pr(2, say("bob", "2026-01-02"), say("me", "2026-01-03")),
        pr(3, say("ci", "2026-01-02", kind="Bot")), pr(4, say("amy", "2026-01-05"))]}}})
    note = lambda i, n, unread: {"id": i, "subject": {"title": "T", "type": "PullRequest", "url": f"https://api.github.com/repos/a/b/pulls/{n}"},
                                 "repository": {"full_name": "a/b"}, "reason": "review_requested", "updated_at": "2026-01-04", "unread": unread}
    monkeypatch.setattr(w, "rest", lambda *a, **k: [note("5", 1, False), note("6", 9, True)])
    w.store.put(seen={})
    r = w.inbox()
    assert [(i["number"], i["unread"]) for i in r["items"]] == [(4, True), (9, True), (1, False)] and r["items"][2]["text"] == "please fix"
    w.mark_read("", "u4", "2026-01-05")
    assert w.inbox()["unread"] == 1

def test_ai_cannot_send():
    import asyncio, pr_helper
    names = {t.name for t in asyncio.run(pr_helper.mcp.list_tools())}
    assert names == {"find_issues", "check_issue", "contribution_rules", "my_prs", "my_stats", "inbox", "read_conversation",
                     "draft_comment", "start_work", "draft_pull_request"}
