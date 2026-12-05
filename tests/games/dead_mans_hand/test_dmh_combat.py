import unittest
from unittest.mock import Mock
import pygame
from solitaireplus.games.dead_mans_hand import pvp


class CombatTests(unittest.TestCase):
    def test_shield_damage_and_overkill(self):
        self.assertEqual(pvp.room_damage(100,100,34),(66,100,34))
        self.assertEqual(pvp.room_damage(10,100,34),(0,76,34))
        self.assertEqual(pvp.room_damage(0,5,34),(0,0,5))

    def test_shields_settings_and_snapshot(self):
        for enabled in (False,True,200):
            room=pvp.DMHRoomAuthority("Host")
            room.join(1,"Guest")
            self.assertFalse(room.configure(shields=1))
            self.assertTrue(room.configure(shields=enabled))
            self.assertTrue(room.start(100))
            self.assertFalse(room.configure(shields=not enabled))
            snap=room.snapshot(1,102)
            self.assertEqual(pvp._clean_room_snapshot(snap,1)["players"][1]["shield"],pvp.shield_capacity(enabled))
            snap["players"][0]["shield"]=pvp.shield_capacity(enabled)+1
            self.assertIsNone(pvp._clean_room_snapshot(snap,1))

    def test_shield_absorbs_host_shot(self):
        room=pvp.DMHRoomAuthority("Host")
        room.join(1,"Guest"); room.configure(shields=True); room.start(100)
        for y,row in enumerate(room.level["map"]):
            x=row.find("...")
            if x>=0: break
        else: self.fail("No corridor")
        shooter=room.players[0]; target=room.players[1]
        shooter["pose"].update(x=x+.5,y=y+.5,angle=0,z=0,weapon="pistol")
        target["pose"].update(x=x+1.5,y=y+.5,z=0)
        self.assertTrue(room.accept_shot(0,dict(shooter["pose"]),102,room.match,0))
        self.assertEqual((target["shield"],target["health"]),(72,100))
        self.assertEqual(room.events[-1]["kind"],"hit")
        self.assertIn("bearing",room.events[-1])

    def test_respawn_restores_shield(self):
        room=pvp.DMHRoomAuthority("Host")
        room.join(1,"Guest"); room.configure(shields=True); room.start(100)
        row=room.players[1]; row.update(health=0,shield=0,dead_until=101)
        room.update(102)
        self.assertEqual((row["health"],row["shield"]),(100,100))

    def test_esc_menu_rects_do_not_overlap(self):
        resume,leave=pvp.leave_menu_rects()
        self.assertFalse(resume.colliderect(leave))
        self.assertTrue(pygame.Rect(0,0,1366,768).contains(resume))
        self.assertTrue(pygame.Rect(0,0,1366,768).contains(leave))
