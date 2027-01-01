"""Career correspondence, relationship history and monthly reports. No graphics or I/O."""
from calendar import month_name
from hashlib import sha256
from random import Random
from solitaireplus.career import inbox, email_templates as copy
from solitaireplus.npc.personality import get_npc_traits

REPLIES = (("friendly", "Friendly", 8), ("neutral", "Neutral", 1), ("taunt", "Taunt", -12))
GAME_NAMES = {"solitaire":"Head-to-Head Solitaire", "score_four":"Score-Four", "texas_holdem":"Texas Hold'em", "five_card_draw":"Five Card Draw", "seven_card_stud":"Seven Card Stud", "five_o_poker":"Five-O Poker"}


def integer(value, default=0):
    try:
        return int(round(float(value)))
    except (ValueError, TypeError, OverflowError):
        return default


def active(s):
    return getattr(s, "current_game_mode", None) in ("career", "head_to_head") and getattr(s, "free_play_snapshot", None) is None


def date(s):
    return f"{s.career_year:04d}-{s.career_month:02d}"


def ranking(rows, s):
    result = [{"id": str(row["id"]), "name": str(row.get("name", "Player")), "rating": integer(row.get("rating"), 1000)} for row in rows if row.get("id") is not None and str(row["id"]) != "player"]
    result.append({"id":"player", "name":str(s.player_name), "rating":integer(s.career_rating,1000)})
    return sorted(result, key=lambda row: -row["rating"])


def normalize(raw, s):
    raw = raw if isinstance(raw, dict) else {}
    from solitaireplus.career import sponsors
    contracts = sponsors.normalize(raw.get("sponsors"))
    from solitaireplus.career import tabloid
    press = tabloid.normalize(raw.get("press"))
    from solitaireplus.career import press_triggers
    triggers = press_triggers.normalize(raw.get("press_triggers"))
    from solitaireplus.career.watchlist import normalize_ids
    watched = normalize_ids(raw.get("watchlist"))
    cash = integer(s.career_cash)
    wallets = raw.get('duel_wallets', {})
    wallets = {str(k): max(0, integer(v)) for k,v in wallets.items()} if isinstance(wallets,dict) else {}
    income_month = integer(raw.get('duel_income_month'), -1)
    relations = {}
    for key, value in (raw.get("relations") if isinstance(raw.get("relations"), dict) else {}).items():
        if not isinstance(value, dict):
            continue
        relations[str(key)] = {"affinity":max(-100,min(100,integer(value.get("affinity")))),
            "played":max(0,integer(value.get("played"))), "wins":max(0,integer(value.get("wins"))),
            "losses":max(0,integer(value.get("losses"))), "streak":integer(value.get("streak")),
            "last_mail_day":integer(value.get("last_mail_day"),-1000)}
    sources = raw.get("cash_sources", {})
    sources = {str(k):integer(v) for k,v in sources.items()} if isinstance(sources,dict) else {}
    previous = raw.get("ranking", [])
    previous = [{"id":str(r["id"]),"name":str(r.get("name","Player")),"rating":integer(r.get("rating"),1000)} for r in previous if isinstance(r,dict) and "id" in r] if isinstance(previous,list) else []
    if raw.get("period",date(s)) != date(s):
        # A legacy/manual calendar warp cannot reconstruct missed periods. Start at this balance.
        raw={}; sources={}; previous=[]
    return {"watchlist":watched, "press_triggers":triggers, "press":press, "sponsors":contracts, "duel_wallets":wallets, "duel_income_month":income_month, "relations":relations, "period":str(raw.get("period",date(s))), "cash_open":integer(raw.get("cash_open"),cash),
            "cash_seen":integer(raw.get("cash_seen"),cash), "cash_sources":sources,
            "ranking":previous, "partial":bool(raw.get("partial",True))}


def data(s):
    if not isinstance(getattr(s,"career_mail_state",None),dict) or "relations" not in s.career_mail_state:
        s.career_mail_state = normalize(None,s)
    return s.career_mail_state


def set_baseline(s, rows):
    d=data(s)
    if not d["ranking"]:
        d["ranking"]=ranking(rows,s)


def observe_cash(s, source="Other / unclassified", *, force=False):
    """Record the actual balance difference; no imagined cash movements."""
    if not force and not active(s):
        return
    if not hasattr(s,"career_mail_state"):
        return
    d=data(s)
    now=integer(s.career_cash)
    delta=now-d["cash_seen"]
    if delta:
        d["cash_sources"][source]=d["cash_sources"].get(source,0)+delta
    d["cash_seen"]=now


def send(s,key,sender,subject,body,kind="system",sender_id=None,replyable=False):
    if not active(s):
        return False
    return inbox.deliver(s,key,sender,subject,body,kind=kind,sender_id=sender_id,replyable=replyable,date=date(s))


def send_template(s,key,message,kind="system",sender_id=None,replyable=False):
    if not active(s): return False
    return inbox.deliver_template(s,key,message,kind=kind,sender_id=sender_id,replyable=replyable,date=date(s))

def relation(s,npc_id):
    return data(s)["relations"].setdefault(str(npc_id),{"affinity":0,"played":0,"wins":0,"losses":0,"streak":0,"last_mail_day":-1000})


def affinity(s, npc_id):
    """Read the relationship without creating a record just by viewing mail."""
    data = getattr(s, "career_mail_state", None) or {}
    return max(-100, min(100, integer(data.get("relations", {}).get(str(npc_id), {}).get("affinity"))))


def match(s,npc,game,score, *, forfeit=False, recovering=False):
    """Record actual settled head-to-head or poker-table comparison, not simulated results."""
    if (not recovering and not active(s)) or not isinstance(npc,dict) or npc.get("id") is None:
        return False
    npc_id=str(npc["id"]); name=str(npc.get("name","Rival")); r=relation(s,npc_id)
    r["played"]+=1
    traits=get_npc_traits(npc)
    if score>0.5:
        r["wins"]+=1; r["streak"]=max(0,r["streak"])+1; r["affinity"]-=max(1, traits["bitterness"]//2)
    elif score<0.5:
        r["losses"]+=1; r["streak"]=min(0,r["streak"])-1; r["affinity"]+=1
    else: r["streak"]=0
    r["affinity"]=max(-100,min(100,r["affinity"]))
    day=integer(s.career_day)
    if day-r["last_mail_day"]<3 or (r["played"]!=1 and r["played"]%3 and abs(r["streak"])!=3):
        return False
    label=GAME_NAMES.get(game,game.replace("_"," ").title())
    if forfeit: template="match_forfeit"
    elif score>0.5 and (r["affinity"]<=-12 or r["streak"]>=3 or traits["bitterness"]>=9): template="match_rival"
    elif score>0.5: template="match_win"
    elif score<0.5: template="match_loss_hostile" if traits['aggressiveness']>=8 or r['affinity']<0 else "match_loss"
    else: template="match_draw"
    key=f"npc_match:{npc_id}:{r['played']}"
    message=copy.render_message(template,key,npc=name,game=label,wins=r['wins'],losses=r['losses'],draws=r['played']-r['wins']-r['losses'])
    sent=inbox.deliver_template(s,key,message,kind="npc",sender_id=npc_id,replyable=True,date=date(s))
    if sent: r["last_mail_day"]=day
    return sent


def reply(s,message_id,choice):
    if not active(s): return False
    m=next((m for m in s.career_inbox if m["id"]==message_id),None)
    option=next((row for row in REPLIES if row[0]==choice),None)
    if not m or m.get("deleted") or (message_id.startswith("duel:") and message_id.endswith(":result")) or not m.get("replyable") or m.get("reply") or not m.get("sender_id") or not option: return False
    r=relation(s,m["sender_id"]); r["affinity"]=max(-100,min(100,r["affinity"]+option[2]))
    m["reply"]=choice; m["read"]=True
    # Monthly conversations get one short response, never a reply loop.
    if message_id.startswith("npc_month:"):
        key = message_id + ":reply"
        response = copy.render_message("reply_followup_" + choice, key, npc=m["sender"])
        inbox.deliver_template(s, key, response, kind="npc", sender_id=m["sender_id"], date=date(s))
    return True


def news_reaction(s,headline,body,category):
    if not active(s) or not hasattr(s,"career_mail_state"): return False
    category=str(category)
    if category not in ("ratings","fans","job","residence","competition","poker","casino","arcade","cards","casual","niche"): return False
    if category in ("competition","poker","casino","arcade","cards","casual","niche") and not str(s.player_name).casefold() in (str(headline)+" "+str(body)).casefold(): return False
    template="notice_playoff" if category=="poker" and "PLAYOFFS" in headline.upper() else "notice_"+category if category in ("ratings","fans","job","residence") else "notice_competition"
    # Limit ordinary activity notices to one per category per day, but keep unique milestones.
    suffix=sha256(str(headline).encode()).hexdigest()[:16] if category in ("ratings","fans") else str(s.career_day)
    key=f"notice:{category}:{suffix}:p{getattr(s,'career_prestige',0)}"
    return send_template(s,key,copy.render_message(template,key,news_body=str(body)),"notice")


def _rank_line(index,row,old):
    previous=old.get(row["id"])
    if previous is None: change="NEW"
    else:
        old_rank,old_rating=previous
        delta=old_rank-index
        movement=f"↑{delta}" if delta>0 else f"↓{-delta}" if delta<0 else "="
        change=f"{movement} | {row['rating']-old_rating:+,} rating"
    return f"#{index} {row['name']} | {row['rating']:,} | {change}"


def monthly(s,rows,old_year,old_month,npcs=()):
    if not active(s): return False
    d=data(s); period=f"{old_year:04d}-{old_month:02d}"
    if d["period"]!=period: return False
    observe_cash(s)
    new_date=date(s); label=f"{month_name[old_month]} {old_year}"
    after=ranking(rows,s)
    old={r["id"]:(i,r["rating"]) for i,r in enumerate(d["ranking"],1)}
    top=[_rank_line(i,r,old) for i,r in enumerate(after[:10],1)]
    player=next(((_rank_line(i,r,old)) for i,r in enumerate(after,1) if r["id"]=="player"),None)
    if player and not any(r["id"]=="player" for r in after[:10]): top.extend(["", "Your standing:",player])
    key=f"courrier:{new_date}"
    send_template(s,key,copy.render_message("leaderboard",key,date=new_date,month=month_name[s.career_month],year=s.career_year,standings="\n".join(top),partial="\n\nFirst report: comparison starts when correspondence tracking began." if d["partial"] else ""),"leaderboard")
    closing=integer(s.career_cash); delta=closing-d["cash_open"]
    sources=dict(d["cash_sources"]); remainder=delta-sum(sources.values())
    if remainder: sources["Other / unclassified"]=sources.get("Other / unclassified",0)+remainder
    movements="\n".join(f"{key}: {'+' if value>=0 else '-'}${abs(value):,}" for key,value in sorted(sources.items()) if value) or "No net movement recorded."
    key=f"bank:{period}"
    send_template(s,key,copy.render_message("finance",key,period=period,month=label,opening=d['cash_open'],closing=closing,net=delta,movements=movements,partial="\n\nPartial statement: tracking began during this period." if d['partial'] else ""),"finance")
    # Deterministic variation: reloading cannot reroll the same monthly mail.
    rng=Random(int.from_bytes(sha256(f"{s.player_name}:{new_date}".encode()).digest()[:8],"big"))
    ratings={r["id"]:r["rating"] for r in after}
    candidates=[n for n in npcs if isinstance(n,dict) and n.get("id") is not None and str(n["id"]) in ratings]
    if candidates and rng.random()<0.40:
        nearby=sorted(candidates,key=lambda n:abs(ratings[str(n["id"])]-integer(s.career_rating)))[:8]
        npc=rng.choice(nearby); npc_id=str(npc["id"]); rel=relation(s,npc_id)
        if integer(s.career_day)-rel["last_mail_day"]>=3:
            key=f"npc_month:{new_date}"
            template="monthly_friendly" if rel["affinity"]>=-10 else "monthly_hostile"
            if send_template(s,key,copy.render_message(template,key,npc=str(npc.get("name","Rival"))),"npc",npc_id,True): rel["last_mail_day"]=integer(s.career_day)
    from solitaireplus.career import duels
    duels.expire(s)
    duels.credit_monthly_income(s, candidates)
    if rng.random() < 0.65:
        npc = duels.choose_rival(s, candidates, rng)
        if npc is not None:
            duels.invite(s, npc, f"duel:{new_date}:{npc['id']}", game=duels.preferred_game(npc,rng))
    if rng.random()<0.45:
        key=f"random:{new_date}"
        send_template(s,key,copy.render_message(rng.choice(copy.spam_keys()),key),"spam")
    d.update(period=new_date,cash_open=closing,cash_seen=closing,cash_sources={},ranking=after,partial=False)
    return True
