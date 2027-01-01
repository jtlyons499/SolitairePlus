"""Wild West Hold'em presentation model.

Builds a read-only view of the isolated engine and social state for the
future saloon screen. Deliberately does not invoke career Hold'em UI globals.
"""
from __future__ import annotations
from dataclasses import dataclass
from solitaireplus.games.poker.wild_west_engine import WildWestTable


@dataclass(frozen=True)
class OutlawView:
    identity: str
    trust: int
    mistakes: int
    alive: bool
    distrust_of_player: int


@dataclass(frozen=True)
class SaloonView:
    mode: str
    hand_number: int
    player_stack: int
    npc_stacks: tuple[int, ...]
    pot: int
    community_cards: tuple
    dealer_index: int
    table_tension: int
    player_trust: int
    player_mistakes: int
    survivors: int
    opponents: tuple[OutlawView, ...]


def build_saloon_view(table: WildWestTable) -> SaloonView:
    """Snapshot only; no mutation, cash handling or reward processing."""
    controller = table.controller
    poker = controller.snapshot()
    status = controller.status()
    social = controller.social
    opponents = tuple(
        OutlawView(
            identity=identity,
            trust=social.participants[identity].trust,
            mistakes=social.participants[identity].mistakes,
            alive=social.participants[identity].alive,
            distrust_of_player=social.participants[identity].distrust.get(controller.player_id, 50),
        )
        for identity in controller.npc_ids
    )
    return SaloonView(
        mode=status["mode"],
        hand_number=poker.hand_number,
        player_stack=poker.player_stack,
        npc_stacks=poker.npc_stacks,
        pot=poker.pot,
        community_cards=poker.community_cards,
        dealer_index=poker.dealer_index,
        table_tension=status["tension"],
        player_trust=status["trust"],
        player_mistakes=status["mistakes"],
        survivors=status["survivors"],
        opponents=opponents,
    )


def betting_button_labels(game, wager):
    """Read-only display of the same bet/raise-to target passed to the engine."""
    stack = max(0, int(game.player_stack))
    due = max(0, int(game.get_player_amount_to_call()))
    call_amount = min(due, stack)
    call = ('CALL', f'${call_amount:,}') if call_amount else ('CALL', '')
    # A short-stack call is a payment, not a raise-to target. Show the amount
    # paid even if the player has already contributed chips this street.
    if due > 0 and stack > 0 and due >= stack:
        return call, ('ALL-IN CALL', f'${stack:,}')
    raising = game.current_bet > 0
    maximum = game.get_player_maximum_raise_to() if raising else stack
    if stack <= 0 or maximum <= 0:
        return call, ('RAISE TO' if raising else 'BET', '')
    amount = max(0, min(int(wager), maximum))
    all_in = amount >= maximum
    label = ('ALL IN TO' if raising else 'ALL IN') if all_in else ('RAISE TO' if raising else 'BET')
    return call, (label, f'${amount:,}')
