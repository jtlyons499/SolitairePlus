import random
import tempfile
import unittest
from pathlib import Path
from solitaireplus.games.dead_mans_hand import pvp
from solitaireplus.games.dead_mans_hand.sprite_variants import (
    assign_variants, discover_variants, variant_candidates,
)


class SpriteVariantTests(unittest.TestCase):
    def test_discovery_and_no_duplicates_until_exhausted(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            for i in range(1, 5):
                (directory / f"neutral_idle_variant_{i}.png").touch()
            (directory / "neutral_death_variant_9.png").touch()
            (directory / "red_idle_variant_1.png").touch()
            self.assertEqual(discover_variants(directory, "none"), list(range(5)))
            players = {i: {"team": "none"} for i in range(6)}
            assign_variants(players, directory, random.Random(10))
            self.assertEqual(len({players[i]["sprite_variant"] for i in range(5)}), 5)
            self.assertEqual(len({r["sprite_variant"] for r in players.values()}), 5)

    def test_variant_animation_fallback_order(self):
        names = variant_candidates("blue", "fire", "pistol", 2)
        self.assertEqual(names, ("blue_pistol_fire_variant_2.png", "blue_fire_variant_2.png",
                                 "blue_pistol_idle_variant_2.png", "blue_idle_variant_2.png"))
        self.assertEqual(variant_candidates("none", "death", "pistol", 3)[-1],
                         "neutral_death_variant_3.png")
        self.assertEqual(variant_candidates("red", "idle", "pistol", 0), ())

    def test_snapshot_sync_and_validation(self):
        room = pvp.DMHRoomAuthority("Host")
        bot = room.add_bot()
        self.assertTrue(room.start(100))
        room.players[bot]["sprite_variant"] = 4
        snap = room.snapshot(0, 100)
        clean = pvp._clean_room_snapshot(snap, 0)
        self.assertEqual(clean["players"][bot]["sprite_variant"], 4)
        row = next(r for r in snap["players"] if r["id"] == bot)
        row["sprite_variant"] = -1
        self.assertIsNone(pvp._clean_room_snapshot(snap, 0))
        row.pop("sprite_variant")
        self.assertEqual(pvp._clean_room_snapshot(snap, 0)["players"][bot]["sprite_variant"], 0)

    def test_respawn_preserves_variant(self):
        room = pvp.DMHRoomAuthority("Host")
        bot = room.add_bot()
        room.start(100)
        row = room.players[bot]
        row.update(sprite_variant=3, health=0, dead_until=105)
        row["pose"]["dead"] = True
        room.update(106)
        self.assertEqual(row["health"], 100)
        self.assertEqual(row["sprite_variant"], 3)
