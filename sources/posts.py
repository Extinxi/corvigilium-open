"""Morning Minute, from the post notes: what goes out, and how far the stock lasts."""
from datetime import date, timedelta

from core import registry

from . import Fact, notes

A_DAY = 3  # the owner's pace


def collect(db, day: date) -> list[Fact]:
    """Today's Shorts, how far ahead the days are full, and the most seen post."""
    data = registry.load()
    if "Morning Minute" not in registry.vault_dirs(data):
        return []
    folder = registry.vault_dirs(data)["Morning Minute"] / "Published" / "Posts"
    project = next((p["id"] for p in registry.projects(data) if p["vault"] == "Morning Minute"), None)
    posts = []
    for note in sorted(folder.iterdir()):
        if note.suffix != ".md":
            continue
        h = notes.head(notes.read(note))
        when = h.get("post_date")
        when = when if isinstance(when, date) else date.fromisoformat(str(when)) if when else None
        if h.get("type") == "post" and when:
            posts.append((when, h, note.name))
    if not posts:
        return []
    facts = []
    by_day = {}
    for when, h, _ in posts:
        by_day[when] = by_day.get(when, 0) + 1
    facts.append(Fact(f"{by_day.get(day, 0)} Shorts planned for today", project, value=by_day.get(day, 0), day=day.isoformat()))
    last = day - timedelta(1)
    while by_day.get(last + timedelta(1), 0) >= A_DAY:
        last += timedelta(1)
    facts.append(Fact("Today doesn't have three Shorts" if last < day else "Tomorrow doesn't have three Shorts yet" if last == day
                      else f"Full days of Shorts are ready until {last.day} {last:%B}",
                      project, waits=last <= day))
    counted = [(h["views_7d"], h, n) for _, h, n in posts if isinstance(h.get("views_7d"), (int, float))]
    if counted:
        views, _, name = max(counted, key=lambda c: c[0])
        facts.append(Fact(f"Most seen in its first week: {name[:-3]}, {views} views", project,
                          f"Morning Minute|Published/Posts/{name}", value=views))
    return facts
