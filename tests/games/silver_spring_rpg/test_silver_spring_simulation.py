import importlib.util
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[3]
spec = importlib.util.spec_from_file_location('ssr_sim', ROOT/'tools'/'simulate_silver_spring_combat.py')
sim = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sim)

class SimulationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.tmp.cleanup)
        with patch.dict(os.environ, {'SOLITAIRE_RPG_SAVE_SCOPE':'guest','SOLITAIRE_RPG_GUEST_DIR':cls.tmp.name}):
            from solitaireplus.games.silver_spring_rpg import main
        cls.game = main

    def test_reproducible(self):
        args=(self.game,'1',1,'Parking Meter','tactical',42)
        self.assertEqual(sim.trial(*args),sim.trial(*args))

    def test_turn_bound(self):
        r=sim.trial(self.game,'1',1,'Meter Lord','random',42,max_turns=1)
        self.assertEqual(r['outcome'],'timeout')
        self.assertEqual(r['turns'],1)

    def test_templates_not_mutated(self):
        from copy import deepcopy
        before=deepcopy(self.game.CLASSES)
        for strategy in sim.STRATEGIES:
            sim.trial(self.game,'5',5,'Parking Meter',strategy,12)
        self.assertEqual(self.game.CLASSES,before)

    def test_metrics(self):
        r=sim.trial(self.game,'3',1,'Parking Meter','aggressive',42,items=False)
        self.assertEqual(r['items_used'],0)
        self.assertEqual(sum(r['actions'].values()),r['turns'])
        self.assertGreaterEqual(r['damage_dealt'],0)
        self.assertEqual(sim.aggregate([r])['trials'],1)
