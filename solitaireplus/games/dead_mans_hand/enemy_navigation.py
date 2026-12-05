"""Single-player card navigation using the same heightfield and jump rules as the player."""
import heapq
from collections import OrderedDict
from time import perf_counter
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


class RouteBudget:
    """FIFO admission for new routes only; active edges and melee never wait.

    A single search is atomic and may exceed the soft time budget. Deferred
    enemies retry next frame with their current position and target.
    """
    def __init__(self, max_routes=2, seconds=.003, clock=None):
        self.max_routes = max_routes
        self.seconds = seconds
        self.clock = clock or perf_counter
        self.waiting = OrderedDict()
        self.seen = set()
        self.used = 0
        self.spent = 0.

    def begin_frame(self):
        # Forget requests which stopped being eligible last frame.
        self.waiting = OrderedDict((key, None) for key in self.waiting if key in self.seen)
        self.seen.clear()
        self.used = 0
        self.spent = 0.

    def admit(self, enemy):
        key = id(enemy)
        self.seen.add(key)
        self.waiting.setdefault(key, None)
        if next(iter(self.waiting)) != key:
            return False
        if self.used >= self.max_routes or (self.used and self.spent >= self.seconds):
            return False
        self.waiting.pop(key)
        self.used += 1
        return True

    def run(self, function, *args, **kwargs):
        started = self.clock()
        try:
            return function(*args, **kwargs)
        finally:
            self.spent += max(0., self.clock() - started)


class NavigationCache:
    """Exact, directed movement edges for one static map; bounded LRU storage."""
    def __init__(self, edge_limit=8192, surface_limit=4096):
        self.edge_limit = edge_limit
        self.surface_limit = surface_limit
        self.map_key = None
        self.edges = OrderedDict()
        self.heights = OrderedDict()

    def prepare(self, level):
        key = tuple(tuple(row) if not isinstance(row, str) else row for row in level["map"])
        if key != self.map_key:
            self.edges.clear()
            self.heights.clear()
            self.map_key = key

    @staticmethod
    def _lookup(store, key, limit, compute, profile, metric):
        if key in store:
            store.move_to_end(key)
            if profile is not None:
                profile.increment(metric + " hit")
            return store[key]
        if profile is not None:
            profile.increment(metric + " miss")
        value = compute()
        store[key] = value
        if len(store) > limit:
            store.popitem(last=False)
        return value

    def surface(self, level, x, y, radius, profile=None):
        return self._lookup(self.heights, (x,y,radius), self.surface_limit,
                            lambda: tuple(surfaces(level,x,y,radius)), profile, "nav surface cache")

    def edge(self, level, a, b, speed, radius, impulse, gravity, profile=None):
        def compute():
            args = (level,a,b,speed,radius,impulse,gravity)
            if profile is not None:
                profile.increment("nav simulations")
                path = profile.timed_call("nav simulate", simulate, *args)
            else:
                path = simulate(*args)
            return None if path is None else tuple(path)
        # Exact coordinates and movement parameters; never quantize or reverse an edge.
        # Keep arbitrary player-directed and start connector edges out of the cache.
        def grid_point(p):
            return all((v / GRID - .5).is_integer() for v in p[:2])
        if not (grid_point(a) and grid_point(b)):
            return compute()
        key = (a,b,speed,radius,impulse,gravity,STEP,GRID)
        return self._lookup(self.edges, key, self.edge_limit, compute, profile, "nav edge cache")


def _near(level, point, radius, surface_fn=surfaces):
    x,y,_ = point
    ix,iy = round(x/GRID-.5),round(y/GRID-.5)
    for i in range(ix-1,ix+2):
        for j in range(iy-1,iy+2):
            px,py = (i+.5)*GRID,(j+.5)*GRID
            for z in surface_fn(level,px,py,radius):
                yield (px,py,z)


def route(level, start, target, speed, radius, impulse, gravity, attack_range, *, profile=None, cache=None):
    """Bounded A* over half-tile waypoints, including both bridge layers."""
    if profile is not None and not profile.enabled:
        profile = None
    surface_fn = surfaces
    if cache is not None:
        cache.prepare(level)
        def surface_fn(level, x, y, radius):
            return cache.surface(level,x,y,radius,profile)
    sight = levels.shot_line_clear
    if profile is not None:
        def sight(*args):
            return profile.timed_call("nav goal sight", levels.shot_line_clear, *args)
    def metric(p):
        return math.hypot(p[0]-target[0],p[1]-target[1])+2*abs(p[2]-target[2])
    def goal(p):
        return (math.hypot(p[0]-target[0],p[1]-target[1]) <= max(.25,attack_range*.85)
                and abs(p[2]-target[2]) < .40
                and sight(level,p[0],p[1],target[0],target[1],p[2]+.5,target[2]+.5))
    def edge(a,b):
        if profile is not None:
            profile.increment("nav edges")
        if cache is not None:
            path = cache.edge(level,a,b,speed,radius,impulse,gravity,profile)
            return None if path is None else list(path)
        if profile is not None:
            profile.increment("nav simulations")
            return profile.timed_call("nav simulate", simulate, level,a,b,speed,radius,impulse,gravity)
        return simulate(level,a,b,speed,radius,impulse,gravity)
    # Direct pursuit is cheap on flat ground and on straightforward ramps.
    distance = math.hypot(target[0]-start[0],target[1]-start[1])
    if distance > .001:
        fraction = min(1., .75/distance)
        x,y = (start[i]+(target[i]-start[i])*fraction for i in (0,1))
        for z in sorted(surface_fn(level,x,y,radius),key=lambda z:abs(z-target[2])):
            p=(x,y,z)
            if metric(p) < metric(start)-.02 and (abs(z-target[2]) < .40 or z > start[2]+.02):
                path=edge(start,p)
                if path is not None:
                    return [path]
    if profile is not None:
        profile.increment("nav searches")
    queue=[]; serial=count(); costs={}; parents={}; best=None
    def push(p, cost, parent, path):
        if cost >= costs.get(p, math.inf):
            return
        costs[p]=cost; parents[p]=(parent,path)
        heapq.heappush(queue,(cost+metric(p)/speed,next(serial),cost,p))
    for p in _near(level,start,radius,surface_fn):
        path=edge(start,p)
        if path is not None:
            push(p,(len(path)-1)*STEP,None,path)
    for _ in range(SEARCH_LIMIT):
        if not queue: break
        _,_,cost,p=heapq.heappop(queue)
        if cost != costs[p]: continue
        if profile is not None:
            profile.increment("nav nodes")
        if best is None or metric(p)<metric(best): best=p
        if goal(p):
            best=p; break
        for dx,dy in ((GRID,0),(-GRID,0),(0,GRID),(0,-GRID)):
            x,y=p[0]+dx,p[1]+dy
            for z in surface_fn(level,x,y,radius):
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
    profile = getattr(game, "performance", None)
    if profile is not None and not profile.enabled:
        profile = None
    sight = levels.shot_line_clear
    if profile is not None:
        profile.increment("nav active")
        def sight(*args):
            return profile.timed_call("nav melee sight", levels.shot_line_clear, *args)
    z=enemy.z
    can_hit=(distance<=enemy.attack_range and abs(game.player_z-z)<.52 and
             sight(game.level,enemy.x,enemy.y,game.player_x,game.player_y,z+.5,game.player_z+.5))
    # Finish an active jump/fall before switching to melee.
    if can_hit and not enemy.nav_edges:
        if enemy.attack_cooldown<=0:
            game._apply_player_damage(enemy.damage)
            enemy.attack_cooldown=.72
        return
    enemy.nav_retry=max(0.,enemy.nav_retry-dt)
    if not enemy.nav_edges:
        if enemy.nav_retry>0: return
        budget = getattr(game, "navigation_budget", None)
        if budget is not None and not budget.admit(enemy):
            if profile is not None:
                profile.increment("nav deferred")
            return
        target=(game.player_x,game.player_y,game.ground_elevation())
        cache = getattr(game, "navigation_cache", None)
        if cache is None:
            cache = game.navigation_cache = NavigationCache()
        def find_route(*args, **kwargs):
            if budget is None:
                return route(*args, **kwargs)
            return budget.run(route, *args, **kwargs)
        if profile is None:
            enemy.nav_edges=find_route(game.level,(enemy.x,enemy.y,z),target,speed,enemy.radius,impulse,gravity,enemy.attack_range,cache=cache)
        else:
            profile.increment("nav requests")
            started = profile.clock()
            try:
                enemy.nav_edges=find_route(game.level,(enemy.x,enemy.y,z),target,speed,enemy.radius,impulse,gravity,enemy.attack_range,profile=profile,cache=cache)
            finally:
                profile.record("nav route", profile.clock()-started)
        enemy.nav_time=0.
        enemy.nav_target=target
        if not enemy.nav_edges:
            enemy.nav_retry=.65
            return
    # Process only one edge at a time; recheck the player at each landing.
    follow_started = profile.clock() if profile is not None else None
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
    if follow_started is not None:
        profile.record("nav follow", profile.clock()-follow_started)
