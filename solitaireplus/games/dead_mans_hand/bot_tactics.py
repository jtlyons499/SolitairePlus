"""Local tactical destinations derived only from previously visible opponents."""
from dataclasses import dataclass
import math
from solitaireplus.games.dead_mans_hand import levels, bot_navigation, bot_team

RANGES = {"pistol": (2., 6.), "thompson": (1.5, 4.), "kar98k": (4., 10.), "scar20": (5., 13.)}
MEMORY_SECONDS = 4.

@dataclass
class BotTactics:
    destination: tuple | None = None
    mode: str = "patrol"
    reconsider_at: float = 0.
    side: int = 1

    def choose(self, level, row, combat, now, radius, rng, hits, *, allies=(), report=None):
        old = self.destination
        p = row["pose"]
        here = tuple(p[k] for k in ("x", "y", "z"))
        seen = combat.last_seen
        if seen is None or now-combat.seen_at > combat.profile.memory:
            if row["team"] != "none" and row["health"] > combat.profile.retreat_health and combat.reload_at <= now:
                if self.mode == "support" and now < self.reconsider_at:
                    return old, False
                goal = bot_team.support_goal(level, here, allies, report, radius, rng)
                if goal is not None:
                    self.destination = goal
                    self.mode = "support"
                    self.reconsider_at = now+combat.profile.reconsider+rng.random()*.35
                    return goal, goal != old
            self.destination = None
            self.mode = "patrol"
            return None, old is not None
        vulnerable = row["health"] <= combat.profile.retreat_health or combat.reload_at > now
        mode = "cover" if vulnerable else "engage" if combat.visible else "search"
        if mode == self.mode and now < self.reconsider_at:
            return old, False
        self.mode = mode
        self.reconsider_at = now+combat.profile.reconsider+rng.random()*.35
        dx,dy = seen[0]-here[0], seen[1]-here[1]
        d = math.hypot(dx,dy)
        if mode == "search":
            # Investigate the observed position, then sweep nearby space.
            self.destination = seen if math.dist(here,seen) > .7 else None
            if self.destination is not None:
                return self.destination, self.destination != old
        angle = math.atan2(dy,dx)
        low,high = RANGES.get(combat.weapon,RANGES["pistol"])
        low *= combat.profile.range_scale
        high *= combat.profile.range_scale
        if mode == "cover" or d < low:
            offsets = (math.pi, self.side*2.2, -self.side*2.2, self.side*math.pi/2, -self.side*math.pi/2)
        elif d > high or mode == "search":
            offsets = (0., self.side*.65, -self.side*.65, self.side*math.pi/2, -self.side*math.pi/2)
        else:
            offsets = (self.side*math.pi/2, -self.side*math.pi/2, self.side*2.2, -self.side*2.2)
        self.side = rng.choice((-1,1))
        candidates = []
        for offset in offsets:
            a = angle+offset
            for length in (1.4,.7):
                q = (here[0]+math.cos(a)*length,here[1]+math.sin(a)*length,here[2])
                if not bot_navigation.clear(level,here[:2],q[:2],here[2],radius):
                    continue
                candidates.append(q)
        if mode == "cover":
            # Prefer positions occluded from the last observed enemy position.
            def exposed(q):
                yaw = math.atan2(q[1]-seen[1],q[0]-seen[0])
                pitch = levels.clamp_pitch(math.atan2(q[2]+.34-seen[2]-levels.EYE_HEIGHT,math.dist(q[:2],seen[:2])))
                return hits(level,dict(x=seen[0],y=seen[1],z=seen[2],angle=yaw,pitch=pitch),dict(x=q[0],y=q[1],z=q[2],pitch=0.))
            candidates.sort(key=lambda q: (exposed(q), bot_team.spacing(q, allies)))
        elif allies:
            candidates.sort(key=lambda q: bot_team.spacing(q, allies))
        self.destination = candidates[0] if candidates else (seen if mode == "search" else None)
        return self.destination, self.destination != old
