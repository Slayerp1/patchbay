"""Patchbay: a window onto the GitHub tools the AI uses. Watch calls live, or use the same tools by hand.

The tools do not need this app. Closing the window hides it to the tray; use Quit in the tray to exit.
"""
import ctypes
import os
import re
import sys
import threading
import time
import webbrowser
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import webview

import activity
import handoff
import store

activity.SOURCE = "you"
PAGE = Path(getattr(sys, "_MEIPASS", Path(__file__).parent)) / "app.html"
k32 = ctypes.WinDLL("kernel32", use_last_error=True)
k32.CreateEventW.restype = ctypes.c_void_p
k32.SetEvent.argtypes = [ctypes.c_void_p]
k32.WaitForSingleObject.argtypes = [ctypes.c_void_p, ctypes.c_uint]


_loading = threading.Lock()


def modules():
    """Loaded after start so the window opens without waiting for the MCP library.

    One thread at a time: these import each other's libraries, and loading them from several
    threads at once can deadlock.
    """
    with _loading:
        import notify
        import pr_helper
        import work
        return pr_helper, work, notify


def tools():
    return modules()[0]


def work():
    return modules()[1]


def answer(fn):
    try:
        return {"ok": True, "data": fn()}
    except Exception as e:
        return {"ok": False, "error": str(e)}


class Ahead:
    """Gets the next batch of issues ready in the background, so pressing Find issues is instant."""
    FRESH = 600  # seconds; after that someone may have taken an issue, so check again

    def __init__(self):
        self.key = self.job = None

    def prepare(self, key):
        self.key, self.job = key, ThreadPoolExecutor(1).submit(self._load, key)

    @staticmethod
    def _load(key):
        labels, language, keywords, limit = key
        when = time.time()
        return *tools().search_issues(list(labels) or None, language, keywords, limit, True), when

    def take(self, key):
        """The prepared batch as (issues, PRs opened today, time checked), or None if there is none to use."""
        job, self.job = self.job, None
        if key != self.key or job is None:
            return None
        try:
            checked, today, when = job.result()
        except Exception:
            return None
        import results
        old = results.seen()  # the AI may have searched in the meantime
        checked = [c for c in checked if c["issue"] not in old]
        return (checked, today, when) if checked and time.time() - when < self.FRESH else None


def find(key):
    pr = tools()

    @activity.watched(lambda r: f"{len(r['free'])} free of {r['checked']} checked")
    def find_issues(labels, language, keywords, limit):
        ready = ahead.take(key)
        if ready:
            return pr.report(ready[0], ready[1], when=ready[2])
        return pr.report(*pr.search_issues(labels or None, language, keywords, limit, True))

    labels, language, keywords, limit = key
    out = find_issues(list(labels), language, keywords, limit)
    ahead.prepare(key)
    return out


ahead = Ahead()


def warm_up():
    """Load the tools and bring the saved screens up to date before anyone clicks on them."""
    pr = tools()
    import results
    ahead.prepare((("good first issue",), "", "", 20))
    # __wrapped__ keeps this off the live feed: nobody asked for it.
    for key, load in (("inbox", work().inbox.__wrapped__), ("prs", pr.my_prs.__wrapped__), ("stats", pr.my_stats.__wrapped__)):
        try:
            saved = results.cache(key)
            if not saved or saved["age"] > 60:
                load()
        except Exception:
            pass  # offline: the screens still show what was saved


class Api:
    def ready(self):
        if os.environ.get("PATCHBAY_TIMING"):
            Path(os.environ["PATCHBAY_TIMING"]).write_text(str(time.time()))
        threading.Thread(target=warm_up, daemon=True).start()

    def cached(self, key):
        import results
        return results.cache(key)

    def next(self, after):
        """Wait until there is something newer than `after`, for at most 20 seconds."""
        end = time.time() + 20
        while True:
            events = activity.read(int(after))
            if events or time.time() > end:
                return events
            time.sleep(0.04)

    def prs(self):
        return answer(lambda: tools().my_prs(only_needing_action=False))

    def issues(self, labels, language, keywords, limit, skip_seen):
        names = tuple(x.strip() for x in labels.split(",") if x.strip())
        language, keywords, limit = language.strip(), keywords.strip(), int(limit)
        if skip_seen:
            return answer(lambda: find((names, language, keywords, limit)))
        return answer(lambda: tools().find_issues(list(names) or None, language, keywords, limit))

    def saved(self):
        import results
        return results.saved()

    def export(self):
        """Ask where to save, then write the CSV. Returns None if the person cancels."""
        def run():
            import results
            name = f"patchbay-issues-{time.strftime('%Y-%m-%d')}.csv"
            path = webview.windows[0].create_file_dialog(webview.FileDialog.SAVE, save_filename=name,
                                                         file_types=("CSV file (*.csv)",))
            if not path:
                return None
            path = path if isinstance(path, str) else path[0]
            return {"count": results.export(path), "path": path}
        return answer(run)

    def forget(self):
        import results
        results.clear()

    def stats(self):
        return answer(lambda: tools().my_stats())

    def hidden(self, projects=None):
        """Read the hidden projects, or replace the list."""
        if projects is not None:
            store.put(hidden=[str(p) for p in projects])
        return store.get("hidden", [])

    def inbox(self):
        return answer(lambda: work().inbox())

    def mark_read(self, thread, url, updated):
        return answer(lambda: work().mark_read(thread, url, updated))

    def talk(self, repo, number):
        return answer(lambda: work().read_conversation(repo, number))

    def comment(self, repo, number, text, draft=None):
        return answer(lambda: work().post_comment(repo, number, text, draft))

    def discard(self, draft):
        return answer(lambda: work().discard_draft(draft))

    def start_work(self, repo, number):
        return answer(lambda: work().start_work(repo, number))

    def waiting(self):
        return answer(lambda: work().waiting())

    def review(self, folder):
        return answer(lambda: work().review(folder))

    def publish(self, folder, tree, title, body, open_pr):
        return answer(lambda: work().publish(folder, tree, title, body, bool(open_pr)))

    def hide_work(self, folder):
        return answer(lambda: work().hide_work(folder))

    def open_folder(self, folder):
        return answer(lambda: os.startfile(work().item(folder)["folder"]))

    def request_text(self, kind, item):
        return answer(lambda: (handoff.for_issue if kind == "issue" else handoff.for_pr)(item))

    def open_url(self, url):
        if re.match(r"https://github\.com/", url):
            webbrowser.open(url)


def dark_title(window):
    hwnd = ctypes.c_void_p(window.native.Handle.ToInt64())
    for attr, value in ((20, 1), (35, 0x1E1A16), (36, 0xD6DEE2)):  # dark mode, caption colour, text colour
        ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, attr, ctypes.byref(ctypes.c_int(value)), 4)


def icon_image():
    from PIL import Image, ImageDraw
    im = Image.new("RGBA", (256, 256))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((8, 8, 248, 248), 56, fill="#1f2a30")
    d.arc((66, 20, 190, 190), 0, 180, fill="#ffb224", width=22)
    for x in (77, 179):
        d.ellipse((x - 34, 66, x + 34, 134), fill="#ffb224")
        d.ellipse((x - 14, 86, x + 14, 114), fill="#1f2a30")
    return im


def main():
    event = k32.CreateEventW(None, False, False, "Local\\PatchbayShow")
    if ctypes.get_last_error() == 183:  # already running: ask that one to come forward
        k32.SetEvent(event)
        return
    quitting = threading.Event()
    notify_every = int(os.environ.get("PATCHBAY_NOTIFY_SECONDS", 600))
    window = webview.create_window("Patchbay", html=PAGE.read_text(encoding="utf-8"), js_api=Api(), width=1240,
                                   height=820, min_size=(760, 560), background_color="#161a1e",
                                   hidden="--background" in sys.argv, text_select=True)

    def show(*_):
        window.show()
        window.restore()

    def listen():
        while True:
            if k32.WaitForSingleObject(event, 0xFFFFFFFF) == 0:
                show()

    def closing():
        if quitting.is_set():
            return True
        threading.Thread(target=window.hide, daemon=True).start()
        return False

    def start():
        threading.Thread(target=listen, daemon=True).start()
        import pystray

        def quit_app(icon, _):
            quitting.set()
            icon.stop()
            window.destroy()

        def enabled(_=None):
            return not store.get("off")

        def toggle(icon, _):
            store.put(off=enabled())

        def watch_drafts(icon):
            """Say so when the AI has prepared something, unless Patchbay is where it was prepared."""
            last = max((e["id"] for e in activity.read(0)), default=0)
            while not quitting.wait(2):
                try:
                    events = activity.read(last)
                except activity.sqlite3.Error:
                    continue  # busy: look again in a moment
                for e in events:
                    last = e["id"]
                    if e["source"] == "ai" and e["kind"] == "end" and e["ok"] and e["tool"] in ("draft_comment", "draft_pull_request"):
                        what = "A comment" if e["tool"] == "draft_comment" else "A pull request"
                        if enabled():
                            icon.notify(f"{what} is ready for you to check in Patchbay, under Publish.", "Your AI prepared something")

        def watch_prs(icon):
            notify = modules()[2]
            while not quitting.wait(notify_every):
                if not enabled():
                    continue
                try:
                    for title, text in notify.popups(notify.check()):
                        icon.notify(text, title)
                        time.sleep(6)
                except Exception:
                    pass  # offline or GitHub is busy: the next round picks it up

        icon = pystray.Icon("patchbay", icon_image().resize((64, 64)), "Patchbay", pystray.Menu(
            pystray.MenuItem("Open Patchbay", show, default=True),
            pystray.MenuItem("Notify me about my pull requests", toggle, checked=enabled),
            pystray.MenuItem("Quit", quit_app)))
        icon.run_detached()
        threading.Thread(target=watch_prs, args=(icon,), daemon=True).start()
        threading.Thread(target=watch_drafts, args=(icon,), daemon=True).start()

    window.events.closing += closing
    window.events.before_show += lambda: dark_title(window)
    if os.environ.get("PATCHBAY_TEST_PORT"):  # automated tests only
        webview.settings["REMOTE_DEBUGGING_PORT"] = int(os.environ["PATCHBAY_TEST_PORT"])
    webview.start(start)


if __name__ == "__main__":
    main()
