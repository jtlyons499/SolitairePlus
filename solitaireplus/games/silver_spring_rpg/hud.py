"""Read-only presentation data for the Silver Spring HUD."""
from .combat_resources import resource_name

XP_THRESHOLD = 18

def meter(now, maximum):
    now = int(now or 0)
    maximum = max(1, int(maximum or 1))
    return now, maximum, max(0.0, min(1.0, now / maximum))

def snapshot(state, enemy=None, enemy_start=1, effects=None):
    player = state.get("player") or {}
    if not player:
        return None
    data = {"name": player.get("name", "Player"), "class": player.get("class", ""),
            "level": player.get("lvl", 1), "hp": meter(player.get("hp"), player.get("max_hp", player.get("hp", 1))),
            "xp": meter(player.get("xp"), XP_THRESHOLD), "armor": player.get("armor", 0),
            "coins": player.get("coins", 0), "enemy": None, "effects": [], "allies": []}
    if enemy is not None:
        data["enemy"] = (enemy.get("name", "Enemy"), meter(enemy.get("HP"), enemy.get("MAX_HP", enemy_start)))
        data["allies"] = [(f.get("name", "Ally"), int(f.get("hp", 0)), bool(f.get("ko"))) for f in state.get("followers", []) if f]
        special = state.get("special", {})
        if special:
            label = resource_name(data["class"])
            data["special"] = (label, meter(special.get("value"), special.get("max", 10)))
    for effect in (state.get("effects", []) if effects is None else effects):
        if effect.get("remaining", 0) > 0:
            data["effects"].append((str(effect.get("source", "Effect")), effect["remaining"], bool(effect.get("to_user"))))
    return data

def attack_color(label, target):
    import re
    match = re.search(r"\(([+-]?\d+)\)$", label)
    if not match or int(match.group(1)) == 0:
        return (172, 187, 198)
    if int(match.group(1)) > 0:
        return (157, 216, 163)
    return (246, 161, 145) if target == "ally" else (229, 194, 130)
