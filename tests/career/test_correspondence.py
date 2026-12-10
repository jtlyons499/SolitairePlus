import copy
import json
import unittest
from types import SimpleNamespace
from solitaireplus.career import inbox, correspondence as mail


class CorrespondenceTests(unittest.TestCase):
    def state(self):
        s=SimpleNamespace(current_game_mode="career", free_play_snapshot=None, career_year=2026, career_month=1,
            career_day=1, career_cash=1000, career_rating=1500, player_name="Test", career_prestige=0,
            career_inbox=[], career_mail_state=None)
        s.career_mail_state=mail.normalize(None,s)
        return s

    def test_legacy_and_metadata(self):
        s=self.state(); inbox.welcome(s)
        self.assertTrue(mail.send(s,"a","A","Hello","Body","npc","a",True))
        self.assertFalse(mail.send(s,"a","A","Hello","Body"))
        normalized=inbox.normalize(json.loads(json.dumps(s.career_inbox)))
        self.assertEqual(normalized,s.career_inbox)
        self.assertEqual(inbox.unread(s),2)

    def test_match_reply_and_cooldown(self):
        s=self.state(); npc={"id":"a","name":"Rival","personality_traits":{"bitterness":10}}
        self.assertTrue(mail.match(s,npc,"solitaire",1))
        self.assertTrue(s.career_inbox[0]["subject"].strip())
        message=s.career_inbox[0]["id"]
        old=mail.relation(s,"a")["affinity"]
        self.assertTrue(mail.reply(s,message,"taunt"))
        self.assertEqual(mail.relation(s,"a")["affinity"],old-12)
        self.assertFalse(mail.reply(s,message,"friendly"))
        self.assertFalse(mail.match(s,npc,"solitaire",1))
        self.assertEqual(mail.relation(s,"a")["played"],2)
        self.assertEqual(inbox.normalize(s.career_inbox)[0]["reply"],"taunt")
        s.career_day+=4
        self.assertTrue(mail.match(s,npc,"solitaire",1))

    def test_monthly_reports_and_deduplication(self):
        s=self.state(); rows=[{"id":"a","name":"A","rating":1600},{"id":"b","name":"B","rating":1400}]
        mail.set_baseline(s,rows)
        s.career_cash+=500; mail.observe_cash(s,"Side jobs")
        s.career_cash-=200; mail.observe_cash(s,"Residence purchases")
        s.career_cash+=50; s.career_rating=1700; s.career_month=2
        self.assertTrue(mail.monthly(s,rows,2026,1))
        m=next(m for m in s.career_inbox if m["kind"]=="finance")
        self.assertIn("Net change: +$350",m["body"])
        self.assertIn("Side jobs: +$500",m["body"])
        self.assertIn("Residence purchases: -$200",m["body"])
        self.assertIn("Other / unclassified: +$50",m["body"])
        report=next(m for m in s.career_inbox if m["kind"]=="leaderboard")
        self.assertIn("↑1 | +200 rating",report["body"])
        self.assertFalse(mail.monthly(s,rows,2026,1))
        self.assertEqual(s.career_mail_state["cash_open"],1350)
        self.assertEqual(s.career_mail_state["cash_sources"],{})

    def test_save_reload_and_slot_isolation(self):
        s=self.state(); mail.match(s,{"id":"a","name":"A"},"score_four",1)
        mail.reply(s,s.career_inbox[0]["id"],"friendly")
        s.career_cash=1300; mail.observe_cash(s,"Side jobs")
        new=self.state(); new.career_cash=s.career_cash
        new.career_mail_state=mail.normalize(json.loads(json.dumps(s.career_mail_state)),new)
        new.career_inbox=inbox.normalize(json.loads(json.dumps(s.career_inbox)))
        self.assertEqual(new.career_mail_state,s.career_mail_state)
        self.assertEqual(new.career_inbox,s.career_inbox)
        self.assertEqual(self.state().career_mail_state["relations"],{})

    def test_free_play_isolation(self):
        s=self.state(); original=copy.deepcopy(s.career_mail_state); s.current_game_mode="free"; s.free_play_snapshot={}; s.career_cash=9000
        self.assertFalse(mail.match(s,{"id":"a"},"score_four",1)); mail.observe_cash(s,"Blackjack")
        self.assertFalse(mail.news_reaction(s,"Test wins","Test wins","competition"))
        self.assertEqual(s.career_inbox,[]); self.assertEqual(s.career_mail_state,original)

    def test_year_rollover(self):
        s=self.state(); s.career_month=12; s.career_mail_state=mail.normalize(None,s)
        mail.set_baseline(s,[]); s.career_year=2027; s.career_month=1
        self.assertTrue(mail.monthly(s,[],2026,12))
        self.assertEqual(s.career_mail_state["period"],"2027-01")
        self.assertTrue(any(m["id"]=="bank:2026-12" for m in s.career_inbox))

    def test_news_deduplication(self):
        s=self.state()
        self.assertTrue(mail.news_reaction(s,"Test reaches 2000","A milestone","ratings"))
        self.assertFalse(mail.news_reaction(s,"Test reaches 2000","A milestone","ratings"))
        self.assertFalse(mail.news_reaction(s,"Another NPC wins","An unrelated result","competition"))


if __name__ == "__main__": unittest.main()
