"""Host-side Card Club lifecycle, independent of the transport and UI.

The caller owns the relay connection, derives identities from the relay, and
supplies an authority factory. All calls belong on the host's main thread.
"""
import copy
from types import MappingProxyType
import uuid

MODE_CAPACITY = MappingProxyType({'holdem': 6, 'score_four': 4,
                                 'blind_mans_bluff': 4, 'roulette': 4})


class ClubSession:
    def __init__(self, host_name, authority_factory):
        self._factory = authority_factory
        self._members = {0: self._clean_name(host_name)}
        self._generation = 0
        self._mode = None
        self._authority = None
        self._session_id = None
        self._closed = False

    @staticmethod
    def _clean_name(name):
        return ''.join(c for c in str(name) if c.isprintable())[:32].strip() or 'Player'

    @property
    def members(self):
        return MappingProxyType(self._members)

    @property
    def authority(self):
        return self._authority

    @property
    def generation(self):
        return self._generation

    @property
    def mode(self):
        return self._mode

    @property
    def session_id(self):
        return self._session_id

    @property
    def closed(self):
        return self._closed

    def _current(self, identity, generation):
        return (not self._closed and type(identity) is int and identity in self._members
                and type(generation) is int and generation == self._generation)

    def join(self, identity, name):
        if self._closed or type(identity) is not int or identity <= 0:
            return False
        if identity in self._members:
            return True
        capacity = MODE_CAPACITY[self._mode] if self._mode else 6
        if len(self._members) >= capacity:
            return False
        name = self._clean_name(name)
        if self._authority is not None:
            self._authority.join(identity, name)
        self._members[identity] = name
        return True

    def leave(self, identity):
        if self._closed or type(identity) is not int or identity not in self._members:
            return False
        if identity == 0:
            self._closed = True
            self._members.clear()
            self._clear_game()
            return True
        if self._authority is not None:
            self._authority.leave(identity)
        del self._members[identity]
        return True

    def select_game(self, identity, mode, generation):
        if not self._current(identity, generation) or identity != 0 or self._authority is not None:
            return False
        if not isinstance(mode, str) or mode not in MODE_CAPACITY:
            return False
        if len(self._members) > MODE_CAPACITY[mode]:
            return False
        # Build completely before changing the room; a failed factory or join
        # leaves the club lobby intact. The transport handles error reporting.
        authority = self._factory(mode, self._members[0])
        for member, name in self._members.items():
            if member != 0:
                authority.join(member, name)
        if set(authority.connections) != set(self._members):
            raise ValueError('New game authority did not accept every room member')
        self._authority = authority
        self._mode = mode
        self._session_id = str(uuid.uuid4())
        self._generation += 1
        return True

    def _clear_game(self):
        self._authority = None
        self._mode = None
        self._session_id = None
        self._generation += 1

    def return_to_club(self, identity, generation, *, confirmed=False):
        if not self._current(identity, generation) or identity != 0 or self._authority is None:
            return False
        # Require explicit confirmation even for configured but unstarted games;
        # callers may safely confirm automatically when they know no play began.
        if confirmed is not True:
            return False
        self._clear_game()
        return True

    def act(self, identity, action, amount, revision, generation):
        if not self._current(identity, generation) or self._authority is None:
            return False
        if type(revision) is not int or revision != self._authority.revision:
            return False
        return self._authority.act(identity, action, amount, revision)

    def update(self, now):
        if not self._closed and self._authority is not None:
            self._authority.update(now)

    def view(self, identity):
        if self._closed or type(identity) is not int or identity not in self._members:
            raise ValueError('Not a connected club member')
        if self._authority is None:
            message = {'type': 'club_lobby', 'members': [
                {'identity': member, 'name': name} for member, name in self._members.items()],
                'available_modes': [mode for mode, limit in MODE_CAPACITY.items()
                                    if len(self._members) <= limit]}
        else:
            # Never combine or broadcast recipient-specific game views.
            message = copy.deepcopy(self._authority.view(identity))
        message.update(mode=self._mode, generation=self._generation,
                       game_session_id=self._session_id)
        return message
