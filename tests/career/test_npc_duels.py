import unittest, json
from types import SimpleNamespace
from solitaireplus.career import inbox, correspondence as mail, duels
class DuelTests(unittest.TestCase):
    def setup_duel(self):
        s=SimpleNamespace(current_game_mode='career',free_play_snapshot=None,career_cash=2000,career_year=2026,career_month=1,career_day=1,career_inbox=[],career_mail_state=None)
        s.career_mail_state=mail.normalize(None,s)
        n={'id':'a','name':'Rival'}
        self.assertTrue(duels.invite(s,n,'duel:a'))
        return s,n,s.career_inbox[0]
    def test_win_once(self):
        s,n,m=self.setup_duel(); self.assertTrue(duels.accept(s,m)); self.assertEqual(s.career_cash,2000-m['wager'])
        self.assertTrue(duels.settle(s,m['id'],n,'won')); self.assertEqual(s.career_cash,2000+m['wager'])
        self.assertFalse(duels.settle(s,m['id'],n,'won')); self.assertEqual(s.career_cash,2000+m['wager'])
    def test_reload_forfeit(self):
        s,n,m=self.setup_duel(); duels.accept(s,m); s.career_inbox=inbox.normalize(json.loads(json.dumps(s.career_inbox))); duels.recover(s)
        self.assertEqual(next(row for row in s.career_inbox if row['id']==m['id'])['duel_status'],'forfeit'); self.assertEqual(s.career_cash,2000-m['wager'])
    def test_recovery_records_forfeit_once_outside_career(self):
        s,n,m=self.setup_duel(); duels.accept(s,m,n)
        s.current_game_mode=None
        duels.recover(s); duels.recover(s)
        self.assertEqual(mail.relation(s,n["id"])["losses"],1)
        self.assertEqual(sum(row["id"]==m["id"]+":result" for row in s.career_inbox),1)
        self.assertFalse(next(row for row in s.career_inbox if row["id"]==m["id"]+":result").get("replyable"))
    def test_unavailable_reason(self):
        s,n,m=self.setup_duel(); s.current_profile_slot=1
        self.assertIsNone(duels.unavailable_reason(s,m,[n]))
        self.assertEqual(duels.unavailable_reason(s,m,[]),"Opponent unavailable")
        duels.set_npc_balance(s,n["id"],0)
        self.assertEqual(duels.unavailable_reason(s,m,[n]),"Opponent lacks funds")
        self.assertEqual(m["duel_status"],"pending")
    def test_decline(self):
        s,n,m=self.setup_duel(); self.assertTrue(duels.decline(s,m)); self.assertFalse(duels.accept(s,m)); self.assertEqual(s.career_cash,2000)
    def test_insufficient(self):
        s,n,m=self.setup_duel(); s.career_cash=0; self.assertFalse(duels.accept(s,m))

    def test_expiry_roundtrip(self):
        s,n,m=self.setup_duel(); s.career_month=2; self.assertFalse(duels.expire(s))
        s.career_month=3; self.assertTrue(duels.expire(s)); self.assertFalse(duels.accept(s,m))
        self.assertEqual(inbox.normalize(s.career_inbox)[0]['duel_status'],'expired')
        self.assertEqual(s.career_cash,2000)
    def test_debug_invite(self):
        s,n,m=self.setup_duel(); self.assertFalse(duels.debug_invite(s,[n]))
        self.assertTrue(duels.debug_invite(s,[{'id':'b','name':'Other'}]))
        self.assertEqual(len(s.career_inbox),2)
    def test_personality(self):
        s,n,m=self.setup_duel(); s.career_cash=10000
        self.assertGreater(duels.wager_for(s,{'id':'b','traits':{'aggressiveness':10}}),duels.wager_for(s,{'id':'c','traits':{'aggressiveness':1}}))

    def test_wallet_win_and_loss(self):
        for result in ('won','lost','forfeit'):
            s,n,m=self.setup_duel(); balance=duels.npc_balance(s,n); w=m['wager']
            self.assertTrue(duels.accept(s,m,n)); self.assertEqual(duels.npc_balance(s,n),balance-w)
            self.assertTrue(duels.settle(s,m['id'],n,result)); self.assertEqual(duels.npc_balance(s,n),balance+(-w if result=='won' else w))
            self.assertEqual(s.career_cash+duels.npc_balance(s,n),2000+balance)
            self.assertFalse(duels.settle(s,m['id'],n,result))
    def test_wallet_recovery(self):
        s,n,m=self.setup_duel(); balance=duels.npc_balance(s,n); w=m['wager']; duels.accept(s,m,n)
        s.career_inbox=inbox.normalize(json.loads(json.dumps(s.career_inbox)))
        s.career_mail_state=mail.normalize(json.loads(json.dumps(s.career_mail_state)),s)
        duels.recover(s); duels.recover(s)
        self.assertEqual(duels.npc_balance(s,n),balance+w)
    def test_wallet_affordability(self):
        s,n,m=self.setup_duel(); duels.set_npc_balance(s,n['id'],0)
        self.assertFalse(duels.accept(s,m,n)); self.assertEqual(duels.wager_for(s,n),0)
    def test_legacy_recovery(self):
        s,n,m=self.setup_duel(); m['duel_status']='started'; balance=duels.npc_balance(s,n)
        duels.recover(s); self.assertEqual(duels.npc_balance(s,n),balance)
    def test_preference(self):
        from random import Random
        rng=Random(7); n={'id':'a','career_ratings':{'strategy':5000,'poker':100}}
        self.assertGreater(sum(duels.preferred_game(n,rng) in ('solitaire','score_four') for _ in range(100)),90)

    def test_monthly_income_is_idempotent_and_persisted(self):
        s,n,m=self.setup_duel()
        duels.set_npc_balance(s,n['id'],0)
        s.career_month=2
        self.assertTrue(duels.credit_monthly_income(s,[n,n]))
        self.assertEqual(duels.npc_balance(s,n),200)
        s.career_mail_state=mail.normalize(json.loads(json.dumps(s.career_mail_state)),s)
        self.assertFalse(duels.credit_monthly_income(s,[n]))
        self.assertEqual(duels.npc_balance(s,n),200)
        s.career_month=3
        s.free_play_snapshot={}
        self.assertFalse(duels.credit_monthly_income(s,[n]))
        s.free_play_snapshot=None
        self.assertTrue(duels.credit_monthly_income(s,[n]))
        self.assertEqual(duels.npc_balance(s,n),400)

    def test_income_ceiling_never_claws_back(self):
        s,n,m=self.setup_duel()
        duels.set_npc_balance(s,n['id'],1000200)
        duels.credit_monthly_income(s,[n])
        self.assertEqual(duels.npc_balance(s,n),1000200)
        self.assertNotIn('unseen',mail.data(s)['duel_wallets'])

    def test_signature_and_weighted_rivals(self):
        from random import Random
        s,n,m=self.setup_duel(); duels.decline(s,m)
        rivals=[{'id':str(i),'career_ratings':{'overall':1000}} for i in range(10)]
        for npc in rivals: mail.relation(s,npc['id'])['affinity']=-20
        self.assertGreater(len({duels.signature_game(npc) for npc in rivals}),1)
        self.assertEqual(duels.signature_game(rivals[0]),duels.signature_game(dict(rivals[0],name='Changed')))
        rng=Random(3)
        self.assertGreater(len({duels.choose_rival(s,rivals,rng)['id'] for _ in range(100)}),5)
        self.assertTrue(duels.invite(s,rivals[0],'duel:pending'))
        self.assertNotIn(rivals[0]['id'],{duels.choose_rival(s,rivals,rng)['id'] for _ in range(100)})

    def test_wager_preserves_wallet_reserve(self):
        s,n,m=self.setup_duel(); s.career_cash=1000000
        duels.set_npc_balance(s,n['id'],1000)
        self.assertLessEqual(duels.wager_for(s,n),250)
        duels.set_npc_balance(s,n['id'],100)
        self.assertEqual(duels.wager_for(s,n),100)
