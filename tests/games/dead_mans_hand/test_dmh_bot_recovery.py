import unittest
from unittest.mock import patch
from solitaireplus.games.dead_mans_hand.bot_recovery import NavigationRecovery
from solitaireplus.games.dead_mans_hand.room_bots import RoomBot
from solitaireplus.games.dead_mans_hand import bot_vertical


class RecoveryTests(unittest.TestCase):
    def test_stationary_and_blacklist(self):
        w = NavigationRecovery()
        triggers = [w.observe((1.,1.,0.), .1, (2.,2.,0.)) for _ in range(27)]
        self.assertEqual(sum(triggers), 1)
        self.assertTrue(w.override((8.,8.,0.)))
        self.assertTrue(w.override((2.,2.,0.)))
        for i in range(31):
            w.observe((1.+i*.25,1.,0.), .1, (8.,8.,0.))
        self.assertFalse(w.override((8.,8.,0.)))
        self.assertTrue(w.override((2.2,2.,0.)))
        for i in range(31):
            w.observe((10.+i*.25,1.,0.), .1, None)
        self.assertFalse(w.override((2.,2.,0.)))

    def test_intentional_hold(self):
        w = NavigationRecovery()
        self.assertFalse(any(w.observe((1.,1.,0.), .1, (1.,1.,0.), holding=True) for _ in range(100)))

    def test_vertical_progress(self):
        w = NavigationRecovery()
        self.assertFalse(any(w.observe((1.,1.,i*.04), .1, None) for i in range(100)))

    def test_vertical_override_and_lifecycle(self):
        level = {'map': ('1111111','1..4..1','1111111')}
        bot = RoomBot(2147483647)
        bot.observe(1,{'generation':0,'health':100})
        pose = dict(x=1.5,y=1.5,z=0.,angle=0.)
        with patch.object(bot_vertical.VerticalPatrol, 'step', return_value=pose) as step:
            for _ in range(27):
                bot.movement_pose(level,pose,.1,1.7,.24,destination=(4.5,1.5,0.))
            self.assertIsNone(step.call_args.kwargs['destination'])
        bot.observe(1,{'generation':1,'health':100})
        self.assertEqual(bot.recovery.remaining, 0.)
        self.assertIsNone(bot.recovery.failed_goal)

    def test_no_recovery_on_actual_objective_hold(self):
        level = {'map': ('11111','1...1','11111')}
        bot = RoomBot(2147483647)
        bot.observe(1,{'generation':0,'health':100})
        pose = dict(x=1.5,y=1.5,z=0.,angle=0.)
        for _ in range(100):
            pose = bot.movement_pose(level,pose,.1,1.7,.24,destination=(1.5,1.5,0.),hold=True)
        self.assertEqual((pose['x'],pose['y']), (1.5,1.5))
        self.assertEqual(bot.recovery.remaining, 0.)
