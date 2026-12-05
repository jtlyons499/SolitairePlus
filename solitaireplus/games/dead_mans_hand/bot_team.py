"""Host-side local team coordination; no access to unseen enemy positions."""
import math
from solitaireplus.games.dead_mans_hand import levels, bot_navigation


def team_context(level, identity, row, players, bots, now, hits):
    if row["team"] == "none":
        return (), None
    p = row["pose"]
    here = tuple(p[k] for k in ("x", "y", "z"))
    allies, reports = [], []
    for other, ally in players.items():
        if other == identity or ally["team"] != row["team"] or ally["health"] <= 0:
            continue
        q = ally["pose"]
        point = tuple(q[k] for k in ("x", "y", "z"))
        d = math.dist(here[:2], point[:2])
        if not .05 < d <= 8.:
            continue
        yaw = math.atan2(q["y"]-p["y"], q["x"]-p["x"])
        pitch = levels.clamp_pitch(math.atan2(q["z"]+.34-p["z"]-levels.EYE_HEIGHT,d))
        if not hits(level,dict(p,angle=yaw,pitch=pitch),q):
            continue
        allies.append(point)
        bot = bots.get(other)
        if bot is not None and bot.alive and bot.generation == ally.get("generation"):
            c = bot.combat
            if c.last_seen is not None and 0 <= now-c.seen_at <= 2.:
                reports.append((c.seen_at, other, c.last_seen))
    return tuple(allies), max(reports)[2] if reports else None


def spacing(point, allies):
    # Avoid stacking on nearby teammates, without chasing distant ones.
    return sum(max(0., 2.2-math.dist(point, ally))**2 for ally in allies)


def support_goal(level, here, allies, report, radius, rng):
    if report is not None and math.dist(here, report) > 1.5:
        return report
    if not allies:
        return None
    ally = min(allies,key=lambda q: math.dist(here,q))
    d = math.dist(here,ally)
    if 2.2 <= d <= 5.5:
        return None
    angle = math.atan2(ally[1]-here[1],ally[0]-here[0])
    if d < 2.2:
        angle += math.pi
    options = []
    side = rng.choice((-1,1))
    for offset in (0.,side*.8,-side*.8,side*1.6,-side*1.6):
        q = (here[0]+1.4*math.cos(angle+offset),here[1]+1.4*math.sin(angle+offset),here[2])
        if bot_navigation.clear(level,here[:2],q[:2],here[2],radius):
            options.append(q)
    return min(options,key=lambda q: spacing(q,allies)) if options else None


def teammate_blocks(level, identity, row, players, shot, hits):
    """Match authority's nearest-hit ordering on the actual randomized shot."""
    if row["team"] == "none":
        return False
    candidates = [(math.hypot(shot["x"]-p["pose"]["x"],shot["y"]-p["pose"]["y"]),other)
                  for other,p in players.items() if other != identity and p["health"] > 0
                  and hits(level,shot,p["pose"])]
    return bool(candidates and players[min(candidates)[1]]["team"] == row["team"])
