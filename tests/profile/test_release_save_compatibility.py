"""Release 0.0.9 compatibility checks; synthetic saves only."""
import copy
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from solitaireplus.profile import saves, achievements
from solitaireplus.career import poker_playoffs
from solitaireplus.games.silver_spring_rpg import paths, preferences, launcher


class ReleaseSaveTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        for override in (patch.object(saves, 'SAVE_FOLDER', str(self.root / 'profiles')),
                         patch.dict(os.environ, {'LOCALAPPDATA': str(self.root / 'appdata'),
                                                 'SOLITAIRE_RPG_SAVE_SCOPE': 'shared'})):
            override.start()
            self.addCleanup(override.stop)
        (self.root / 'profiles').mkdir()

    def legacy(self, slot=1):
        data = saves.make_default_profile()
        data['profile_version'] = 10
        data['identity']['name'] = 'Compatibility Player'
        data['progression'].update(level=20, xp=125, solitaire_points=200)
        data['career'].update(unlocked=True, cash=84321, fans=12000, career_day=201,
                              rounds_won=50, challenges_won=9, total_moves=5000,
                              poker_playoffs={'round':9, 'last_period':100})
        data['career']['ratings']['poker'] = 1400.0
        data['career']['arcade']['trophies'] = ['compatibility_cup']
        data['cosmetics']['unlocked_menu_backgrounds'].append('bg_score_four_10')
        data['cosmetics']['selected_menu_background'] = 'bg_score_four_10'
        data['achievements']['unlocked'] = ['first_score_four_win']
        data['achievements']['stats'] = {'score_four_best_ms_standard_unassisted': 42000,
                                         'score_four_best_ms_standard_assisted': 31000}
        data['settings']['score_four_layout'] = 'wide'
        path = Path(saves.get_profile_path(slot))
        path.write_text(json.dumps(data), encoding='utf-8')
        return data, path

    def test_profile_load_and_roundtrip(self):
        old, path = self.legacy()
        original = path.read_bytes()
        loaded = saves.load_profile(1)
        self.assertEqual(path.read_bytes(), original, 'Loading must not rewrite the original')
        for section in ('identity','progression','cosmetics','achievements','settings'):
            self.assertEqual(loaded[section], old[section], section)
        for key in ('cash','fans','career_day','rounds_won','challenges_won','total_moves'):
            self.assertEqual(loaded['career'][key], old['career'][key], key)
        self.assertEqual(loaded['career']['ratings']['poker'], 1400.0)
        self.assertEqual(loaded['career']['arcade']['trophies'], ['compatibility_cup'])
        expected = copy.deepcopy(loaded)
        self.assertTrue(saves.save_profile(loaded, 1))
        self.assertEqual(saves.load_profile(1), expected)
        self.assertEqual(Path(saves.backup_path(1)).read_bytes(), original)

    def test_playoff_migration_and_persistence(self):
        self.legacy()
        data = saves.load_profile(1)
        progress = poker_playoffs.normalize_progress(data['career']['poker_playoffs'])
        self.assertEqual((progress['round'], progress['championships']), (1,1))
        self.assertFalse(poker_playoffs.can_enter(progress, 100))
        self.assertTrue(poker_playoffs.can_enter(progress, 101))
        data['career']['poker_playoffs'] = progress
        self.assertTrue(saves.save_profile(data, 1))
        self.assertEqual(poker_playoffs.normalize_progress(saves.load_profile(1)['career']['poker_playoffs']), progress)

    def test_score_four_records_are_independent(self):
        self.legacy()
        data = saves.load_profile(1)
        stats = data['achievements']
        for target in (12,36,48,100):
            key = f'target_{target}'
            self.assertIsNone(achievements.score_four_best_ms(stats, key))
            self.assertTrue(achievements.record_score_four_time(stats, key, target))
            self.assertTrue(achievements.record_score_four_time(stats, key, target/2, True))
        self.assertTrue(saves.save_profile(data, 1))
        stats = saves.load_profile(1)['achievements']
        self.assertEqual(achievements.score_four_best_ms(stats,'standard'),42000)
        self.assertEqual(achievements.score_four_best_ms(stats,'standard',True),31000)
        for target in (12,36,48,100):
            self.assertEqual(achievements.score_four_best_ms(stats,f'target_{target}'),target*1000)
            self.assertEqual(achievements.score_four_best_ms(stats,f'target_{target}',True),target*500)

    def test_empty_and_damaged_slot_isolation(self):
        _, path = self.legacy()
        self.assertIsNone(saves.load_profile(2))
        second = saves.make_default_profile()
        second['career']['cash'] = 777
        self.assertTrue(saves.save_profile(second, 2))
        path.write_text('invalid json', encoding='utf-8')
        with self.assertRaises(saves.ProfileDamaged):
            saves.load_profile(1)
        self.assertEqual(saves.load_profile(2)['career']['cash'],777)

    def test_rpg_slots_and_preferences(self):
        directories = []
        for slot in range(1,6):
            with patch.dict(os.environ, {'SOLITAIRE_RPG_SAVE_SCOPE':launcher.profile_scope(slot)}):
                folder = paths.save_directory()
                self.assertTrue(folder.is_relative_to(self.root))
                folder.mkdir(parents=True)
                (folder/'test_character.json').write_text(json.dumps({'slot':slot}), encoding='utf-8')
                preferences.save(folder.parent/'preferences.json', {'music':slot*10})
                directories.append(folder)
        self.assertEqual(len(set(directories)),5)
        for slot, folder in enumerate(directories,1):
            self.assertEqual(json.loads((folder/'test_character.json').read_text())['slot'],slot)
            self.assertEqual(preferences.load(folder.parent/'preferences.json')['music'],slot*10)

    def test_guest_paths_and_child_environment(self):
        with tempfile.TemporaryDirectory(dir=self.root) as guest:
            with patch.dict(os.environ, {'SOLITAIRE_RPG_SAVE_SCOPE':launcher.profile_scope(1, True),
                                        'SOLITAIRE_RPG_GUEST_DIR':guest}):
                folder = paths.save_directory()
                self.assertEqual(folder, Path(guest)/'saves')
                folder.mkdir()
                (folder/'guest.json').write_text('{}')
            with patch.object(launcher.subprocess, 'Popen') as popen:
                launcher.launch('guest',guest)
                self.assertEqual(popen.call_args.kwargs['env']['SOLITAIRE_RPG_GUEST_DIR'],guest)
                launcher.launch('profile_1')
                env = popen.call_args.kwargs['env']
                self.assertEqual(env['SOLITAIRE_RPG_SAVE_SCOPE'],'profile_1')
                self.assertNotIn('SOLITAIRE_RPG_GUEST_DIR',env)
        self.assertFalse(folder.exists())
        with patch.dict(os.environ, {'SOLITAIRE_RPG_SAVE_SCOPE':'../bad'}):
            with self.assertRaises(ValueError):
                paths.save_directory()


if __name__ == '__main__':
    unittest.main()
