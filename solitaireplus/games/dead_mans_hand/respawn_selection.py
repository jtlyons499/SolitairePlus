"""Host-side respawn selection, independent of player identity or bot status."""
import math
import random
from functools import lru_cache
from solitaireplus.games.dead_mans_hand import levels


@lru_cache(maxsize=32)
def candidates(rows, start, radius):
    level = {"map": rows}
    result = []
    for x, y in sorted(levels._reachable_floor(rows, start)):
        x, y = x+.5, y+.5
        if levels.support_height(level,x,y,radius,0.) != 0. or not levels.bridge_body_clear(level,x,y,0.,radius):
            continue
        angles = tuple(math.atan2(dy,dx) for dx,dy in ((1,0),(0,1),(-1,0),(0,-1))
                       if levels.support_height(level,x+dx,y+dy,radius,0.) == 0.
                       and levels.bridge_body_clear(level,x+dx,y+dy,0.,radius))
        result.append((x,y,angles or (0.,)))
    return tuple(result)


def select_spawn(level, row, players, radius, rng=random):
    rows = tuple(tuple(r) for r in level["map"])
    options = candidates(rows,tuple(level["player"]),radius)
    if not options:
        return None
    old = row.get("last_spawn", (row["pose"]["x"],row["pose"]["y"]))
    live = [p for p in players.values() if p is not row and p["health"] > 0]
    friends = [p["pose"] for p in live if row["team"] != "none" and p["team"] == row["team"]]
    enemies = [p["pose"] for p in live if row["team"] == "none" or p["team"] != row["team"]]
    def distance(c,p):
        return math.dist((c[0],c[1],0.),(p["x"],p["y"],p.get("z",0.)))
    def occupied(c):
        return any(distance(c,p["pose"]) < max(1.,radius*2) for p in live)
    free = [c for c in options if not occupied(c)]
    if not free:
        return None
    # Avoid the previous spawn whenever another unoccupied location exists.
    pool = [c for c in free if c[:2] != old] or free
    def score(c):
        d = min((distance(c,p) for p in enemies),default=12.)
        exposed = sum(levels.shot_line_clear(level,p["x"],p["y"],c[0],c[1],
                      p.get("z",0.)+levels.EYE_HEIGHT,levels.EYE_HEIGHT) for p in enemies)
        ally = min((distance(c,p) for p in friends),default=4.)
        # Safety dominates grouping; prefer a nearby ally, not an occupied tile.
        return min(d,12.)*1.5 - exposed*6. - max(0.,4.-d)*4. - min(abs(ally-3.),8.)*.45 if friends else min(d,12.)*1.5 - exposed*6. - max(0.,4.-d)*4.
    ranked = sorted(((score(c),c) for c in pool),key=lambda item:item[0],reverse=True)
    best = ranked[0][0]
    shortlist = [c for s,c in ranked[:8] if s >= best-1.5]
    x,y,angles = rng.choice(shortlist)
    return x,y,rng.choice(angles)
