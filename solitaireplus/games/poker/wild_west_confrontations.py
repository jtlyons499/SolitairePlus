"""Editable NPC confrontation profiles and a bounded, session-only challenge.

All timing values are arcade minigame settings. No ordinary poker or career
state is changed by the profile loader.
"""
from dataclasses import dataclass, field, replace
import json
import math

from solitaireplus.app import paths
from solitaireplus.games.poker.wild_west_reactions import disposition_for


@dataclass(frozen=True)
class ConfrontationProfile:
    reaction: float = 1.0
    aim_window: float = 1.0
    restraint: float = 0.5
    resolve: float = 1.0


# Default character balance, not dialogue or artwork.
DEFAULT_PROFILES = {
    'ww_buck': ConfrontationProfile(1.08, .92, .40, 1.12),
    'ww_clara': ConfrontationProfile(.82, 1.14, .85, .80),
    'ww_silas': ConfrontationProfile(1.24, .85, .15, 1.04),
    'ww_elias': ConfrontationProfile(.96, .94, .65, 1.20),
}
LIMITS = {'reaction': (.75, 1.25), 'aim_window': (.75, 1.25),
          'restraint': (0., 1.), 'resolve': (.65, 1.35)}


def effective_profile(profile, mood):
    """A bounded snapshot for the duration of a single arcade shootout."""
    change = {'intimidated':(-.12,.12), 'frustrated':(.07,.05),
              'confident':(.08,-.08), 'resentful':(.04,0.)}.get(mood,(0.,0.))
    return replace(profile,
                   reaction=max(.75,min(1.25,profile.reaction+change[0])),
                   aim_window=max(.75,min(1.25,profile.aim_window+change[1])))


def validate_profiles(data):
    if not isinstance(data, dict):
        raise ValueError('Expected an object keyed by NPC ID')
    result = {}
    for identity, row in data.items():
        if not isinstance(identity, str) or not identity or not isinstance(row, dict):
            raise ValueError('Invalid NPC profile')
        if set(row) - set(LIMITS):
            raise ValueError(f'{identity}: unknown confrontation field')
        base = DEFAULT_PROFILES.get(identity, ConfrontationProfile())
        values = {}
        for key, (lo, hi) in LIMITS.items():
            value = row.get(key, getattr(base,key))
            if isinstance(value,bool) or not isinstance(value,(int,float)) or not math.isfinite(value) or not lo <= value <= hi:
                raise ValueError(f'{identity}: {key} must be between {lo} and {hi}')
            values[key] = float(value)
        result[identity] = ConfrontationProfile(**values)
    return result


def load_profiles(path=None):
    try:
        data = json.loads((path or paths.data('wild_west_confrontation_profiles.json')).read_text(encoding='utf-8'))
        return {**DEFAULT_PROFILES, **validate_profiles(data)}
    except (OSError, ValueError, TypeError) as exc:
        print(f'[Wild West confrontations] {exc}; using defaults.')
        return dict(DEFAULT_PROFILES)


@dataclass(frozen=True)
class Challenge:
    target_index: int
    npc_id: str
    hand: int
    started_ms: int
    duration_ms: int
    can_appease: bool

    def seconds_remaining(self, now):
        return max(0, (self.started_ms + self.duration_ms - now + 999)//1000)

    def timed_out(self, now):
        return now >= self.started_ms + self.duration_ms


@dataclass
class ChallengeHistory:
    """One warning window per hand; each choice can be consumed only once."""
    pending: Challenge | None = None
    last_hand: int = 0
    appeased: dict[str,int] = field(default_factory=dict)

    def open(self, table, reputation, target_index, now):
        game = table.engine
        ids = table.controller.npc_ids
        if (self.pending is not None or game.hand_number <= self.last_hand
                or game.hand_complete or getattr(game,'deal',None) is not None
                or not 0 <= target_index < len(ids) or game.npc_busted[target_index]
                or not table.controller.social.participants[ids[target_index]].alive):
            return None
        identity = ids[target_index]
        profile = table.controller.confrontation_profile(identity)
        person = table.controller.social.participants[identity]
        player_id = table.controller.player_id
        player = table.controller.social.participants[player_id]
        m = table.controller.psychology.state(identity)
        distrust = person.distrust.get(player_id,50)
        # A deterministic preview based entirely on existing public social state.
        # Previous successful apologies diminish the effect rather than creating
        # a free permanent immunity to confrontation.
        score = (profile.restraint*55 + disposition_for(table,identity).forgiveness*15
                 + player.trust*.25 - distrust*.25 - reputation.tension_with(identity)*.15
                 - m.grudge*.22 - self.appeased.get(identity,0)*12)
        self.last_hand = game.hand_number
        self.pending = Challenge(target_index,identity,game.hand_number,int(now),
                                 round(6000+4000*profile.restraint),score>=34)
        return self.pending

    def resolve(self, choice, now):
        if choice not in ('apologize','face'):
            raise ValueError('Invalid confrontation response')
        warning = self.pending
        if warning is None:
            return None
        self.pending = None
        if choice=='apologize' and not warning.timed_out(now) and warning.can_appease:
            self.appeased[warning.npc_id] = self.appeased.get(warning.npc_id,0)+1
            return 'calmed'
        return 'duel'
