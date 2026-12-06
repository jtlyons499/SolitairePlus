import unittest
from club_session import ClubSession, MODE_CAPACITY


class FakeAuthority:
    def __init__(self, mode, name):
        self.mode = mode
        self.connections = {0: name}
        self.revision = 0
        self.actions = []
        self.times = []

    def join(self, identity, name):
        self.connections[identity] = name
        self.revision += 1

    def leave(self, identity):
        del self.connections[identity]
        self.revision += 1

    def act(self, identity, action, amount, revision):
        self.actions.append((identity, action, amount, revision))
        self.revision += 1
        return True

    def update(self, now):
        self.times.append(now)

    def view(self, identity):
        return {'type': 'state', 'revision': self.revision, 'private': [identity]}


class ClubSessionTests(unittest.TestCase):
    def setUp(self):
        self.created = []
        def factory(mode, name):
            authority = FakeAuthority(mode, name)
            self.created.append(authority)
            return authority
        self.room = ClubSession('Host', factory)

    def test_all_modes_keep_same_members_and_distinct_sessions(self):
        self.room.join(9, 'Friend')
        sessions = set()
        for mode in MODE_CAPACITY:
            old = self.room.generation
            self.assertTrue(self.room.select_game(0, mode, old))
            self.assertEqual(dict(self.room.members), {0: 'Host', 9: 'Friend'})
            self.assertEqual(self.created[-1].connections, dict(self.room.members))
            self.assertNotIn(self.room.session_id, sessions)
            sessions.add(self.room.session_id)
            self.assertTrue(self.room.return_to_club(0, self.room.generation, confirmed=True))
            self.assertEqual(self.room.view(9)['type'], 'club_lobby')
        self.assertEqual(self.room.generation, 8)

    def test_stale_action_rejected_even_when_revision_repeats(self):
        self.room.join(1, 'Guest')
        self.room.select_game(0, 'holdem', 0)
        old = self.room.view(1)
        self.room.return_to_club(0, old['generation'], confirmed=True)
        self.room.select_game(0, 'roulette', self.room.generation)
        new = self.room.view(1)
        self.assertEqual(old['revision'], new['revision'])
        self.assertFalse(self.room.act(1, 'bet', 20, old['revision'], old['generation']))
        self.assertFalse(self.room.act(1, 'bet', 20, -1, new['generation']))
        self.assertTrue(self.room.act(1, 'bet', 20, new['revision'], new['generation']))
        self.assertEqual(len(self.created[-1].actions), 1)

    def test_only_host_can_select_and_confirm_return(self):
        self.room.join(1, 'Guest')
        self.assertFalse(self.room.select_game(1, 'holdem', 0))
        self.assertFalse(self.room.select_game(False, 'holdem', 0))
        self.assertFalse(self.room.select_game(0, 'dmh', 0))
        self.assertTrue(self.room.select_game(0, 'holdem', 0))
        self.assertFalse(self.room.select_game(0, 'roulette', 1))
        self.assertFalse(self.room.return_to_club(1, 1, confirmed=True))
        self.assertFalse(self.room.return_to_club(0, 0, confirmed=True))
        self.assertFalse(self.room.return_to_club(0, 1))
        self.assertTrue(self.room.return_to_club(0, 1, confirmed=True))

    def test_capacity_and_available_games(self):
        for i in range(1, 6):
            self.assertTrue(self.room.join(i, str(i)))
        self.assertFalse(self.room.join(6, 'Extra'))
        self.assertEqual(self.room.view(0)['available_modes'], ['holdem'])
        self.assertFalse(self.room.select_game(0, 'score_four', 0))
        self.room.leave(5)
        self.room.leave(4)
        self.assertTrue(self.room.select_game(0, 'score_four', 0))
        self.assertFalse(self.room.join(6, 'Extra'))

    def test_membership_updates_and_host_close(self):
        self.room.select_game(0, 'holdem', 0)
        self.assertTrue(self.room.join(3, 'Guest'))
        self.assertTrue(self.room.join(3, 'Duplicate'))
        self.assertEqual(self.created[-1].connections[3], 'Guest')
        self.room.update(100)
        self.assertEqual(self.created[-1].times, [100])
        self.assertTrue(self.room.leave(3))
        self.assertFalse(self.room.act(3, 'start', 0, 2, 1))
        self.assertTrue(self.room.leave(0))
        self.assertTrue(self.room.closed)
        self.assertFalse(self.room.join(2, 'New'))
        self.room.update(200)
        self.assertEqual(self.created[-1].times, [100])
        with self.assertRaises(ValueError):
            self.room.view(0)

    def test_views_are_recipient_specific_and_detached(self):
        self.room.join(1, 'Guest')
        self.room.select_game(0, 'holdem', 0)
        host, guest = self.room.view(0), self.room.view(1)
        self.assertEqual(host['private'], [0])
        self.assertEqual(guest['private'], [1])
        host['private'].append(8)
        self.assertEqual(self.room.view(0)['private'], [0])
        with self.assertRaises(ValueError):
            self.room.view(2)

    def test_factory_failure_leaves_lobby_unchanged(self):
        def fail(mode, name):
            raise RuntimeError('factory failed')
        room = ClubSession('Host', fail)
        room.join(1, 'Guest')
        with self.assertRaises(RuntimeError):
            room.select_game(0, 'holdem', 0)
        self.assertEqual(room.generation, 0)
        self.assertIsNone(room.session_id)
        self.assertEqual(room.view(0)['type'], 'club_lobby')
        self.assertEqual(len(room.members), 2)

    def test_missing_or_malformed_generation_and_revision(self):
        self.room.select_game(0, 'holdem', 0)
        for bad in (None, True, '1', 1.0):
            self.assertFalse(self.room.act(0, 'start', 0, 0, bad))
        for bad in (None, False, '0', 0.0):
            self.assertFalse(self.room.act(0, 'start', 0, bad, 1))
        self.assertEqual(self.created[-1].actions, [])
