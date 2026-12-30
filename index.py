"""A list of open issues kept on this computer, so choosing a language needs no search on GitHub.

It only says which issues exist. Every issue is still checked live before it is called free.
"""
import threading
import time

import activity
import results
import store

LANGUAGES = ["Python", "TypeScript", "JavaScript", "Rust", "Go", "Java", "C++", "C#", "PHP", "Kotlin", "Swift", "Ruby", "C", "Shell", "Dart"]
LABELS = ["good first issue", "help wanted"]
ALIASES = {"js": "javascript", "ts": "typescript", "py": "python", "golang": "go", "cpp": "c++", "csharp": "c#", "rs": "rust", "bash": "shell"}
RENEW = 300    # seconds between updates while the app is in use
USABLE = 1800  # an older list may miss too many new issues: search GitHub instead


def name(language):
    """One spelling for each language, so "py" and "python" are the same search."""
    language = language.strip().lower()
    language = ALIASES.get(language, language)
    return next((x for x in LANGUAGES if x.lower() == language), language)


def spot(labels, language):
    """Where the list for these filters is kept, or None if it is not one of the indexed ones."""
    language = name(language).lower()
    label = labels[0].lower() if len(labels) == 1 else "good first issue" if not labels else None
    return f"{label}|{language}" if label in LABELS and language in ("", *(x.lower() for x in LANGUAGES)) else None


class Index:
    def __init__(self, load):
        """load(label, language) returns (login, [(repo, number, title)])."""
        self.load = load
        self.me, self.lists, self.when = None, {}, {}
        self._busy = threading.Lock()

    def restore(self):
        saved = results.cache("index")
        if saved and not self.lists:
            d = saved["data"]
            self.me, self.lists, self.when = d["me"], d["lists"], d["when"]

    def update(self, workers=8):
        """Fetch the lists that are due. Does nothing if another update is running."""
        if not self._busy.acquire(blocking=False):
            return
        try:
            due = [(label, lang) for label in LABELS for lang in ("", *LANGUAGES)
                   if time.time() - self.when.get(spot([label], lang), 0) > RENEW]

            def one(item):
                began = time.time()
                try:
                    me, found = self.load(*item)
                except Exception:
                    return  # offline or busy: the old list stays, with its old time
                where = spot([item[0]], item[1])
                self.me, self.lists[where], self.when[where] = me, found, began
            activity.pmap(one, due, workers)
            if due and self.me:
                results.cache("index", {"me": self.me, "lists": self.lists, "when": self.when})
        finally:
            self._busy.release()

    def find(self, labels, language, keywords, limit, old):
        """(login, {(repo, number): title}), or None if GitHub has to be asked."""
        where = spot(labels or [], language)
        if keywords or where is None or not self.me or time.time() - self.when.get(where, 0) > USABLE:
            return None
        hidden = store.get("hidden", [])
        found = {(repo, number): title for repo, number, title in self.lists[where]
                 if repo not in hidden and f"{repo}#{number}" not in old}
        # Too few left: GitHub has more than the newest 100 kept here.
        return (self.me, dict(list(found.items())[:limit])) if len(found) >= limit else None
