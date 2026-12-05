"""Host-side difficulty and personality settings; no damage modifiers."""
from dataclasses import dataclass

@dataclass(frozen=True)
class BotProfile:
    reaction: float
    yaw_speed: float
    pitch_speed: float
    aim_error: float
    pitch_error: float
    view_half_angle: float
    detection_range: float
    shot_interval: float
    memory: float
    retreat_health: int
    reconsider: float
    range_scale: float = 1.

PROFILES = {
    "easy": BotProfile(.85, 2.2, 1.8, .085, .065, 1.20, 16., .40, 2., 20, 1.05),
    "medium": BotProfile(.45, 3.5, 2.5, .045, .035, 1.5707963267948966, 24., .20, 4., 35, .65),
    "hard": BotProfile(.24, 4.5, 3.3, .022, .018, 1.75, 28., .16, 6., 45, .42),
}
PERSONALITIES = ("balanced", "aggressive", "cautious", "marksman")

def profile_for(difficulty, personality="balanced"):
    from dataclasses import replace
    p = PROFILES.get(difficulty, PROFILES["medium"])
    if personality == "aggressive":
        return replace(p, retreat_health=max(5,p.retreat_health-12), range_scale=.80)
    if personality == "cautious":
        return replace(p, retreat_health=min(75,p.retreat_health+12), range_scale=1.15)
    if personality == "marksman":
        return replace(p, range_scale=1.25)
    return p
