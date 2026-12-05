"""Host-only bot identities and per-life controller state."""
from dataclasses import dataclass
import math
import random
from dataclasses import field

from solitaireplus.games.dead_mans_hand import bot_navigation, bot_vertical

from solitaireplus.games.dead_mans_hand import levels
from solitaireplus.games.dead_mans_hand.bot_combat import BotCombat
from solitaireplus.games.dead_mans_hand.bot_tactics import BotTactics
from solitaireplus.games.dead_mans_hand.bot_profiles import PERSONALITIES, profile_for
from solitaireplus.games.dead_mans_hand.bot_recovery import NavigationRecovery
from solitaireplus.games.dead_mans_hand.bot_elimination_search import EliminationSearch

BOT_IDS = tuple(range(2**31-1, 2**31-6, -1))
BOT_DIFFICULTIES = ("easy", "medium", "hard")


def reserved_bot_id(identity):
    return type(identity) is int and identity in BOT_IDS


@dataclass
class RoomBot:
    identity: int
    difficulty: str = "medium"
    match: int | None = None
    generation: int | None = None
    alive: bool = False
    heading: float | None = None
    turn_index: int = 0
    waypoints: list = field(default_factory=list)
    previous_goal: tuple | None = None
    route_delay: float = 0.
    stalled: float = 0.
    progress_position: tuple | None = None
    rng: random.Random = field(default_factory=random.Random, repr=False)

    combat: BotCombat = field(default_factory=BotCombat)
    tactics: BotTactics = field(default_factory=BotTactics)

    vertical: bot_vertical.VerticalPatrol = field(default_factory=bot_vertical.VerticalPatrol)

    personality: str = ""
    objective_destination: tuple | None = None
    recovery: NavigationRecovery = field(default_factory=NavigationRecovery)
    elimination_search: EliminationSearch = field(default_factory=EliminationSearch)

    def __post_init__(self):
        if not self.personality:
            self.personality = self.rng.choice(PERSONALITIES)
        self.refresh_profile()

    def refresh_profile(self):
        self.combat.profile = profile_for(self.difficulty, self.personality)

    def clear_navigation(self):
        self.tactics = BotTactics()
        self.recovery = NavigationRecovery()
        self.elimination_search = EliminationSearch()
        self.objective_destination = None
        self.vertical = bot_vertical.VerticalPatrol(delay=.12*(1+self.identity%5))
        self.waypoints.clear()
        self.previous_goal = None
        self.route_delay = .12 * (1 + self.identity % 5)
        self.stalled = 0.
        self.progress_position = None

    def reset(self):
        self.match = self.generation = None
        self.alive = False
        self.combat = BotCombat()
        self.refresh_profile()
        self.heading = None
        self.turn_index = 0
        self.clear_navigation()

    def observe(self, match, row):
        if (self.match != match or self.generation != row["generation"]
                or not self.alive or row["health"] <= 0):
            self.combat = BotCombat()
            self.refresh_profile()
            self.heading = None
            self.turn_index = 0
            self.clear_navigation()
        self.match = match
        self.generation = row["generation"]
        self.alive = row["health"] > 0

    def movement_pose(self, level, pose, elapsed, speed, radius, *,
                      impulse=bot_vertical.DEFAULT_IMPULSE, gravity=bot_vertical.DEFAULT_GRAVITY, destination=None, hold=False):
        """Propose patrol motion; authority validates the resulting pose."""
        dt = min(.10, max(0., elapsed))
        if not self.alive or dt <= 0:
            return None
        here = tuple(pose[k] for k in ("x", "y", "z"))
        holding = (hold and destination is not None and not self.vertical.samples
                   and math.dist(here, destination) <= .12
                   and abs(levels.support_height(level, *here[:2], radius, here[2])-here[2]) <= .001)
        if self.recovery.observe(here, dt, destination, holding=holding):
            # Recover from the last authoritative pose, never teleport. Preserve
            # the previous goal as an exclusion for the next patrol search.
            self.waypoints.clear()
            self.route_delay = 0.
            self.stalled = 0.
            self.progress_position = here[:2]
            self.heading = None
            self.vertical.samples.clear()
            self.vertical.expected = None
            self.vertical.remaining = bot_vertical.nav.STEP
            self.vertical.delay = 0.
        if self.recovery.override(destination):
            destination = None
            holding = False
        if holding:
            self.waypoints.clear()
            return dict(pose, angle=levels.normalize_angle(pose["angle"]+.8*dt))
        if bot_vertical.has_elevation(level):
            return self.vertical.step(level,pose,dt,speed,radius,self.rng,impulse,gravity,destination=destination)
        x, y, z = (pose[k] for k in ("x", "y", "z"))
        angle = pose["angle"]
        self.route_delay = max(0., self.route_delay-dt)
        if self.progress_position is None or math.dist((x,y), self.progress_position) >= .08:
            self.progress_position = (x,y)
            self.stalled = 0.
        else:
            self.stalled += dt
        if self.stalled >= 2.0:
            self.waypoints.clear()
            self.route_delay = .15 + .08*(self.identity % 5)
            self.stalled = 0.
            self.progress_position = (x,y)
        while self.waypoints and math.dist((x,y), self.waypoints[0]) <= .015:
            self.waypoints.pop(0)
        if not self.waypoints and self.route_delay <= 0.:
            self.waypoints = bot_navigation.patrol_route(
                level, (x,y), z, radius, self.rng, self.previous_goal,
                goal=destination[:2] if destination is not None else None)
            if self.waypoints:
                self.previous_goal = self.waypoints[-1]
                while self.waypoints and math.dist((x,y), self.waypoints[0]) <= .015:
                    self.waypoints.pop(0)
            self.route_delay = .65 + .12*(self.identity % 5)
        if self.waypoints:
            tx,ty = self.waypoints[0]
            self.heading = math.atan2(ty-y,tx-x)
        if self.heading is None:
            self.heading = angle
        delta = levels.normalize_angle(self.heading - angle)
        turn = min(abs(delta), 3.5 * dt)
        angle = levels.normalize_angle(angle + math.copysign(turn, delta))
        result = dict(pose, angle=angle)
        if self.waypoints and (destination is not None or self.recovery.remaining > 0.):
            angle = self.heading
        elif abs(delta) > turn + .001:
            return result
        def clear(direction, distance):
            # Check the entire short segment with the player's footprint.
            steps = max(1, math.ceil(distance / .04))
            for i in range(1, steps + 1):
                nx = x + math.cos(direction) * distance * i / steps
                ny = y + math.sin(direction) * distance * i / steps
                ground = levels.support_height(level, nx, ny, radius, z)
                if abs(ground - z) > .001 or not levels.bridge_body_clear(level, nx, ny, z, radius):
                    return False
            return True
        distance = speed * dt
        if self.waypoints:
            distance = min(distance, math.dist((x,y), self.waypoints[0]))
        if clear(angle, distance):
            result.update(x=x + math.cos(angle) * distance,
                          y=y + math.sin(angle) * distance)
            return result
        if self.waypoints:
            self.waypoints.clear()
            self.route_delay = .2 + .08*(self.identity % 5)
        # Alternate preferred turning side; look ahead before committing.
        side = 1 if (self.identity + self.turn_index) % 2 else -1
        self.turn_index += 1
        for offset in (side*math.pi/2, -side*math.pi/2, math.pi,
                       side*math.pi/4, -side*math.pi/4):
            candidate = levels.normalize_angle(angle + offset)
            if clear(candidate, max(.30, distance)):
                self.heading = candidate
                break
        else:
            self.heading = levels.normalize_angle(angle + side*math.pi/2)
        return result
