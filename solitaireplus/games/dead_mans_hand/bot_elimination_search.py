"""Elimination-only exploration, independent of unseen opponent positions."""
from dataclasses import dataclass, field
from functools import lru_cache
import math
from solitaireplus.games.dead_mans_hand import levels

@lru_cache(maxsize=16)
def floor_candidates(rows, radius):
    level = {"map": rows}
    return tuple((x+.5,y+.5,0.) for y,row in enumerate(rows) for x,tile in enumerate(row)
                 if tile in ".7" and levels.support_height(level,x+.5,y+.5,radius,0.) == 0.
                 and levels.bridge_body_clear(level,x+.5,y+.5,0.,radius))


def sector(p):
    return int(p[0]//3), int(p[1]//3)

@dataclass
class EliminationSearch:
    started: float | None = None
    goal: tuple | None = None
    expires: float = 0.
    visited: dict = field(default_factory=dict)

    def choose(self, mode, level, row, combat, now, radius, rng, tactical, hold, allies=()):
        if mode not in ("ffa_one", "tdm_one"):
            return tactical, hold
        here = tuple(row["pose"][k] for k in ("x", "y", "z"))
        self.visited[sector(here)] = now
        if self.started is None:
            self.started = now
        last_contact = max(self.started, combat.seen_at)
        quiet = now-last_contact
        if quiet < 10. or combat.visible:
            self.goal = None
            return tactical, hold
        # Preserve a short reload pause early on, but never camp indefinitely.
        if quiet < 20. and combat.reload_at > now:
            self.goal = None
            return tactical, hold
        if self.goal is not None and now < self.expires and math.dist(here,self.goal) > .65:
            return self.goal, False
        old = self.goal
        rows = tuple(tuple(r) for r in level["map"])
        candidates = floor_candidates(rows, radius)
        # Longer destinations as a round grows quiet. Prefer unexplored sectors,
        # and spread away from currently visible allies, not hidden enemies.
        min_dist = 3. if quiet < 20. else 5. if quiet < 30. else 7.
        pool = [q for q in candidates if math.dist(q,here) >= min_dist and q != old]
        if not pool:
            pool = [q for q in candidates if math.dist(q,here) > 1. and q != old]
        if not pool:
            self.goal = None
            return None, False
        def score(q):
            age = min(90.,now-self.visited.get(sector(q),now-90.))
            spacing = min(6., min((math.dist(q,a) for a in allies), default=6.))
            return age/10. + spacing*(.6 if quiet >= 30. else .25) + min(12.,math.dist(q,here))*.25 + rng.random()*2.
        self.goal = max(pool,key=score)
        self.expires = now + (8. if quiet < 20. else 12.)
        return self.goal, False
