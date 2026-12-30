"""Wild West Hold'em isolated session model.

This module deliberately does not import or mutate career state. Its first
integration milestone is a separate entry point, not a change to normal Hold'em.
"""
from __future__ import annotations
from dataclasses import dataclass, field
from typing import Dict

MODE_ID = "wild_west_holdem"
MAX_METER = 100


def clamp(value: int, low: int = 0, high: int = MAX_METER) -> int:
    return max(low, min(high, int(value)))


@dataclass
class Outlaw:
    npc_id: str
    trust: int = 50
    mistakes: int = 0
    alive: bool = True
    distrust: Dict[str, int] = field(default_factory=dict)

    def adjust_trust(self, delta: int) -> None:
        self.trust = clamp(self.trust + delta)

    def adjust_mistakes(self, delta: int) -> None:
        self.mistakes = clamp(self.mistakes + delta)

    def adjust_distrust(self, other_id: str, delta: int) -> None:
        self.distrust[other_id] = clamp(self.distrust.get(other_id, 50) + delta)


@dataclass
class WildWestSession:
    """Session-only social data. No career reward or save side effects."""
    participants: Dict[str, Outlaw]
    tension: int = 20
    finished: bool = False

    def __post_init__(self) -> None:
        if len(self.participants) < 2:
            raise ValueError("Wild West Hold'em needs at least two participants")
        if len(self.participants) != len(set(self.participants)):
            raise ValueError("Participant IDs must be unique")
        self.tension = clamp(self.tension)

    def adjust_tension(self, delta: int) -> None:
        self.tension = clamp(self.tension + delta)

    def surviving_ids(self) -> list[str]:
        return [key for key, outlaw in self.participants.items() if outlaw.alive]

    def eliminate(self, npc_id: str) -> str | None:
        if npc_id not in self.participants:
            raise KeyError(npc_id)
        self.participants[npc_id].alive = False
        survivors = self.surviving_ids()
        self.finished = len(survivors) <= 1
        return survivors[0] if self.finished and survivors else None


def create_session(player_id: str, opponent_ids: list[str]) -> WildWestSession:
    ids = [player_id, *opponent_ids]
    if len(ids) != len(set(ids)):
        raise ValueError("Duplicate participant IDs")
    return WildWestSession({npc_id: Outlaw(npc_id) for npc_id in ids})
