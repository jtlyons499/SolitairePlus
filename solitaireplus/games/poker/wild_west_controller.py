"""Wild West Hold'em session controller, independent of ordinary career records.

Batch 16.2b adds a safe bridge to the existing poker engine. No screen or
calendar dispatch is changed. The controller never starts the poker engine
itself: normal Hold'em's start_session currently binds career rival-learning.
That requires explicit isolation before Wild West can launch gameplay.
"""
from __future__ import annotations
from dataclasses import dataclass
from typing import Any
from solitaireplus.games.poker.wild_west_journal import SaloonJournal
from solitaireplus.games.poker.wild_west_dialogue import DialogueRotation
from solitaireplus.games.poker.wild_west_psychology import SaloonPsychology
from solitaireplus.games.poker.wild_west_confrontations import ConfrontationProfile, load_profiles, effective_profile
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
        from solitaireplus.games.poker.wild_west_progression import Boosts
        self.boosts = Boosts()
        self.journal = SaloonJournal()
        self.dialogue_rotation = DialogueRotation()
        self.poker = poker_engine
        self.social: WildWestSession = create_session(player_id, npc_ids)
        self.player_id = player_id
        self.npc_ids = tuple(npc_ids)
        self.psychology = SaloonPsychology(self.npc_ids)
        self.confrontation_profiles = load_profiles()
        from solitaireplus.games.poker.wild_west_drinking import DrinkingSystem
        self.drinking = DrinkingSystem(self.npc_ids, getattr(self.poker,'npcs',()))
        self.poker.wild_west_drinking = self.drinking
        # Shared read-only-to-renderer map for this run; never persisted in NPC definitions.
        self.npc_fates = {}
        self.poker.wild_west_fates = self.npc_fates

    def confrontation_profile(self, identity):
        return self.confrontation_profiles.get(identity, ConfrontationProfile())

    def duel_components(self, identity, *, player_target=True):
        from solitaireplus.games.poker.wild_west_inspection import age_reaction_speed
        from solitaireplus.games.poker.wild_west_progression import intoxication_dexterity
        base = self.confrontation_profile(identity)
        mood = effective_profile(base,self.psychology.state(identity).mood)
        row = next((npc for npc in self.poker.npcs if npc.get('id')==identity),{})
        age = age_reaction_speed(row.get('age',25))
        speed, window = intoxication_dexterity(self.drinking.state(identity).level)
        bonus_speed = self.boosts.reaction if player_target else 1.
        bonus_window = self.boosts.window if player_target else 1.
        return dict(base_speed=base.reaction, base_window=base.aim_window,
                    mood_speed=mood.reaction/base.reaction, mood_window=mood.aim_window/base.aim_window,
                    age=age, drink_speed=speed, drink_window=window,
                    boost_speed=bonus_speed, boost_window=bonus_window,
                    speed=max(.25,min(1.8,mood.reaction*age*speed*bonus_speed)),
                    window=max(.4,min(2.8,mood.aim_window*window*bonus_window)))

    def effective_confrontation_profile(self, identity, *, player_target=True):
        from dataclasses import replace
        profile = effective_profile(self.confrontation_profile(identity),self.psychology.state(identity).mood)
        c = self.duel_components(identity,player_target=player_target)
        return replace(profile,reaction=c['speed'],aim_window=c['window'])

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
