"""Reusable procedural furnishing textures for the existing tile raycaster."""

# Coordinates are tile indices; geometry remains owned by levels.py.
_FURNISHINGS = {}
for x in (8, 9):
    _FURNISHINGS[(x, 2)] = "counter"
    _FURNISHINGS[(x, 4)] = "bench"
for x in (2, 3, 14, 15):
    _FURNISHINGS[(x, 8)] = "crate"
for x in (7, 10):
    for y in (9, 10):
        _FURNISHINGS[(x, y)] = "bench"
for x in (5, 6, 11, 12):
    _FURNISHINGS[(x, 12)] = "barrel"

TOP_COLORS = {"counter": (139, 88, 49), "bench": (155, 110, 65),
              "crate": (170, 124, 72), "barrel": (119, 77, 41)}


def furnishing_at(level, tile, x, y):
    if level.get("name") != "Skull Saloon" or tile not in ("4", "5"):
        return None
    kind = _FURNISHINGS.get((x, y))
    if kind == "bench":
        return kind if tile == "4" else None
    return kind if tile == "5" else None


def make_texture(kind):
    """Generate an opaque 64px face once; no external artwork needed."""
    import pygame
    s = pygame.Surface((64, 64))
    draw = pygame.draw
    s.fill(TOP_COLORS[kind])
    for x in range(0, 64, 8):
        c = (104 + (x % 24), 67 + (x % 16), 36 + (x % 12))
        draw.rect(s, c, (x, 0, 7, 64))
        draw.line(s, (75, 45, 25), (x, 0), (x, 63))
        draw.line(s, (157, 105, 59), (x+2, 2), (x+2, 61))
    if kind == "counter":
        draw.rect(s, (66, 35, 21), (0, 0, 64, 10))
        draw.rect(s, (188, 129, 70), (0, 1, 64, 3))
        draw.rect(s, (79, 45, 27), (0, 50, 64, 14))
        for x in (5, 35):
            draw.rect(s, (179, 121, 65), (x, 15, 24, 30), 2)
    elif kind == "bench":
        draw.rect(s, (183, 129, 72), (0, 0, 64, 13))
        draw.rect(s, (70, 43, 24), (0, 13, 64, 5))
        draw.rect(s, (84, 52, 30), (0, 56, 64, 8))
    elif kind == "crate":
        draw.rect(s, (182, 129, 72), (0, 0, 64, 64), 6)
        draw.line(s, (181, 127, 70), (5, 58), (58, 5), 8)
        draw.line(s, (181, 127, 70), (5, 5), (58, 58), 8)
        for x in (4, 59):
            for y in (4, 59):
                draw.circle(s, (53, 46, 37), (x, y), 2)
    elif kind == "barrel":
        for y in (7, 45):
            draw.rect(s, (53, 53, 49), (0, y, 64, 9))
            draw.line(s, (116, 113, 99), (0, y+1), (63, y+1))
            for x in (8, 32, 56):
                draw.circle(s, (151, 144, 123), (x, y+4), 2)
    return s
