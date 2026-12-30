"""Live activity feed: every tool call is written to a small SQLite file that the Patchbay app watches.

Tools never depend on the app. If the feed cannot be written, the tool carries on without it.
"""
import contextvars
import functools
import os
import sqlite3
import sys
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from pathlib import Path

# The built app lives in <home>/Patchbay/Patchbay.exe
HOME = Path(sys.executable).parents[1] if getattr(sys, "frozen", False) else Path(__file__).parent
DB = Path(os.environ.get("PATCHBAY_DB") or HOME / "activity.db")
SOURCE = "ai"  # the app sets this to "you"
KEEP = 4000
COLS = "id, ts, call, source, tool, kind, target, text, ok, ms"
_call = contextvars.ContextVar("call", default=None)
_local = threading.local()


def connect() -> sqlite3.Connection:
    con = getattr(_local, "con", None)
    if con is None:
        con = sqlite3.connect(DB, timeout=2, isolation_level=None)
        con.execute("PRAGMA journal_mode=WAL")
        con.execute("PRAGMA synchronous=OFF")
        con.execute("CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL, call TEXT,"
                    " source TEXT, tool TEXT, kind TEXT, target TEXT, text TEXT, ok INTEGER, ms INTEGER)")
        _local.con = con
    return con


def emit(kind: str, target: str = "", text: str = "", ok: bool = True, ms: int | None = None) -> None:
    call = _call.get()
    if not call:
        return
    try:
        cur = connect().execute(
            "INSERT INTO events(ts,call,source,tool,kind,target,text,ok,ms) VALUES(?,?,?,?,?,?,?,?,?)",
            (time.time(), call[0], SOURCE, call[1], kind, target, text[:300], int(ok), ms))
        if cur.lastrowid % 500 == 0:
            connect().execute("DELETE FROM events WHERE id <= ?", (cur.lastrowid - KEEP,))
    except sqlite3.Error:
        pass


def read(after: int, limit: int = 600) -> list[dict]:
    rows = connect().execute(f"SELECT {COLS} FROM (SELECT * FROM events WHERE id>? ORDER BY id DESC LIMIT ?) ORDER BY id",
                             (after, limit)).fetchall()
    names = COLS.split(", ")
    return [dict(zip(names, r)) for r in rows]


@contextmanager
def step(target: str, text: str):
    emit("step", target, text)
    t, ok = time.perf_counter(), False
    try:
        yield
        ok = True
    finally:
        emit("stepped", target, text, ok, int((time.perf_counter() - t) * 1000))


def watched(summary=lambda r: ""):
    """Decorator: put a tool's start, steps and outcome on the live feed."""
    def deco(fn):
        @functools.wraps(fn)
        def run(*args, **kwargs):
            token = _call.set((uuid.uuid4().hex[:12], fn.__name__))
            t = time.perf_counter()
            try:
                emit("start", text=", ".join(" + ".join(a) if isinstance(a, list) else str(a) for a in (*args, *kwargs.values()) if a not in ("", None, True, False)))
                result = fn(*args, **kwargs)
                try:
                    note = summary(result)
                except Exception:
                    note = ""
                emit("end", text=note, ms=int((time.perf_counter() - t) * 1000))
                return result
            except Exception as e:
                emit("end", text=str(e), ok=False, ms=int((time.perf_counter() - t) * 1000))
                raise
            finally:
                _call.reset(token)
        return run
    return deco


def pmap(fn, items, workers: int) -> list:
    """Parallel map whose steps still belong to the current call."""
    items = list(items)
    if not items:
        return []
    with ThreadPoolExecutor(min(workers, len(items))) as pool:
        futures = [pool.submit(contextvars.copy_context().run, fn, x) for x in items]
        return [f.result() for f in futures]
