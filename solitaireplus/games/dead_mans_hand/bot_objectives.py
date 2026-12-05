"""Host-side objective policy; only public hill coordinates and observed threats."""
import math
from solitaireplus.games.dead_mans_hand import bot_navigation


def choose(mode, hill, row, combat, now, level, radius, tactical, allies=()):
    """Return an optional destination and whether to hold it once reached."""
    here = tuple(row['pose'][k] for k in ('x','y','z'))
    recent = combat.last_seen is not None and now-combat.seen_at <= combat.profile.memory
    vulnerable = row['health'] <= combat.profile.retreat_health or combat.reload_at > now
    if mode in ('koth', 'koth_team') and hill is not None:
        # Survive an observed threat before returning to the public objective.
        if recent and vulnerable and tactical is not None:
            return tactical, False
        goal = (*hill, 0.)
        # A nearby visible teammate already capturing can be defended from outside.
        if mode == 'koth_team' and any(abs(a[0]-hill[0])<=.48 and abs(a[1]-hill[1])<=.48 for a in allies):
            candidates = [(hill[0]+dx,hill[1]+dy,0.) for dx,dy in ((1,0),(-1,0),(0,1),(0,-1),(2,0),(-2,0),(0,2),(0,-2))]
            candidates = [q for q in candidates if bot_navigation.clear(level,q[:2],q[:2],0.,radius)
                          and bot_navigation.clear(level,q[:2],hill,0.,radius)]
            if candidates:
                goal = min(candidates,key=lambda q: (sum(max(0.,1.5-math.dist(q,a)) for a in allies),math.dist(q,here),q))
        return goal, True
    if mode in ('ffa_one','tdm_one') and vulnerable:
        if recent and tactical is not None:
            return tactical, True
        # No enemy to pursue: pause while reloading rather than wander into danger.
        if combat.reload_at > now:
            return here, True
    return tactical, False
