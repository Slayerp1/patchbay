"""Remembers every issue that was checked, so results survive a restart and searches can skip old ones."""
import json
import time

import activity


def _db():
    con = activity.connect()
    con.execute("CREATE TABLE IF NOT EXISTS issues(issue TEXT PRIMARY KEY, checked REAL, free INTEGER, data TEXT)")
    return con


def save(found: list[dict]) -> None:
    now = time.time()
    _db().executemany("INSERT OR REPLACE INTO issues VALUES(?,?,?,?)",
                      [(r["issue"], now, int(r["free"]), json.dumps(r)) for r in found if "free" in r])


def seen() -> set[str]:
    return {r[0] for r in _db().execute("SELECT issue FROM issues")}


def saved() -> list[dict]:
    """Issues that were free when last checked, newest check first."""
    rows = _db().execute("SELECT data, checked FROM issues WHERE free=1 ORDER BY checked DESC, rowid")
    return [{**json.loads(d), "checked": time.strftime("%Y-%m-%d %H:%M", time.localtime(t))} for d, t in rows]


def clear() -> None:
    _db().execute("DELETE FROM issues")
