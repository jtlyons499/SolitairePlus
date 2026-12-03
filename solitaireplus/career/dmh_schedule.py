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
