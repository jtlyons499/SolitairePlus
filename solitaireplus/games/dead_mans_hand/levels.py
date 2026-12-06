"""Core data and pure helpers for Dead Man's Hand.

This module deliberately has no pygame dependency so map validation, level
progression, and Career integration can be tested without initializing the
renderer.
"""

from __future__ import annotations

import math

GAME_ID = "dead_mans_hand"
GAME_TITLE = "Dead Man's Hand"
CAREER_ACTIVITY_ID = "dead_mans_hand"

RENDER_WIDTH = 480
RENDER_HEIGHT = 270
FOV = math.radians(62.0)
MAX_RAY_DEPTH = 28.0

# Solid map cells block movement and sight at every playable elevation.
# Keep the visible roofline above the maximum bridge-assisted jump eye height.
SOLID_WALL_HEIGHT = 2.5
SOLID_WALL_TRIM_HEIGHT = .14


def solid_wall_projection(horizon, eye, depth, zoom=1.0):
    """Return face top, roofline trim bottom and ground edge in screen pixels.

    The ground edge is anchored independently of wall height. Use the same
    perspective scale and near-plane cap as the cover/bridge renderer.
    """
    scale = min(RENDER_HEIGHT * 3, RENDER_HEIGHT * .92 * zoom / max(.055, depth))
    top = horizon + round((eye - SOLID_WALL_HEIGHT) * scale)
    trim = horizon + round((eye - SOLID_WALL_HEIGHT + SOLID_WALL_TRIM_HEIGHT) * scale)
    bottom = horizon + round(eye * scale)
    return top, trim, bottom


def _build_map(width: int, height: int, blocks=()) -> tuple[str, ...]:
    """Build an enclosed grid map from authored rectangular wall blocks."""
    width = max(8, int(width))
    height = max(8, int(height))
    grid = [["." for _ in range(width)] for _ in range(height)]
    for x in range(width):
        grid[0][x] = "1"
        grid[-1][x] = "1"
    for y in range(height):
        grid[y][0] = "1"
        grid[y][-1] = "1"

    for material, bx, by, bw, bh in blocks:
        material = str(material)
        for y in range(int(by), int(by + bh)):
            for x in range(int(bx), int(bx + bw)):
                if 0 < x < width - 1 and 0 < y < height - 1:
                    grid[y][x] = material
    return tuple("".join(row) for row in grid)


def _reachable_floor(rows, player) -> set[tuple[int, int]]:
    """Return the floor cells (x, y) the player can walk to from the start."""
    sx, sy = int(math.floor(player[0])), int(math.floor(player[1]))
    if not (0 <= sy < len(rows) and 0 <= sx < len(rows[sy]) and rows[sy][sx] == "."):
        return set()
    reachable = {(sx, sy)}
    pending = [(sx, sy)]
    while pending:
        x, y = pending.pop()
        # Orthogonal steps only: the square collision box cannot slip between
        # two walls that touch at a corner.
        for nx, ny in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
            if (nx, ny) in reachable or not (0 <= ny < len(rows) and 0 <= nx < len(rows[ny])):
                continue
            if rows[ny][nx] == ".":
                reachable.add((nx, ny))
                pending.append((nx, ny))
    return reachable


def _enemy_spawns(rows, player, cards, salt=0):
    """Spread an authored card roster across reachable floor cells deterministically."""
    px, py, _angle = player
    reachable = _reachable_floor(rows, player)
    candidates = []
    for y, row in enumerate(rows):
        for x, cell in enumerate(row):
            if cell != ".":
                continue
            cx, cy = x + 0.5, y + 0.5
            distance = math.hypot(cx - px, cy - py)
            if distance < 3.0:
                continue
            # Distance keeps most enemies away from the spawn; the small hashed
            # term stops every level from placing them in the exact same pattern.
            spread = ((x * 37 + y * 53 + int(salt) * 97) % 101) / 101.0
            candidates.append((distance + spread * 1.6, cx, cy))
    candidates.sort(reverse=True)
    if not any((int(cx), int(cy)) in reachable for _score, cx, cy in candidates):
        return ()

    def is_reachable(spawn):
        return (int(spawn[1]), int(spawn[2])) in reachable

    def stride(index):
        start = (index * 7 + int(salt) * 3) % len(candidates)
        return candidates[start:] + candidates[:start]

    def pick(card, pool, taken):
        for _score, cx, cy in pool:
            if all(math.hypot(cx - ox, cy - oy) >= 1.35 for _c, ox, oy in taken):
                return (str(card), cx, cy)
        _score, cx, cy = pool[0]
        return (str(card), cx, cy)

    # Walk through the sorted pool at different strides, rejecting points
    # that would stack cards on top of one another.
    chosen = [None] * len(cards)
    for index, card in enumerate(cards):
        chosen[index] = pick(card, stride(index), chosen[:index])
    # B61: a card that landed where the player cannot reach (a sealed-off room)
    # is moved to a reachable cell; every card that was already reachable keeps
    # its spot, so connected maps get exactly the same spawns as before.
    for index, card in enumerate(cards):
        if not is_reachable(chosen[index]):
            pool = [entry for entry in stride(index) if is_reachable(entry)]
            taken = [spawn for other, spawn in enumerate(chosen) if other != index and is_reachable(spawn)]
            chosen[index] = pick(card, pool, taken)
    return tuple(chosen)


def _level(name, width, height, player, blocks, cards, theme, salt):
    rows = _build_map(width, height, blocks)
    return {
        "name": str(name),
        "map": rows,
        "player": tuple(player),
        "enemies": _enemy_spawns(rows, player, cards, salt=salt),
        "theme": dict(theme),
    }


# Each level has a distinct layout plus a renderer theme.  Authored art can be
# dropped into assets/dead_mans_hand/levels/level_XX/ as skybox.png, floor.png,
# and wall_1.png / wall_2.png / wall_3.png.  The renderer uses these procedural
# themes when those optional files do not exist.
LEVELS = (
    _level(
        "The Ante", 16, 12, (2.5, 9.5, -0.55),
        (("2", 3, 2, 2, 2), ("3", 9, 3, 3, 2), ("1", 6, 5, 2, 2), ("3", 3, 8, 3, 2), ("2", 11, 8, 2, 2),
         ("5", 8, 2, 1, 2), ("4", 3, 5, 2, 1), ("5", 10, 6, 2, 1), ("4", 8, 9, 1, 2)),
        ("9H", "9S", "JS", "9D", "KH"),
        {"sky_top": (20, 27, 43), "sky_bottom": (65, 75, 94), "floor_near": (22, 21, 20), "floor_far": (63, 55, 45),
         "walls": {"1": (126, 38, 43), "2": (54, 91, 117), "3": (128, 94, 48)}, "wall_style": "boards", "sky_style": "dusk"}, 1,
    ),
    _level(
        "Skull Saloon", 18, 14, (2.5, 11.5, -0.72),
        (("2", 3, 2, 3, 2), ("3", 12, 2, 3, 2), ("1", 6, 5, 2, 3), ("1", 10, 5, 2, 3), ("3", 3, 9, 3, 2), ("2", 12, 9, 3, 2), ("1", 8, 11, 2, 1),
         # Saloon furnishings: tall counters, short benches, and support posts.
         ("5", 8, 2, 2, 1), ("4", 8, 4, 2, 1),
         ("3", 3, 6, 1, 1), ("3", 14, 6, 1, 1),
         ("5", 2, 8, 2, 1), ("5", 14, 8, 2, 1),
         ("4", 7, 9, 1, 2), ("4", 10, 9, 1, 2),
         ("5", 5, 12, 2, 1), ("5", 11, 12, 2, 1)),
        ("9C", "9D", "JH", "JS", "QH", "QS", "KC"),
        {"sky_top": (31, 18, 24), "sky_bottom": (113, 61, 48), "floor_near": (25, 16, 14), "floor_far": (83, 51, 33),
         "walls": {"1": (104, 45, 35), "2": (143, 105, 60), "3": (70, 50, 31)}, "wall_style": "saloon", "sky_style": "sunset"}, 2,
    ),
    _level(
        "All In", 18, 14, (2.5, 11.5, -0.55),
        (("2", 2, 2, 3, 2), ("3", 7, 2, 3, 2), ("2", 12, 2, 3, 2), ("1", 5, 5, 2, 2), ("1", 11, 5, 2, 2),
         ("3", 2, 8, 3, 2), ("2", 7, 8, 3, 2), ("3", 12, 8, 3, 2), ("2", 5, 11, 2, 1), ("2", 11, 11, 2, 1),
         ("5", 4, 5, 1, 2), ("4", 8, 5, 2, 1), ("5", 14, 5, 1, 2), ("4", 8, 11, 2, 1)),
        ("8S", "8C", "9H", "9D", "JH", "JS", "QH", "QS", "KH"),
        {"sky_top": (11, 15, 28), "sky_bottom": (38, 47, 69), "floor_near": (15, 17, 19), "floor_far": (48, 50, 52),
         "walls": {"1": (67, 72, 79), "2": (116, 25, 34), "3": (33, 78, 72)}, "wall_style": "steel", "sky_style": "night"}, 3,
    ),
    _level(
        "The Gem", 20, 14, (2.5, 11.5, -0.35),
        (("3", 4, 2, 2, 5), ("2", 8, 2, 5, 2), ("1", 15, 2, 2, 5), ("1", 8, 6, 2, 5), ("3", 12, 8, 5, 2), ("2", 3, 9, 3, 2),
         ("5", 2, 5, 1, 2), ("4", 6, 4, 2, 1), ("5", 12, 5, 2, 1), ("4", 17, 10, 1, 2)),
        ("8H", "9S", "9C", "JH", "JS", "QC", "QH", "KS", "KD", "9D"),
        {"sky_top": (54, 36, 31), "sky_bottom": (155, 105, 66), "floor_near": (44, 31, 22), "floor_far": (112, 83, 52),
         "walls": {"1": (111, 67, 42), "2": (73, 91, 82), "3": (150, 116, 73)}, "wall_style": "brick", "sky_style": "dust"}, 4,
    ),
    _level(
        "Westworld", 20, 15, (2.5, 12.5, -0.62),
        (("1", 4, 2, 4, 2), ("2", 11, 2, 2, 5), ("3", 15, 3, 2, 4), ("3", 4, 6, 3, 2), ("1", 9, 8, 5, 2), ("2", 4, 11, 3, 2), ("1", 16, 10, 2, 3),
         ("5", 8, 4, 2, 1), ("4", 3, 9, 2, 1), ("5", 13, 12, 2, 1), ("4", 17, 8, 1, 2)),
        ("8C", "9H", "9S", "9D", "JC", "JH", "JS", "QD", "QH", "KC", "KS"),
        {"sky_top": (15, 7, 16), "sky_bottom": (100, 30, 42), "floor_near": (20, 16, 18), "floor_far": (70, 42, 43),
         "walls": {"1": (85, 50, 58), "2": (108, 82, 75), "3": (91, 27, 34)}, "wall_style": "brick", "sky_style": "moon"}, 5,
    ),
    _level(
        "O.K. Corral", 20, 16, (2.5, 13.5, -0.50),
        (("6", 3, 2, 1, 4), ("4", 4, 2, 1, 4), ("3", 7, 3, 2, 5), ("4", 12, 2, 2, 1), ("5", 12, 3, 2, 1), ("7", 12, 4, 2, 2), ("2", 16, 3, 2, 5), ("2", 4, 9, 3, 2), ("1", 10, 9, 2, 5), ("3", 14, 11, 3, 2)),
        ("8D", "8S", "9C", "9H", "9S", "JC", "JH", "JS", "QC", "QH", "QS", "KH"),
        {"sky_top": (22, 31, 28), "sky_bottom": (83, 101, 74), "floor_near": (27, 26, 19), "floor_far": (86, 80, 55),
         "walls": {"1": (97, 94, 73), "2": (65, 83, 67), "3": (132, 125, 95)}, "wall_style": "stone", "sky_style": "cloud"}, 6,
    ),
    _level(
        "Blackwater", 22, 16, (2.5, 13.5, -0.40),
        (("3", 4, 2, 2, 6), ("1", 8, 2, 2, 3), ("2", 12, 2, 6, 2), ("1", 16, 5, 2, 5), ("3", 8, 7, 5, 2), ("2", 4, 10, 2, 4), ("1", 10, 11, 6, 2),
         ("5", 7, 5, 2, 1), ("4", 13, 5, 2, 1), ("5", 7, 10, 1, 2), ("4", 18, 12, 2, 1)),
        ("8H", "8S", "9C", "9D", "9H", "JC", "JD", "JH", "JS", "QC", "QD", "QH", "KS"),
        {"sky_top": (8, 11, 14), "sky_bottom": (34, 36, 34), "floor_near": (13, 13, 12), "floor_far": (46, 42, 36),
         "walls": {"1": (67, 58, 47), "2": (49, 54, 58), "3": (105, 78, 48)}, "wall_style": "mine", "sky_style": "night"}, 7,
    ),
    _level(
        "Armadillo", 22, 17, (2.5, 14.5, -0.55),
        (("2", 4, 2, 5, 2), ("3", 12, 2, 5, 2), ("1", 5, 5, 2, 7), ("1", 10, 5, 2, 3), ("1", 15, 5, 2, 7), ("3", 8, 10, 6, 2), ("2", 8, 13, 6, 2),
         ("5", 3, 7, 1, 2), ("5", 18, 7, 1, 2), ("4", 9, 9, 2, 1), ("4", 17, 14, 2, 1)),
        ("8C", "8D", "9C", "9D", "9H", "9S", "JC", "JH", "JS", "QC", "QH", "QS", "KC", "KH"),
        {"sky_top": (20, 10, 29), "sky_bottom": (77, 38, 86), "floor_near": (27, 14, 25), "floor_far": (84, 49, 70),
         "walls": {"1": (91, 42, 87), "2": (155, 123, 58), "3": (50, 92, 100)}, "wall_style": "wallpaper", "sky_style": "city"}, 8,
    ),
    _level(
        "Beecher's Hope", 22, 17, (2.5, 14.5, -0.35),
        (("1", 4, 2, 2, 10), ("2", 8, 2, 2, 5), ("3", 12, 2, 2, 10), ("2", 16, 2, 2, 5), ("1", 8, 9, 2, 5), ("3", 16, 9, 2, 5), ("2", 6, 13, 10, 2)),
        ("8S", "9C", "9D", "9H", "9S", "JC", "JD", "JH", "JS", "QC", "QD", "QH", "QS", "KC", "KS"),
        {"sky_top": (5, 16, 19), "sky_bottom": (32, 68, 70), "floor_near": (12, 19, 19), "floor_far": (42, 66, 61),
         "walls": {"1": (48, 66, 68), "2": (94, 82, 58), "3": (43, 91, 84)}, "wall_style": "rail", "sky_style": "fog"}, 9,
    ),
    _level(
        "Sad Hill Cemetery", 24, 18, (2.5, 15.5, -0.48),
        (("1", 4, 2, 3, 4), ("2", 9, 2, 2, 7), ("3", 13, 2, 2, 7), ("1", 17, 2, 3, 4), ("3", 4, 8, 3, 5), ("2", 17, 8, 3, 5),
         ("1", 9, 11, 2, 4), ("3", 13, 11, 2, 4), ("2", 7, 7, 10, 2), ("1", 7, 15, 10, 1)),
        ("8C", "8D", "8H", "9C", "9D", "9H", "9S", "JC", "JD", "JH", "JS", "QC", "QD", "QH", "QS", "KC", "KH", "KS"),
        {"sky_top": (20, 3, 5), "sky_bottom": (112, 20, 18), "floor_near": (19, 8, 8), "floor_far": (77, 29, 21),
         "walls": {"1": (98, 24, 24), "2": (55, 47, 51), "3": (139, 88, 39)}, "wall_style": "inferno", "sky_style": "storm"}, 10,
    ),
)


def normalize_angle(angle: float) -> float:
    """Return an angle in the [-pi, pi) range."""
    return (float(angle) + math.pi) % math.tau - math.pi


def map_size(level: dict) -> tuple[int, int]:
    rows = level.get("map") or ()
    if not rows:
        return 0, 0
    return len(rows[0]), len(rows)


def wall_at(level: dict, x: float, y: float) -> str | None:
    """Return wall material at a world coordinate or None for open space."""
    rows = level.get("map") or ()
    if not rows:
        return "1"
    tx = int(math.floor(x))
    ty = int(math.floor(y))
    if ty < 0 or ty >= len(rows) or tx < 0 or tx >= len(rows[0]):
        return "1"
    cell = rows[ty][tx]
    return None if cell == "." else cell


# Solid raised floors; ramp 6 rises toward positive X to join tile 4.
# Tile 7 has two walkable layers, separated by a solid slab.
BRIDGE_BOTTOM = .92
BRIDGE_TOP = 1.12
PLAYER_BODY_HEIGHT = .68
COVER_HEIGHTS = {"4": .36, "5": .68, "6": .36, "7": BRIDGE_TOP}
COVER_MATERIALS = {"4": "3", "5": "1", "6": "3", "7": "3"}


def bridge_body_clear(level, x, y, z, radius=0.0):
    """The player fits either below the underside or above the deck."""
    if z >= BRIDGE_TOP-.001 or z+PLAYER_BODY_HEIGHT <= BRIDGE_BOTTOM+.001:
        return True
    return all(wall_at(level,x+dx,y+dy)!="7"
               for dx in (-radius,0,radius) for dy in (-radius,0,radius))


def bridge_ceiling(level, x, y, z, radius=0.0):
    """Maximum foot height under an overhead slab; infinity elsewhere."""
    if z < BRIDGE_TOP-.001 and any(wall_at(level,x+dx,y+dy)=="7"
            for dx in (-radius,0,radius) for dy in (-radius,0,radius)):
        return BRIDGE_BOTTOM-PLAYER_BODY_HEIGHT
    return math.inf


def bridge_segment_clear(level,x0,y0,z0,x1,y1,z1):
    """Reject movement through a deck, including a vertical move in one tile."""
    steps=max(1,math.ceil(max(math.hypot(x1-x0,y1-y0),abs(z1-z0))/.04))
    return all(bridge_body_clear(level,x0+(x1-x0)*i/steps,y0+(y1-y0)*i/steps,
                                 z0+(z1-z0)*i/steps) for i in range(steps+1))


def bridge_ray_blocked(z0,z1):
    return min(z0,z1)<=BRIDGE_TOP and max(z0,z1)>=BRIDGE_BOTTOM


def arena_extra_height(level):
    # Keep flat arenas and pre-bridge elevation fixtures unchanged.
    tiles=set().union(*(set(row) for row in level.get("map",())))
    if "7" in tiles: return BRIDGE_TOP
    return .68 if tiles.intersection("456") else 0.0


def floor_height(level, x, y, z=0.0):
    material = wall_at(level, x, y)
    if material == "7":
        return BRIDGE_TOP if z >= BRIDGE_TOP-.001 else 0.0
    if material == "6":
        return .36 * (x-math.floor(x))
    return 0.0 if material is None else COVER_HEIGHTS.get(material, math.inf)


def support_height(level, x, y, radius=0.0, z=0.0):
    # Highest surface under the footprint prevents clipping through platform edges.
    return max(floor_height(level, x+dx, y+dy, z)
               for dx in (-radius,0,radius) for dy in (-radius,0,radius))


def traversal_clear(level, x0, y0, z0, x1, y1, z1):
    """Check sampled foot heights along a short network movement segment."""
    if not bridge_segment_clear(level,x0,y0,z0,x1,y1,z1):
        return False
    steps = max(1, math.ceil(math.hypot(x1-x0,y1-y0)/.05))
    for i in range(steps+1):
        t=i/steps
        z=z0+(z1-z0)*t
        h=floor_height(level,x0+(x1-x0)*t,y0+(y1-y0)*t,z)
        if h > z+.08:
            return False
    return True


def advance_elevation(z, velocity, ground, dt, gravity):
    if z <= ground+.0001 and velocity <= 0:
        return ground, 0.0
    velocity -= gravity*dt
    z += velocity*dt
    return (ground,0.0) if z <= ground else (z,velocity)


def height_at(level, x, y):
    material = wall_at(level, x, y)
    if material is None:
        return 0.0
    return floor_height(level, x, y)


def shot_line_clear(level, x0, y0, x1, y1, z0=.5, z1=.5):
    """Traverse exact cell boundaries; both endpoints of each interval must clear cover."""
    dx, dy = x1-x0, y1-y0
    tx, ty = math.floor(x0), math.floor(y0)
    sx = 1 if dx > 0 else -1
    sy = 1 if dy > 0 else -1
    ix = ((tx+(dx>0))-x0)/dx if dx else math.inf
    iy = ((ty+(dy>0))-y0)/dy if dy else math.inf
    stepx = abs(1/dx) if dx else math.inf
    stepy = abs(1/dy) if dy else math.inf
    t = 0.0
    # Endpoints are also checked, including a shot originating inside a wall.
    while True:
        end = min(1.0, ix, iy)
        tile = wall_at(level, tx+.5, ty+.5)
        if tile == "7" and bridge_ray_blocked(z0+(z1-z0)*t,z0+(z1-z0)*end):
            return False
        if tile == "6":
            h0 = .36*max(0,min(1,x0+dx*t-tx))
            h1 = .36*max(0,min(1,x0+dx*end-tx))
        else:
            h0 = h1 = height_at(level, tx+.5, ty+.5)
        if (h0 and z0+(z1-z0)*t <= h0) or (h1 and z0+(z1-z0)*end <= h1):
            return False
        if end >= 1.0:
            if wall_at(level,x1,y1)=="7" and bridge_ray_blocked(z1,z1):
                return False
            return not (height_at(level,x1,y1) and z1 <= height_at(level,x1,y1))
        if ix <= iy:
            tx += sx; ix += stepx
        else:
            ty += sy; iy += stepy
        t = end


# Pitch uses the same vertical scale as the wall/sprite projection.
MAX_LOOK_PITCH = math.radians(45)
EYE_HEIGHT = .5


def clamp_pitch(pitch):
    return max(-MAX_LOOK_PITCH, min(MAX_LOOK_PITCH, pitch))


def pitch_offset(pitch, fov=FOV):
    return round(RENDER_HEIGHT * .92 * FOV / max(.001, fov) * math.tan(clamp_pitch(pitch)))


def aimed_height(shooter_z, pitch, depth):
    return shooter_z + EYE_HEIGHT + math.tan(clamp_pitch(pitch)) * depth


def aimed_shot_clear(level, sx, sy, sz, yaw, pitch, tx, ty, bottom, top):
    # Use camera-forward depth, matching the billboard projection. The
    # existing horizontal hit cone permits modest lateral aim forgiveness.
    depth = (tx-sx)*math.cos(yaw)+(ty-sy)*math.sin(yaw)
    if depth <= .04:
        return False
    height = aimed_height(sz,pitch,depth)
    if not bottom <= height <= top:
        return False
    return shot_line_clear(level,sx,sy,tx,ty,sz+EYE_HEIGHT,height)


def validate_levels(levels=LEVELS) -> list[str]:
    """Return human-readable validation errors for level data."""
    errors: list[str] = []
    for index, level in enumerate(levels):
        label = level.get("name") or f"Level {index + 1}"
        rows = level.get("map") or ()
        if not rows:
            errors.append(f"{label}: map is empty")
            continue
        width = len(rows[0])
        if width < 3 or len(rows) < 3:
            errors.append(f"{label}: map is too small")
            continue
        if any(len(row) != width for row in rows):
            errors.append(f"{label}: map rows have different widths")
            continue
        if any(cell not in ".1234567" for row in rows for cell in row):
            errors.append(f"{label}: map contains an unsupported tile")
        if any(row[0] not in "123" or row[-1] not in "123" for row in rows):
            errors.append(f"{label}: side border is open")
        if any(cell not in "123" for cell in rows[0] + rows[-1]):
            errors.append(f"{label}: top/bottom border is open")
        player = level.get("player") or ()
        if len(player) != 3 or (len(player) == 3 and wall_at(level, player[0], player[1])):
            errors.append(f"{label}: invalid player spawn")
        for enemy in level.get("enemies") or ():
            if len(enemy) != 3:
                errors.append(f"{label}: malformed enemy spawn")
                continue
            if wall_at(level, enemy[1], enemy[2]):
                errors.append(f"{label}: enemy {enemy[0]} starts inside a wall")
    return errors


LEVEL_VALIDATION_ERRORS = validate_levels()
