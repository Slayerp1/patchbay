import copy
import pytest
from mcp.server.mcpserver.exceptions import ToolError
import pr_helper as p

def repo(**issue):
    i = dict(title="t", url="u", state="OPEN", locked=False, createdAt="2026-01-01", assignees={"nodes": []},
             labels={"nodes": []}, comments={"totalCount": 0, "nodes": []}, timelineItems={"nodes": []})
    i.update(issue)
    return dict(nameWithOwner="a/b", isArchived=False, stargazerCount=1, pushedAt="2026-01-01T0",
                pullRequests={"totalCount": 0, "nodes": []}, issue=i)

def said(body, who="bob", kind="User"):
    return {"totalCount": 1, "nodes": [{"body": body, "createdAt": "2026-01-02T0", "author": {"login": who, "__typename": kind}}]}

def test_plain_issue_is_free():
    assert p.judge(repo(), 7, "me")["free"]

@pytest.mark.parametrize("body", ["I'll take this", "I\u2019ll take this one", "I'd like to work on this", "can I work on it?",
    "Please assign me", "assign this to me", "Working on it", "/assign", "I would love to work on this", "Could I please take this?",
    "I'm on it", "opened #35 for this"])
def test_claims_block(body):
    assert not p.judge(repo(comments=said(body)), 7, "me")["free"]

@pytest.mark.parametrize("body", ["This is still broken", "Contributions welcome!", "It works for me on Linux"])
def test_ordinary_comments_do_not_block(body):
    assert p.judge(repo(comments=said(body)), 7, "me")["free"]

def test_own_and_bot_claims_do_not_block():
    r = p.judge(repo(comments=said("I'll take this", "me")), 7, "me")
    assert r["free"] and r["notes"]
    assert p.judge(repo(comments=said("comment /assign or say assign me", "x", "Bot")), 7, "me")["free"]

@pytest.mark.parametrize("pr,free", [
    (dict(title="x", body="Fixes #7", headRefName="z"), False), (dict(title="x", body="Fixes #77", headRefName="z"), True),
    (dict(title="x", body=None, headRefName="fix-7"), False), (dict(title="x", body="", headRefName="fix-70"), True)])
def test_unlinked_open_pr(pr, free):
    r = repo(); r["pullRequests"]["nodes"] = [{**pr, "url": "pr", "author": None}]
    assert p.judge(r, 7, "me")["free"] is free

@pytest.mark.parametrize("state,free", [("OPEN", False), ("CLOSED", True), ("MERGED", True)])
@pytest.mark.parametrize("key", ["source", "subject"])
def test_timeline_pr(key, state, free):
    r = p.judge(repo(timelineItems={"nodes": [{key: {"url": "pr", "state": state, "author": None}}, {key: {}}]}), 7, "me")
    assert r["free"] is free

def test_closed_assigned_archived():
    r = repo(state="CLOSED", locked=True, assignees={"nodes": [{"login": "z"}]}); r["isArchived"] = True
    assert len(p.judge(r, 7, "me")["blockers"]) == 4

PR = dict(id="i", number=1, title="t", url="u", createdAt="2026-01-01T0", isDraft=False, mergeable="MERGEABLE", reviewDecision=None,
          repository={"nameWithOwner": "a/b"}, commits={"nodes": [{"commit": {"statusCheckRollup": None}}]},
          comments={"nodes": []}, reviews={"nodes": []})

def test_triage():
    assert p.triage(PR, "me")["needs"] == []
    x = copy.deepcopy(PR)
    x.update(mergeable="CONFLICTING", reviewDecision="CHANGES_REQUESTED", comments=said("please fix"))
    x["commits"]["nodes"][0]["commit"]["statusCheckRollup"] = {"state": "FAILURE"}
    assert len(p.triage(x, "me")["needs"]) == 4
    assert p.triage({**PR, "comments": said("done", "me")}, "me")["needs"] == []
    assert p.triage({**PR, "comments": said("hi", "ci", "Bot")}, "me")["needs"] == []

def test_summarise():
    pr = lambda repo, state, merged=None: {"state": state, "mergedAt": merged, "repository": {"nameWithOwner": repo, "stargazerCount": 5}}
    s = p.summarise([pr("a/a", "MERGED", "2026-12-20T1"), pr("a/a", "MERGED", "2026-01-01T1"), pr("b/b", "OPEN"), pr("b/b", "CLOSED")], "2026-12-01")
    assert (s["merged"], s["open"], s["closed"], s["merge_rate_percent"], s["merged_last_30_days"], s["projects_merged_into"]) == (2, 1, 1, 67, 1, 1)
    assert s["projects"][0]["project"] == "a/a"
    assert p.summarise([], "2026-12-01")["merge_rate_percent"] is None

def test_missing_github_cli_is_explained(monkeypatch):
    monkeypatch.setattr(p.subprocess, "run", lambda *a, **k: (_ for _ in ()).throw(FileNotFoundError()))
    with pytest.raises(ToolError, match="cli.github.com"):
        p.gh("api", "user")

def test_pace():
    assert "warning" not in p.pace(p.DAILY_LIMIT - 1) and "51" in p.pace(51)["warning"]

def test_hidden_projects_are_left_out(monkeypatch):
    seen = []
    def fake(query, about="", area="", **v):
        seen.append(v.get("q", ""))
        return {"viewer": {"login": "me"}, "search": {"pageInfo": {"hasNextPage": False, "endCursor": "x"},
                           "nodes": [{"number": 1, "title": "T", "repository": {"nameWithOwner": r}} for r in ("a/a", "b/b")]}}
    monkeypatch.setattr(p, "graphql", fake)
    monkeypatch.setattr(p, "whoami", lambda: ("me", 0))
    monkeypatch.setattr(p, "inspect", lambda repo, n, me, *a: {"issue": repo, "free": True})
    p.store.put(hidden=["a/a"])
    assert [x["issue"] for x in p.find_issues()["free"]] == ["b/b"] and "-repo:a/a" in seen[0]
    p.store.put(hidden=[])

def test_second_search_gives_new_issues_and_results_are_saved(monkeypatch):
    p.results.clear()
    def fake(query, about="", area="", q="", c="0"):
        start = int(c)
        return {"viewer": {"login": "me"}, "search": {"pageInfo": {"hasNextPage": start < 200, "endCursor": str(start + 100)},
                           "nodes": [{"number": n, "title": "T", "repository": {"nameWithOwner": "a/b"}} for n in range(start, start + 100)]}}
    monkeypatch.setattr(p, "graphql", fake)
    monkeypatch.setattr(p, "whoami", lambda: ("me", 0))
    monkeypatch.setattr(p, "inspect", lambda repo, n, me, *a: {"issue": f"{repo}#{n}", "free": n % 2 == 0})
    runs = [{x["issue"] for x in p.find_issues(limit=90, skip_seen=True)["free"]} for _ in range(4)]
    assert [len(r) for r in runs] == [45, 45, 45, 15]
    assert len(set.union(*runs)) == 150 == len(p.results.saved())
    assert p.find_issues(limit=90, skip_seen=True)["checked"] == 0
    p.results.save([{"issue": "a/b#0", "free": False}])
    assert len(p.results.saved()) == 149
    p.results.clear()
    assert p.find_issues(limit=20, skip_seen=True)["checked"] == 20

def test_export(tmp_path):
    p.results.clear()
    p.results.save([{"issue": "a/b#1", "free": True, "title": '=HYPERLINK("x")', "url": "u", "stars": 3, "created": "2026-01-01",
                     "labels": ["bug", "caf\u00e9"], "rules": [{"badge": "Ask first"}]}])
    assert p.results.export(str(tmp_path / "x.csv")) == 1
    import csv
    rows = list(csv.reader(open(tmp_path / "x.csv", encoding="utf-8-sig", newline="")))
    assert rows[1][1].startswith("'=") and rows[1][3] == "3" and rows[1][6] == "bug, caf\u00e9" and rows[1][7] == "Ask first"
    p.results.clear()

@pytest.mark.parametrize("bad", ["a", "a/b/c", "-x/y", "a/b?x=1", "a b/c"])
def test_bad_repo(bad):
    with pytest.raises(ToolError):
        p.check_repo(bad)

def test_github_setting_closes_a_project_except_to_its_own_people():
    text = {"f0": {"text": "We do not accept pull requests."}}
    def got(**repo):
        return [r["rule"] for r in p.rule_badges(repo)]
    assert got(pullRequestCreationPolicy="COLLABORATORS_ONLY", viewerPermission="READ") == ["no-prs"]
    assert got(hasPullRequestsEnabled=False) == ["no-prs"]
    assert got(pullRequestCreationPolicy="ALL", hasPullRequestsEnabled=True) == []
    assert got(**text) == ["no-prs"] and got(**text, viewerPermission="WRITE") == []
    assert got(pullRequestCreationPolicy="COLLABORATORS_ONLY", viewerPermission="ADMIN") == []

def test_every_rule_file_is_asked_for_by_name(monkeypatch):
    asked = []
    def fake(q, *a, **v):
        asked.append(q)
        return {"repository": {"pullRequests": {"totalCount": 0}}}
    monkeypatch.setattr(p, "graphql", fake)
    p.contribution_rules("a/b")
    p.fetch("a/b", 1)
    for q in asked:
        for i in range(len(p.rules.FILES + p.rules.AGENT_FILES)):
            assert __import__("re").search(rf"(?<!\w)f{i}:object", q)
