import unittest
from unittest.mock import Mock, patch
from solitaireplus.games.silver_spring_rpg import launcher, menu_panel


class RPGLauncherTests(unittest.TestCase):
    def test_source_command(self):
        with patch.object(launcher.sys, "frozen", False, create=True):
            self.assertEqual(launcher.launch_command()[-1], "--silver-spring-rpg")
            self.assertTrue(launcher.launch_command()[1].endswith("main.py"))

    def test_frozen_command_and_environment(self):
        with patch.object(launcher.sys, "frozen", True, create=True), patch.object(launcher.subprocess, "Popen") as popen:
            launcher.launch()
            self.assertEqual(popen.call_args.args[0], [launcher.sys.executable, "--silver-spring-rpg"])
            self.assertEqual(popen.call_args.kwargs["env"]["PYINSTALLER_RESET_ENVIRONMENT"], "1")

    def test_wait_and_close_request(self):
        process = Mock(returncode=0)
        process.poll.side_effect = [None, None, 0]
        pump = Mock(side_effect=[True, False])
        tick = Mock()
        self.assertEqual(menu_panel.wait_for_child(process,pump,tick), (0, True))
        self.assertEqual(tick.call_count, 2)
        process.terminate.assert_not_called()

    def test_failure_return(self):
        process = Mock(returncode=1)
        process.poll.return_value = 1
        self.assertEqual(menu_panel.wait_for_child(process, Mock(), Mock()), (1,False))
