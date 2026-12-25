"""Career records: observed peaks, isolated per profile."""

def number(value, default=0):
    import math
    if isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value):
        return int(round(value))
    return default

def capture(raw, career, progression):
    raw = raw if isinstance(raw, dict) else {}
    ratings = career.get("ratings", {})
    values = {"global": career.get("rating", 1000), "strategy": ratings.get("strategy", 1000), "poker": ratings.get("poker", 1000), "casino": ratings.get("casino", 1000), "cash": career.get("cash", 0), "fans": career.get("fans", 0), "level": progression.get("level", 1)}
    result = {key: max(number(raw.get(key), number(value)), number(value)) for key,value in values.items()}
    result["since_day"] = max(1, number(raw.get("since_day"), number(career.get("career_day"), 1)))
    result["finance"] = normalize_finance(raw.get("finance"))
    return result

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
    career = data.get("career", {})
    state.career_records = capture(career.get("records"), career, data.get("progression", {}))

def capture_save(state, data):
    career = data["career"]
    state.career_records = capture(getattr(state, "career_records", {}), career, data["progression"])
    career["records"] = dict(state.career_records)

def current(state):
    career = {"rating": state.career_rating, "ratings": state.career_ratings, "cash": state.career_cash, "fans": state.career_fans, "career_day": state.career_day}
    return capture(getattr(state, "career_records", {}), career, {"level": state.player_level})

TABS = ("Overview", "Games", "Finances", "Milestones")
_tab = "Overview"


def handle_event(event, position):
    import pygame
    global _tab
    if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
        _tab = "Overview"
        return True
    if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1 and position is not None:
        if pygame.Rect(533, 665, 300, 48).collidepoint(position):
            _tab = "Overview"
            return True
        for i, tab in enumerate(TABS):
            if pygame.Rect(203 + i*240, 113, 230, 42).collidepoint(position):
                _tab = tab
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
    text("Observed peaks since career day " + str(records["since_day"]) + " | Earlier peaks may be unavailable", 22, 683, 100)
    for i, tab in enumerate(TABS):
        rect = pygame.Rect(203+i*240,113,230,42)
        pygame.draw.rect(surface,(75,105,78) if tab == _tab else (32,55,45),rect,border_radius=6)
        text(tab,25,rect.centerx,rect.centery)
    if _tab != "Overview":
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
    if _tab == "Games":
        games = (("solitaire", "Solitaire (head-to-head)"), ("score_four", "Score-Four"), ("texas_holdem", "Texas Hold'em"), ("five_card_draw", "Five Card Draw"), ("seven_card_stud", "Seven Card Stud"), ("five_o_poker", "Five-O Poker"), ("blackjack", "Blackjack"), ("roulette", "Roulette"), ("faro", "Faro"))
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
    elif _tab == "Finances":
        f=records["finance"]
        text("Tracked game settlements only | Not total career income",24,683,185)
        text("Tracking since day " + str(f["since_day"]) if f["since_day"] else "Tracking begins at the next recorded settlement",22,683,220)
        items=(("Current cash",number(state.career_cash)),("Highest cash balance",records["cash"]),("Positive settlement totals",f["gains"]),("Negative settlement totals",f["losses"]),("Net tracked results",f["gains"]-f["losses"]),("Largest positive settlement",f["largest_gain"]),("Largest negative settlement",f["largest_loss"]))
        for i,(label,v) in enumerate(items):
            y=265+i*45
            text(label,25,325,y,align="left")
            text(f"${v:,}",27,1000,y,align="right")
        text(f"Recorded settlements: {f['settlements']:,}",22,683,608)
    else:
        text("Dated career milestones will be added in Batch 12.2.",28,683,350)
