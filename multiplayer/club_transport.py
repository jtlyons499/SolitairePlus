"""Adapter for the existing relay lobby envelope; no socket or UI ownership."""

# Enable only games with a complete live integration.
LIVE_MODES = ('holdem', 'score_four', 'blind_mans_bluff', 'roulette')

class ClubLobbyAuthority:
    def __init__(self, session):
        self.session = session
        self.revision = 0

    @property
    def connections(self):
        return self.session.members

    def join(self, identity, name):
        previous = len(self.connections)
        accepted = self.session.join(identity, name)
        if len(self.connections) != previous:
            self.revision += 1
        return accepted

    def leave(self, identity):
        accepted = self.session.leave(identity)
        if accepted:
            self.revision += 1
        return accepted

    def update(self, now):
        pass

    def view(self, identity):
        snapshot = self.session.view(identity)
        # The deployed version-2 relay only permits existing lobby/state envelopes.
        snapshot.update(type='lobby', mode='club', club_room=True, revision=self.revision)
        snapshot['available_modes'] = [m for m in snapshot['available_modes'] if m in LIVE_MODES]
        return snapshot
