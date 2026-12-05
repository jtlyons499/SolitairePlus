"""Bounded same-height patrol routing for host-controlled room bots."""
from collections import deque
from functools import lru_cache
import math
from solitaireplus.games.dead_mans_hand import levels


def clear(level, a, b, z, radius):
    distance = math.dist(a, b)
    steps = max(1, math.ceil(distance / .04))
    for i in range(steps + 1):
        x = a[0] + (b[0]-a[0])*i/steps
        y = a[1] + (b[1]-a[1])*i/steps
        if (abs(levels.support_height(level,x,y,radius,z)-z) > .001
                or not levels.bridge_body_clear(level,x,y,z,radius)):
            return False
    return True


@lru_cache(maxsize=12)
def graph(rows, z, radius):
    # Tile centers keep routes clear of corners; no elevation transitions yet.
    level = {"map": rows}
    nodes = {(x+.5,y+.5) for y,row in enumerate(rows) for x in range(len(row))
             if clear(level,(x+.5,y+.5),(x+.5,y+.5),z,radius)}
    return {a: tuple(b for dx,dy in ((1,0),(0,1),(-1,0),(0,-1))
                     if (b := (a[0]+dx,a[1]+dy)) in nodes
                     and clear(level,a,b,z,radius)) for a in nodes}


def patrol_route(level, start, z, radius, rng, previous=None, *, goal=None):
    if goal is not None and clear(level, start, goal, z, radius):
        return [goal]
    rows = tuple(tuple(row) for row in level["map"])
    links = graph(rows, round(z, 6), radius)
    nearby = sorted((a for a in links if math.dist(a,start) <= 1.5),
                    key=lambda a: (math.dist(a,start),a))
    origin = next((a for a in nearby if clear(level,start,a,z,radius)),None)
    if origin is None:
        return []
    parents = {origin: None}
    depth = {origin: 0}
    queue = deque([origin])
    while queue and len(parents) < 512:
        a = queue.popleft()
        for b in links[a]:
            if b not in parents:
                parents[b] = a
                depth[b] = depth[a]+1
                queue.append(b)
    candidates = sorted(a for a in parents if a != origin and a != previous)
    if not candidates:
        candidates = sorted(a for a in parents if a != origin)
    if not candidates:
        return []
    distant = [a for a in candidates if depth[a] >= 3]
    target = min(parents, key=lambda a: math.dist(a, goal)) if goal is not None else rng.choice(distant or candidates)
    route = []
    while target is not None:
        route.append(target)
        target = parents[target]
    return list(reversed(route))
