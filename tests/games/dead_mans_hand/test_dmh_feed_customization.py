import unittest
import random
from solitaireplus.games.dead_mans_hand import feed_customization as f

class FeedCustomizationTests(unittest.TestCase):
    def test_legacy_and_fallback(self):
        self.assertEqual(f.choose({"pistol":"old"},"pistol",1),"old")
        self.assertEqual(f.choose({"pistol":[None],"default":"fallback"},"pistol",1),"fallback")
    def test_weights_and_determinism(self):
        data={"pistol":[{"text":"rare","weight":1},{"text":"common","weight":99}, {"text":"bad","weight":False}]}
        values=[f.choose(data,"pistol",i) for i in range(1000)]
        self.assertEqual(values,[f.choose(data,"pistol",i) for i in range(1000)])
        self.assertTrue(0 < values.count("rare") < 40)
        self.assertNotIn("bad",values)
    def test_names(self):
        data={"names":["BOT Doc","Dusty",None]}
        self.assertEqual(f.bot_name(data,["bot doc"],rng=random.Random(1)),"BOT Dusty")
        self.assertEqual(f.bot_name(data,["BOT Doc","BOT Dusty","BOT 1"]),"BOT 2")
        self.assertEqual(f.bot_name({},[],"X"*50),"BOT "+"X"*20)
    def test_settings(self):
        self.assertEqual(f.settings({"settings":{"duration_seconds":True,"max_entries":99}}),f.settings({}))
        c=f.settings({"settings":{"duration_seconds":5,"max_entries":8,"colors":{"red":"#FF0000"}}})
        self.assertEqual((c["duration_seconds"],c["max_entries"],c["colors"]["red"]),(5,8,(255,0,0)))
    def test_segments(self):
        c=f.settings({"settings":{"team_colored_names":True}})
        parts=f.segments("{victim} vs {killer} {weapon}","{victim}","B","P","red","blue",c)
        self.assertEqual("".join(t for t,_ in parts),"B vs {victim} P")
        self.assertEqual(parts[0][1],c["colors"]["blue"])
        self.assertEqual(parts[2][1],c["colors"]["red"])
        self.assertEqual(sum(len(t) for t,_ in f.segments("a"*160,"A","B","P","red","blue",c)),72)
