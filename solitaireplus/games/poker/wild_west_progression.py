"""Global Wild West XP; independent of profiles, career and practice."""
from __future__ import annotations

import json
import logging
import os
import tempfile
import threading
import uuid
import time
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path

THRESHOLDS = (0, 100, 200, 300, 400, 500, 600, 700, 850, 1000)
XP_AWARDS = {"hand": 10, "kill": 25, "victory": 125}
REWARDS = (
    ("Starting level",),
    ("Cowboy background", "Peek stealth +5%; Spread Rumor effectiveness +5%"),
    ("The Good title", "Defend / Reconcile / Praise +8%; enemy reaction time +5%"),
    ("Lasso cursor", "Stack Deck / Expose stealth +10%"),
    ("Swap Burn stealth +10%", "Survive first missed shot in a personal duel (once per run)"),
    ("Cowpoke background", "Player shot window +15%"),
    ("Western Stars avatar top", "Truce / Apology effectiveness +15%"),
    ("Gunslinger avatar top", "Hypnotize once per run"),
    ("Tombstone avatar top", "Blunder consequences -25%"),
    ("Rocket Launcher", "Spatial shot window x2.2 (stacks with Level 6)"),
)
# Stable IDs, independent of artwork availability.
COSMETICS = {
    "bg_cowboy": (2, "background", "Cowboy", "bg_cowboy.png"),
    "title_the_good": (3, "title", "The Good", "title_the_good.png"),
    "cursor_lasso": (4, "cursor", "Lasso", "cursor_lasso.png"),
    "bg_cowpoke": (6, "background", "Cowpoke", "bg_cowpoke.png"),
    "top_western_stars": (7, "avatar_top", "Western Stars", "top_western_stars.png"),
    "top_gunslinger": (8, "avatar_top", "Gunslinger", "top_gunslinger.png"),
    "top_tombstone": (9, "avatar_top", "Tombstone", "top_tombstone.png"),
}
_LOCK = threading.RLock()
_LOG = logging.getLogger(__name__)
_SUMMARIES = {}


def level_for(xp):
    return sum(xp >= threshold for threshold in THRESHOLDS)


def next_threshold(xp):
    return next((n for n in THRESHOLDS if n > xp), None)


def owned_cosmetics(xp):
    return {key for key, (level, *_rest) in COSMETICS.items() if level_for(xp) >= level}


def default_path():
    from solitaireplus.app.runtime_support import user_data_dir
    return Path(user_data_dir()) / "wild_west_progression.json"


def _validated(data):
    if not isinstance(data, dict):
        raise ValueError("expected an object")
    xp = data.get("xp", 0)
    enabled = data.get("boosts_enabled", True)
    events = data.get("awarded_events", [])
    if type(xp) is not int or xp < 0 or type(enabled) is not bool:
        raise ValueError("invalid XP or boost preference")
    if not isinstance(events, list) or any(not isinstance(e, str) or not e for e in events):
        raise ValueError("invalid award ledger")
    return {**data, "xp": xp, "boosts_enabled": enabled, "awarded_events": events}


class ProgressionStore:
    def __init__(self, path=None):
        self.path = Path(path) if path is not None else default_path()
        self.last_error = None

    def _read(self):
        try:
            return _validated(json.loads(self.path.read_text(encoding="utf-8")))
        except FileNotFoundError:
            return _validated({})

    def read(self):
        try:
            with _LOCK:
                data=self._read()
                self.last_error=None
                return data
        except (OSError, ValueError, UnicodeError) as exc:
            self.last_error=str(exc)
            _LOG.warning("Wild West progression unavailable; original retained: %s", exc)
            return _validated({})

    def summary(self):
        """Small UI-facing cache; writes always re-read the true on-disk ledger."""
        try:
            stat=self.path.stat()
            signature=(stat.st_mtime_ns,stat.st_size,stat.st_ino)
        except OSError:
            signature=None
        with _LOCK:
            cached=_SUMMARIES.get(self.path)
            if cached is None or cached[0]!=signature:
                data=self.read()
                cached=(signature,{"xp":data["xp"],"boosts_enabled":data["boosts_enabled"],"valid":self.last_error is None})
                _SUMMARIES[self.path]=cached
            return dict(cached[1])

    @contextmanager
    def _write_lock(self):
        # Serialize read-modify-write even across two game instances.
        self.path.parent.mkdir(parents=True, exist_ok=True)
        lock_path=self.path.with_suffix(".lock")
        with lock_path.open("a+b") as stream:
            if os.name=="nt":
                import msvcrt
                stream.seek(0,os.SEEK_END)
                if stream.tell()==0:
                    stream.write(b"0"); stream.flush()
                stream.seek(0)
                msvcrt.locking(stream.fileno(),msvcrt.LK_LOCK,1)
                try:
                    yield
                finally:
                    stream.seek(0)
                    msvcrt.locking(stream.fileno(),msvcrt.LK_UNLCK,1)
            else:
                import fcntl
                fcntl.flock(stream.fileno(),fcntl.LOCK_EX)
                try:
                    yield
                finally:
                    fcntl.flock(stream.fileno(),fcntl.LOCK_UN)

    def _write(self, data):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd, name = tempfile.mkstemp(prefix=".wild_west_", suffix=".tmp", dir=self.path.parent)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                json.dump(data, fh, ensure_ascii=False, indent=2)
                fh.write("\n")
                fh.flush()
                os.fsync(fh.fileno())
            os.replace(name, self.path)
            _SUMMARIES.pop(self.path,None)
        finally:
            if os.path.exists(name):
                os.unlink(name)

    def award(self, key, kind):
        if kind not in XP_AWARDS or not isinstance(key, str) or not key:
            raise ValueError("invalid award")
        try:
            with _LOCK, self._write_lock():
                data = self._read()
                if key in data["awarded_events"]:
                    return False
                data["xp"] += XP_AWARDS[kind]
                data["awarded_events"].append(key)
                self._write(data)
                self.last_error=None
                return True
        except (OSError, ValueError, UnicodeError) as exc:
            self.last_error=str(exc)
            _LOG.error("Wild West XP not saved; progression file retained: %s", exc)
            return False

    def set_boosts(self, enabled):
        if type(enabled) is not bool:
            raise ValueError("expected a boolean")
        try:
            with _LOCK, self._write_lock():
                data = self._read()
                data["boosts_enabled"] = enabled
                self._write(data)
                self.last_error=None
                return True
        except (OSError, ValueError, UnicodeError) as exc:
            self.last_error=str(exc)
            _LOG.error("Wild West boost preference not saved: %s", exc)
            return False


@dataclass(frozen=True)
class Boosts:
    level: int = 1
    enabled: bool = False

    def has(self, level):
        return self.enabled and self.level >= level

    def stealth(self, trick, probability):
        bonus = {"peek": .05 if self.has(2) else 0,
                 "stack": .10 if self.has(4) else 0,
                 "expose": .10 if self.has(4) else 0,
                 "burn_swap": .10 if self.has(5) else 0}.get(trick, 0)
        return max(.04, min(.93, 1 - (1-probability)*(1+bonus))) if bonus else probability

    def social(self, action):
        if action == "rumor" and self.has(2):
            return 1.05
        if action in ("defend", "reconcile", "praise") and self.has(3):
            return 1.08
        if action in ("truce", "apologize") and self.has(7):
            return 1.15
        return 1.

    def blunder(self, value):
        if not self.has(9) or value == 0:
            return value
        return (1 if value > 0 else -1) * max(1, round(abs(value)*.75))

    @property
    def reaction(self):
        return 1/1.05 if self.has(3) else 1.

    @property
    def window(self):
        return (1.15 if self.has(6) else 1.) * (2.2 if self.has(10) else 1.)


def boosts_for(table):
    return getattr(table.controller, "boosts", Boosts())


@dataclass
class RunProgression:
    store: ProgressionStore = field(default_factory=ProgressionStore)
    run_id: str = field(default_factory=lambda: uuid.uuid4().hex)
    boosts: Boosts = field(default_factory=Boosts)
    miss_used: bool = False
    hypnotize_used: bool = False
    started: bool = False
    pending: dict = field(default_factory=dict)
    confirmed: set = field(default_factory=set)
    retry_at: float = 0.
    warning_shown: bool = False

    def begin(self):
        if not self.started:
            data = self.store.read()
            self.boosts = Boosts(level_for(data["xp"]), data["boosts_enabled"])
            self.started = True
        return self.boosts

    def award(self, kind, identity=""):
        if not self.started:
            return False
        key = f"{self.run_id}:{kind}:{identity}"
        if key in self.confirmed or key in self.pending:
            return False
        self.pending[key] = kind
        return self.flush(key)

    def flush(self, key=None):
        saved = False
        for event in ([key] if key else list(self.pending)):
            kind = self.pending[event]
            if self.store.award(event, kind) or event in self.store.read()["awarded_events"]:
                self.pending.pop(event, None)
                self.confirmed.add(event)
                saved = True
        self.retry_at=time.monotonic()+2.
        return saved

    def retry_pending(self):
        if self.pending and time.monotonic()>=self.retry_at:
            self.flush()

    def hypnotize(self, table):
        if not self.started or not self.boosts.has(8) or self.hypnotize_used:
            return False
        controller = table.controller
        active = [identity for i, identity in enumerate(controller.npc_ids)
                  if not table.engine.npc_busted[i] and controller.social.participants[identity].alive]
        if not active:
            return False
        self.hypnotize_used = True
        for identity in active:
            controller.social.participants[identity].distrust[controller.player_id] = 0
        return True


def intoxication_dexterity(level):
    points = ((20,1.,1.),(30,.95,1.05),(40,.90,1.10),(50,.85,1.15),
              (60,.80,1.20),(70,.75,1.25),(80,.65,1.35),(90,.60,1.40),(100,.55,1.45))
    level = max(20, min(100, level))
    for (a,s,w),(b,t,v) in zip(points,points[1:]):
        if level <= b:
            f = (level-a)/(b-a)
            return s+(t-s)*f, w+(v-w)*f
    return points[-1][1:]
