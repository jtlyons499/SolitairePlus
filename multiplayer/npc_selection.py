"""Host-side NPC selection and roster filtering for Hold'em setup."""
import random


def eligible_npcs(roster, npcs, human_seats, seat, query=''):
    if type(seat) is not int or not 1 <= seat <= len(npcs) or seat in human_seats:
        return []
    occupied = {n['id'] for i, n in enumerate(npcs, 1) if i != seat and i not in human_seats}
    query = query.strip().casefold()
    return sorted((n for n in roster if n['id'] not in occupied and query in n['name'].casefold()),
                  key=lambda n: n['name'].casefold())


def select_npc(roster, npcs, human_seats, seat, npc_id):
    """Return a new assignment, swapping a hidden human-seat reserve if needed."""
    chosen = next((n for n in eligible_npcs(roster, npcs, human_seats, seat) if n['id'] == npc_id), None)
    if chosen is None:
        return None
    result = list(npcs)
    previous = result[seat - 1]
    for i, n in enumerate(result, 1):
        if i != seat and n['id'] == npc_id:
            result[i - 1] = previous
            break
    result[seat - 1] = chosen
    return result


def random_npc(roster, npcs, human_seats, seat):
    candidates = eligible_npcs(roster, npcs, human_seats, seat)
    if not candidates:
        return None
    alternatives = [n for n in candidates if n['id'] != npcs[seat - 1]['id']]
    return select_npc(roster, npcs, human_seats, seat, random.choice(alternatives or candidates)['id'])


def shuffle_npcs(roster, npcs, human_seats):
    if not any(i not in human_seats for i in range(1, len(npcs) + 1)):
        return None
    return random.sample(roster, len(npcs))
