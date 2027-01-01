import ast
import copy
import json
from pathlib import Path
from types import SimpleNamespace
import random
import tempfile
import unittest

from solitaireplus.career.npc_world import add_prospect, ensure_career_world
from tools import npc_editor_model as model
from solitaireplus.career import ratings


class EditorTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / "data").mkdir()
        (self.root / ".git").mkdir()
        for fname, kind in zip(model.ROSTER_FILES, model.CATEGORIES):
            npc = model.new_record(kind)
            npc.update(id="base" if kind == model.CATEGORIES[0] else "prospect_old",
                       name="Original", country="USA", hometown="Baltimore",
                       custom_metadata={"keep": True})
            path = self.root / "data" / fname
            path.write_text(json.dumps([npc]), encoding="utf-8")
        self.store = model.RosterStore(self.root)

    def tearDown(self):
        self.tmp.cleanup()

    def draft(self, kind="Base game", name="New Guy"):
        record = model.new_record(kind)
        model.randomize(record, "all", kind, model.locations(self.store.all_records()), random.Random(31))
        record["name"] = name
        return record

    def test_random_new_npc_leaves_name_bio_blank(self):
        for kind in model.CATEGORIES:
            record = model.new_record(kind)
            model.randomize(record, "all", kind, {"NOR": ["Oslo, Norway"]}, random.Random(8))
            self.assertEqual((record["name"], record["bio"]), ("", ""))
            self.assertEqual((record["country"], record["hometown"]), ("NOR", "Oslo, Norway"))
            self.assertTrue(all(1 <= n <= 10 for n in record["personality_traits"].values()))
            for part in model.AVATAR_PARTS:
                value = record["avatar"][part]
                self.assertTrue(model.valid_part_id(part, value) or
                                (part in model.OPTIONAL_PARTS and value is None))

    def test_random_selected_field_and_existing_identity(self):
        r = self.draft()
        r["bio"] = "Keep me"
        r["id"] = "fixed_id"
        model.randomize(r, "all", "Base game", {"CAN": ["Ottawa"]}, random.Random(10))
        self.assertEqual((r["name"],r["bio"],r["id"]), ("New Guy","Keep me","fixed_id"))
        before = copy.deepcopy(r)
        model.randomize(r, "tenacity", "Base game", {}, random.Random(22))
        before["personality_traits"]["tenacity"] = r["personality_traits"]["tenacity"]
        self.assertEqual(r, before)

    def test_save_and_backup_and_collision_safe_id(self):
        old = (self.root / "data" / "npcs.json").read_bytes()
        first, backup = self.store.save(self.draft(), "Base game")
        self.assertEqual(first["id"], "new_guy")
        self.assertEqual(backup.read_bytes(), old)
        second, _ = self.store.save(self.draft(), "Base game")
        self.assertEqual(second["id"], "new_guy_2")
        self.assertEqual(len(model.RosterStore(self.root).rosters["npcs.json"]), 3)

    def test_edit_keeps_id_and_unknown_fields(self):
        before = self.store.rosters["npcs.json"][0]
        r = copy.deepcopy(before)
        r["name"] = "Renamed"
        edited, _ = self.store.save(r, "Base game", before["id"])
        self.assertEqual(edited["id"], before["id"])
        self.assertEqual(edited["custom_metadata"], {"keep": True})
        self.assertEqual(len(self.store.rosters["npcs.json"]), 1)
        with self.assertRaises(ValueError):
            self.store.save(r, "Prospect", before["id"])

    def test_blank_invalid_and_external_change_do_not_write(self):
        p = self.root / "data" / "npcs.json"
        before = p.read_bytes()
        for field, value in (("name", ""), ("birthday_month", 13), ("age", -1)):
            r = self.draft()
            r[field] = value
            with self.assertRaises(ValueError):
                self.store.save(r, "Base game")
            self.assertEqual(p.read_bytes(), before)
        p.write_bytes(before + b"\n")
        with self.assertRaises(ValueError):
            self.store.save(self.draft(), "Base game")
        self.assertEqual(p.read_bytes(), before + b"\n")

    def test_prodigy_runtime_honors_editor_values(self):
        draft = self.draft("Prodigy")
        draft.update(age=9,birthday_month=4,initial_ratings={"strategy": 700, "poker": 650, "casino": 600})
        record,_ = self.store.save(draft, "Prodigy")
        self.assertTrue(record["force_prodigy"])
        self.assertEqual(record["arrival_age"], 9)
        states = {}
        world = ensure_career_world({}, states, [], 2026, 1, seed=42)
        story = add_prospect(world, states, [record], 2026, 5)
        state = states[story["npc_id"]]
        self.assertTrue(state["development"]["prodigy"])
        self.assertEqual((state["age"],state["birthday_month"]), (9,4))
        self.assertEqual([state["ratings"][key] for key in ("strategy","poker","casino")], [700,650,600])

    def test_existing_prospect_keeps_legacy_random_age(self):
        record = copy.deepcopy(self.store.rosters["npc_prospects.json"][0])
        # Real old templates do not have explicit birthday months.
        record.pop("birthday_month")
        edited,_ = self.store.save(record, "Prospect", record["id"])
        self.assertNotIn("arrival_age", edited)
        self.assertNotIn("force_prodigy", edited)

    def test_new_base_initial_ratings_and_no_retroactive_reset(self):
        r = self.draft()
        r["initial_ratings"] = {"strategy": 1800, "poker": 1200, "casino": 900}
        record,_ = self.store.save(r, "Base game")
        states = {}
        world = ensure_career_world({}, states, [record], 2026, 1, seed=42)
        ratings = states[record["id"]]["ratings"]
        self.assertEqual([ratings[key] for key in ("strategy","poker","casino")], [1800,1200,900])
        r2 = dict(record, initial_ratings={"strategy": 2000})
        ensure_career_world(world, states, [r2], 2026, 1)
        self.assertEqual(states[record["id"]]["ratings"]["strategy"], 1800)

    def test_fresh_leaderboard_respects_explicit_ratings(self):
        # Execute the actual new-career initializer without launching the UI.
        source = Path(__file__).resolve().parents[2] / "solitaireplus/career/leaderboard_engine.py"
        tree = ast.parse(source.read_text(encoding="utf-8"))
        node = next(n for n in tree.body if isinstance(n, ast.FunctionDef)
                    and n.name == "initialize_career_leaderboard")
        state = SimpleNamespace()
        authored = dict(id="authored", name="Authored", age=40, skill_tier="elite",
                        initial_ratings={"strategy": 2200, "poker": 1900, "casino": 1100})
        automatic = dict(id="auto", name="Auto", age=25, skill_tier="mid")
        env = dict(state=state, CAREER_LEADERBOARD_PLAYERS=[authored, automatic],
                   random=random.Random(42), sync_npc_runtime_state=lambda *_: None,
                   sync_career_npc_runtime_state=lambda: None,
                   make_npc_rating_bundle=ratings.make_npc_rating_bundle,
                   ensure_npc_career_state=ratings.ensure_npc_career_state,
                   boost_npc_overall=ratings.boost_npc_overall)
        exec(compile(ast.Module(body=[node], type_ignores=[]), str(source), "exec"), env)
        env["initialize_career_leaderboard"]()
        self.assertEqual(state.career_leaderboard_star_id, "auto")
        data = state.career_leaderboard_state["authored"]["ratings"]
        self.assertEqual([data[key] for key in ("strategy","poker","casino")], [2200,1900,1100])

    def test_delete_has_backup(self):
        npc,_ = self.store.save(self.draft(), "Base game")
        backup = self.store.delete("npcs.json", npc["id"])
        self.assertEqual(len(json.loads(backup.read_bytes())), 2)
        self.assertEqual(len(self.store.rosters["npcs.json"]), 1)
        with self.assertRaises(ValueError):
            self.store.delete("npcs.json", "base")


if __name__ == "__main__":
    unittest.main()
