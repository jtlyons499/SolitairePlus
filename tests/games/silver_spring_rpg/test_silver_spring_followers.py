import unittest
from solitaireplus.games.silver_spring_rpg.follower_tactics import PartyTactics, normalize_health, refresh_effect

class FollowerTests(unittest.TestCase):
    def test_legacy_and_ko(self):
        a={'lvl':5,'hp':0}; normalize_health(a)
        self.assertEqual(a['hp'],0); self.assertTrue(a['ko']); self.assertEqual(a['max_hp'],25)
        b={'lvl':1}; normalize_health(b); self.assertEqual(b['hp'],13)
        b['hp']=99; normalize_health(b); self.assertEqual(b['hp'],13)
    def test_aid_once_and_guard(self):
        t=PartyTactics(); a={'id':'sennessar','hp':4,'max_hp':20}; p={'hp':4,'max_hp':20}
        self.assertEqual(t.choose(a,p,10,True),'aid')
        self.assertEqual(t.choose(a,p,10,True),'guard'); self.assertEqual(t.mitigate(a,7),3)
        t.guarding.clear(); self.assertEqual(t.mitigate(a,7),7)
        self.assertEqual(t.choose(a,p,0,False),'skip')
        a['ko']=True; self.assertEqual(t.choose(a,p,10,False),'skip')
    def test_effect_refresh(self):
        e=[]; a={'source':'Sand','to_user':False,'mods':{'enemy_dex_mod':-3},'remaining':2}
        refresh_effect(e,a.copy()); refresh_effect(e,dict(a,remaining=1))
        self.assertEqual(len(e),1); self.assertEqual(e[0]['remaining'],2)
        refresh_effect(e,dict(a,to_user=True)); refresh_effect(e,dict(a,source='Other'))
        self.assertEqual(len(e),3)
