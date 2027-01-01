"""Run the actual shortcut handler and skip bookkeeping without a display."""
import ast
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

ROOT = Path(__file__).resolve().parents[2] / "solitaireplus/career"


def extract(path, name, namespace, cls=None):
    tree = ast.parse(path.read_text(encoding="utf-8"))
    body = tree.body if cls is None else next(
        n.body for n in tree.body if isinstance(n, ast.ClassDef) and n.name == cls)
    node = next(n for n in body if isinstance(n, ast.FunctionDef) and n.name == name)
    exec(compile(ast.Module(body=[node], type_ignores=[]), str(path), "exec"), namespace)
    return namespace[name]


class FastSkipTests(unittest.TestCase):
    def test_shortcut_click_calls_skip_once(self):
        controls = SimpleNamespace(playoffs_result=None, event_warp_open=False, records_open=False,
                                   playoffs_intro_open=False, warp_open=False,
                                   event_warp_rect=SimpleNamespace(collidepoint=lambda p:False),
                                   request_fast_skip_at=Mock(return_value=9))
        state = SimpleNamespace(career_inbox_open=False, career_prestige_prompt=False,
                                game_mouse_pos=(800,260))
        skip = Mock()
        sound = Mock()
        no_hit = SimpleNamespace(collidepoint=lambda p:False)
        click = extract(ROOT/"hub_screen.py", "handle_event", {
            "state":state, "career_hub_controls":controls, "pygame":SimpleNamespace(MOUSEBUTTONDOWN=1),
            "MAIL_RECT":no_hit, "PRESTIGE_RECT":no_hit,
            "sounds":SimpleNamespace(audio=SimpleNamespace(play_sound=sound)),
            "skip_to_selected_career_day":skip})
        click(SimpleNamespace(type=1, button=1))
        controls.request_fast_skip_at.assert_called_once_with((800,260))
        skip.assert_called_once_with()
        sound.assert_called_once_with("button_click")

    def test_shortcut_selects_future_day_and_revalidates(self):
        request = extract(ROOT/"hub_controls.py", "request_fast_skip_at", {}, "CareerHubControls")
        days_to_skip = extract(ROOT/"hub_controls.py", "days_to_skip", {}, "CareerHubControls")
        controls = SimpleNamespace(fast_skip_rects={9:SimpleNamespace(collidepoint=lambda p:p==(1,2))},
                                   selected_day=None, message="previous")
        self.assertIsNone(request(controls, (3,4)))
        self.assertIsNone(controls.selected_day)
        self.assertEqual(request(controls, (1,2)), 9)
        self.assertEqual(controls.selected_day, 9)
        schedule = [{"day_number":d} for d in range(1,31)]
        self.assertEqual(days_to_skip(controls, schedule, 5), 4)
        self.assertEqual(days_to_skip(controls, schedule, 9), 0)
        self.assertEqual(days_to_skip(controls, schedule, 16), 0)

    def test_skip_bookkeeping_leaves_target_unplayed_and_saves_once(self):
        state = SimpleNamespace(career_current_schedule=[{"day_number":d} for d in range(1,31)],
                                career_day_of_month=5)
        controls = SimpleNamespace(days_to_skip=lambda schedule, day:9-day, show_message=Mock())
        def advance(**kwargs):
            self.assertEqual(kwargs, {"completed":False,"save_after":False})
            state.career_day_of_month += 1
        calendar = SimpleNamespace(ensure_career_schedule=Mock(), reset_career_hub_runtime=Mock(),
                                   advance_career_day=Mock(side_effect=advance))
        saving = SimpleNamespace(auto_save_career=Mock())
        run = extract(ROOT/"hub_screen.py", "skip_to_selected_career_day", {
            "state":state, "calendar":calendar, "career_hub_controls":controls,
            "career_saving":saving, "pygame":SimpleNamespace(time=SimpleNamespace(get_ticks=lambda:0))})
        run()
        self.assertEqual(state.career_day_of_month, 9)
        self.assertEqual(calendar.advance_career_day.call_count, 4)
        saving.auto_save_career.assert_called_once_with()
