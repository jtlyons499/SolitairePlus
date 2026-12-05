import unittest
from solitaireplus.career import poker_playoffs as p


class RepeatablePlayoffsTests(unittest.TestCase):
    def test_legacy_champion(self):
        old = {'round': 9, 'last_period': 100, 'active': {'round': 9, 'period': 100}}
        progress = p.normalize_progress(old)
        self.assertEqual((progress['round'], progress['championships']), (1, 1))
        self.assertIsNone(progress['active'])
        self.assertEqual(p.normalize_progress(progress), progress)
        self.assertFalse(p.can_enter(progress, 100))
        self.assertTrue(p.can_enter(progress, 101))

    def test_two_seasons(self):
        progress = {}
        for season in range(2):
            for r in range(1, 9):
                period = 100 + season * 8 + r
                active = p.begin_attempt(progress, period)
                chips = p.round_stakes(r)[0]
                progress, result = p.finish_attempt(active, period, 1, chips * 5, [0]*4)
                self.assertEqual(result['season'], season + 1)
                self.assertEqual(result['champion'], r == 8)
                self.assertFalse(p.can_enter(progress, period))
            self.assertEqual(progress['round'], 1)
            self.assertEqual(progress['championships'], season + 1)
            self.assertEqual(progress['retry_history'], {})
        self.assertEqual(progress['championship_periods'], [108, 116])

    def test_new_roster_stable(self):
        ids = [i for row in p.ROUND_ROSTERS for i in row]
        pool = [{'id': i, 'skill_tier': 'mid'} for i in ids + [f'new_{i}' for i in range(40)]]
        progress = p.normalize_progress({'round': 9})
        roster = p.season_roster(progress, pool, pool)
        self.assertEqual(len({i for row in roster for i in row}), 32)
        self.assertFalse(set(ids) & {i for row in roster for i in row})
        self.assertEqual(roster, p.season_roster(progress, list(reversed(pool)), pool))
        progress['season_roster'] = roster
        self.assertEqual(p.season_roster(progress, [], pool), roster)
        self.assertEqual([n['id'] for n in p.round_opponents(1, pool, pool, progress)], roster[0])

    def test_schedule_next_season(self):
        progress = {'round': 9, 'last_period': p.event_period(2026, 1)}
        schedule = [{'day_number': 20, 'event_id': 'press_interview_01'}]
        p.schedule_playoffs(schedule, 2026, 3, 1, progress)
        self.assertEqual(schedule[0]['event_id'], 'poker_playoffs')
