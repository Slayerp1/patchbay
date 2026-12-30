"""The search engine behind Find issues: it searches before you ask, and hands over results as they arrive.

A new search needs two answers from GitHub, one after the other, and each takes 0.3 seconds or more.
Nothing on this computer can shorten that, so the engine starts early instead: when a filter changes,
when the app opens, and after every search. Only issues that finished every check are ever called free.
"""
import contextvars
import threading
import time

import index
import store

FRESH = 600     # seconds; after that someone may have taken an issue, so check again
RENEW = 480     # refresh prepared searches before they become too old to show
ACTIVE = 1800   # stop refreshing this long after the last search or filter change
KEEP = 4        # last searches to prepare at the next start and keep up to date
MOST = 30       # prepared searches held at once
COMMON = 6      # popular languages also checked once when the app opens
RESERVE = 1500  # GitHub allows 5,000 points an hour; leave this many for real work


class Search:
    """One search, running or finished. key: (labels, language, keywords, limit). find does the work."""

    index = None

    def __init__(self, find, key, skip_seen=True):
        self.find, self.key, self.skip_seen = find, key, skip_seen
        self.cancelled = False
        self.prepared = False  # started before anyone asked for it
        self.when = self.error = self.result = None
        self.listed, self.checked = [], {}
        self.changes = 0
        self._news = threading.Condition()
        self._started = False

    def start(self):
        with self._news:
            if self._started:
                return self
            self._started = True
        self.when = time.time()
        threading.Thread(target=contextvars.copy_context().run, args=(self._run,), daemon=True).start()
        return self

    def _run(self):
        try:
            labels, language, keywords, limit = self.key
            result = self.find(list(labels) or None, language, keywords, limit, self.skip_seen, self)
            self._tell(result=result)
        except Exception as e:
            self._tell(error=e)

    def _tell(self, **values):
        with self._news:
            self.__dict__.update(values)
            self.changes += 1
            self._news.notify_all()

    def from_index(self, old):
        labels, language, keywords, limit = self.key
        return self.index.find(labels, language, keywords, limit, old) if self.index else None

    # search_issues reports through these two.
    def on_list(self, items):
        self._tell(listed=items)

    def on_check(self, r):
        with self._news:
            self.checked[r["issue"]] = r
            self.changes += 1
            self._news.notify_all()

    def check_wanted(self):
        """Called before each check, so a search nobody will look at stops asking GitHub."""
        if self.cancelled:
            raise RuntimeError("The search was replaced by a newer one.")

    @property
    def done(self):
        return self.result is not None or self.error is not None

    def usable(self):
        return not self.cancelled and self.error is None and (self.when is None or time.time() - self.when < FRESH)

    def wait(self):
        with self._news:
            self._news.wait_for(lambda: self.done)
        if self.error:
            raise self.error
        return self.result

    def progress(self, after=0, timeout=1.0):
        """What is known so far, as soon as there is more than at change number `after`."""
        with self._news:
            self._news.wait_for(lambda: self.changes > after or self.done, timeout)
            return {"at": self.changes, "done": self.done, "items": [
                {"issue": i, "title": t, "result": self.checked.get(i)} for i, t in self.listed]}


class Engine:
    def __init__(self, find, load=None):
        self.find = find
        self.index = index.Index(load) if load else None
        self.typed = None
        self.ready = {}  # key -> Search, oldest use first
        self.runs = {}   # the window's number for a search -> Search
        self.used = 0.0
        self._lock = threading.Lock()

    def _new(self, key, skip_seen=True):
        search = Search(self.find, key, skip_seen)
        search.index = self.index
        return search

    def update_index(self):
        import github
        if self.index and (github.remaining is None or github.remaining >= RESERVE):
            self.index.update()

    def prepare(self, key, renew=False):
        """Search in the background, unless that is already done or GitHub's hourly allowance is running low."""
        import github
        with self._lock:
            old = self.ready.pop(key, None)
            if old and old.usable() and not renew:
                self.ready[key] = old  # now the most recently used
                return old
            if github.remaining is not None and github.remaining < RESERVE:
                return None
            self.ready[key] = search = self._new(key)
            search.prepared = True
            while len(self.ready) > MOST:
                self.ready.pop(next(iter(self.ready)))
        return search.start()

    def touch(self, key):
        """A filter changed in the window. Stops the search for the previous, half-typed filter."""
        self.used = time.time()
        with self._lock:
            old = self.typed
            if old and old.key != key and not old.done and self.ready.get(old.key) is old:
                old.cancelled = True
                del self.ready[old.key]
        self.typed = self.prepare(key)
        return self.typed

    def take(self, key, run=None, skip_seen=True):
        """The search for this key: a prepared one, even if still running, or else a new one."""
        self.used = time.time()
        with self._lock:
            search = self.ready.pop(key, None) if skip_seen else None
        if search is None or not search.usable():
            search = self._new(key, skip_seen)
        if run is not None:
            self.runs = {run: search}
        return search.start()

    def progress(self, run, after):
        search = self.runs.get(run)
        return search.progress(after) if search else None

    def remember(self, key):
        """Keep the last searches, to prepare them when the app opens."""
        names, *rest = key
        mine = [list(names), *rest]
        store.put(searches=[mine, *(s for s in store.get("searches", []) if s != mine)][:KEEP])

    def usual(self):
        try:
            keys = [(tuple(map(str, n)), str(l), str(w), int(c)) for n, l, w, c in store.get("searches", [])]
        except (TypeError, ValueError):
            keys = []
        return keys[:KEEP] or [(("good first issue",), "", "", 20)]

    def open(self):
        """Prepare the usual searches one after the other, the latest first, then popular languages."""
        self.used = time.time()
        usual = self.usual()
        if self.index:
            self.index.restore()
            threading.Thread(target=self.update_index, daemon=True).start()
        common = [(("good first issue",), x, "", 20) for x in index.LANGUAGES[:COMMON]] if self.index else []
        for key in [*usual, *(k for k in common if k not in usual)]:
            search = self.prepare(key)
            if search:
                try:
                    search.wait()
                except Exception:
                    return  # offline: the next search tries again

    def renew(self):
        """Replace prepared searches that are about to be too old, while someone is using the app."""
        if time.time() - self.used > ACTIVE:
            return
        self.update_index()
        usual = self.usual()
        for key, search in list(self.ready.items()):
            if key in usual and search.done and time.time() - search.when > RENEW:
                fresh = self.prepare(key, renew=True)
                if fresh:
                    try:
                        fresh.wait()
                    except Exception:
                        return

    def keep_fresh(self, stop: threading.Event):
        while not stop.wait(30):
            self.renew()
