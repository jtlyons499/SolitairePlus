"""Private Hold'em engine for Wild West sessions; no career-state entry point.

This is deliberately not a calendar launch. Never call the ordinary
holdem_screen.start_texas_holdem_session from this module: it debits career cash.
"""
from __future__ import annotations
from dataclasses import dataclass
from typing import Any, Callable

from solitaireplus.games.poker.wild_west_controller import WildWestController


@dataclass
class WildWestTable:
    engine: Any
    controller: WildWestController


def create_wild_west_table(
    opponents: list[Any], *, starting_stack: int = 1000,
    small_blind: int = 10, engine_factory: Callable[[], Any] | None = None,
    player_id: str = "player", npc_ids: list[str] | None = None,
) -> WildWestTable:
    """Start an independent poker engine and social model.

    No career wallet, reward, rating or save functions are invoked. A fresh
    engine avoids sharing ordinary Hold'em's session and NPC learning state.
    UI/calendar integration must use this function, not the career launcher.
    """
    if not isinstance(starting_stack, int) or starting_stack <= 0:
        raise ValueError("starting_stack must be a positive integer")
    if not isinstance(small_blind, int) or not 0 < small_blind < starting_stack:
        raise ValueError("small_blind must be positive and below starting_stack")
    if not opponents:
        raise ValueError("Wild West requires at least one NPC")
    if npc_ids is None:
        npc_ids = [f"outlaw_{i + 1}" for i in range(len(opponents))]
    if len(npc_ids) != len(opponents) or len(set([player_id, *npc_ids])) != len(opponents) + 1:
        raise ValueError("NPC identities must be distinct and match the seats")
    if engine_factory is None:
        from solitaireplus.games.poker.holdem import TexasHoldemGame
        engine_factory = TexasHoldemGame
    engine = engine_factory()
    # Set before start_session, which initializes table reads and NPC memory.
    engine.rating_game_key = "wild_west_holdem"
    engine.career_session_rated = False
    engine.learning_store = None
    engine.session_xp_rewarded = False
    engine.duel_id = None
    engine.start_session(list(opponents), starting_stack, small_blind)
    controller = WildWestController(engine, player_id, list(npc_ids))
    return WildWestTable(engine, controller)
