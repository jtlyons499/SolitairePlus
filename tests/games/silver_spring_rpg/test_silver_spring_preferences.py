import unittest
import tempfile
import json
from pathlib import Path
from solitaireplus.games.silver_spring_rpg import preferences as p

class PreferencesTests(unittest.TestCase):
    def test_defaults_and_bad_data(self):
        self.assertEqual(p.normalize(None),p.DEFAULTS)
        self.assertEqual(p.normalize({'dialogue': [], 'music': True, 'fullscreen': 1}),p.DEFAULTS)
    def test_clamp(self):
        self.assertEqual(p.normalize({'music':-10,'sfx':120})['music'],0)
        self.assertEqual(p.normalize({'music':-10,'sfx':120})['sfx'],100)
    def test_persistence(self):
        with tempfile.TemporaryDirectory() as d:
            a=Path(d)/'a'/'preferences.json'; b=Path(d)/'b'/'preferences.json'
            p.save(a,{'music':0,'dialogue':'instant','fullscreen':True})
            self.assertEqual(p.load(a)['music'],0)
            self.assertEqual(p.load(a)['dialogue'],'instant')
            self.assertEqual(p.load(b),p.DEFAULTS)
    def test_character_label(self):
        with tempfile.TemporaryDirectory() as d:
            a=Path(d)/'hero.json'; a.write_text(json.dumps({'player':{'name':'Hero','class':'Mage','lvl':3},'location':'MCP'}))
            self.assertIn('Hero | Mage Lv.3 | Plaza',p.save_label(a,{'MCP':{'name':'Plaza'}}))
            a.write_text('bad')
            self.assertIn('unreadable',p.save_label(a,{}))
