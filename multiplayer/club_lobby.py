"""Presentation state for the persistent club lobby; no transport ownership."""
from club_session import MODE_CAPACITY

GAME_LABELS = {
    'holdem': ("Texas Hold'em", 'Poker'),
    'score_four': ('Score-Four', 'Race to the target'),
    'blind_mans_bluff': ("Blind Man's Bluff", 'Forehead poker'),
    'roulette': ('Roulette', 'Shared wheel'),
}


class ClubLobby:
    def __init__(self):
        self.selected = None
        self.generation = None
        self.members = ()
        self.available = ()
        self.identity = None
        self.code = ''

    def sync(self, snapshot, identity, code):
        """Consume a host lobby view; do not mutate it or start a game."""
        if snapshot.get('type') != 'club_lobby':
            raise ValueError('Expected a club lobby snapshot')
        generation = snapshot['generation']
        if type(generation) is not int or generation < 0:
            raise ValueError('Invalid generation')
        if self.generation != generation or self.code != code or self.identity != identity:
            self.selected = None
        self.generation = generation
        self.code = code
        self.identity = identity
        self.members = tuple((m['identity'], m['name']) for m in snapshot['members'])
        self.available = tuple(mode for mode in GAME_LABELS
                               if mode in snapshot['available_modes']
                               and len(self.members) <= MODE_CAPACITY[mode])
        if self.selected not in self.available:
            self.selected = None

    @property
    def hosting(self):
        return type(self.identity) is int and self.identity == 0 and any(i == 0 for i, _ in self.members)

    def select(self, mode):
        if not self.hosting or mode not in self.available:
            return False
        self.selected = mode
        return True

    def configure_intent(self):
        if not self.hosting or self.selected not in self.available:
            return None
        return {'type': 'club_select', 'mode': self.selected, 'generation': self.generation}
