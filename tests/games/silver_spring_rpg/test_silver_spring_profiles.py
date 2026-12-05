import os
import unittest
from pathlib import Path
from unittest.mock import patch
from solitaireplus.games.silver_spring_rpg import launcher, paths

class RPGProfileTests(unittest.TestCase):
    def test_slots(self):
        self.assertEqual(launcher.profile_scope(1), "profile_1")
        self.assertEqual(launcher.profile_scope(5), "profile_5")
        self.assertEqual(launcher.profile_scope(None), "guest")
        self.assertEqual(launcher.profile_scope(1, True), "guest")
        with self.assertRaises(ValueError):
            launcher.profile_scope(6)

    def test_separate_paths(self):
        with patch.dict(os.environ, {"SOLITAIRE_RPG_SAVE_SCOPE": "profile_1"}):
            first = paths.save_directory()
        with patch.dict(os.environ, {"SOLITAIRE_RPG_SAVE_SCOPE": "profile_2"}):
            second = paths.save_directory()
        self.assertNotEqual(first, second)
        self.assertEqual(first.parts[-3:], ("profiles", "profile_1", "saves"))
        with patch.dict(os.environ, {"SOLITAIRE_RPG_SAVE_SCOPE": "shared"}):
            self.assertEqual(paths.save_directory(), first.parents[2] / "saves")

    def test_guest_and_invalid(self):
        with patch.dict(os.environ, {"SOLITAIRE_RPG_SAVE_SCOPE": "guest", "SOLITAIRE_RPG_GUEST_DIR": str(Path.home())}):
            self.assertEqual(paths.save_directory(), Path.home() / "saves")
        with patch.dict(os.environ, {"SOLITAIRE_RPG_SAVE_SCOPE": "../bad"}):
            with self.assertRaises(ValueError):
                paths.save_directory()

    def test_child_environment(self):
        with patch.object(launcher.subprocess, "Popen") as popen:
            launcher.launch("profile_3")
            self.assertEqual(popen.call_args.kwargs["env"]["SOLITAIRE_RPG_SAVE_SCOPE"], "profile_3")
            launcher.launch("guest", str(Path.home()))
            self.assertEqual(popen.call_args.kwargs["env"]["SOLITAIRE_RPG_GUEST_DIR"], str(Path.home()))
