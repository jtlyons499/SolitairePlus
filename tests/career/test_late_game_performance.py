"""Regression coverage for late-career history and compact profile saves."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from solitaireplus.career.calendar import completed_days_for_month
from solitaireplus.profile import saves


class LateGamePerformanceTests(unittest.TestCase):
    def test_history_preserves_first_match_and_filters_month(self):
        history = [dict(year=2081, month=1, day=1, completed=True)] * 13500
        first = dict(year=2082, month=1, day=1, completed=False)
        history += [first, dict(first, completed=True), dict(first, day=2)]
        result = completed_days_for_month(history, 2082, 1)
        self.assertIs(result[1], first)
        self.assertEqual(set(result), {1, 2})
        self.assertEqual(len(history), 13503)
        self.assertEqual(completed_days_for_month(history, 2082, 2), {})

    def test_history_observes_same_length_edits_and_appends(self):
        history = [dict(year=2082, month=1, day=1, completed=True)]
        self.assertTrue(completed_days_for_month(history, 2082, 1)[1]['completed'])
        history[0] = dict(history[0], completed=False)
        history.append(dict(history[0], day=2))
        result = completed_days_for_month(history, 2082, 1)
        self.assertFalse(result[1]['completed'])
        self.assertIn(2, result)

    def test_compact_save_retains_history_and_backup(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(saves, 'SAVE_FOLDER', folder):
            data = saves.make_default_profile()
            history = [dict(year=2081, month=1, day=i, completed=bool(i % 2)) for i in range(1, 16)]
            data['career']['completed_days'] = history
            self.assertTrue(saves.save_profile(data))
            path = Path(saves.get_profile_path(1))
            raw = path.read_text(encoding='utf-8')
            self.assertNotIn('\n', raw)
            self.assertEqual(json.loads(raw)['career']['completed_days'], history)
            self.assertEqual(saves.load_profile(1)['career']['completed_days'], history)
            data['career']['cash'] += 100
            self.assertTrue(saves.save_profile(data))
            self.assertEqual(json.loads(Path(saves.backup_path(1)).read_text(encoding='utf-8')), json.loads(raw))


class CacheRegressionTests(unittest.TestCase):
    def test_catalog_reads_once_and_reloads(self):
        from solitaireplus.career import email_templates as mail
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'email_templates.json'
            path.write_text(json.dumps({'replies': {'friendly': 'first'}}))
            with patch.object(mail.paths, 'data', return_value=path), patch.object(mail.json, 'loads', wraps=json.loads) as parse:
                self.assertEqual(mail.reply_label('friendly'), 'first')
                for _ in range(100): self.assertEqual(mail.reply_label('friendly'), 'first')
                self.assertEqual(parse.call_count, 1)
                mail.load()['replies']['friendly'] = 'mutated'
                self.assertEqual(mail.reply_label('friendly'), 'first')
                path.write_text(json.dumps({'replies': {'friendly': 'second longer'}}))
                self.assertEqual(mail.reply_label('friendly'), 'second longer')
                self.assertEqual(parse.call_count, 2)
                path.write_text('{bad')
                self.assertEqual(mail.reply_label('friendly'), mail.DEFAULTS['replies']['friendly'])
                path.unlink()
                self.assertEqual(mail.reply_label('friendly'), mail.DEFAULTS['replies']['friendly'])

    def test_variant_cache_matches_uncached_after_changes(self):
        from solitaireplus.games.solitaire.variants import VariantBoard
        for variant, step in [('yukon', 1), ('stalactites', 1), ('stalactites', 2)]:
            board = VariantBoard(variant, step)
            with patch.object(board, '_calculate_legal_moves', wraps=board._calculate_legal_moves) as calculate:
                first = board.legal_moves()
                for _ in range(100): self.assertEqual(board.legal_moves(), first)
                self.assertEqual(calculate.call_count, 1)
                board.legal_moves().clear()
                self.assertEqual(board.legal_moves(), first)
            if first:
                self.assertTrue(board.move(*first[0]))
                self.assertEqual(board.legal_moves(), board._calculate_legal_moves())
                board.suggest_move()
                self.assertEqual(board.legal_moves(), board._calculate_legal_moves())
                self.assertTrue(board.undo())
                self.assertEqual(board.legal_moves(), first)
            board.tableau[0][-1].face_up = not board.tableau[0][-1].face_up
            self.assertEqual(board.legal_moves(), board._calculate_legal_moves())
            board.restart()
            self.assertEqual(board.legal_moves(), first)
