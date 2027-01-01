"""Frame-rate-independent simultaneous Wild West shooting mechanic.

No graphics or sound dependencies. The production screen drives this state;
the presentation module draws the existing Dead Man's Hand sprites.
"""
from __future__ import annotations
from dataclasses import dataclass, field


@dataclass(frozen=True)
class Shot:
    outcome: str  # hit, miss, ignored
    target_index: int | None = None


@dataclass
class Shootout:
    target_indices: list[int]
    names: dict[int, str]
    aggressor: str
    started_ms: int
    player_level: int
    trust: int
    tension: int
    notoriety: int
    ammo: int
    unprovoked: bool
    hit_indices: set[int] = field(default_factory=set)
    phase: str = 'aim'
    hit: bool = False
    fired_ms: int = 0
    profiles: dict = field(default_factory=dict)
    identities: dict[int, str] = field(default_factory=dict)
    miss_protection: bool = False
    spared: bool = False
    rocket_launcher: bool = False
    expanded_window: bool = False
    _view: object = field(default=None, init=False, repr=False)

    @property
    def target_index(self):
        return self.target_indices[0]

    @property
    def npc_name(self):
        return self.names[self.target_indices[0]]

    @property
    def hostile_remaining(self):
        return [index for index in self.target_indices if index not in self.hit_indices]

    def target_positions(self):
        count = len(self.target_indices)
        if count == 1:
            locations = [683]
        else:
            span = 980
            locations = [round(193 + span * i / (count - 1)) for i in range(count)]
        return dict(zip(self.target_indices, locations))

    def speed(self):
        # 16.6 baseline is about 2.2x 16.5. Notoriety raises challenge,
        # progression moderates it, but never makes a reckless sweep easy.
        return max(900.0, min(2700.0,
                   (620 + self.tension * 2.1 - self.trust * 1.45
                    - (self.player_level - 1) * 36) * 2.2
                   + self.notoriety * 3.5 + (150 if self.unprovoked else 0)))

    def hit_radius(self, index=None):
        base = max(31, min(57, round(39 + self.player_level * 3 + self.trust / 18
                                     - (8 if self.unprovoked else 0))))
        profile = self.profiles.get(index)
        return max(22,min(160 if self.expanded_window else 72,round(base*profile.aim_window))) if profile else base

    def base_time_limit_ms(self):
        count = len(self.target_indices)
        if not self.unprovoked:
            return 4500 if self.aggressor == 'npc' else 3500
        return 2500 + count * 1000 if count >= 2 else 3500

    def target_time_limit_ms(self, index):
        profile = self.profiles.get(index)
        base = self.base_time_limit_ms()
        return round(base/profile.reaction) if profile else base

    def time_limit_ms(self):
        # The first remaining opponent's timer is the shared failure deadline.
        return min((self.target_time_limit_ms(i) for i in self.hostile_remaining),
                   default=self.base_time_limit_ms())

    def crosshair_x(self, now_ms):
        travel = 1030.0
        distance = max(0, int(now_ms) - self.started_ms) / 1000 * self.speed()
        phase = distance % (2 * travel)
        return 168 + (phase if phase <= travel else 2 * travel - phase)

    def fire(self, now_ms):
        if self.phase != 'aim':
            return Shot('ignored')
        if now_ms - self.started_ms >= self.time_limit_ms():
            self.fail(now_ms)
            return Shot('miss')
        if self.ammo <= 0:
            self.fail(now_ms)
            return Shot('miss')
        self.ammo -= 1
        x = self.crosshair_x(now_ms)
        positions = self.target_positions()
        remaining = self.hostile_remaining
        nearest = min(remaining, key=lambda i: abs(positions[i] - x)) if remaining else None
        if nearest is None or abs(positions[nearest] - x) > self.hit_radius(nearest):
            self.fail(now_ms)
            if self.miss_protection and not self.unprovoked and len(self.target_indices)==1:
                self.spared = True
                self.miss_protection = False
                return Shot('spared')
            return Shot('miss')
        self.hit_indices.add(nearest)
        if not self.hostile_remaining:
            self.hit = True
            self.phase = 'result'
            self.fired_ms = int(now_ms)
        elif self.ammo <= 0:
            self.fail(now_ms)
        return Shot('hit', nearest)

    def fail(self, now_ms):
        if self.phase == 'aim':
            self.phase = 'result'
            self.hit = False
            self.fired_ms = int(now_ms)

    def timed_out(self, now_ms):
        return self.phase == 'aim' and now_ms - self.started_ms >= self.time_limit_ms()

    def result_ready(self, now_ms):
        return self.phase == 'result' and now_ms - self.fired_ms >= 1350

    def draw(self, surface, now_ms, font):
        from solitaireplus.games.poker.wild_west_166_view import draw_shootout
        draw_shootout(surface, self, now_ms, font)
