"""Single-player card navigation using the same heightfield and jump rules as the player."""
import heapq
import math
from itertools import count
from solitaireplus.games.dead_mans_hand import levels

STEP = .04
GRID = .5
# A bounded search avoids unbounded work when a target is unreachable.
SEARCH_LIMIT = 120


def ground(level, x, y, z, radius):
    return levels.support_height(level, x, y, radius, z)


def simulate(level, start, target, speed, radius, impulse, gravity):
    """Return a timed, collision-checked walking/jumping edge, or None.

    Positions are sampled at fixed simulation intervals. A blocked grounded
    step may initiate one jump; the card never climbs a vertical face by snapping.
    """
    x, y, z = start
    tx, ty, tz = target
    if speed <= 0 or not all(map(math.isfinite, (*start, *target))):
        return None
    if not levels.bridge_body_clear(level, x, y, z, radius):
        return None
    velocity = 0.0
    jumped = False
    samples = [(x, y, z)]
    duration = math.hypot(tx-x, ty-y)/speed + 1.5
    for _ in range(math.ceil(duration/STEP)):
        old = ground(level, x, y, z, radius)
        if not math.isfinite(old):
            return None
        grounded = z <= old+.001 and velocity <= 0
        dx, dy = tx-x, ty-y
        distance = math.hypot(dx, dy)
        if distance < .00001 and grounded:
            return samples if abs(z-tz) < .06 else None
        if not grounded:
            ceiling = levels.bridge_ceiling(level, x, y, z, radius)
            z, velocity = levels.advance_elevation(z, velocity, old, STEP, gravity)
            if z > ceiling:
                z, velocity = ceiling, min(0., velocity)
            grounded = z <= old+.001 and velocity <= 0
        step = min(distance, speed*STEP)
        if distance > .00001:
            nx, ny = x+dx/distance*step, y+dy/distance*step
            new = ground(level, nx, ny, z, radius)
            allowed = (math.isfinite(new) and
                (new <= z+.001 or (grounded and new-old <= step*.36+.001)) and
                levels.bridge_body_clear(level, nx, ny, max(z,new), radius))
            if allowed:
                x, y = nx, ny
                if grounded and abs(new-old) <= step*.36+.001:
                    z = new
                elif z < new:
                    z, velocity = new, max(0., velocity)
            elif grounded:
                if jumped or not math.isfinite(new):
                    return None
                jumped = True
                velocity = impulse
        samples.append((x,y,z))
    return None


def surfaces(level, x, y, radius):
    """Find the distinct, standable lower and upper layers at a waypoint."""
    values = set()
    for hint in (0., levels.BRIDGE_TOP):
        z = ground(level,x,y,hint,radius)
        if math.isfinite(z) and levels.bridge_body_clear(level,x,y,z,radius):
            # A footprint beside a bridge must actually stand on the chosen layer.
            if abs(ground(level,x,y,z,radius)-z) < .001:
                values.add(z)
    return sorted(values)


def _near(level, point, radius):
    x,y,_ = point
    ix,iy = round(x/GRID-.5),round(y/GRID-.5)
    for i in range(ix-1,ix+2):
        for j in range(iy-1,iy+2):
            px,py = (i+.5)*GRID,(j+.5)*GRID
            for z in surfaces(level,px,py,radius):
                yield (px,py,z)


def route(level, start, target, speed, radius, impulse, gravity, attack_range):
    """Bounded A* over half-tile waypoints, including both bridge layers."""
    def metric(p):
        return math.hypot(p[0]-target[0],p[1]-target[1])+2*abs(p[2]-target[2])
    def goal(p):
        return (math.hypot(p[0]-target[0],p[1]-target[1]) <= max(.25,attack_range*.85)
                and abs(p[2]-target[2]) < .40
                and levels.shot_line_clear(level,p[0],p[1],target[0],target[1],p[2]+.5,target[2]+.5))
    def edge(a,b):
        return simulate(level,a,b,speed,radius,impulse,gravity)
    # Direct pursuit is cheap on flat ground and on straightforward ramps.
    distance = math.hypot(target[0]-start[0],target[1]-start[1])
    if distance > .001:
        fraction = min(1., .75/distance)
        x,y = (start[i]+(target[i]-start[i])*fraction for i in (0,1))
        for z in sorted(surfaces(level,x,y,radius),key=lambda z:abs(z-target[2])):
            p=(x,y,z)
            if metric(p) < metric(start)-.02 and (abs(z-target[2]) < .40 or z > start[2]+.02):
                path=edge(start,p)
                if path is not None:
                    return [path]
    queue=[]; serial=count(); costs={}; parents={}; best=None
    def push(p, cost, parent, path):
        if cost >= costs.get(p, math.inf):
            return
        costs[p]=cost; parents[p]=(parent,path)
        heapq.heappush(queue,(cost+metric(p)/speed,next(serial),cost,p))
    for p in _near(level,start,radius):
        path=edge(start,p)
        if path is not None:
            push(p,(len(path)-1)*STEP,None,path)
    for _ in range(SEARCH_LIMIT):
        if not queue: break
        _,_,cost,p=heapq.heappop(queue)
        if cost != costs[p]: continue
        if best is None or metric(p)<metric(best): best=p
        if goal(p):
            best=p; break
        for dx,dy in ((GRID,0),(-GRID,0),(0,GRID),(0,-GRID)):
            x,y=p[0]+dx,p[1]+dy
            for z in surfaces(level,x,y,radius):
                q=(x,y,z)
                path=edge(p,q)
                if path is not None:
                    push(q,cost+(len(path)-1)*STEP,p,path)
    if best is None or (not goal(best) and metric(best)>=metric(start)-.08):
        return []
    result=[]
    while best is not None:
        best,path=parents[best]
        if len(path)>1: result.append(path)
    return result[::-1]


def update(game, enemy, dt, speed, impulse, gravity):
    """Follow prevalidated edges. Freeze all navigation when the game pauses."""
    enemy.attack_cooldown=max(0.,enemy.attack_cooldown-dt)
    if game.invisibility_timer>0: return
    distance=math.hypot(game.player_x-enemy.x,game.player_y-enemy.y)
    if distance>game.ENEMY_WAKE_DISTANCE: return
    z=enemy.z
    can_hit=(distance<=enemy.attack_range and abs(game.player_z-z)<.52 and
             levels.shot_line_clear(game.level,enemy.x,enemy.y,game.player_x,game.player_y,z+.5,game.player_z+.5))
    # Finish an active jump/fall before switching to melee.
    if can_hit and not enemy.nav_edges:
        if enemy.attack_cooldown<=0:
            game._apply_player_damage(enemy.damage)
            enemy.attack_cooldown=.72
        return
    enemy.nav_retry=max(0.,enemy.nav_retry-dt)
    if not enemy.nav_edges:
        if enemy.nav_retry>0: return
        target=(game.player_x,game.player_y,game.ground_elevation())
        enemy.nav_edges=route(game.level,(enemy.x,enemy.y,z),target,speed,enemy.radius,impulse,gravity,enemy.attack_range)
        enemy.nav_time=0.
        enemy.nav_target=target
        if not enemy.nav_edges:
            enemy.nav_retry=.65
            return
    # Process only one edge at a time; recheck the player at each landing.
    path=enemy.nav_edges[0]
    enemy.nav_time+=dt
    index=min(len(path)-1,int(enemy.nav_time/STEP))
    if index==len(path)-1:
        enemy.x,enemy.y,enemy.z=path[-1]
        enemy.nav_edges.pop(0)
        enemy.nav_time=0.
        # Do not chase an old route indefinitely after the player moves.
        if (can_hit or not enemy.nav_edges or
                math.hypot(game.player_x-enemy.nav_target[0],game.player_y-enemy.nav_target[1]) > .9 or
                abs(game.ground_elevation()-enemy.nav_target[2]) > .35):
            enemy.nav_edges=[]
    else:
        f=enemy.nav_time/STEP-index
        enemy.x,enemy.y,enemy.z=(a+(b-a)*f for a,b in zip(path[index],path[index+1]))
