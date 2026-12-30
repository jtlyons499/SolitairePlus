"""Wild West Hold'em conversation actions and evolving personal reputation.

Pure social rules, independent of pygame, Career, profile data and persistence.
Designed for calls from an in-game table with a fixed per-hand dialogue budget.
"""
from __future__ import annotations
from dataclasses import dataclass

from solitaireplus.games.poker.wild_west_reactions import DISPOSITIONS, Disposition
from solitaireplus.games.poker.wild_west_dialogue import load_action_data, load_response_data


@dataclass(frozen=True)
class SaloonAction:
    key: str
    label: str
    words: str
    category: str


ACTIONS = (
    SaloonAction('tip_hat', 'Tip Your Hat', 'Evening, partner.', 'polite'),
    SaloonAction('joke', 'Crack a Joke', 'This table couldn\'t tell the difference between Bizet and Bach.', 'friendly'),
    SaloonAction('nice_hand', 'Nice Hand', 'You done got an eye for the game.', 'polite'),
    SaloonAction('whiskey', 'Offer Whiskey', 'Base burner for ya, on me.', 'friendly'),
    SaloonAction('stare', 'Stare Down', 'You think yer made of hardtack like me?', 'threat'),
    SaloonAction('revolver', 'Inspect Revolver', 'Just checkin\' my iron ally for dust.', 'threat'),
    SaloonAction('bored', "I'm Bored", "Can we get a black-leg with some gumption here?", 'pressure'),
    SaloonAction('big_hand', 'Claim a Big Hand', 'My cards\'ll send y\'all to the boot yard.', 'bluff'),
    SaloonAction('draw_revolver', 'DRAW REVOLVER', 'Smoke wagon!', 'gunfight'),
)
# Initial data is copied verbatim from the author's edited 16.5 source.
_FALLBACK_ACTIONS = ACTIONS
ACTIONS = tuple(SaloonAction(**row) for row in load_action_data([
    {'key': action.key, 'label': action.label, 'words': action.words,
     'category': action.category} for action in _FALLBACK_ACTIONS
]))
ACTION_BY_KEY = {action.key: action for action in ACTIONS}

RESPONSES = {
    'polite': ('Damn pleasant to see .',
               'You as kind as my gang\'s dough boxer.',
               'Just enjoy the game, ducky.'),
    'friendly': ('Y\'all trying to jump the broom wit\' me?',
                 'You\'s good folk, feller.',
                 'You charm like bricks, don\'t ya?'),
    'threat': ('A limsy feller acting against their nature.',
               'You ain\'t startling a lubber like me.',
               'I don\'t pay mind to hooligans in a lush crib.'),
    'pressure': ('Deviltry can be dealt back, partner.',
                 'I can go it strong if you so desire.',
                 'Oh go boil your shirt.'),
    'bluff': ('Y\'all as clever as a granger.',
              'Best mizzle if we find you\'re monkeying.',
              'Lyin\' like a mudsill, ain\'t ya?'),
}

RESPONSES = {key: tuple(value) for key, value in load_response_data(RESPONSES).items()}


@dataclass(frozen=True)
class Conversation:
    player_line: str
    reply_line: str
    status: str
    target_id: str
    distrust_delta: int


def can_speak(hand_number: int, dialogue_hand: int, used: int, limit: int = 3) -> bool:
    """Allow a few decisions per hand; no clock-dependent or random gating."""
    return hand_number > 0 and (hand_number != dialogue_hand or used < limit)


def speak(table, action_key: str, npc_id: str) -> Conversation:
    """Apply one player saloon interaction to the session and target NPC.

    Caller must enforce per-hand action limit. Only living opponents may be targeted.
    Amounts are deterministic by disposition so NPC reactions are meaningful.
    """
    if action_key not in ACTION_BY_KEY:
        raise ValueError('Unknown saloon action')
    controller = table.controller
    if npc_id not in controller.npc_ids:
        raise ValueError('Unknown saloon target')
    person = controller.social.participants[npc_id]
    if not person.alive:
        raise ValueError('That outlaw has left the table')
    player = controller.social.participants[controller.player_id]
    temperament = DISPOSITIONS.get(npc_id, Disposition('Wary', 1, 1, 1))
    action = ACTION_BY_KEY[action_key]
    # A high-suspicion outlaw interprets pressure and stories differently.
    if action.category == 'polite':
        distrust = -max(2, round(5 * temperament.forgiveness))
        trust, tension, mistakes = 2, -2, 0
    elif action.category == 'friendly':
        distrust = -max(2, round(7 * temperament.forgiveness))
        trust, tension, mistakes = 3, -3, 0
    elif action.category == 'threat':
        distrust = max(5, round(10 * temperament.suspicion))
        trust, tension, mistakes = -4, round(8 * temperament.aggression), 6 if action_key == 'revolver' else 2
    elif action.category == 'pressure':
        distrust = max(2, round(5 * temperament.suspicion))
        trust, tension, mistakes = -1, 7, 0
    else:
        distrust = max(2, round(6 * temperament.suspicion))
        trust, tension, mistakes = 0, 4, 0
    person.adjust_distrust(controller.player_id, distrust)
    player.adjust_trust(trust)
    player.adjust_mistakes(mistakes)
    controller.social.adjust_tension(tension)
    # The targeted outlaw becomes more hostile or sympathetic to the player.
    # Direction is stored separately from their distrust of other outlaws.
    response_index = 0 if temperament.forgiveness > 1.2 else (2 if temperament.suspicion > 1.4 else 1)
    response = RESPONSES[action.category][response_index]
    target_name = next((npc.get('name', npc_id) for npc in table.engine.npcs
                        if npc.get('id') == npc_id), npc_id)
    return Conversation(action.words, response,
                        f'{target_name}: distrust {distrust:+d} | trust {trust:+d} | tension {tension:+d}',
                        npc_id, distrust)
