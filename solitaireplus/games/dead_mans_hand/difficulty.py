"""Single-player tuning; shared multiplayer weapon definitions stay untouched."""
PRESETS = {
    # Player speed, enemy speed, damage, magazine, defeat penalty, victory reward.
    "Easy": (1., 1., 1., 1., 1000, 3000),
    "Medium": (.85, 1.25, 1., 1., 1500, 4000),
    "Hard": (.8, 1.5, 1.5, .75, 5000, 15000),
    "Nightmare": (.8, 2., 2., .5, 15000, 50000),
}

def tuning(game):
    return PRESETS[getattr(game, "singleplayer_difficulty", "Easy")]

def magazine(game, base):
    return max(1, int(base * tuning(game)[3]))

def payout(name, won):
    # No entry fee: settle exactly one full reward or defeat penalty.
    defeat_penalty, victory_reward = PRESETS[name][4:]
    return victory_reward if won else -defeat_penalty


def cash_text(change):
    return f"{'+' if change >= 0 else '-'}${abs(change):,}"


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
