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

    def test_footsteps_use_half_gain_and_preserve_pan(self):
        from unittest.mock import patch
        audio = game.DMHEnvironmentAudio()
        source = object()
        with patch.object(audio, "_sound", return_value=object()), \
                patch.object(audio, "_play") as play:
            for left, right in ((1., 1.), (.2, .8), (.0, .4)):
                audio._step(source, left, right)
                target, name, actual_left, actual_right = play.call_args.args
                self.assertIs(target, source)
                self.assertIn(name, [f"dmh_footstep_{i}" for i in range(1, 5)])
                self.assertAlmostEqual(actual_left, left * .5)
                self.assertAlmostEqual(actual_right, right * .5)

    def test_landing_gain_is_unchanged(self):
        from unittest.mock import patch
        audio = game.DMHEnvironmentAudio()
        source = object()
        with patch.object(audio, "_play") as play:
            audio._track(source, "local", 1., 1., False, 0, .75, .4, .8)
            audio._track(source, "local", 1., 1., True, 0, .75, .4, .8)
            play.assert_called_once_with(source, "dmh_land", .4, .8)

    def test_stop_without_mixer(self):
        audio=game.DMHEnvironmentAudio()
        audio.stop(); audio.stop()
        self.assertEqual(audio.samples,{})
