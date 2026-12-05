import ast
import unittest
from pathlib import Path
from types import SimpleNamespace
from solitaireplus.games.dead_mans_hand import pvp


class MedalAudioTests(unittest.TestCase):
    def test_new_awards_only(self):
        game = SimpleNamespace(medal_counts=pvp.dmh_new_medals(), medal_notices=[])
        counts = dict(game.medal_counts, double_kill=1, hunting_spree=1)
        awards = pvp.DMHRoomGame.receive_medals(game, counts, 10)
        self.assertEqual(awards, ["double_kill", "hunting_spree"])
        self.assertEqual(pvp.DMHRoomGame.receive_medals(game, counts, 11), [])
        self.assertEqual(len(game.medal_notices), 2)

    def test_all_medals_and_repeated_awards(self):
        game = SimpleNamespace(medal_counts=pvp.dmh_new_medals(), medal_notices=[])
        counts = dict.fromkeys(pvp.DMH_MEDALS, 1)
        self.assertEqual(pvp.DMHRoomGame.receive_medals(game, counts, 10), list(pvp.DMH_MEDALS))
        counts["double_kill"] += 2
        self.assertEqual(pvp.DMHRoomGame.receive_medals(game, counts, 11), ["double_kill"] * 2)

    def test_loader_and_fallback(self):
        # Load the actual pure helpers without initializing the multiplayer UI.
        path = Path(__file__).resolve().parents[3] / "multiplayer/main.py"
        tree = ast.parse(path.read_text(encoding="utf-8"))
        helpers = [n for n in tree.body if isinstance(n, ast.FunctionDef)
                   and n.name in ("_sound_key", "_resolve_sound_key")]
        ns = {}
        exec(compile(ast.Module(body=helpers, type_ignores=[]), str(path), "exec"), ns)
        key = ns["_sound_key"]
        resolve = ns["_resolve_sound_key"]
        for medal in pvp.DMH_MEDALS:
            self.assertEqual(key(Path("sounds/dead_mans_hand/medals") / (medal + ".wav")), "dmh_medal_" + medal)
        self.assertEqual(key(Path("sounds/double_kill.wav")), "double_kill")
        self.assertEqual(resolve("dmh_medal_double_kill", {"dmh_medal_double_kill": 1, "dmh_medal_generic": 1}), "dmh_medal_double_kill")
        self.assertEqual(resolve("dmh_medal_double_kill", {"dmh_medal_generic": 1}), "dmh_medal_generic")
        self.assertEqual(resolve("dmh_medal_double_kill", {"dmh_medal": 1}), "dmh_medal")
        self.assertNotIn(resolve("dmh_medal_double_kill", {}), {})
        self.assertEqual(resolve("chip_move", {"chips_1": 1}), "chips_1")
