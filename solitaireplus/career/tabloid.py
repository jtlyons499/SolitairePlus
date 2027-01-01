"""Persistent monthly press stories; rendered copy is frozen at publication."""
import json
from pathlib import Path
from hashlib import sha256
from random import Random
from calendar import month_name


def normalize(raw):
    if not isinstance(raw, list): return []
    rows = {}
    for r in raw:
        if isinstance(r, dict) and all(isinstance(r.get(k), str) for k in ("date", "headline", "body", "template")):
            row = {k:r[k] for k in ("date", "headline", "body", "template")}
            row["read"] = bool(r.get("read", True))
            row["author"] = str(r.get("author", ""))
            if isinstance(r.get("next_day"),int): row["next_day"] = r["next_day"]
            rows[(r["date"], r["template"])] = row
    return sorted(rows.values(), key=lambda r:r["date"], reverse=True)


def archive(s):
    from solitaireplus.career import correspondence
    return correspondence.data(s).setdefault("press", [])


def unread(s):
    return any(not r.get("read", False) for r in archive(s))


def resolve_article(s, article, rows=()):
    """Resolve only supported tokens; preserve literal braces and frozen copy."""
    import re
    fields = ("headline", "body", "author")
    pattern = re.compile(r"\{(npc|rival|rating(?::,)?|player|month|year)\}")
    tokens = {m.group(1) for key in fields for m in pattern.finditer(article.get(key, ""))}
    if not tokens:
        return True
    date = article["date"]
    year, month = map(int, date.split("-"))
    values = {"player": str(s.player_name), "month": month_name[month], "year": str(year)}
    if tokens & {"npc", "rival", "rating", "rating:,"}:
        if not rows:
            from solitaireplus.npc.manager import NPCS
            rows = [{"id": n.get("id"), "name": n.get("name"),
                     "rating": n.get("career_ratings", {}).get("overall", 1000)} for n in NPCS]
        candidates = sorted({str(r["id"]): r for r in rows if r.get("id") is not None and r.get("name") and not r.get("is_player") and str(r["name"]) != str(s.player_name)}.values(), key=lambda r: str(r["id"]))
        if len(candidates) < (2 if "rival" in tokens else 1):
            return False
        rng = Random(int.from_bytes(sha256(f"cast:{s.player_name}:{date}:{article['template']}".encode()).digest()[:8], "big"))
        first = rng.choice(candidates)
        others = [r for r in candidates if r["name"] != first["name"]]
        if "rival" in tokens and not others:
            return False
        rating = int(first.get("rating", 1000))
        values.update(npc=str(first["name"]), rating=str(rating), **{"rating:,": f"{rating:,}"})
        if others:
            values["rival"] = str(rng.choice(others)["name"])
    for key in fields:
        article[key] = pattern.sub(lambda m: values[m.group(1)], article.get(key, ""))
    return True


def publish(s, rows, templates=None, *, force=False):
    from solitaireplus.career import correspondence
    if not correspondence.active(s): return None
    history = archive(s)
    if any(r["template"] == "tabloid_shutdown" for r in history): return None
    date = correspondence.date(s)
    if history and not force:
        last = history[0]
        if last["date"] == date: return None
        if s.career_day < last.get("next_day", s.career_day): return None
        if "next_day" not in last:
            y,m = map(int,last["date"].split("-"))
            if (s.career_year-y)*12+s.career_month-m < 3: return None
    if templates is None:
        try:
            templates = json.loads((Path(__file__).resolve().parents[2]/"data/tabloid_articles.json").read_text(encoding="utf-8-sig"))
        except (OSError, ValueError): return None
    if not isinstance(templates,dict) or not isinstance(templates.get("articles"),list): return None
    def valid(t):
        return isinstance(t,dict) and isinstance(t.get("id"),str) and bool(t["id"]) and isinstance(t.get("headline"),str) and isinstance(t.get("author",""),str) and (isinstance(t.get("body"),str) or isinstance(t.get("body"),list) and all(isinstance(p,str) for p in t["body"]))
    library=templates["articles"]
    if not all(valid(t) for t in library): return None
    ids=[t["id"] for t in library]
    if len(set(ids))!=len(ids) or "tabloid_shutdown" in ids: return None
    seen={r["template"] for r in history}
    options=[t for t in library if t["id"] not in seen]
    rng=Random(int.from_bytes(sha256(f"scribe:{s.player_name}:{date}".encode()).digest()[:8],"big"))
    if options: t=rng.choice(options)
    else:
        t=templates.get("final_article")
        if not valid(t) or t["id"]!="tabloid_shutdown": return None
    body=t["body"]
    if isinstance(body,list): body="\n\n".join(body)
    article=dict(date=date,template=t["id"],headline=t["headline"],body=body,author=t.get("author",""),read=False,next_day=s.career_day+rng.randint(60,90))
    if not resolve_article(s, article, rows): return None
    history.insert(0,article)
    return article
