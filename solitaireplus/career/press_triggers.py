"""Finite publication opportunities, independent of article subject."""
from solitaireplus.career import correspondence, tabloid, playtime

THRESHOLDS = {
    "achievements": (5,15,30,50,75,100,150,200),
    "fans": (1000,7500,23000,78000,150000,350000,750000,1500000),
    "jobs": (4,7,10,15), "residences": (3,5,8,12),
    "level": (10,20,35,50), "rounds": (25,100,250,500,1000,2500),
    "cash": (10000,50000,250000,1000000),
    "hours": (1,3,7,15,30,60,100,200),
    "bigfoot": (1,), "alien": (1,),
}

def normalize(raw):
    raw = raw if isinstance(raw, dict) else {}
    seen = raw.get("seen", [])
    return dict(initialized=bool(raw.get("initialized")), pending=bool(raw.get("pending")),
                seen=sorted(set(x for x in seen if isinstance(x,str))) if isinstance(seen,list) else [],
                year=raw.get("year") if type(raw.get("year")) is int else 0,
                prestige=raw.get("prestige") if type(raw.get("prestige")) is int else 0)

def values(s):
    return dict(achievements=len(set(s.achievement_state.get("unlocked", []))), fans=s.career_fans,
        jobs=len(set(s.career_fan_rewarded_jobs)|{s.career_job}), residences=len(set(s.career_owned_residences)|{s.career_residence}),
        level=s.player_level, rounds=s.career_rounds_won, cash=s.career_cash,
        hours=playtime.total(s.career_records.get("playtime"))//3600000,
        bigfoot=int(bool(s.career_bigfoot_story.get("finished"))), alien=int(bool(s.career_alien_story.get("finished"))))

def observe(s):
    if not correspondence.active(s): return None
    if any(r["template"]=="tabloid_shutdown" for r in tabloid.archive(s)): return None
    d=correspondence.data(s).setdefault("press_triggers",normalize(None))
    reached={f"{key}:{n}" for key,value in values(s).items() for n in THRESHOLDS[key] if value>=n}
    seen=set(d["seen"])
    year=s.career_year; prestige=s.career_prestige
    if not d["initialized"]:
        d.update(initialized=True, year=year, prestige=prestige, pending=not bool(tabloid.archive(s)))
    elif reached-seen or year>d["year"] or prestige>d["prestige"]:
        d["pending"]=True
    d.update(seen=sorted(seen|reached),year=max(year,d["year"]),prestige=max(prestige,d["prestige"]))
    if d["pending"]:
        article=tabloid.publish(s, [])
        if article is not None:
            d["pending"]=False
            return article
    return None
