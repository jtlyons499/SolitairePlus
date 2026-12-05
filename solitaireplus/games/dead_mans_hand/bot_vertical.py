"""Host patrols over the existing singleplayer collision-checked motion edges."""
from collections import deque
from dataclasses import dataclass, field
from functools import lru_cache
import math
from solitaireplus.games.dead_mans_hand import enemy_navigation as nav, levels

# Same constants as game.py; supplied by the host in production.
DEFAULT_IMPULSE = 3.35
DEFAULT_GRAVITY = 8.6
CACHE = nav.NavigationCache()


def has_elevation(level):
    return any(any(c in '4567' for c in row) for row in level['map'])


def segment_clear(level, a, b, radius):
    if not levels.traversal_clear(level, *a, *b):
        return False
    n = max(1, math.ceil(math.dist(a,b)/.025))
    for i in range(n+1):
        x,y,z = (a[j]+(b[j]-a[j])*i/n for j in range(3))
        if (levels.support_height(level,x,y,radius,z) > z+.001 or
                not levels.bridge_body_clear(level,x,y,z,radius)):
            return False
    return True


@lru_cache(maxsize=4096)
def checked_edge(rows, start, target, speed, radius, impulse, gravity):
    level = {'map': rows}
    # Use the existing simulator when its full swept footprint is legal.
    path = nav.simulate(level,start,target,speed,radius,impulse,gravity)
    if path and math.dist(path[-1],target)<.001 and all(segment_clear(level,a,b,radius) for a,b in zip(path,path[1:])):
        return tuple(path)
    if not path:
        return None
    # A jump can reach a step in a single simulation tick, yet its diagonal
    # chord clips the face. Wait vertically until the whole footprint clears.
    a = start
    velocity = 0.
    jumped = False
    samples = [a]
    for _ in range(math.ceil((math.dist(start[:2],target[:2])/speed+1.5)/nav.STEP)):
        x,y,z = a
        old = levels.support_height(level,x,y,radius,z)
        grounded = z<=old+.001 and velocity<=0
        distance = math.dist(a[:2],target[:2])
        if distance<1e-7 and grounded:
            return tuple(samples) if abs(z-target[2])<.001 else None
        nz,v = levels.advance_elevation(z,velocity,old,nav.STEP,gravity)
        ceiling = levels.bridge_ceiling(level,x,y,z,radius)
        if nz>ceiling:
            nz,v = ceiling,min(v,0.)
        b = (x,y,nz)
        if distance>1e-7:
            step = min(distance,speed*nav.STEP)
            nx,ny = (a[i]+(target[i]-a[i])*step/distance for i in (0,1))
            new = levels.support_height(level,nx,ny,radius,nz)
            if not math.isfinite(new):
                return None
            hz = new if grounded and abs(new-old)<=step*.36+.001 else max(nz,new)
            candidate = (nx,ny,hz)
            allowed = new<=nz+.001 or (grounded and new-old<=step*.36+.001)
            if allowed and segment_clear(level,a,candidate,radius):
                b = candidate
            elif grounded:
                if jumped:
                    return None
                jumped = True
                v = impulse
        if not segment_clear(level,a,b,radius):
            return None
        a,velocity = b,v
        samples.append(a)
    return None


def patrol(level, start, speed, radius, rng, previous, impulse, gravity, *, destination=None):
    CACHE.prepare(level)
    def surfaces(x,y):
        return CACHE.surface(level,x,y,radius)
    rows = tuple(tuple(row) for row in level['map'])
    def edge(a,b):
        return checked_edge(rows,a,b,speed,radius,impulse,gravity)
    nearby = sorted(nav._near(level,start,radius,lambda _,x,y,r: surfaces(x,y)),
                    key=lambda p: math.dist(start,p))
    parents = {}
    queue = deque()
    for p in nearby:
        path = edge(start,p)
        if path:
            parents[p] = (None,path,0)
            queue.append(p)
            break
    for _ in range(24):
        if not queue:
            break
        p = queue.popleft()
        directions = [(nav.GRID,0),(-nav.GRID,0),(0,nav.GRID),(0,-nav.GRID)]
        rng.shuffle(directions)
        for dx,dy in directions:
            x,y = p[0]+dx,p[1]+dy
            for z in surfaces(x,y):
                q = (x,y,z)
                if q in parents:
                    continue
                path = edge(p,q)
                if path:
                    parents[q] = (p,path,parents[p][2]+1)
                    queue.append(q)
    choices = [p for p,(_,_,depth) in parents.items() if depth and p != previous]
    if not choices:
        # A valid connector can move us out of an off-grid corner even if
        # this bounded search cannot find a second edge.
        if parents:
            origin, (_, path, _) = next(iter(parents.items()))
            if math.dist(start, origin) >= .15:
                return list(path[1:]), origin
        return [], None
    high = [p for p in choices if abs(p[2]-start[2]) >= .15]
    distant = [p for p in choices if parents[p][2]>=3]
    goal = min(choices, key=lambda p: math.dist(p,destination)) if destination is not None else rng.choice(high if high and rng.random()<.7 else distant or choices)
    paths = []
    p = goal
    while p is not None:
        p,path,_ = parents[p]
        paths.append(path)
    return [sample for path in reversed(paths) for sample in path[1:]], goal


@dataclass
class VerticalPatrol:
    samples: deque = field(default_factory=deque)
    goal: tuple | None = None
    delay: float = 0.
    remaining: float = nav.STEP
    expected: tuple | None = None
    falling_velocity: float = 0.

    def step(self, level, pose, dt, speed, radius, rng, impulse, gravity, *, destination=None):
        a = tuple(pose[k] for k in ('x','y','z'))
        if self.expected is not None and math.dist(a,self.expected)>.0001:
            # Authority rejected the preceding proposal or repositioned us.
            self.samples.clear()
            self.remaining = nav.STEP
            self.delay = .3
        self.expected = None
        self.delay = max(0.,self.delay-dt)
        ground = levels.support_height(level,*a[:2],radius,a[2])
        if not self.samples and a[2]>ground+.001:
            z,self.falling_velocity = levels.advance_elevation(a[2],self.falling_velocity,ground,dt,gravity)
            b = (*a[:2],z)
            if segment_clear(level,a,b,radius):
                self.expected = b
                return dict(pose,z=z)
            return dict(pose)
        if not self.samples and self.delay<=0:
            samples,self.goal = patrol(level,a,speed,radius,rng,self.goal,impulse,gravity,destination=destination)
            self.samples.extend(samples)
            self.remaining = nav.STEP
            self.delay = .65+rng.random()*.35
        if not self.samples:
            return dict(pose)
        target = self.samples[0]
        angle = pose['angle']
        # Smooth facing independently of motion; never pause mid-jump to turn.
        if math.dist(a[:2],target[:2])>1e-7:
            heading = math.atan2(target[1]-a[1],target[0]-a[0])
            delta = levels.normalize_angle(heading-angle)
            angle = levels.normalize_angle(angle+math.copysign(min(abs(delta),3.5*dt),delta))
        # Consume multiple samples when possible, but never send a shortcut
        # whose straight network segment would intersect geometry.
        b = a
        budget = dt
        while self.samples and budget>1e-8:
            target = self.samples[0]
            used = min(budget,self.remaining)
            fraction = used/self.remaining
            candidate = tuple(b[i]+(target[i]-b[i])*fraction for i in range(3))
            if not segment_clear(level,b,candidate,radius):
                self.samples.clear()
                self.remaining = nav.STEP
                self.delay = .3
                break
            if not segment_clear(level,a,candidate,radius):
                break
            b = candidate
            budget -= used
            self.remaining -= used
            if self.remaining<=1e-8:
                self.samples.popleft()
                self.remaining = nav.STEP
        self.expected = b
        return dict(pose,x=b[0],y=b[1],z=b[2],angle=angle)
