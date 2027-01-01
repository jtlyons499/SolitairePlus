import json
from pathlib import Path
import tempfile
import unittest
from solitaireplus.games.poker.wild_west_text_books import read_section, SPEECH, INTERFACE

class TextBooksTests(unittest.TestCase):
    def test_precedence_and_split(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder=Path(tmp)
            def write(name,data):
                (folder/name).write_text(json.dumps(data))
            write('saloon_events.json', {'departure':'OLD','warning_75':'OLD'})
            write(SPEECH, {'saloon_events':{'entries':{'departure':'NEW'}}})
            write(INTERFACE, {'saloon_events':{'entries':{'warning_75':'NOTICE'}}})
            self.assertEqual(read_section(folder,'saloon_events.json'),{'departure':'NEW','warning_75':'NOTICE'})
            write('npc_responses.json', {'polite':['LEGACY']})
            self.assertEqual(read_section(folder,'npc_responses.json'),{'polite':['LEGACY']})
    def test_action_labels(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder=Path(tmp)
            (folder/SPEECH).write_text(json.dumps({'player_actions':{'entries':[{'key':'tip_hat','words':'TEST','category':'polite'}]}}))
            (folder/INTERFACE).write_text(json.dumps({'player_actions':{'entries':{'tip_hat':'LABEL'}}}))
            self.assertEqual(read_section(folder,'player_actions.json')[0]['label'],'LABEL')
    def test_duplicate_keys_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder=Path(tmp)
            (folder/SPEECH).write_text('{"npc_responses":{},"npc_responses":{}}')
            with self.assertRaises(ValueError): read_section(folder,'npc_responses.json')
