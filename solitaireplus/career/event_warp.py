"""Pure event lookup and bounded calendar traversal."""

EVENTS = (
    ("poker_playoffs", "Poker Playoffs"),
    ("dead_mans_hand", "Dead Man's Hand"),
    ("wild_west_holdem", "Wild West Hold'em"),
    ("Poker Night", "Poker Night"),
    ("Casino Night", "Casino Night"),
    ("Arcade Night", "Arcade Night"),
    ("Casual Cards", "Casual Cards"),
    ("Niche Game Night", "Niche Game Night"),
    ("head_to_head_01", "Head-to-Head"),
    ("press_interview_01", "Press Interview"),
    ("sign_autographs_01", "Sign Autographs"),
    ("bigfoot_night", "Bigfoot Night"),
    ("alien_night", "Alien Night"),
)


def matches(entry, key):
    return isinstance(entry, dict) and not entry.get("completed") and (
        entry.get("event_id") == key or entry.get("title") == key
        or (key in ("dead_mans_hand", "wild_west_holdem") and entry.get("challenge_id") == key))


def next_month(year, month):
    return (year + 1, 1) if month == 12 else (year, month + 1)


def find_next(key, date, current, build, available, horizon=3):
    """Return (year, month, day, skipped days), or None. No live mutation."""
    year, month, day = date
    offset = 0
    schedule = current
    for _ in range(horizon + 1):
        for entry in schedule:
            if not isinstance(entry, dict):
                continue
            target = entry.get("day_number")
            if (type(target) is int and day <= target <= len(schedule)
                    and matches(entry, key) and available(key, year, month, entry)):
                return year, month, target, offset + target - day
        offset += max(0, len(schedule) - day + 1)
        year, month = next_month(year, month)
        day = 1
        schedule = build(year, month)
    return None


def advance_to(target, get_date, advance_day, limit=120):
    skipped = 0
    while get_date() < target:
        if skipped >= limit:
            raise RuntimeError("Event Warp exceeded its calendar bound")
        before = get_date()
        advance_day(completed=False, save_after=False)
        if get_date() <= before:
            raise RuntimeError("Career calendar did not advance")
        skipped += 1
    return skipped
