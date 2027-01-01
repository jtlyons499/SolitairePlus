"""Career-specific NPC watchlist and rank-preserving filters."""
def normalize_ids(raw):
    return sorted({x for x in raw if isinstance(x, str) and x and x != "player"}) if isinstance(raw, list) else []


def ids(state):
    from solitaireplus.career import correspondence
    return correspondence.data(state).setdefault("watchlist", [])


def toggle(state, entry):
    key = entry.get("id")
    if entry.get("is_player") or not isinstance(key, str) or not key or key == "player":
        return False
    watched = ids(state)
    if key in watched:
        watched.remove(key)
    else:
        watched.append(key)
    return True


def filter_rows(rows, query, watched=None):
    query = query.strip().casefold()
    return [dict(row, display_rank=rank) for rank, row in enumerate(rows, 1)
            if (watched is None or row.get("id") in watched)
            and query in str(row.get("name", "")).casefold()]
