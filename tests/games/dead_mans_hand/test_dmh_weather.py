import unittest
from solitaireplus.games.dead_mans_hand import game, pvp


class WeatherTests(unittest.TestCase):
    def test_options_and_snapshot(self):
        room = pvp.DMHRoomAuthority("Host")
        room.join(1, "Guest")
        self.assertEqual(room.settings["weather"], "clear")
        for weather in game.WEATHER_MODES:
            self.assertTrue(room.configure(weather=weather))
            clean = pvp._clean_room_snapshot(room.snapshot(1, 100), 1)
            self.assertEqual(clean["settings"]["weather"], weather)
        for bad in (None, True, 1, "hail", []):
            self.assertFalse(room.configure(weather=bad))
        self.assertTrue(room.start(100))
        self.assertFalse(room.configure(weather="rain"))
        snap = room.snapshot(1, 101)
        self.assertEqual(pvp._clean_room_snapshot(snap, 1)["settings"]["weather"], "fog")
        snap["settings"]["weather"] = "invalid"
        self.assertIsNone(pvp._clean_room_snapshot(snap, 1))

    def test_particle_deterministic_and_bounded(self):
        for weather in ("rain", "snow"):
            for i in range(115):
                pos = game.weather_particle(i, 99.2, weather, 480, 270)
                self.assertEqual(pos, game.weather_particle(i, 99.2, weather, 480, 270))
                self.assertTrue(0 <= pos[0] < 480 and 0 <= pos[1] < 270)
            self.assertNotEqual(game.weather_particle(3, 0, weather, 480, 270),
                                game.weather_particle(3, .2, weather, 480, 270))

    def test_settings_fit(self):
        layout = pvp.dmh_room_layout()
        rows = list(layout["options"].values())
        self.assertEqual(len(rows), 8)
        self.assertTrue(all(layout["settings"].contains(row) for row in rows))
        self.assertTrue(all(not a.colliderect(b) for i, a in enumerate(rows) for b in rows[i+1:]))
