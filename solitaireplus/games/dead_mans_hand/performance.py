"""Opt-in, local-only frame diagnostics for Dead Man's Hand."""
from collections import deque
from functools import wraps
from time import perf_counter


class Performance:
    def __init__(self, clock=perf_counter):
        self.clock = clock
        self.enabled = False
        self.samples = deque(maxlen=120)
        self.pending = {}
        self.last_frame = None
        self.frame_start = None
        self.stage_start = None
        self.frame = {}
        self.counts = {}
        self.refresh_at = 0.0
        self.panel = None
        self.context = None

    def toggle(self):
        self.enabled = not self.enabled
        self.samples.clear()
        self.pending.clear()
        self.last_frame = self.frame_start = self.stage_start = None
        self.frame.clear()
        self.counts.clear()
        self.refresh_at = 0.0
        self.panel = None
        self.context = None
        return self.enabled

    def record(self, name, elapsed):
        if self.enabled:
            self.pending[name] = self.pending.get(name, 0.0) + max(0.0, elapsed) * 1000

    def increment(self, name, amount=1):
        if self.enabled:
            self.pending[name] = self.pending.get(name, 0) + amount

    def timed_call(self, name, function, *args):
        if not self.enabled:
            return function(*args)
        start = self.clock()
        try:
            return function(*args)
        finally:
            self.record(name, self.clock() - start)

    def begin_enemy_sample(self, living):
        if self.enabled:
            for key in ("nav active", "nav requests", "nav searches", "nav nodes",
                        "nav edges", "nav route", "nav simulate", "nav goal sight",
                        "nav melee sight", "nav follow", "nav simulations",
                        "nav edge cache hit", "nav edge cache miss",
                        "nav surface cache hit", "nav surface cache miss", "nav deferred"):
                self.pending.setdefault(key, 0)
            self.pending["nav living"] = living

    def begin_draw(self, context=None):
        if not self.enabled:
            return
        now = self.clock()
        if context != self.context:
            self.samples.clear()
            self.last_frame = None
            self.panel = None
            self.refresh_at = 0.0
            self.context = context
        self.frame = dict(self.pending)
        self.pending.clear()
        self.counts = {"bridge hits": 0, "ramp hits": 0}
        if self.last_frame is not None:
            interval = now - self.last_frame
            if 0 < interval < 1.0:
                self.frame["frame"] = interval * 1000
            else:
                self.samples.clear()
        self.last_frame = self.frame_start = self.stage_start = now

    def mark(self, name):
        if self.enabled and self.stage_start is not None:
            now = self.clock()
            self.frame[name] = (now - self.stage_start) * 1000
            self.stage_start = now

    def geometry_hit(self, tile):
        if self.enabled and tile in ("6", "7"):
            key = "bridge hits" if tile == "7" else "ramp hits"
            self.counts[key] = self.counts.get(key, 0) + 1

    def finish_draw(self):
        if not self.enabled or self.frame_start is None:
            return
        self.frame["draw"] = (self.clock() - self.frame_start) * 1000
        self.samples.append({**self.frame, **self.counts})
        self.frame_start = self.stage_start = None

    def average(self, name):
        values = [sample[name] for sample in self.samples if name in sample]
        return sum(values) / len(values) if values else None

    def lines(self):
        interval = self.average("frame")
        fps = f"{1000 / interval:.1f}" if interval else "--"
        peak = max((s.get("frame", 0) for s in self.samples), default=0)
        result = [f"FPS {fps} | peak {peak:.1f} ms"]
        for key, label in (("frame", "Frame interval"), ("draw", "Draw total"),
                           ("world", "World geometry"), ("sprites", "Sprites / pickups"),
                           ("weather", "Weather"), ("viewmodel", "Weapon / crosshair"),
                           ("hud", "Scale / HUD"), ("update", "Game update"),
                           ("enemies", "Enemy processing*"), ("room", "Room update**")):
            value = self.average(key)
            if value is not None:
                result.append(f"{label}: {value:.2f} ms")
        result.append(f"Bridge / ramp hits: {self.counts.get('bridge hits', 0)} / {self.counts.get('ramp hits', 0)}")
        result.append(f"Bridge runs drawn: {self.counts.get('bridge runs', 0)}")
        if self.average("enemies") is not None:
            result.append("* Included in game update")
        if self.average("nav living") is not None:
            def avg(key):
                return self.average(key) or 0.0
            result.extend([
                f"Enemies alive / awake: {self.frame.get('nav living', 0)} / {self.frame.get('nav active', 0)}",
                f"Enemy peak: {max((s.get('enemies', 0) for s in self.samples), default=0):.2f} ms",
                f"Route total: {avg('nav route'):.2f} ms",
                f"Requests / A*: {avg('nav requests'):.2f} / {avg('nav searches'):.2f} per frame",
                f"Nodes / edges: {avg('nav nodes'):.1f} / {avg('nav edges'):.1f} per frame",
                f"Edge simulation: {avg('nav simulate'):.2f} ms",
                f"LOS melee / goal: {avg('nav melee sight'):.2f} / {avg('nav goal sight'):.2f} ms",
                f"Path following: {avg('nav follow'):.2f} ms",
                f"Actual simulations: {avg('nav simulations'):.1f} per frame",
                f"Edge cache: {100*avg('nav edge cache hit')/max(1e-12,avg('nav edge cache hit')+avg('nav edge cache miss')):.0f}% hit",
                f"Surface cache: {100*avg('nav surface cache hit')/max(1e-12,avg('nav surface cache hit')+avg('nav surface cache miss')):.0f}% hit",
                f"Deferred routes: {avg('nav deferred'):.2f} per frame",
                "Route includes edge simulation / goal LOS",
            ])
        if self.average("room") is not None:
            result.append("** Includes game update")
        return result

    def overlay(self, target, game):
        if not self.enabled:
            return
        import pygame
        now = self.clock()
        if self.panel is None or now >= self.refresh_at:
            font = game._font(16 if self.average("nav living") is not None else 18, False)
            heading = game._font(20, True)
            name = str(game.level.get("name", "Arena"))
            lines = [name + " | " + str(getattr(game, "weather", "clear"))] + self.lines()
            texts = [heading.render("DMH PERFORMANCE  [F3]", True, (143, 235, 171))]
            texts += [font.render(line, True, (235, 241, 235)) for line in lines]
            width = max(text.get_width() for text in texts) + 24
            height = sum(text.get_height() + 3 for text in texts) + 18
            panel = pygame.Surface((width, height), pygame.SRCALPHA)
            panel.fill((10, 17, 20, 230))
            pygame.draw.rect(panel, (85, 137, 105), panel.get_rect(), 1)
            y = 9
            for text in texts:
                panel.blit(text, (12, y))
                y += text.get_height() + 3
            self.panel = panel
            self.refresh_at = now + .35
        target.blit(self.panel, (max(0, target.get_width() - self.panel.get_width() - 14), 136))


def measure_update(method):
    """Measure simulation time, including early returns, only while enabled."""
    @wraps(method)
    def wrapped(self, *args, **kwargs):
        perf = getattr(self, "performance", None)
        if perf is None or not perf.enabled:
            return method(self, *args, **kwargs)
        start = perf.clock()
        try:
            return method(self, *args, **kwargs)
        finally:
            perf.record("update", perf.clock() - start)
    return wrapped


def measure_room(method):
    """Separate inclusive coordinator cost from the nested game update."""
    @wraps(method)
    def wrapped(self, *args, **kwargs):
        game = getattr(self, "game", None)
        perf = getattr(game, "performance", None)
        if perf is None or not perf.enabled:
            return method(self, *args, **kwargs)
        start = perf.clock()
        try:
            return method(self, *args, **kwargs)
        finally:
            if getattr(self, "game", None) is game:
                perf.record("room", perf.clock() - start)
    return wrapped


# Compatibility for lightweight test objects that do not run game __init__.
OFF = Performance()


def for_game(game):
    return getattr(game, "performance", OFF)
