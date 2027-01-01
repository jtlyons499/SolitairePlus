"""Active career time, measured in milliseconds using a monotonic clock."""
from time import monotonic

GAMES = set("playing score_four crazy_eights bango blackjack texas_holdem five_card_draw seven_card_stud roulette horse_races faro five_o_poker blind_mans_bluff king_pong battle_bosses ace_invaders suit_snake dead_mans_hand".split())
EXCLUDED = set("splash menu profile_select mode_select free_play_select debug_menu debug_poker_npc_select options".split())

def normalize(raw):
    raw = raw if isinstance(raw, dict) else {}
    def n(v): return max(0,v) if type(v) is int else 0
    games = raw.get("games", {})
    games = {k:n(v) for k,v in games.items() if isinstance(k,str)} if isinstance(games,dict) else {}
    return dict(games=games, menus=n(raw.get("menus")), sessions=n(raw.get("sessions")), longest=n(raw.get("longest")))

def reset(s):
    s._playtime_runtime = None

def tick(s, focused, activity=False, now=None, game=None):
    now = monotonic() if now is None else now
    screen = getattr(s,"current_state",None)
    eligible = getattr(s,"current_game_mode",None) in ("career","head_to_head") and getattr(s,"free_play_snapshot",None) is None and screen not in EXCLUDED and not getattr(s,"game_pause_menu_open",False) and focused
    records = getattr(s,"career_records",None)
    if not isinstance(records,dict): return
    r = getattr(s,"_playtime_runtime",None)
    if r is None:
        r = s._playtime_runtime = dict(last=now, input=now, session=0, counted=False, previous=None, carry=0.0)
    if activity: r["input"] = now
    dt = now-r["last"]
    r["last"] = now
    category = (game or screen) if screen in GAMES else "menus"
    current = category if eligible and now-r["input"] <= 120 else None
    previous = r["previous"]
    r["previous"] = current
    if screen in ("menu","profile_select","mode_select"):
        r.update(session=0,counted=False,carry=0.0)
    if current is None or previous != current or not 0 < dt <= 2: return
    amount = dt*1000+r["carry"]
    ms = int(amount); r["carry"] = amount-ms
    if not ms: return
    p = records.setdefault("playtime",normalize(None))
    if not r["counted"]: p["sessions"] += 1; r["counted"] = True
    if category == "menus": p["menus"] += ms
    else: p["games"][category] = p["games"].get(category,0)+ms
    r["session"] += ms
    p["longest"] = max(p["longest"],r["session"])

def duration(ms):
    minutes = max(0, ms // 60000)
    days, remainder = divmod(minutes, 1440)
    hours, minutes = divmod(remainder, 60)
    return (f"{days}d " if days else "") + (f"{hours}h " if days or hours else "") + f"{minutes}m"

def total(raw):
    p=normalize(raw)
    return p["menus"]+sum(p["games"].values())
