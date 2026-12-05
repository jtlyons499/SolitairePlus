"""Pure rules and persistent progression for the career Poker Playoffs."""

STARTING_CHIPS = 25000
SMALL_BLIND = 125
BIG_BLIND = 250
ROUND_COUNT = 8



def event_period(year, month):
    """Stable two-month period identifier, independent of calendar day."""
    if type(year) is not int or type(month) is not int or year < 1 or not 1 <= month <= 12:
        raise ValueError("Invalid career date")
    return year * 6 + (month - 1) // 2


def _integer(value, default, low, high):
    return value if type(value) is int and low <= value <= high else default


def normalize_progress(raw=None):
    raw = raw if isinstance(raw, dict) else {}
    round_number = _integer(raw.get("round"), 1, 1, ROUND_COUNT + 1)
    championships = _integer(raw.get("championships"), 0, 0, 10**9)
    legacy_complete = round_number == ROUND_COUNT + 1
    if legacy_complete:
        championships = max(1, championships)
        round_number = 1
    last_period = _integer(raw.get("last_period"), -1, -1, 10**9)
    active = raw.get("active")
    if legacy_complete or not isinstance(active, dict) or active.get("period") != last_period or active.get("round") != round_number or round_number > ROUND_COUNT or last_period < 0:
        active = None
    else:
        active = {"period": last_period, "round": round_number}
    return {"round": round_number, "last_period": last_period, "active": active,
            "championships": championships,
            "season_roster": normalize_season_roster(raw.get("season_roster")),
            "previous_roster": normalize_season_roster(raw.get("previous_roster")),
            "championship_periods": [v for v in raw.get("championship_periods", []) if type(v) is int and 0 <= v <= 10**9] if isinstance(raw.get("championship_periods"), list) else [],
            "retry_history": {} if legacy_complete else normalize_retry_history(raw.get("retry_history"))}


def can_enter(progress, period):
    p = normalize_progress(progress)
    return type(period) is int and 0 <= period <= 10**9 and period > p["last_period"] and p["round"] <= ROUND_COUNT


def begin_attempt(progress, period):
    """Consume the event immediately, preventing repeat entry after a reload."""
    p = normalize_progress(progress)
    if not can_enter(p, period):
        return None
    p["last_period"] = period
    p["active"] = {"period": period, "round": p["round"]}
    return p


def qualifying_places(round_number):
    if type(round_number) is not int or not 1 <= round_number <= ROUND_COUNT:
        raise ValueError("Invalid playoff round")
    return 3 if round_number <= 2 else 2 if round_number <= 6 else 1


def hand_limits(round_number):
    """Minimum voluntary qualification and maximum completed hands."""
    qualifying_places(round_number)
    return (15, 25) if round_number <= 2 else (20, 35) if round_number <= 6 else (35, 50)


def opening_hands(round_number):
    return {25: 5, 35: 7, 50: 10}[hand_limits(round_number)[1]]


def round_stakes(round_number):
    """Equal 100-big-blind stacks. Return starting chips, small and big blind."""
    qualifying_places(round_number)
    chips = 25000 if round_number <= 2 else 50000 if round_number <= 6 else 100000 if round_number == 7 else 250000
    return chips, chips // 200, chips // 100


def evaluate_attempt(hands, player_chips, opponent_chips, *, voluntary=False, round_number=1, bust_rank=None):
    """Evaluate settled stacks only; None means the session should continue.

    Opponent stacks must include eliminated seats (zero), not an empty roster.
    Ties qualify only if all tied seats fit within the cutoff. No entry stake is deducted.
    """
    minimum, maximum = hand_limits(round_number)
    if type(hands) is not int or not 0 <= hands <= maximum:
        raise ValueError("Invalid completed hand count")
    if type(player_chips) is not int or player_chips < 0:
        raise ValueError("Invalid player stack")
    if not isinstance(opponent_chips, (tuple, list)) or not opponent_chips or any(type(x) is not int or x < 0 for x in opponent_chips):
        raise ValueError("Invalid opponent stacks")
    starting_chips = round_stakes(round_number)[0]
    if player_chips + sum(opponent_chips) != starting_chips * (len(opponent_chips) + 1):
        raise ValueError("Stacks must conserve the comped chips after settlement")
    cutoff = qualifying_places(round_number)
    qualifies = sum(x >= player_chips for x in opponent_chips) < cutoff
    if player_chips == 0:
        rank = elimination_rank(opponent_chips) if bust_rank is None else bust_rank
        if type(rank) is not int or not 1 + sum(x > 0 for x in opponent_chips) <= rank <= len(opponent_chips) + 1:
            raise ValueError("Invalid elimination rank")
        outcome = "advanced" if rank <= cutoff else "busted"
    elif not any(opponent_chips):
        outcome = "advanced"
    elif voluntary and hands < minimum:
        outcome = "dnf"
    elif voluntary or hands == maximum:
        outcome = "advanced" if qualifies else "failed"
    else:
        return None
    return {"outcome": outcome, "hands": hands, "chips": player_chips,
            "profit": max(0, player_chips - starting_chips),
            "rank": rank if player_chips == 0 else 1 + sum(x > player_chips for x in opponent_chips),
            "tied": player_chips > 0 and any(x == player_chips for x in opponent_chips)}


def finish_attempt(progress, period, hands, player_chips, opponent_chips, *, voluntary=False, bust_rank=None):
    """Return (new progress, result) once per active attempt; otherwise None.

    The future session integration must commit progression and payouts together.
    """
    p = normalize_progress(progress)
    if p["active"] is None or type(period) is not int or p["active"]["period"] != period:
        return None
    result = evaluate_attempt(hands, player_chips, opponent_chips, voluntary=voluntary, round_number=p["round"], bust_rank=bust_rank)
    if result is None:
        return None
    result["round"] = p["round"]
    result["season"] = p["championships"] + 1
    if result["outcome"] == "advanced":
        p["round"] += 1
    result["champion"] = p["round"] > ROUND_COUNT
    if result["champion"]:
        p["championships"] += 1
        p["championship_periods"].append(period)
        p["previous_roster"] = p["season_roster"] or [list(row) for row in ROUND_ROSTERS]
        p["season_roster"] = []
        p["retry_history"] = {}
        p["round"] = 1
    result.update(attempt_rewards(result["round"], result["outcome"] == "advanced"))
    p["active"] = None
    return p, result


def schedule_playoffs(schedule, year, month, day, progress):
    """Replace one future ordinary public event in odd months, idempotently."""
    if month % 2 == 0 or not can_enter(progress, event_period(year, month)):
        return
    if any(e.get("event_id") == "poker_playoffs" for e in schedule if isinstance(e, dict)):
        return
    for entry in reversed(schedule):
        if (isinstance(entry, dict) and entry.get("day_number", 0) >= max(16, day)
                and not entry.get("completed") and entry.get("event_id") in
                ("press_interview_01", "sign_autographs_01", "head_to_head_01")):
            entry["event_id"] = "poker_playoffs"
            entry["title"] = "Poker Playoffs"
            return


def settled_stacks(game):
    """Use the last completed hand, or equal starting stacks before hand one."""
    hands = len(game.rating_seen_hands)
    stacks = game.rating_final_stacks
    if not hands:
        starting_chips = round_stakes(getattr(game, "playoff_round", 1) or 1)[0]
        stacks = [starting_chips] * (len(game.npcs) + 1)
    return hands, int(stacks[0]), [int(s) for s in stacks[1:]]


def intro_details(progress, year, month):
    """Read-only preview; opening the screen never consumes an attempt."""
    p = normalize_progress(progress)
    return {"round": min(p["round"], ROUND_COUNT),
            "champion": False, "season": p["championships"] + 1,
            "championships": p["championships"],
            "available": month % 2 == 1 and can_enter(p, event_period(year, month))}


ROUND_ROSTERS = (
    ("sultan_griffin", "molly_courts", "monkus_carlton", "gunther_hindenburg"),
    ("em_marley", "chad_whiskey", "ami_amica", "mohammed_ramadan"),
    ("luke_jingle", "palina_pepper", "iona_mcdougal", "jack_zitbomb"),
    ("crikey_dingo", "jairo_ponytail", "rosalie_de_leon", "olga_mire"),
    ("elinur_butter", "danny_de_leon", "jiu_wang", "melinda_cromwell"),
    ("jacques_rousseau", "asseel_bat", "doon_ficus", "chum_whopper"),
    ("harpreet_rajah", "lewis_nixon", "oussama_defendable", "captain_winters"),
    ("gary_undo", "big_mike", "shelly_barn", "hugh_minx"),
)


def normalize_season_roster(raw):
    if not isinstance(raw, (list, tuple)) or len(raw) != ROUND_COUNT:
        return []
    if any(not isinstance(row, (list, tuple)) or len(row) != 4 for row in raw):
        return []
    ids = [i for row in raw for i in row]
    if any(not isinstance(i, str) or not i for i in ids) or len(set(ids)) != 32:
        return []
    return [list(row) for row in raw]


def season_roster(progress, live, original):
    """Stable tier-matched field; prefer opponents absent from the prior season."""
    import hashlib
    p = normalize_progress(progress)
    if p['championships'] == 0:
        return [list(row) for row in ROUND_ROSTERS]
    if p['season_roster']:
        return p['season_roster']
    previous = p['previous_roster'] or ROUND_ROSTERS
    previous_ids = {i for row in previous for i in row}
    base = {n['id']: n for n in original}
    pool = dict(base)
    pool.update({n['id']: n for n in live if n['id'] in base})
    if len(pool) < 32:
        return []
    live_ids = {n['id'] for n in live}
    def tier(n):
        value = n.get('skill_tier', 'mid')
        return TIER_ORDER.index(value) if value in TIER_ORDER else 1
    def tie(i, r, seat):
        return hashlib.sha256(f"{p['championships']}:{r}:{seat}:{i}".encode()).digest()
    used = set()
    result = []
    for r, template in enumerate(ROUND_ROSTERS):
        row = []
        for seat, old in enumerate(template):
            target = tier(base.get(old, pool.get(old, {})))
            candidates = [i for i in pool if i not in used]
            choice = min(candidates, key=lambda i: (
                abs(tier(pool[i]) - target), i in previous[r], i in previous_ids,
                bool(pool[i].get('playoff_reserve')), i not in live_ids, tie(i, r, seat)))
            used.add(choice)
            row.append(choice)
        result.append(row)
    return result


def round_opponents(round_number, live, original, progress=None):
    """Keep fixed identities; use original metadata if a career NPC has retired."""
    qualifying_places(round_number)
    by_id = {npc['id']: npc for npc in original}
    by_id.update({npc['id']: npc for npc in live})
    ids = retry_field(round_number, live, original, progress)
    return [by_id[i] for i in ids] if len(ids) == 4 and all(i in by_id for i in ids) else []


def elimination_rank(opponent_chips, pre_hand_stacks=None):
    """Survivors place ahead; simultaneous busts rank by starting hand stack.

    Equal starting stacks use the worst shared place for qualification.
    Previously eliminated opponents do not count ahead of this player.
    """
    rank = 1 + sum(x > 0 for x in opponent_chips)
    if pre_hand_stacks is not None:
        if len(pre_hand_stacks) != len(opponent_chips) + 1 or pre_hand_stacks[0] <= 0:
            raise ValueError('Invalid pre-hand stacks')
        rank += sum(end == 0 and start >= pre_hand_stacks[0]
                    for end, start in zip(opponent_chips, pre_hand_stacks[1:]))
    return rank


def bust_rank_for_game(game, chips, opponents):
    if chips:
        return None
    return elimination_rank(opponents, getattr(game, 'playoff_pre_hand_stacks', None))


# cash, fans, fixed rating for advancement, fixed rating for failure
ROUND_REWARDS = (
    (5000, 1000, 70, -25),
    (10000, 5000, 150, -50),
    (15000, 7500, 200, -50),
    (25000, 10000, 250, -75),
    (50000, 25000, 250, -75),
    (100000, 50000, 300, -100),
    (150000, 75000, 750, -150),
    (500000, 150000, 1250, -250),
)


def round_rewards(round_number):
    qualifying_places(round_number)
    return ROUND_REWARDS[round_number - 1]


def attempt_rewards(round_number, advanced):
    cash, fans, gain, loss = round_rewards(round_number)
    return {'bonus_cash': cash if advanced else 0,
            'bonus_fans': fans if advanced else 0,
            'rating_request': gain if advanced else loss}


def remember_eliminations(game):
    """Record each bust from the completed-hand snapshot, not a live wager."""
    hands, chips, opponents = settled_stacks(game)
    if not hands:
        return
    stacks = [chips, *opponents]
    before = getattr(game, 'playoff_pre_hand_stacks', None)
    if before is None or len(before) != len(stacks):
        return
    history = game.playoff_eliminations
    for seat, (start, end) in enumerate(zip(before, stacks)):
        if start > 0 and end == 0:
            history.setdefault(seat, (hands, int(start)))


def final_standings(names, stacks, eliminations, round_number, result):
    """Live stacks sort first; later busts beat earlier busts, then pre-hand stack.

    Tied seats share a display rank; qualification requires the entire tied
    group to fit the cutoff. The human outcome is authoritative (including DNF).
    """
    cutoff = qualifying_places(round_number)
    keys = [(1, int(chips), 0) if chips > 0 else
            (0, *eliminations.get(i, (0, 0))) for i, chips in enumerate(stacks)]
    rows = []
    for seat in sorted(range(len(stacks)), key=lambda i: keys[i], reverse=True):
        rank = 1 + sum(key > keys[seat] for key in keys)
        worst = sum(key >= keys[seat] for key in keys)
        status = 'ADV' if worst <= cutoff else 'OUT'
        if seat == 0:
            status = 'ADV' if result['outcome'] == 'advanced' else 'DNF' if result['outcome'] == 'dnf' else 'OUT'
        rows.append({'rank': rank, 'name': str(names[seat]), 'chips': int(stacks[seat]),
                     'status': status, 'player': seat == 0, 'seat': seat})
    return rows


def standings_news(result, rows, actual_fans, actual_rating):
    """Compact, durable five-row article; plain text survives existing saves."""
    clean = lambda value: ' '.join(str(value).split())
    lines = ['PLAYOFFS_STANDINGS_V1']
    for row in rows:
        lines.append(f"{row['rank']}. {clean(row['name'])} | ${row['chips']:,} | {row['status']}")
    lines.append(f"{result['hands']} hands | Cash +${result['profit'] + result['bonus_cash']:,} | Fans +{actual_fans:,} | Rating {actual_rating:+,}")
    return '\n'.join(lines)


TIER_ORDER = ('low', 'mid', 'strong', 'elite')


def normalize_retry_history(raw):
    result = {}
    if isinstance(raw, dict):
        for key, value in raw.items():
            if str(key) not in tuple(map(str, range(1, 9))) or not isinstance(value, dict):
                continue
            field = value.get('field', [])
            excluded = value.get('excluded', [])
            if not isinstance(field, list) or not isinstance(excluded, list):
                continue
            if len(field) != 4 or len(set(x for x in field if isinstance(x, str))) != 4:
                continue
            result[str(key)] = {'field': list(field),
                'excluded': list(dict.fromkeys(x for x in excluded if isinstance(x, str)))}
    return result


def retry_field(round_number, live, original, progress=None):
    qualifying_places(round_number)
    history = normalize_retry_history(progress.get('retry_history') if isinstance(progress, dict) else None)
    saved = history.get(str(round_number))
    # Preserve the first encounter exactly, regardless of other rounds.
    if saved is None:
        roster = season_roster(progress, live, original)
        return list(roster[round_number-1]) if roster else []
    base = {npc['id']: npc for npc in original}
    by_id = dict(base)
    by_id.update({npc['id']: npc for npc in live})
    field = saved['field']
    excluded = set(saved['excluded'])
    all_original = {i for roster in season_roster(progress, live, original) for i in roster}
    used = {i for i in field if i not in excluded and i in by_id}
    result = []
    def tier(npc):
        value = npc.get('skill_tier', 'mid')
        return TIER_ORDER.index(value) if value in TIER_ORDER else 1
    for old in field:
        if old not in excluded and old in used and old in by_id:
            result.append(old)
            continue
        target = tier(base.get(old, by_id.get(old, {})))
        def choose(allow_old=False):
            candidates = [i for i in by_id if i not in used and (allow_old or i not in excluded)]
            if not candidates:
                return None
            # First exhaust reserves, then use other non-original NPCs, and only
            # then original opponents. Recycling is the final safety fallback.
            return min(candidates, key=lambda i: (
                0 if by_id[i].get('playoff_reserve') else 1 if i not in all_original else 2,
                abs(tier(by_id[i])-target),
                0 if i in live_ids else 1, i))
        live_ids = {npc['id'] for npc in live}
        replacement = choose() or choose(True)
        if replacement is None:
            return []
        used.add(replacement)
        result.append(replacement)
    return result


def record_retry_field(progress, round_number, npcs, rows):
    """Commit the exact played field and only officially qualifying NPC IDs."""
    history = normalize_retry_history(progress.get('retry_history'))
    key = str(round_number)
    field = [npc['id'] for npc in npcs]
    if len(field) != 4 or len(set(field)) != 4:
        raise ValueError('Invalid playoffs field')
    excluded = history.get(key, {}).get('excluded', [])
    for row in rows:
        seat = row['seat']
        if 1 <= seat <= 4 and row['status'] == 'ADV':
            excluded.append(field[seat-1])
    history[key] = {'field': field, 'excluded': list(dict.fromkeys(excluded))}
    progress['retry_history'] = history


def can_cash_out(game):
    if getattr(game, 'playoff_period', None) is None or not getattr(game, 'hand_complete', False):
        return False
    hands, chips, opponents = settled_stacks(game)
    minimum, maximum = hand_limits(game.playoff_round)
    return (minimum <= hands < maximum and chips > 0 and any(opponents)
            and sum(x >= chips for x in opponents) < qualifying_places(game.playoff_round))
