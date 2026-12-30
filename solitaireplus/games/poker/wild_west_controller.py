"""Wild West Hold'em session controller, independent of ordinary career records.

Batch 16.2b adds a safe bridge to the existing poker engine. No screen or
calendar dispatch is changed. The controller never starts the poker engine
itself: normal Hold'em's start_session currently binds career rival-learning.
That requires explicit isolation before Wild West can launch gameplay.
"""
from __future__ import annotations
from dataclasses import dataclass
from typing import Any
from solitaireplus.games.poker.wild_west import MODE_ID, WildWestSession, create_session


@dataclass(frozen=True)
class TableSnapshot:
    hand_number: int
    player_stack: int
    npc_stacks: tuple[int, ...]
    pot: int
    community_cards: tuple[Any, ...]
    dealer_index: int


class WildWestController:
    """Composition-based bridge; reads poker state, owns separate social state."""

    mode_id = MODE_ID

    def __init__(self, poker_engine: Any, player_id: str, npc_ids: list[str]):
        if not player_id or not npc_ids:
            raise ValueError("A player and at least one NPC are required")
        self.poker = poker_engine
        self.social: WildWestSession = create_session(player_id, npc_ids)
        self.player_id = player_id
        self.npc_ids = tuple(npc_ids)

    def snapshot(self) -> TableSnapshot:
        """Read only. Does not invoke career rating or session tracking."""
        poker = self.poker
        stacks = tuple(int(s) for s in poker.npc_stacks)
        if len(stacks) != len(self.npc_ids):
            raise ValueError("NPC seat count does not match Wild West participants")
        return TableSnapshot(
            hand_number=int(poker.hand_number),
            player_stack=int(poker.player_stack),
            npc_stacks=stacks,
            pot=int(poker.pot),
            community_cards=tuple(poker.community_cards),
            dealer_index=int(poker.dealer_index),
        )

    def status(self) -> dict:
        """UI-friendly values, with no ordinary career state writes."""
        player = self.social.participants[self.player_id]
        return {
            "mode": self.mode_id,
            "trust": player.trust,
            "mistakes": player.mistakes,
            "tension": self.social.tension,
            "alive": player.alive,
            "survivors": len(self.social.surviving_ids()),
        }
