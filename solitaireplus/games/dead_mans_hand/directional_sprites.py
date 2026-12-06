"""Viewer-relative sprite orientations; no simulation or network state changes."""
import math
from .sprite_variants import team_prefix, valid_variant

# Right means the character faces screen-right, not the viewer's right flank.
DIRECTIONS = (("front", False), ("front_right", False), ("right", False),
              ("back_right", False), ("back", False), ("back_right", True),
              ("right", True), ("front_right", True))
STEP = math.pi / 4
HYSTERESIS = math.radians(5)


def viewing_sector(actor_x, actor_y, facing, viewer_x, viewer_y, previous=None):
    """Quantize actor-to-viewer bearing minus facing, with boundary hysteresis."""
    dx, dy = viewer_x - actor_x, viewer_y - actor_y
    if math.hypot(dx, dy) < 1e-6:
        return previous if previous in range(8) else 0
    relative = (math.atan2(dy, dx) - facing) % math.tau
    if previous in range(8):
        error = (relative - previous * STEP + math.pi) % math.tau - math.pi
        if abs(error) <= STEP / 2 + HYSTERESIS:
            return previous
    return int(math.floor(relative / STEP + .5)) % 8


def directional_candidates(team, frame, weapon, variant, sector):
    """Return (filename, mirror) pairs, preferring the selected variant."""
    if frame == "death" or sector not in range(8):
        return ()
    direction, mirror = DIRECTIONS[sector]
    prefix = team_prefix(team)
    frame = frame if frame in ("idle", "walk1", "walk2", "fire", "hurt") else "idle"
    poses = (frame,) if frame == "idle" else (frame, "idle")
    suffixes = (f"_variant_{variant}", "") if valid_variant(variant) and variant else ("",)
    names = []
    for suffix in suffixes:
        for pose in poses:
            if weapon in ("pistol", "kar98k", "thompson", "scar20"):
                names.append((f"{prefix}_{weapon}_{pose}_{direction}{suffix}.png", mirror))
            names.append((f"{prefix}_{pose}_{direction}{suffix}.png", mirror))
    return tuple(names)


def is_directional(filename):
    """Directional art already has the appropriate silhouette; don't overlay a frontal gun."""
    return any(f"_{pose}_{direction}" in filename for pose in ("idle", "walk1", "walk2", "fire", "hurt")
               for direction in ("front", "front_right", "right", "back_right", "back"))
