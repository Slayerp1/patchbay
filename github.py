"""Direct GitHub API calls over connections that stay open, signed in with the `gh` CLI's login.

Starting `gh` for every request costs time, so it is only used to get the login token and as a
fallback when a direct connection fails, for example behind a proxy. The token is only kept in memory.
"""
import http.client
import json
from collections import deque

_idle = deque(maxlen=30)
_token = None


def _post(body: bytes, token: str) -> tuple[int, bytes]:
    while True:
        try:
            con, reused = _idle.pop(), True  # newest first: least likely to have been closed
        except IndexError:
            con, reused = http.client.HTTPSConnection("api.github.com", timeout=30), False
        try:
            con.request("POST", "/graphql", body, {"Authorization": f"bearer {token}", "User-Agent": "patchbay",
                                                   "Content-Type": "application/json"})
            r = con.getresponse()
            out = r.status, r.read()
        except (http.client.HTTPException, OSError):
            con.close()
            if not reused:
                raise
            continue  # GitHub had closed that idle connection; try the next one
        _idle.append(con)
        return out


def query(text: str, variables: dict, get_token) -> dict:
    """Returns GitHub's answer. Raises OSError or HTTPException if it could not be reached."""
    global _token
    body = json.dumps({"query": text, "variables": variables}).encode()
    if _token is None:
        _token = get_token()
    status, raw = _post(body, _token)
    if status == 401:  # signed in again or switched account since we started
        _token = get_token()
        status, raw = _post(body, _token)
    try:
        answer = json.loads(raw)
    except ValueError:
        answer = {}
    if status != 200 or "data" not in answer or answer.get("errors"):
        errors = answer.get("errors") or [{"message": answer.get("message") or f"GitHub answered with status {status}"}]
        return {"error": "; ".join(e["message"] for e in errors)[:400]}
    return answer
