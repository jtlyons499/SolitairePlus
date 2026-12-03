import unittest
from solitaireplus.career import dmh_schedule


class DMHScheduleTests(unittest.TestCase):
    def test_one_replacement(self):
        entries = [dict(day_number=i, activity_type="challenge", challenge_id="draw_3", completed=False)
                   for i in (5, 8, 13, 20, 23, 28)]
        self.assertTrue(dmh_schedule.schedule_dmh(entries, "challenge"))
        self.assertFalse(dmh_schedule.schedule_dmh(entries, "challenge"))
        self.assertEqual(sum(e["challenge_id"] == "dead_mans_hand" for e in entries), 1)
        self.assertEqual(entries[-1]["title"], "Dead Man's Hand")

    def test_history_preserved(self):
        entries = [dict(day_number=5, activity_type="challenge", completed=False),
                   dict(day_number=13, activity_type="challenge", completed=True),
                   dict(day_number=20, activity_type="work", completed=False)]
        self.assertFalse(dmh_schedule.schedule_dmh(entries, "challenge", 10))
        self.assertNotIn("challenge_id", entries[0])

    def test_existing_past_dmh_not_replaced(self):
        entries = [dict(day_number=5, activity_type="challenge", challenge_id="dead_mans_hand"),
                   dict(day_number=20, activity_type="challenge", challenge_id="draw_3")]
        self.assertFalse(dmh_schedule.schedule_dmh(entries, "challenge", 10))
        self.assertEqual(entries[1]["challenge_id"], "draw_3")
