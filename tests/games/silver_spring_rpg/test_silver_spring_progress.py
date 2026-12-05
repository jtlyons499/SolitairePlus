import unittest
import tempfile, json
from pathlib import Path
from unittest.mock import patch
from solitaireplus.games.silver_spring_rpg import main as game, campaign_progress as cp

class ProgressTests(unittest.TestCase):
    def setUp(self):
        self.g = game.ENCOUNTER_GAUNTLETS
        self.s = {"flags":{"liberated_RDC":True,"liberated_CVS":True,"liberated_DBB":True,"all_liberated":True,"lot_key":True,"birdie_drone_ready":True,"philly_hacker_ready":True},"gauntlet":{"progress":{},"cleared":set()}}
        self.p = {"lvl":15,"inventory":[]}
    def test_flags_do_not_bypass(self):
        self.assertFalse(game._all_liberated(self.s))
        self.assertFalse(game._impound_requirements_met(self.p,self.s))
        self.s["gauntlet"]["progress"] = {c:len(self.g[c]) for c in cp.REQUIRED}
        self.assertTrue(game._impound_requirements_met(self.p,self.s))
        self.p["lvl"]=14
        self.assertFalse(game._impound_requirements_met(self.p,self.s))
    def test_journal_materials(self):
        self.s["flags"]["birdie_drone_ready"]=False
        self.p["inventory"]=[{"name":"Circuit Boards","qty":3,"type":"junk"},{"name":"Circuit Boards","qty":2,"type":"junk"}]
        lines=cp.journal_lines(self.p,self.s,self.g,game.WORLD)
        self.assertIn("  Circuit Boards: 5/5",lines)
        self.assertIn("  Propane Tank: 0/5",lines)
        self.assertFalse(any("Computer Parts:" in l for l in lines))
    def test_material_hints(self):
        self.s["flags"]["inspect_claimed"]={"MCP:vr_store"}
        hints=list(cp.material_sources(self.s,game.WORLD))
        self.assertTrue(any("Campfire Grill" in h for h in hints))
        self.assertFalse(any("VR Headset" in h for h in hints))
    def test_victory_legacy(self):
        self.s["flags"]={"game_won":True}
        self.assertTrue(game._gauntlet_is_cleared(self.s,"IMP"))
        self.assertTrue(game._impound_requirements_met(self.p,self.s))
    def test_full_state_load(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/"test.json"
            self.s["gauntlet"]={"progress":{"RDC":2},"cleared":["CVS"]}
            path.write_text(json.dumps({"player":self.p,"class_key":"1","location":"RDC","effects":[],"state":self.s}))
            restored=game.load_game(str(path),full_state=True)
            self.assertEqual(game._gauntlet_index(restored,"RDC"),2)
            self.assertTrue(game._gauntlet_is_cleared(restored,"CVS"))
            self.assertFalse(restored["_fresh_start"])
    def test_every_drop_reachable(self):
        for name,_ in game.CRAFTING_JUNK_DROP_TABLE:
            p={"inventory":[]}
            with patch.object(game.rng,"random",return_value=.1), patch.object(game.rng,"choices",return_value=[name]), patch.object(game,"print",create=True):
                game.maybe_drop_crafting_junk(p)
            self.assertEqual(p["inventory"][0]["name"],name)
    def test_poi_cannot_mark_gauntlet(self):
        s={"flags":{"inspect_claimed":{"RDC:wash_monument"}}}
        game._maybe_mark_location_liberated(s,"RDC")
        self.assertFalse(game._is_location_liberated(s,"RDC"))
