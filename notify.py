"""Work out which pull request changes are worth a Windows notification."""
import datetime

import pr_helper
import store

CLOSED = """query($q:String!){search(type:ISSUE,first:50,query:$q){nodes{... on PullRequest{
 number title url merged repository{nameWithOwner}}}}}"""


def snapshot(prs: list[dict]) -> dict:
    return {p["url"]: {"pr": p["pr"], "needs": p["needs"]} for p in prs}


def changes(old: dict, new: dict, closed: list[dict]) -> tuple[list[dict], dict]:
    """Compare two snapshots. Returns the news and the state to remember."""
    news, state = [], dict(new)
    done = {c["url"]: c for c in closed}
    for url, before in old.items():
        if url in new:
            continue
        if url in done:
            word = "merged" if done[url]["merged"] else "closed without merging"
            news.append({"title": f"PR {word}", "text": f"{before['pr']}: {done[url]['title']}", "url": url})
        else:
            state[url] = before  # GitHub's search can lag; decide next time
    for url, now in new.items():
        if url not in old:
            continue
        for need in now["needs"]:
            # Conflicts come and go while GitHub recalculates them, so they are not announced.
            if need not in old[url]["needs"] and need != "merge conflict":
                title = "New reply on your PR" if " wrote last: " in need else f"PR: {need}"
                news.append({"title": title, "text": f"{now['pr']}: {need}", "url": url})
    return news, state


def check() -> list[dict]:
    """One round. The first ever round only remembers the current state."""
    # __wrapped__ skips the live feed: background checks are not something the AI or the person did.
    now = snapshot(pr_helper.my_prs.__wrapped__(only_needing_action=False)["prs"])
    old = store.get("prs")
    news = []
    if old is None:
        store.put(prs=now)
    else:
        found = pr_helper.graphql(CLOSED, q="is:pr is:closed author:@me sort:updated-desc")["search"]["nodes"]
        news, state = changes(old, now, [c for c in found if c])
        store.put(prs=state)
    count, day = pr_helper.whoami()[1], datetime.date.today().isoformat()
    if count >= pr_helper.DAILY_LIMIT and store.get("warned") != day:
        store.put(warned=day)
        news.append({"title": "Slow down on new PRs", "text": pr_helper.pace(count)["warning"], "url": ""})
    return news


def popups(news: list[dict]) -> list[tuple[str, str]]:
    """Title and text for each popup; many changes at once become a single one."""
    if len(news) > 3:
        kinds = {}
        for n in news:
            kinds[n["title"]] = kinds.get(n["title"], 0) + 1
        return [(f"{len(news)} pull request updates", "\n".join(f"{k}: {v}" for k, v in kinds.items())[:250])]
    return [(n["title"][:60], n["text"][:250]) for n in news]
