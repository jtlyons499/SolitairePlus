"""Opt-in frame timing; F9 starts/stops a bounded diagnostic capture."""
from collections import deque
from datetime import datetime
from time import perf_counter
import csv
from contextlib import contextmanager
from types import SimpleNamespace as _RuntimeNamespace

_runtime_state = _RuntimeNamespace()
_runtime_state._active = None
DETAILS = ('press', 'month_baseline', 'npc_ratings', 'correspondence', 'sponsors', 'news', 'schedule', 'autosave', 'save_build', 'save_total', 'backup', 'encode_write', 'flush', 'fsync', 'replace')

@contextmanager
def measure(name):
    p = _runtime_state._active
    if p is None or not p.enabled or p.start is None:
        yield
        return
    start = perf_counter()
    try:
        yield
    finally:
        p.details[name] = p.details.get(name, 0) + (perf_counter()-start)*1000


PHASES = ("services", "events", "pre_draw", "update", "draw", "late_and_overlays", "diagnostics", "present", "limiter")
LIMIT = 36000

class Profiler:
    def __init__(self):
        self.enabled = False
        self.rows = []
        self.recent = deque(maxlen=120)
        self.font = None
        self.lines = []
        self.last_refresh = 0
        self.start = None

    def toggle(self):
        if self.enabled:
            self.stop()
        else:
            self.rows.clear()
            self.recent.clear()
            self.lines = []
            self.last_refresh = 0
            self.enabled = True
            _runtime_state._active = self
            self.start = None  # skip the partial toggle frame
            print("Performance capture started (F9 to save)")

    def begin(self, screen):
        if self.enabled:
            self.start = self.last = perf_counter()
            self.screen = screen
            self.phases = {}
            self.details = {}

    def mark(self, phase):
        if self.enabled and self.start is not None:
            now = perf_counter()
            self.phases[phase] = (now - self.last) * 1000
            self.last = now

    def end(self, screen):
        if not self.enabled or self.start is None:
            return
        total = (self.last - self.start) * 1000
        row = (str(self.screen), str(screen), round(total, 3), *(round(self.phases.get(p, 0), 3) for p in PHASES), *(round(self.details.get(p, 0), 3) for p in DETAILS))
        self.rows.append(row)
        self.recent.append(total)
        if len(self.rows) >= LIMIT:
            self.stop()

    def overlay(self, surface):
        if not self.enabled:
            return
        import pygame
        now = perf_counter()
        if self.font is None:
            self.font = pygame.font.SysFont("Arial", 16)
        if now - self.last_refresh >= .5:
            values = sorted(self.recent)
            mean = sum(values) / len(values) if values else 0
            p95 = values[int(.95 * (len(values)-1))] if values else 0
            labels = ["F9: save performance capture", f"FPS: {1000/mean if mean else 0:.1f} | p95: {p95:.1f} ms", f"Frames: {len(self.rows)} | max: {max(values, default=0):.1f} ms"]
            self.lines = [self.font.render(t, True, (255,255,255)) for t in labels]
            self.last_refresh = now
        pygame.draw.rect(surface, (20,20,20), (8,8,300,68), border_radius=5)
        for i, line in enumerate(self.lines):
            surface.blit(line, (14,12+i*19))

    def stop(self):
        if not self.enabled:
            return
        self.enabled = False
        self.start = None
        from solitaireplus.app.runtime_support import user_data_dir
        try:
            folder = user_data_dir() / "logs"
            folder.mkdir(parents=True, exist_ok=True)
            path = folder / ("performance_" + datetime.now().strftime("%Y%m%d_%H%M%S_%f") + ".csv")
            with path.open("w", newline="", encoding="utf-8") as f:
                writer = csv.writer(f)
                writer.writerow(("start_screen", "end_screen", "frame_ms", *PHASES, *(p + "_ms" for p in DETAILS)))
                writer.writerows(self.rows)
            print(f"Performance capture saved: {path}")
        except OSError as exc:
            print(f"Performance capture could not be saved: {exc}")
