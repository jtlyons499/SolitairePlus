"""Wild West saloon social events, session-local and deterministic.

NPCs autonomously address one another at hand boundaries. Relationships are
directional and evolve based on individual dispositions. No career writes.
"""
from __future__ import annotations
from dataclasses import dataclass, field
from solitaireplus.games.poker.wild_west_reactions import DISPOSITIONS
from solitaireplus.games.poker.wild_west_dialogue import load_conversations

LINES = (
    ("ww_buck", "ww_silas", "Buck: Silas, keep those cards in the open.", "accuse"),
    ("ww_clara", "ww_buck", "Clara: Easy, Buck. Don\'t get ornery.", "calm"),
    ("ww_silas", "ww_elias", "Silas: Elias, you got a feelin\' to express?", "threaten"),
    ("ww_elias", "ww_clara", "Elias: Clara, you be calmer than a deputy on a Monday.", "praise"),
    ("ww_buck", "ww_elias", "Buck: Elias, I wouldn\'t put a cent on your honor.", "accuse"),
    ("ww_clara", "ww_silas", "Clara: Sheathe that salty demeanor, Silas.", "calm"),
    ("ww_silas", "ww_buck", "Silas: Hobble your lip, Buck.", "threaten"),
    ("ww_elias", "ww_buck", "Elias: You're quite the intellectual, Buck.", "praise"),
)

LINES = tuple((row['source'], row['target'], row['line'], row['kind'])
              for row in load_conversations([
    {'source': s, 'target': t, 'line': text, 'kind': k} for s, t, text, k in LINES
]))

@dataclass
class SaloonSocial:
    relationships: dict[tuple[str, str], int] = field(default_factory=dict)
    events: list[str] = field(default_factory=list)
    last_hand: int = 0

    def relationship(self, source: str, target: str) -> int:
        return self.relationships.get((source, target), 50)

    def _change(self, source: str, target: str, delta: int) -> None:
        self.relationships[(source, target)] = max(
            0, min(100, self.relationship(source, target) + delta)
        )

    def on_new_hand(self, table) -> str | None:
        hand = int(table.engine.hand_number)
        if hand <= self.last_hand:
            return None
        self.last_hand = hand
        active = {
            identity for identity, busted in zip(
                table.controller.npc_ids, table.engine.npc_busted
            ) if not busted
        }
        # Each new hand gets at most one spontaneous exchange.
        for offset in range(len(LINES)):
            source, target, line, kind = LINES[(hand - 1 + offset) % len(LINES)]
            if source not in active or target not in active:
                continue
            personality = DISPOSITIONS[source]
            if kind in ("accuse", "threaten"):
                self._change(source, target, -round(3 + personality.aggression * 4))
                self._change(target, source, -round(2 + DISPOSITIONS[target].suspicion * 3))
                table.controller.social.adjust_tension(3)
            elif kind == "calm":
                self._change(source, target, 3)
                self._change(target, source, 2)
                table.controller.social.adjust_tension(-2)
            else:
                self._change(source, target, 4)
                self._change(target, source, 3)
                table.controller.social.adjust_tension(-1)
            self.events.append(line)
            self.events[:] = self.events[-12:]
            return line
        return None

    def most_strained(self) -> tuple[str, str, int] | None:
        if not self.relationships:
            return None
        pair = min(self.relationships, key=self.relationships.get)
        return (*pair, self.relationships[pair])
