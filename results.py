"""Remembers every issue that was checked, so results survive a restart and searches can skip old ones."""
import csv
import json
import time

import activity


def _db():
    con = activity.connect()
    con.execute("CREATE TABLE IF NOT EXISTS issues(issue TEXT PRIMARY KEY, checked REAL, free INTEGER, data TEXT)")
    return con


def cache(key: str, data=None):
    """Remember the latest answer for a screen, or read it back as {"data", "age"} (age in seconds)."""
    con = _db()
    con.execute("CREATE TABLE IF NOT EXISTS cache(key TEXT PRIMARY KEY, ts REAL, data TEXT)")
    if data is not None:
        con.execute("INSERT OR REPLACE INTO cache VALUES(?,?,?)", (key, time.time(), json.dumps(data)))
        return None
    row = con.execute("SELECT ts, data FROM cache WHERE key=?", (key,)).fetchone()
    return {"age": time.time() - row[0], "data": json.loads(row[1])} if row else None


def save(found: list[dict], when: float | None = None) -> None:
    now = when or time.time()
    _db().executemany("INSERT OR REPLACE INTO issues VALUES(?,?,?,?)",
                      [(r["issue"], now, int(r["free"]), json.dumps(r)) for r in found if "free" in r])


def rules(repos) -> dict:
    """Project rules read in the last day, by repo, so searches need not download them again."""
    con = _db()
    con.execute("CREATE TABLE IF NOT EXISTS project_rules(repo TEXT PRIMARY KEY, ts REAL, data TEXT)")
    repos = list(repos)
    marks = ",".join("?" * len(repos))
    rows = con.execute(f"SELECT repo, data FROM project_rules WHERE ts>? AND repo IN ({marks})", (time.time() - 86400, *repos))
    return {r: json.loads(d) for r, d in rows}


def save_rules(found: dict) -> None:
    _db().executemany("INSERT OR REPLACE INTO project_rules VALUES(?,?,?)", [(r, time.time(), json.dumps(d)) for r, d in found.items()])


def seen() -> set[str]:
    return {r[0] for r in _db().execute("SELECT issue FROM issues")}


def saved() -> list[dict]:
    """Issues that were free when last checked, newest check first."""
    rows = _db().execute("SELECT data, checked FROM issues WHERE free=1 ORDER BY checked DESC, rowid")
    return [{**json.loads(d), "checked": time.strftime("%Y-%m-%d %H:%M", time.localtime(t))} for d, t in rows]


def export(path: str) -> int:
    """Write the saved results to a CSV file that Excel opens correctly. Returns how many."""
    def cell(v):
        # Titles are written by strangers; a leading = + - @ would run as a formula in Excel.
        v = str(v)
        return "'" + v if v.startswith(("=", "+", "-", "@", "\t", "\r")) else v

    rows = saved()
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        out = csv.writer(f)
        out.writerow(["Issue", "Title", "Link", "Stars", "Opened", "Checked", "Labels", "Project rules"])
        for r in rows:
            out.writerow([cell(v) for v in (r["issue"], r["title"], r["url"], r["stars"], r.get("created", ""), r["checked"],
                                            ", ".join(r["labels"]), "; ".join(x["badge"] for x in r["rules"]))])
    return len(rows)


def clear() -> None:
    _db().execute("DELETE FROM issues")
