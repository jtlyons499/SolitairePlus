"""Profile-local presentation preferences, separate from character saves."""
import json
import os
import tempfile
from pathlib import Path

DEFAULTS = {"dialogue": "normal", "music": 65, "sfx": 100, "fullscreen": False}
SPEEDS = {"slow": 1.5, "normal": 1.0, "fast": 0.4, "instant": 0.0}

def normalize(raw):
    result = DEFAULTS.copy()
    if not isinstance(raw, dict): return result
    if isinstance(raw.get("dialogue"), str) and raw["dialogue"] in SPEEDS:
        result["dialogue"] = raw["dialogue"]
    for k in ("music", "sfx"):
        if type(raw.get(k)) is int: result[k] = max(0, min(100, raw[k]))
    if type(raw.get("fullscreen")) is bool: result["fullscreen"] = raw["fullscreen"]
    return result

def load(path):
    try: return normalize(json.loads(Path(path).read_text(encoding="utf-8")))
    except (OSError, ValueError): return DEFAULTS.copy()

def save(path, values):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as f:
        tmp = Path(f.name)
        json.dump(normalize(values), f, indent=2)
    try: os.replace(tmp, path)
    finally: tmp.unlink(missing_ok=True)

def save_label(path, world):
    try:
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
        p = raw["player"]
        if not isinstance(p, dict): raise ValueError()
        loc = raw.get("location", "?")
        return f"{p.get('name', '?')} | {p.get('class', '?')} Lv.{p.get('lvl', '?')} | {world.get(loc, {}).get('name', loc)} | {Path(path).stem}"
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return f"{Path(path).stem} (unreadable save)"
