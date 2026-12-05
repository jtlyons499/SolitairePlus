import unittest
from solitaireplus.career import poker_playoffs as p


class PokerPlayoffsTests(unittest.TestCase):
    def test_periods(self):
        self.assertEqual(p.event_period(2026, 1), p.event_period(2026, 2))
        self.assertEqual(p.event_period(2026, 12) + 1, p.event_period(2027, 1))

    def test_entry_once(self):
        a = p.begin_attempt({}, 100)
        self.assertIsNone(p.begin_attempt(a, 100))
        self.assertIsNone(p.begin_attempt(a, 99))
        self.assertEqual(p.begin_attempt(a, 101)["round"], 1)

    def test_minimum(self):
        self.assertEqual(p.evaluate_attempt(14, 30000, [20000], voluntary=True)["outcome"], "dnf")
        self.assertEqual(p.evaluate_attempt(15, 30000, [20000], voluntary=True)["outcome"], "advanced")
        self.assertIsNone(p.evaluate_attempt(15, 30000, [20000]))

    def test_limit_and_tie(self):
        self.assertEqual(p.evaluate_attempt(50, (25000) * (p.round_stakes(8)[0] // 25000), [x * (p.round_stakes(8)[0] // 25000) for x in [25000]], round_number=8)["outcome"], "failed")
        self.assertEqual(p.evaluate_attempt(25, 30000, [20000])["outcome"], "advanced")
        self.assertEqual(p.evaluate_attempt(25, 20000, [30000])["profit"], 0)

    def test_sweep_and_bust(self):
        self.assertEqual(p.evaluate_attempt(2, 75000, [0, 0])["outcome"], "advanced")
        self.assertEqual(p.evaluate_attempt(2, (0) * (p.round_stakes(8)[0] // 25000), [x * (p.round_stakes(8)[0] // 25000) for x in [50000]], round_number=8)["outcome"], "busted")

    def test_finish_once_and_retry(self):
        a = p.begin_attempt({}, 100)
        b, r = p.finish_attempt(a, 100, 25, 30000, [20000], voluntary=True)
        self.assertEqual((b["round"], r["profit"]), (2, 5000))
        self.assertIsNone(p.finish_attempt(b, 100, 25, 30000, [20000], voluntary=True))
        c = p.begin_attempt(b, 101)
        d, r = p.finish_attempt(c, 101, 25, 20000, [30000, 25000, 25000])
        self.assertEqual(d["round"], 2)

    def test_champion(self):
        a = p.begin_attempt({"round": 8}, 100)
        b, r = p.finish_attempt(a, 100, 50, (30000) * (p.round_stakes(8)[0] // 25000), [x * (p.round_stakes(8)[0] // 25000) for x in [20000]])
        self.assertTrue(r["champion"])
        self.assertTrue(p.can_enter(b, 101))

    def test_bad_data(self):
        self.assertEqual(p.normalize_progress({"round": True, "last_period": "bad"}), p.normalize_progress())
        with self.assertRaises(ValueError):
            p.evaluate_attempt(25, 30000, [25000], voluntary=True)
        with self.assertRaises(ValueError):
            p.evaluate_attempt(101, 30000, [20000])


class PlayoffsIntegrationRulesTests(unittest.TestCase):
    def test_schedule_once(self):
        schedule = [{"day_number": 30, "event_id": "press_interview_01"}]
        p.schedule_playoffs(schedule, 2026, 2, 1, {})
        self.assertEqual(schedule[0]["event_id"], "press_interview_01")
        p.schedule_playoffs(schedule, 2026, 3, 1, {})
        self.assertEqual(schedule[0]["event_id"], "poker_playoffs")
        p.schedule_playoffs(schedule, 2026, 3, 1, {})
        self.assertEqual(len(schedule), 1)

    def test_no_past_event(self):
        schedule = [{"day_number": 20, "event_id": "press_interview_01"}]
        p.schedule_playoffs(schedule, 2026, 3, 21, {})
        self.assertEqual(schedule[0]["event_id"], "press_interview_01")

    def test_snapshots(self):
        from types import SimpleNamespace
        game = SimpleNamespace(npcs=[{}, {}], rating_seen_hands=set(), rating_final_stacks=None)
        self.assertEqual(p.settled_stacks(game), (0, 25000, [25000, 25000]))
        game.rating_seen_hands = {1, 2}
        game.rating_final_stacks = [35000, 15000, 25000]
        self.assertEqual(p.settled_stacks(game), (2, 35000, [15000, 25000]))


class PlayoffsIntroTests(unittest.TestCase):
    def test_preview_does_not_consume(self):
        progress = p.normalize_progress({"round": 3})
        before = dict(progress)
        self.assertEqual(p.intro_details(progress, 2026, 1),
                         {"round": 3, "champion": False, "available": True, "season": 1, "championships": 0})
        self.assertEqual(progress, before)

    def test_consumed_and_champion(self):
        progress = p.begin_attempt({}, p.event_period(2026, 1))
        self.assertFalse(p.intro_details(progress, 2026, 1)["available"])
        self.assertFalse(p.intro_details({}, 2026, 2)["available"])
        self.assertEqual(p.intro_details({"round": 9}, 2026, 3)["season"], 2)
        self.assertTrue(p.intro_details({"round": 9}, 2026, 3)["available"])


class RevisedQualificationTests(unittest.TestCase):
    def test_cutoffs(self):
        self.assertEqual([p.qualifying_places(r) for r in range(1,9)], [3,3,2,2,2,2,1,1])

    def test_third_and_second(self):
        for r, expected in [(1,'advanced'),(3,'failed'),(7,'failed')]:
            self.assertEqual(p.evaluate_attempt(p.hand_limits(r)[0],(25000) * (p.round_stakes(r)[0] // 25000),[x * (p.round_stakes(r)[0] // 25000) for x in [40000,30000,20000,10000]],voluntary=True,round_number=r)['outcome'],expected)
        for r, expected in [(3,'advanced'),(7,'failed')]:
            self.assertEqual(p.evaluate_attempt(p.hand_limits(r)[1],(35000) * (p.round_stakes(r)[0] // 25000),[x * (p.round_stakes(r)[0] // 25000) for x in [40000,25000,15000,10000]],round_number=r)['outcome'],expected)

    def test_boundary_ties(self):
        self.assertEqual(p.evaluate_attempt(20,25000,[40000,30000,25000,5000],voluntary=True,round_number=1)['outcome'],'failed')
        self.assertEqual(p.evaluate_attempt(20,35000,[35000,25000,20000,10000],voluntary=True,round_number=1)['outcome'],'advanced')

    def test_twenty_and_progression(self):
        a=p.begin_attempt({'round':3},100)
        stacks=[40000,25000,15000,10000]
        self.assertEqual(p.evaluate_attempt(19,(35000) * (p.round_stakes(3)[0] // 25000),[x * (p.round_stakes(3)[0] // 25000) for x in stacks],voluntary=True,round_number=3)['outcome'],'dnf')
        b,r=p.finish_attempt(a,100,20,(35000) * (p.round_stakes(3)[0] // 25000),[x * (p.round_stakes(3)[0] // 25000) for x in stacks],voluntary=True)
        self.assertEqual((b['round'],r['outcome']), (4,'advanced'))


class PermanentRosterTests(unittest.TestCase):
    def test_unique_fields(self):
        ids = [i for row in p.ROUND_ROSTERS for i in row]
        self.assertEqual(len(ids), 32)
        self.assertEqual(len(set(ids)), 32)
        self.assertEqual(p.ROUND_ROSTERS[-1][-1], 'hugh_minx')
        original = [{'id': i} for i in ids]
        live = [{'id': ids[0], 'name': 'live'}]
        self.assertEqual(p.round_opponents(1, live, original)[0]['name'], 'live')
        self.assertEqual(p.round_opponents(1, live, original)[1]['id'], ids[1])

    def test_early_elimination(self):
        for r, expected in [(1,'advanced'), (3,'busted'), (8,'busted')]:
            result = p.evaluate_attempt(5,(0) * (p.round_stakes(r)[0] // 25000),[x * (p.round_stakes(r)[0] // 25000) for x in [65000,60000,0,0]],round_number=r)
            self.assertEqual((result['outcome'],result['rank'],result['profit']), (expected,3,0))
        self.assertEqual(p.evaluate_attempt(5,(0) * (p.round_stakes(6)[0] // 25000),[x * (p.round_stakes(6)[0] // 25000) for x in [125000,0,0,0]],round_number=6)['outcome'],'advanced')

    def test_simultaneous_bust(self):
        end = [75000,50000,0,0]
        self.assertEqual(p.elimination_rank(end,[10000,50000,50000,15000,0]),4)
        self.assertEqual(p.elimination_rank(end,[15000,50000,50000,10000,0]),3)
        self.assertEqual(p.elimination_rank(end,[10000,50000,55000,10000,0]),4)
        self.assertEqual(p.evaluate_attempt(5,0,end,round_number=1,bust_rank=4)['outcome'],'busted')

    def test_progression_on_bust(self):
        a = p.begin_attempt({},100)
        b,r = p.finish_attempt(a,100,5,0,[65000,60000,0,0],bust_rank=3)
        self.assertEqual((b['round'],r['outcome'],r['profit']), (2,'advanced',0))
        self.assertIsNone(p.finish_attempt(b,100,5,0,[65000,60000,0,0],bust_rank=3))


class BroadcastTrackerTests(unittest.TestCase):
    def make_game(self, stacks, hands, round_number=1):
        from types import SimpleNamespace
        return SimpleNamespace(npcs=[{"name": str(i)} for i in range(4)],
            rating_seen_hands=set(range(hands)), rating_final_stacks=stacks,
            playoff_round=round_number, playoff_pre_hand_stacks=None)

    def test_tracker_cutoff(self):
        from solitaireplus.games.poker import ui_assets
        game = self.make_game([25000, 40000, 30000, 20000, 10000], 20)
        cutoff, hands, rows, status = ui_assets.playoff_tracker_snapshot(game, "Player")
        self.assertEqual((cutoff, hands, status), (3, 20, "CASH-OUT: ADVANCE"))
        self.assertEqual(sum(r[3] for r in rows), 3)

        game = self.make_game([50000, 80000, 60000, 40000, 20000], 20)
        game.playoff_round = 3
        self.assertEqual(ui_assets.playoff_tracker_snapshot(game, "Player")[3], "OUTSIDE QUALIFYING PLACES")

    def test_tracker_early_and_ties(self):
        from solitaireplus.games.poker import ui_assets
        game=self.make_game([25000]*5,0)
        self.assertEqual(ui_assets.playoff_tracker_snapshot(game,"Player")[3],"CASH-OUT LOCKED UNTIL 15")
        self.assertFalse(any(r[3] for r in ui_assets.playoff_tracker_snapshot(game,"Player")[2]))

    def test_tracker_bust_qualification(self):
        from solitaireplus.games.poker import ui_assets
        game=self.make_game([0,65000,60000,0,0],5)
        self.assertEqual(ui_assets.playoff_tracker_snapshot(game,"Player")[3],"QUALIFIED")


class RoundPacingTests(unittest.TestCase):
    def test_each_boundary(self):
        for r in range(1,9):
            lo, hi = p.hand_limits(r)
            self.assertEqual((lo,hi), (15,25) if r<=2 else (20,35) if r<=6 else (35, 50))
            rivals=[30000,20000,15000,10000]
            self.assertEqual(p.evaluate_attempt(lo-1,(50000) * (p.round_stakes(r)[0] // 25000),[x * (p.round_stakes(r)[0] // 25000) for x in rivals],voluntary=True,round_number=r)['outcome'],'dnf')
            self.assertEqual(p.evaluate_attempt(lo,(50000) * (p.round_stakes(r)[0] // 25000),[x * (p.round_stakes(r)[0] // 25000) for x in rivals],voluntary=True,round_number=r)['outcome'],'advanced')
            self.assertIsNone(p.evaluate_attempt(hi-1,(50000) * (p.round_stakes(r)[0] // 25000),[x * (p.round_stakes(r)[0] // 25000) for x in rivals],round_number=r))
            self.assertEqual(p.evaluate_attempt(hi,(50000) * (p.round_stakes(r)[0] // 25000),[x * (p.round_stakes(r)[0] // 25000) for x in rivals],round_number=r)['outcome'],'advanced')
            with self.assertRaises(ValueError):
                p.evaluate_attempt(hi+1,(50000) * (p.round_stakes(r)[0] // 25000),[x * (p.round_stakes(r)[0] // 25000) for x in rivals],round_number=r)

    def test_early_bust_still_qualifies(self):
        self.assertEqual(p.evaluate_attempt(3,0,[65000,60000,0,0],round_number=1)['outcome'],'advanced')
        self.assertEqual(p.evaluate_attempt(3,(0) * (p.round_stakes(3)[0] // 25000),[x * (p.round_stakes(3)[0] // 25000) for x in [65000,60000,0,0]],round_number=3)['outcome'],'busted')
