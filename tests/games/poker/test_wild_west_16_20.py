"""Release audio routes and actual duel firing, with no persistent test data."""
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch, Mock, call

try:
    import pygame
except ImportError:
    pygame = None

@unittest.skipIf(pygame is None, 'pygame unavailable')
class RocketAudioTests(unittest.TestCase):
    def setUp(self):
        pygame.init()
        from solitaireplus.games.poker import wild_west_screen
        self.screen=wild_west_screen

    def test_primary_sound_once_revolver_and_legacy_fallback(self):
        s=self.screen
        for action in ('shot','kill'):
            with patch.object(s,'_optional_west_sound',return_value=True) as play:
                self.assertTrue(s._player_weapon_sound(action,True))
                play.assert_called_once_with(f'rocket_{action}.wav')
                play.reset_mock()
                self.assertTrue(s._player_weapon_sound(action,False))
                play.assert_called_once_with(f'revolver_{action}.wav')
            with patch.object(s,'_optional_west_sound',side_effect=[False,True]) as play:
                self.assertTrue(s._player_weapon_sound(action,True))
                self.assertEqual(play.call_args_list,[call(f'rocket_{action}.wav'),call(f'rocket_launcher_{action}.wav')])
            with patch.object(s,'_optional_west_sound',side_effect=[False,False,True]) as play:
                self.assertTrue(s._player_weapon_sound(action,True))
                self.assertEqual(play.call_args_list,[call(f'rocket_{action}.wav'),call(f'rocket_launcher_{action}.wav'),call(f'revolver_{action}.wav')])

    def test_optional_sound_uses_global_volume_and_missing_is_safe(self):
        s=self.screen
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'test.wav'
            path.touch()
            sound=Mock()
            with patch.object(s.paths,'asset',return_value=path), patch.object(pygame.mixer,'get_init',return_value=True), patch.object(pygame.mixer,'Sound',return_value=sound), patch.object(s,'sounds',SimpleNamespace(audio=SimpleNamespace(sfx_volume=0.0))):
                self.assertTrue(s._optional_west_sound('test.wav'))
                sound.set_volume.assert_called_once_with(0.0)
                sound.play.assert_called_once_with()
            with patch.object(s.paths,'asset',return_value=path), patch.object(pygame.mixer,'get_init',return_value=True), patch.object(pygame.mixer,'Sound',side_effect=pygame.error('bad wav')):
                self.assertFalse(s._optional_west_sound('test.wav'))
            path.unlink()
            with patch.object(s.paths,'asset',return_value=path):
                self.assertFalse(s._optional_west_sound('test.wav'))

    def test_shipped_rocket_wavs_decode(self):
        from solitaireplus.app import paths
        for filename in ('rocket_shot.wav','rocket_kill.wav'):
            path=paths.asset('wild_west','sfx',filename)
            self.assertTrue(path.is_file(),str(path))
            self.assertGreater(pygame.mixer.Sound(str(path)).get_length(),0)

    def test_actual_level10_shot_and_elimination_dispatch_once(self):
        from test_wild_west_16_16 import fixture
        from test_wild_west_16_19 import duel
        from solitaireplus.games.poker.wild_west_progression import ProgressionStore,RunProgression
        s=self.screen
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'xp.json'; p.write_text('{"xp":1000}')
            t,rep,_=fixture(); progression=RunProgression(ProgressionStore(p)); progression.begin()
            run=s.SaloonRun(t,progression=progression,reputation=rep,started=True)
            run.duel=duel(rocket_launcher=True,expanded_window=True)
            with patch.object(s._runtime,'run',run), patch.object(s,'_sound'), patch.object(s,'_announce'), patch.object(s,'_log'), patch.object(s,'_optional_west_sound',return_value=True) as audio, patch.object(pygame.time,'get_ticks',return_value=100), patch.object(run.duel,'crosshair_x',return_value=683):
                s._fire_duel()
                s._fire_duel()
            self.assertEqual(audio.call_args_list,[call('rocket_shot.wav'),call('rocket_kill.wav')])
            self.assertEqual(progression.store.read()['xp'],1025)
