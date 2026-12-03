"""Single-player tuning; shared multiplayer weapon definitions stay untouched."""
PRESETS = {
    "Easy": (1., 1., 1., 1., 1000, 1000),
    "Medium": (.85, 1.25, 1., 1., 1500, 2000),
    "Hard": (.8, 1.5, 1.5, .75, 5000, 5000),
    "Nightmare": (.8, 2., 2., .5, 10000, 10000),
}

def tuning(game):
    return PRESETS[getattr(game, "singleplayer_difficulty", "Easy")]

def magazine(game, base):
    return max(1, int(base * tuning(game)[3]))

def payout(name, won):
    return PRESETS[name][5] if won else -PRESETS[name][4]


def choose_weather(roll):
    """Map a uniform random number in [0, 1) to level weather."""
    if not 0 <= roll < 1:
        raise ValueError("Weather roll must be in [0, 1)")
    if roll < .5:
        return "clear"
    if roll < .7:
        return "rain"
    if roll < .9:
        return "snow"
    return "fog"
