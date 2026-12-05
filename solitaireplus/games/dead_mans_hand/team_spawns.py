"""Grouped starting positions for team matches, not individual respawns."""
from collections import deque
import math
from solitaireplus.games.dead_mans_hand.respawn_selection import candidates


def grouped_spawns(level, slots, fallback, radius):
    """Return slot-indexed positions, keeping existing FFA positions unchanged."""
    groups = {team: sorted(slot for slot, side in slots.items() if side == team)
              for team in ("red", "blue")}
    if not all(groups.values()) or sum(map(len, groups.values())) != len(slots):
        return fallback
    options = candidates(tuple(tuple(r) for r in level["map"]), tuple(level["player"]), radius)
    cells = {c[:2]: c[2] for c in options}
    if len(cells) < len(slots):
        return fallback
    def distances(start):
        dist = {start: 0}
        todo = deque([start])
        while todo:
            x,y = todo.popleft()
            for p in ((x+1,y),(x-1,y),(x,y+1),(x,y-1)):
                if p in cells and p not in dist:
                    dist[p] = dist[(x,y)]+1
                    todo.append(p)
        return dist
    # Find two distant anchors within the same walkable component.
    seed = min(cells, key=lambda p: math.dist(p, fallback[0][:2]))
    d = distances(seed)
    if len(d) < len(slots):
        return fallback
    a = max(d, key=lambda p: (d[p], p))
    da = distances(a)
    b = max(da, key=lambda p: (da[p], p))
    db = distances(b)
    chosen = list(fallback)
    used = set()
    for team, own, other, reserved in (("red",da,db,b),("blue",db,da,a)):
        for slot in groups[team]:
            available = [p for p in own if p not in used and p != reserved]
            if not available:
                return fallback
            p = min(available,key=lambda q:(own[q],-other[q],q))
            used.add(p)
            target = b if team == "red" else a
            angle = math.atan2(target[1]-p[1],target[0]-p[0])
            facing = min(cells[p],key=lambda t:abs(math.atan2(math.sin(t-angle),math.cos(t-angle))))
            chosen[slot] = (*p,facing)
    return tuple(chosen)
