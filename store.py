"""Small settings file shared by the app and the tools."""
import json
import os
import threading
from pathlib import Path

import activity

FILE = Path(os.environ.get("PATCHBAY_STATE") or activity.HOME / "state.json")
_lock = threading.Lock()


def _read() -> dict:
    try:
        return json.loads(FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def get(key: str, default=None):
    return _read().get(key, default)


def put(**values) -> None:
    with _lock:
        tmp = Path(f"{FILE}.{os.getpid()}.tmp")
        tmp.write_text(json.dumps({**_read(), **values}), encoding="utf-8")
        tmp.replace(FILE)
