"""Direct GitHub API calls over connections that stay open, signed in with the `gh` CLI's login.

Starting `gh` for every request costs time, so it is only used to get the login token and as a
fallback when a direct connection fails, for example behind a proxy. The token is only kept in memory.
"""
import http.client
import json
import threading
from collections import deque

_idle = deque(maxlen=60)
_token = None
remaining = None  # points left this hour, from GitHub's last answer


def _send(method: str, path: str, body: bytes | None, token: str, once: bool = False) -> tuple[int, bytes]:
    """once: for anything that writes. Uses a new connection and never repeats the request."""
    while True:
        try:
            con, reused = (None, False) if once else (_idle.pop(), True)  # newest first: least likely to be closed
        except IndexError:
            con, reused = None, False
        con = con or http.client.HTTPSConnection("api.github.com", timeout=30)
        try:
            con.request(method, path, body, {"Authorization": f"bearer {token}", "User-Agent": "patchbay",
                                             "Accept": "application/vnd.github+json", "Content-Type": "application/json"})
            r = con.getresponse()
            out = r.status, r.read()
            if path == "/graphql" and (left := r.getheader("x-ratelimit-remaining") or "").isdigit():
                global remaining
                remaining = int(left)
        except (http.client.HTTPException, OSError):
            con.close()
            if not reused:
                raise
            continue  # GitHub had closed that idle connection; try the next one
        _idle.append(con)
        return out


def warm(count: int) -> None:
    """Open connections before they are needed; each takes about 0.1 seconds."""
    def connect():
        con = http.client.HTTPSConnection("api.github.com", timeout=30)
        try:
            con.connect()
            _idle.append(con)
        except OSError:
            pass  # offline: the first request reports it
    for _ in range(count - len(_idle)):
        threading.Thread(target=connect, daemon=True).start()


def _signed(method: str, path: str, body: bytes | None, get_token, once: bool = False) -> tuple[int, bytes]:
    global _token
    if _token is None:
        _token = get_token()
    status, raw = _send(method, path, body, _token, once)
    if status == 401:  # signed in again or switched account since we started; a 401 means nothing was done
        _token = get_token()
        status, raw = _send(method, path, body, _token, once)
    return status, raw


def rest(method: str, path: str, data: dict | None, get_token) -> tuple[int, object]:
    status, raw = _signed(method, path, json.dumps(data).encode() if data is not None else None, get_token, method != "GET")
    try:
        return status, json.loads(raw) if raw else None
    except ValueError:
        return status, None


def query(text: str, variables: dict, get_token) -> dict:
    """Returns GitHub's answer. Raises OSError or HTTPException if it could not be reached."""
    status, raw = _signed("POST", "/graphql", json.dumps({"query": text, "variables": variables}).encode(), get_token)
    try:
        answer = json.loads(raw)
    except ValueError:
        answer = {}
    if status != 200 or "data" not in answer or answer.get("errors"):
        errors = answer.get("errors") or [{"message": answer.get("message") or f"GitHub answered with status {status}"}]
        return {"error": "; ".join(e["message"] for e in errors)[:400]}
    return answer
