"""Career records: observed peaks, isolated per profile."""

def number(value, default=0):
    import math
    if isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value):
        return int(round(value))
    return default

# Thresholds are intentionally finite; existing accomplishments are baselined.
MILESTONE_GROUPS = (
    ("global", "Global rating", (1200, 1500, 1800, 2000, 2200, 2500, 3000)),
    ("strategy", "Strategy rating", (1500, 2000, 2500, 3000)),
    ("poker", "Poker rating", (1500, 2000, 2500, 3000)),
    ("casino", "Casino rating", (1500, 2000, 2500, 3000)),
    ("cash", "Cash balance", (10000, 50000, 100000, 500000, 1000000)),
    ("fans", "Fans", (1000, 10000, 50000, 100000, 500000, 1000000)),
    ("level", "Level", (5, 10, 20, 30, 40, 50)),
    ("rounds", "Rounds won", (1, 10, 50, 100, 500, 1000)),
    ("challenges", "Challenges won", (1, 10, 25, 50, 100)),
    ("championships", "Poker championships", (1, 5, 10, 25)),
    ("prestige", "Prestige", (1,)),
)


def capture_milestones(raw, career, peaks):
    values = dict(peaks)
    playoffs = career.get("poker_playoffs") or {}
    values.update(rounds=career.get("rounds_won", 0), challenges=career.get("challenges_won", 0), championships=playoffs.get("championships", 0), prestige=career.get("prestige", 0))
    day = max(1, number(career.get("career_day"), 1))
    previous = raw.get("milestones")
    initialized = isinstance(previous, dict) and isinstance(previous.get("seen"), list)
    seen = set(x for x in previous["seen"] if isinstance(x, str)) if initialized else set()
    events = []
    if initialized:
        for entry in previous.get("events", []):
            if isinstance(entry, dict) and isinstance(entry.get("id"), str) and isinstance(entry.get("label"), str) and number(entry.get("day")) > 0:
                events.append(dict(entry))
                seen.add(entry["id"])
    for key, label, thresholds in MILESTONE_GROUPS:
        for threshold in thresholds:
            ident = f"{key}:{threshold}"
            if number(values.get(key)) < threshold or ident in seen:
                continue
            seen.add(ident)
            if initialized:
                amount = f"${threshold:,}" if key == "cash" else f"{threshold:,}"
                events.append({"id": ident, "label": "Prestige unlocked" if key == "prestige" else f"{label}: {amount}", "day": day})
    return {"seen": sorted(seen), "events": events, "since_day": max(1, number(previous.get("since_day"), day)) if initialized else day}


def capture(raw, career, progression):
    raw = raw if isinstance(raw, dict) else {}
    ratings = career.get("ratings", {})
    values = {"global": career.get("rating", 1000), "strategy": ratings.get("strategy", 1000), "poker": ratings.get("poker", 1000), "casino": ratings.get("casino", 1000), "cash": career.get("cash", 0), "fans": career.get("fans", 0), "level": progression.get("level", 1)}
    result = {key: max(number(raw.get(key), number(value)), number(value)) for key,value in values.items()}
    result["since_day"] = max(1, number(raw.get("since_day"), number(career.get("career_day"), 1)))
    from solitaireplus.career import playtime
    result["playtime"] = playtime.normalize(raw.get("playtime"))
    result["activity"] = normalize_activity(raw.get("activity"))
    result["finance"] = normalize_finance(raw.get("finance"))
    result["milestones"] = capture_milestones(raw, career, result)
    return result

ACTIVITY_LIMIT = 250


def normalize_activity(raw):
    raw = raw if isinstance(raw, dict) else {}
    events = raw.get("events", [])
    snapshot = raw.get("snapshot")
    return {"snapshot": snapshot if isinstance(snapshot, dict) else None,
            "events": [e for e in events if isinstance(e, dict)][-ACTIVITY_LIMIT:] if isinstance(events, list) else []}


def capture_activity(raw, data):
    """Internal save-checkpoint observations, not a complete transaction ledger."""
    log = normalize_activity(raw)
    c = data.get("career", {})
    mail = c.get("mail_state") or {}
    contracts = (mail.get("sponsors") or {}).get("contracts", [])
    snapshot = {"job": c.get("job"), "residence": c.get("residence"),
                "prestige": number(c.get("prestige")),
                "championships": number((c.get("poker_playoffs") or {}).get("championships")),
                "bigfoot": bool((c.get("bigfoot_story") or {}).get("finished")),
                "alien": bool((c.get("alien_story") or {}).get("finished")),
                "achievements": sorted({x for x in (data.get("achievements") or {}).get("unlocked", []) if isinstance(x, str)}),
                "contracts": {str(x["id"]): x.get("status") for x in contracts if isinstance(x, dict) and "id" in x}}
    previous = log["snapshot"]
    if previous is not None:
        day = max(1, number(c.get("career_day"), 1))
        def add(kind, **details):
            log["events"].append(dict(day=day, kind=kind, **details))
        for key in ("job", "residence", "prestige", "championships", "bigfoot", "alien"):
            if key in previous and previous[key] != snapshot[key]:
                add(key, before=previous[key], after=snapshot[key])
        for ident in sorted(set(snapshot["achievements"]) - set(previous.get("achievements", []))):
            add("achievement", id=ident)
        for ident, status in snapshot["contracts"].items():
            before = previous.get("contracts", {}).get(ident)
            if before != status:
                add("contract", id=ident, before=before, after=status)
    log["snapshot"] = snapshot
    log["events"] = log["events"][-ACTIVITY_LIMIT:]
    return log


def normalize_finance(raw):
    raw = raw if isinstance(raw, dict) else {}
    return {key: max(0, number(raw.get(key))) for key in ("gains", "losses", "largest_gain", "largest_loss", "settlements", "since_day")}


def record_finance(records, net, day):
    if not isinstance(records, dict):
        return
    f = normalize_finance(records.get("finance"))
    net = number(net)
    if not f["since_day"]:
        f["since_day"] = max(1, number(day, 1))
    f["settlements"] += 1
    f["gains"] += max(0, net)
    f["losses"] += max(0, -net)
    f["largest_gain"] = max(f["largest_gain"], net)
    f["largest_loss"] = max(f["largest_loss"], -net)
    records["finance"] = f


def load(state, data):
    from solitaireplus.career import playtime
    playtime.reset(state)
    career = data.get("career", {})
    state.career_records = capture(career.get("records"), career, data.get("progression", {}))

def capture_save(state, data):
    career = data["career"]
    state.career_records = capture(getattr(state, "career_records", {}), career, data["progression"])
    state.career_records["activity"] = capture_activity(state.career_records["activity"], data)
    career["records"] = dict(state.career_records)

def current(state):
    career = {"rating": state.career_rating, "ratings": state.career_ratings, "cash": state.career_cash, "fans": state.career_fans, "career_day": state.career_day, "rounds_won": state.career_rounds_won, "challenges_won": state.career_challenges_won, "poker_playoffs": state.career_poker_playoffs, "prestige": state.career_prestige}
    return capture(getattr(state, "career_records", {}), career, {"level": state.player_level})

TABS = ("Overview", "Games", "Finances", "Milestones", "Playtime")
from types import SimpleNamespace as _RuntimeNamespace

_runtime_state = _RuntimeNamespace()
_runtime_state._tab = "Overview"
_runtime_state._milestone_page = 0
_PAGE_SIZE = 9


def handle_event(event, position):
    import pygame
    if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
        _runtime_state._tab = "Overview"
        _runtime_state._milestone_page = 0
        return True
    if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1 and position is not None:
        if pygame.Rect(533, 665, 300, 48).collidepoint(position):
            _runtime_state._tab = "Overview"
            _runtime_state._milestone_page = 0
            return True
        if _runtime_state._tab == "Milestones":
            if pygame.Rect(390, 600, 100, 40).collidepoint(position):
                _runtime_state._milestone_page = max(0, _runtime_state._milestone_page - 1)
            elif pygame.Rect(876, 600, 100, 40).collidepoint(position):
                _runtime_state._milestone_page += 1
        for i, tab in enumerate(TABS):
            if pygame.Rect(103 + i*232, 113, 222, 42).collidepoint(position):
                _runtime_state._tab = tab
                _runtime_state._milestone_page = 0
                break
    return False

def draw(surface, state, get_font):
    import pygame
    records = current(state)
    surface.fill((16, 29, 26))
    def text(value, size, x, y, color=(240, 240, 230), align="center"):
        image = get_font(None, size).render(str(value), True, color)
        anchor = {"left": "midleft", "right": "midright", "center": "center"}[align]
        surface.blit(image, image.get_rect(**{anchor: (x, y)}))
    text("CAREER RECORDS", 44, 683, 55)
    for i, tab in enumerate(TABS):
        rect = pygame.Rect(103+i*232,113,222,42)
        pygame.draw.rect(surface,(75,105,78) if tab == _runtime_state._tab else (32,55,45),rect,border_radius=6)
        text(tab,25,rect.centerx,rect.centery)
    if _runtime_state._tab != "Overview":
        draw_detail(surface, state, records, text)
        rect=pygame.Rect(533,665,300,48)
        pygame.draw.rect(surface,(75,105,78),rect,border_radius=7)
        text("Back to Calendar",26,683,689)
        return
    items = [("Peak Global Rating",records["global"]),("Peak Strategy Rating",records["strategy"]),("Peak Poker Rating",records["poker"]),("Peak Casino Rating",records["casino"]),("Highest Cash Balance",f'${records["cash"]:,}'),("Peak Fans",records["fans"]),("Peak Level",records["level"]),("Rounds Won",state.career_rounds_won),("Challenges Won",state.career_challenges_won),("Poker Championships",state.career_poker_playoffs.get("championships",0)),("Total Moves",state.career_total_moves),("Career Day",state.career_day)]
    for i,(label,value) in enumerate(items):
        x=105+(i%3)*390; y=165+(i//3)*120
        rect=pygame.Rect(x,y,376,108)
        pygame.draw.rect(surface,(32,55,45),rect,border_radius=8)
        pygame.draw.rect(surface,(194,159,80),rect,2,border_radius=8)
        text(label,24,rect.centerx,y+29)
        text(f"{value:,}" if isinstance(value,int) else value,36,rect.centerx,y+72)
    rect=pygame.Rect(533,665,300,48)
    pygame.draw.rect(surface,(75,105,78),rect,border_radius=7)
    text("Back to Calendar",26,683,689)


def draw_detail(surface, state, records, text):
    import pygame
    if _runtime_state._tab == "Playtime":
        from solitaireplus.career import playtime
        p = records["playtime"]
        summary = [("Total active career time", playtime.duration(playtime.total(p))), ("Game time", playtime.duration(sum(p["games"].values()))), ("Menu time", playtime.duration(p["menus"])), ("Sessions", p["sessions"]), ("Longest session", playtime.duration(p["longest"]))]
        for i,(label,value) in enumerate(summary):
            text(label,25,110,190+i*45,align="left")
            text(value,25,625,190+i*45,align="right")
        text("Individual games",30,1000,180)
        games = sorted(p["games"].items(),key=lambda kv:(-kv[1],kv[0]))
        for i,(key,value) in enumerate(games):
            x=700+(i//10)*300; y=220+(i%10)*34
            text(key.replace("_"," ").title(),20,x,y,align="left")
            text(playtime.duration(value),20,x+285,y,align="right")
        return
    if _runtime_state._tab == "Games":
        games = (("solitaire_head_to_head", "Solitaire (Head-to-Head)"), ("score_four", "Score-Four"), ("texas_holdem", "Texas Hold'em"), ("five_card_draw", "Five Card Draw"), ("seven_card_stud", "Seven Card Stud"), ("five_o_poker", "Five-O Poker"), ("blackjack", "Blackjack"), ("roulette", "Roulette"), ("faro", "Faro"))
        text("Recorded rated results | Poker counts rated sessions, not hands",22,683,181)
        cols=(290,600,745,880,1010,1160)
        for x,label in zip(cols,("Game","Played","Wins","Draws","Losses","Win %")):
            text(label,24,x,218)
        results=getattr(state,"career_rating_results",{}) or {}
        for i,(key,label) in enumerate(games):
            y=255+i*39
            pygame.draw.rect(surface,(32,55,45),pygame.Rect(105,y-17,1156,35),border_radius=4)
            r=results.get(key,{}) or {}
            played,wins,draws,losses=(max(0,number(r.get(k))) for k in ("played","wins","draws","losses"))
            for x,v in zip(cols,(label,played,wins,draws,losses,f"{100*wins/played:.1f}%" if played else "--")):
                text(v,23,x,y)
        text("Unrated games and unrecorded historical results are not included.",21,683,626)
    elif _runtime_state._tab == "Finances":
        f=records["finance"]
        text("Tracked game settlements only | Not total career income",24,683,185)
        items=(("Current cash",number(state.career_cash)),("Highest cash balance",records["cash"]),("Positive settlement totals",f["gains"]),("Negative settlement totals",f["losses"]),("Net tracked results",f["gains"]-f["losses"]),("Largest positive settlement",f["largest_gain"]),("Largest negative settlement",f["largest_loss"]))
        for i,(label,v) in enumerate(items):
            y=265+i*45
            text(label,25,325,y,align="left")
            text(f"${v:,}",27,1000,y,align="right")
        text(f"Recorded settlements: {f['settlements']:,}",22,683,608)
    else:
        m = records["milestones"]
        events = sorted(m["events"], key=lambda e: e["day"], reverse=True)
        pages = max(1, (len(events) + _PAGE_SIZE - 1) // _PAGE_SIZE)
        _runtime_state._milestone_page = min(_runtime_state._milestone_page, pages - 1)
        text("Milestones | Newest first", 23, 683, 185)
        if not events:
            text("No new milestones recorded yet.", 30, 683, 360)
        for i, entry in enumerate(events[_runtime_state._milestone_page * _PAGE_SIZE:(_runtime_state._milestone_page + 1) * _PAGE_SIZE]):
            y = 255 + i * 37
            pygame.draw.rect(surface, (32,55,45), pygame.Rect(205,y-16,956,33), border_radius=4)
            text(entry["label"], 24, 230, y, align="left")
            text(f"Career day {entry['day']:,}", 23, 1135, y, align="right")
        for x, label, enabled in ((390,"Previous",_runtime_state._milestone_page > 0),(876,"Next",_runtime_state._milestone_page + 1 < pages)):
            pygame.draw.rect(surface,(75,105,78) if enabled else (32,55,45),pygame.Rect(x,600,100,40),border_radius=5)
            text(label,22,x+50,620)
        text(f"Page {_runtime_state._milestone_page + 1} / {pages} | {len(events)} milestones",22,683,620)
