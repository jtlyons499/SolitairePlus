"""Multiplayer-only balance values; campaign weapons remain unchanged."""
from solitaireplus.games.dead_mans_hand.weapons import WEAPON_DEFINITIONS as CAMPAIGN_WEAPONS

MOVE_SCALE = .90
PVP_DAMAGE = {"pistol": 28, "kar98k": 68, "thompson": 14, "scar20": 56}
WEAPON_DEFINITIONS = {key: dict(config) for key, config in CAMPAIGN_WEAPONS.items()}
WEAPON_DEFINITIONS["scar20"].update(mag_size=5, fire_interval=1.0)
WEAPON_DEFINITIONS["thompson"].update(mag_size=20)


def valid_shields(value):
    # Preserve the existing boolean setting for 0/100 HP; 200 is new.
    return type(value) is bool or (type(value) is int and value == 200)


def shield_capacity(value):
    if value is True:
        return 100
    if type(value) is int and value == 200:
        return 200
    return 0
