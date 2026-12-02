import unittest
import math
from solitaireplus.games.dead_mans_hand import game

class DMHAudioTests(unittest.TestCase):
    def test_stationary_silent(self):
        sample,step,land=game.dmh_step_sample(None,1,1,True,0)
        for _ in range(20):
            sample,step,land=game.dmh_step_sample(sample,1,1,True,0)
            self.assertFalse(step or land)

    def test_distance_cadence(self):
        sample=None; count=0
        for i in range(21):
            sample,step,_=game.dmh_step_sample(sample,i*.1,1,True,0,.75)
            count+=step
        self.assertEqual(count,2)

    def test_airborne_and_landing(self):
        sample,_,_=game.dmh_step_sample(None,1,1,True,0)
        sample,step,land=game.dmh_step_sample(sample,1.4,1,False,0)
        self.assertFalse(step or land)
        sample,step,land=game.dmh_step_sample(sample,1.6,1,True,0)
        self.assertTrue(land); self.assertFalse(step)
        _,step,land=game.dmh_step_sample(sample,1.6,1,True,0)
        self.assertFalse(step or land)

    def test_respawn_and_teleport_silent(self):
        sample,_,_=game.dmh_step_sample(None,1,1,False,0)
        _,step,land=game.dmh_step_sample(sample,1,1,True,1)
        self.assertFalse(step or land)
        _,step,land=game.dmh_step_sample(sample,5,5,True,0)
        self.assertFalse(step or land)

    def test_pan_and_distance(self):
        left,right=game.dmh_audio_pan(0,2,0)
        self.assertGreater(right,left)
        left,right=game.dmh_audio_pan(0,2,math.pi)
        self.assertGreater(left,right)
        self.assertEqual(game.dmh_audio_pan(20,0,0),(0.,0.))
        self.assertGreater(game.dmh_audio_pan(1,0,0)[0],game.dmh_audio_pan(4,0,0)[0])

    def test_stop_without_mixer(self):
        audio=game.DMHEnvironmentAudio()
        audio.stop(); audio.stop()
        self.assertEqual(audio.samples,{})
