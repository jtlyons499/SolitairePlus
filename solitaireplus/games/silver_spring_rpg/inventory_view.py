"""Read-only inventory presentation; indices always refer to the original bag."""
CATEGORIES = (("H", "Healing"), ("B", "Buffs"), ("A", "Attack items"), ("T", "Trinkets"), ("K", "Quest items"), ("M", "Miscellaneous"))

def category(item):
    return {"heal":"H", "party_heal":"H", "buff":"B", "attack":"A", "trinket":"T", "key":"K", "quest":"K"}.get(item.get("type"), "M")

def effects_text(effect):
    parts = []
    for key, value in (effect or {}).items():
        if key.endswith("_mod") and isinstance(value, (int, float)):
            stat = key[:-4].replace("usr_", "Self ").replace("enemy_", "Enemy ")
            parts.append(f"{stat.upper()} {value:+g}")
    return ", ".join(parts) + (f" / {effect.get('duration_turns', 3)}T" if parts else "")

def item_label(item):
    kind = item.get("type")
    detail = {"heal": lambda: f"+{item.get('amount',0)} HP", "party_heal": lambda: f"+{item.get('amount',0)} follower HP", "buff": lambda: effects_text(item.get("effect")) or "Buff", "attack": lambda: item.get("hint") or "Combat only"}.get(kind, lambda: "")()
    return f"{item.get('name','Unknown')} x{item.get('qty',1)}" + (f" | {detail}" if detail else "")

def item_options(items, group=None):
    return [(str(i+1), item_label(item)) for i, item in enumerate(items) if group is None or category(item) == group]

def category_options(items):
    return [(key, f"{label} ({sum(category(i)==key for i in items)})") for key,label in CATEGORIES if any(category(i)==key for i in items)]

def weapon_label(weapon):
    parts = [str(weapon.get("kind", "move")).title()]
    if weapon.get("stat"): parts.append(f"Scaling: {weapon['stat']}")
    if "bonus" in weapon: parts.append(f"Bonus {weapon['bonus']:+g}")
    if "heal" in weapon: parts.append(f"Heal {weapon['heal']} HP")
    effect = effects_text(weapon.get("effect"))
    if effect: parts.append(effect)
    return f"{weapon.get('name','Unknown')} | " + " | ".join(parts)
