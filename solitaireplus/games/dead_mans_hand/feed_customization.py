"""Local killfeed customization and host-owned bot names."""
import json
import math
import random
import re
from solitaireplus.app import paths

DEFAULT = "{killer} [{weapon}] {victim}"
COLORS = {"red": (230,90,90), "blue": (100,149,237), "neutral": (255,255,255), "message": (242,232,209)}
DEFAULT_NAMES = ["Clint", "Dusty", "Benny", "Big Iron", "Doc", "Jethro", "Buckshot", "Ringo", "Gambit", "Snake Eyes", "Blackjack", "Deadwood", "Cheeseburger", "Tax Evader"]
TOKEN = re.compile(r"\{(killer|victim|weapon)\}")


def read_config(filename):
    try:
        return json.loads(paths.asset("dead_mans_hand", "ui", filename).read_text(encoding="utf-8-sig"))
    except (OSError, ValueError, RecursionError):
        return {}


def clean_text(value, limit):
    return "".join(c for c in value if c.isprintable())[:limit].strip() if isinstance(value,str) else ""


def bot_name(data, used, explicit=None, rng=random):
    used = {str(n).casefold() for n in used}
    raw = data.get("names", []) if isinstance(data,dict) else []
    if not isinstance(raw,list):
        raw = []
    def label(n):
        n = clean_text(n, 24)
        if n.upper().startswith("BOT "):
            n = n[4:].strip()
        return "BOT " + n[:20] if n else ""
    pool = [label(n) for n in raw[:1000]]
    preferred = label(explicit)
    if preferred and preferred.casefold() not in used:
        return preferred
    available = list(dict.fromkeys(n for n in pool if n and n.casefold() not in used))
    if available:
        return rng.choice(available)
    i = 1
    while f"bot {i}" in used:
        i += 1
    return f"BOT {i}"


def options(value):
    result = []
    for entry in (value[:256] if isinstance(value,list) else [value]):
        text, weight = (entry.get("text"),entry.get("weight",1)) if isinstance(entry,dict) else (entry,1)
        if not isinstance(text,str) or not 0 < len(text) <= 160 or not clean_text(text,160):
            continue
        if type(weight) not in (int,float) or not 0 < weight <= 1e9 or not math.isfinite(weight):
            continue
        result.append((clean_text(text,160),weight))
    return result


def templates(data):
    return {k:v for k,v in data.items() if k != "settings" and options(v)} if isinstance(data,dict) else {}


def choose(data, weapon, seed):
    pool = options(data.get(weapon)) or options(data.get("default")) or [(DEFAULT,1)]
    return random.Random(seed).choices([t for t,w in pool],weights=[w for t,w in pool],k=1)[0]


def settings(data):
    raw = data.get("settings",{}) if isinstance(data,dict) else {}
    if not isinstance(raw,dict): raw = {}
    duration = raw.get("duration_seconds",4.0)
    count = raw.get("max_entries",4)
    colors = dict(COLORS)
    supplied = raw.get("colors",{})
    if isinstance(supplied,dict):
        for key in colors:
            value = supplied.get(key)
            if isinstance(value,str) and re.fullmatch(r"#[0-9a-fA-F]{6}",value):
                colors[key] = tuple(int(value[i:i+2],16) for i in (1,3,5))
    return {"duration_seconds": float(duration) if type(duration) in (int,float) and 1 <= duration <= 10 else 4.0,
            "max_entries": count if type(count) is int and 1 <= count <= 8 else 4,
            "team_colored_names": raw.get("team_colored_names") is True, "colors": colors}


def segments(template, killer, victim, weapon, killer_team, victim_team, config):
    colors = config["colors"]
    values = {"killer":killer,"victim":victim,"weapon":weapon}
    def color(team):
        return colors.get(team,colors["neutral"]) if config["team_colored_names"] else colors["message"]
    palette = {"killer":color(killer_team),"victim":color(victim_team),"weapon":colors["message"]}
    result=[]; pos=0; remaining=72
    def add(text, shade):
        nonlocal remaining
        text=text[:remaining]; remaining-=len(text)
        if text: result.append((text,shade))
    for match in TOKEN.finditer(template):
        add(template[pos:match.start()],colors["message"])
        add(values[match.group(1)],palette[match.group(1)])
        pos=match.end()
    add(template[pos:],colors["message"])
    return result
