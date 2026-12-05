import unittest
from copy import deepcopy
from unittest.mock import patch
from solitaireplus.games.silver_spring_rpg import main as game

class CombatCorrectnessTests(unittest.TestCase):
    def test_weapon_effective_stat(self):
        w = {"stat":"DEX","roll":"str"}
        self.assertEqual(game.weapon_damage({"DEX":10,"STR":2},w),6)
        self.assertEqual(game.weapon_damage({"DEX":14,"STR":2},w),8)
    def test_effect_targets_and_armor(self):
        effects=[]
        game.apply_combat_effect(effects,"Pledge",{"usr_armor_mod":2,"duration_turns":3})
        game.apply_combat_effect(effects,"Sand",{"enemy_dex_mod":-3})
        game.apply_combat_effect(effects,"Enemy hit",{"enemy_armor_mod":-1},enemy_cast=True)
        self.assertEqual(game.calc_current_stats({"armor":5},effects)["armor"],6)
        self.assertEqual(game.calc_current_stats({"DEX":8},effects,False)["DEX"],5)
        self.assertEqual(game.calc_current_stats({"DEX":8},effects)["DEX"],8)
    def test_healing_and_legacy(self):
        p=game.make_player("1","Test")
        p["hp"]=19
        self.assertEqual(game.heal(p,8),1)
        self.assertEqual(game.heal(p,8),0)
        self.assertEqual(p["max_hp"],20)
        p["hp"]=40
        game._ensure_player_core(p)
        self.assertEqual(p["hp"],20)
        p["max_hp"]=50
        game._ensure_player_core(p)
        self.assertEqual(p["max_hp"],50)
    def test_levelup_increases_max_even_when_injured(self):
        p=game.make_player("1","Test")
        p["hp"]=5
        with patch.object(game.rng,"randrange",return_value=2), patch.object(game.rng,"random",return_value=.9), patch.object(game,"read_menu",return_value="1"), patch.object(game,"print",create=True):
            game.level_up(p,"1")
        self.assertEqual((p["hp"],p["max_hp"]),(7,22))
    def test_templates_independent(self):
        a=game.make_player("1","A"); b=game.make_player("1","B")
        a["weapons"][0]["effect"]["enemy_int_mod"]=999
        self.assertNotEqual(a["weapons"],b["weapons"])
    def test_damage_types_and_difficulty(self):
        self.assertEqual(game.weapon_damage_type({"name":"Silver Staff"}),"magic")
        self.assertEqual(game.weapon_damage_type({"name":"Steel Whip"}),"physical")
        self.assertEqual(game.difficulty_damage(20,"easy"),23)
        self.assertEqual(game.difficulty_damage(100,"hard"),90)
    def test_enemy_maximum(self):
        with patch.object(game,"state",{"player":{"lvl":5},"location":"MCP"},create=True):
            e=game.make_enemy("Parking Meter")
        self.assertEqual(e["MAX_HP"],e["HP"])
