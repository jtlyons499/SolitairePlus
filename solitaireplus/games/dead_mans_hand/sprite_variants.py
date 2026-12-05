"""Match-stable multiplayer appearance selection and asset naming."""
import random
import re

MAX_VARIANT = 9999


def valid_variant(value):
    return type(value) is int and 0 <= value <= MAX_VARIANT


def team_prefix(team):
    return team if team in ("red", "blue") else "neutral"


def discover_variants(directory, team):
    prefix = team_prefix(team)
    pattern = re.compile(rf"{prefix}_idle_variant_([1-9][0-9]{{0,3}})\.png")
    variants = {0}
    for path in directory.glob(f"{prefix}_idle_variant_*.png"):
        match = pattern.fullmatch(path.name)
        if match and path.is_file():
            variants.add(int(match[1]))
    return sorted(variants)


def assign_variants(players, directory, rng=None):
    rng = rng if rng is not None else random.SystemRandom()
    for team in ("red", "blue", "none"):
        rows = [row for row in players.values() if row["team"] == team]
        available = discover_variants(directory, team)
        bag = []
        for row in rows:
            if not bag:
                bag = available.copy()
                rng.shuffle(bag)
            row["sprite_variant"] = bag.pop()


def variant_candidates(team, frame, weapon, variant):
    if not valid_variant(variant) or not variant:
        return ()
    prefix = team_prefix(team)
    frame = frame if frame in ("idle", "walk1", "walk2", "fire", "hurt", "death") else "idle"
    frames = (frame,) if frame in ("idle", "death") else (frame, "idle")
    names = []
    for pose in frames:
        if weapon in ("pistol", "kar98k", "thompson", "scar20"):
            names.append(f"{prefix}_{weapon}_{pose}_variant_{variant}.png")
        names.append(f"{prefix}_{pose}_variant_{variant}.png")
    return tuple(names)
