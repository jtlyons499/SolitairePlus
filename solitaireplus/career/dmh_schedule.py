"""One Dead Man's Hand challenge per career month."""
CHALLENGE_ID = "dead_mans_hand"


def schedule_dmh(schedule, challenge_type, current_day=1):
    """Replace one unplayed challenge, preserving history and other activities."""
    if any(e.get("challenge_id") == CHALLENGE_ID for e in schedule):
        return False
    choices = [e for e in schedule if e.get("activity_type") == challenge_type
               and not e.get("completed") and e.get("day_number", 0) >= current_day]
    if not choices:
        return False
    entry = choices[-1]
    entry.update(title="Dead Man's Hand", challenge_id=CHALLENGE_ID,
                 challenge_name="Dead Man's Hand")
    return True


ACTION_EVENTS = {CHALLENGE_ID: "Dead Man's Hand", "wild_west_holdem": "Wild West Hold'em"}


def schedule_action_events(schedule, challenge_type, round_type, current_day=1):
    """Reconcile only unplayed challenge/round slots. History is immutable."""
    schedule = [e for e in schedule if isinstance(e,dict)]
    def mutable(entry):
        return not entry.get("career_activity") and not entry.get("wild_west_attempt") and not entry.get("completed") and entry.get("day_number", 0) >= current_day

    def ordinary(entry):
        return entry.get("activity_type") == challenge_type and entry.get("challenge_id") not in ACTION_EVENTS

    def to_round(entry):
        entry.update(activity_type=round_type, title="Play Solitaire")
        entry.pop("challenge_id", None)
        entry.pop("challenge_name", None)

    for identity, title in ACTION_EVENTS.items():
        found = [e for e in schedule if e.get("challenge_id") == identity]
        historic = [e for e in found if not mutable(e)]
        future = [e for e in found if mutable(e)]
        # Preserve historical duplicates but prevent all additional future ones.
        keep = 0 if historic else 1
        for entry in future[keep:]:
            to_round(entry)
        if historic or future:
            continue
        eligible = [e for e in schedule if mutable(e) and ordinary(e)]
        if not eligible:
            eligible = [e for e in schedule if mutable(e) and e.get("activity_type")==round_type]
        if eligible:
            # Spread the two guaranteed events across the month when possible.
            ideal = 10 if identity==CHALLENGE_ID else 23
            entry=min(eligible,key=lambda e:(abs(e["day_number"]-ideal),e["day_number"]))
            entry.update(activity_type=challenge_type,title=title,challenge_id=identity,challenge_name=title)
    historic_count = sum(ordinary(e) and not mutable(e) for e in schedule)
    future = [e for e in schedule if ordinary(e) and mutable(e)]
    for entry in future[max(0,2-historic_count):]:
        to_round(entry)
