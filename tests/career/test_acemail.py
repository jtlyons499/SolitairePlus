import json
import unittest
from types import SimpleNamespace
from unittest.mock import patch
import pygame
from solitaireplus.career import correspondence as mail, inbox, duels, inbox_view as view, email_templates


def profile():
    s = SimpleNamespace(current_game_mode='career', free_play_snapshot=None,
                        career_year=2026, career_month=1, career_day=1, career_cash=2000,
                        career_inbox=[], career_mail_state=None, career_inbox_selected=None,
                        game_mouse_pos=None)
    s.career_mail_state = mail.normalize(None, s)
    return s


class AceMailTests(unittest.TestCase):
    def test_delete_persists_and_prevents_redelivery(self):
        s = profile()
        inbox.welcome(s)
        self.assertTrue(inbox.delete(s, 'welcome_inbox'))
        self.assertEqual(inbox.unread(s), 0)
        self.assertEqual(inbox.visible(s), [])
        s.career_inbox = inbox.normalize(json.loads(json.dumps(s.career_inbox)))
        self.assertFalse(inbox.welcome(s))
        self.assertEqual(inbox.visible(s), [])

    def test_delete_pending_declines_but_active_duel_is_protected(self):
        s = profile()
        npc = {'id':'rival', 'name':'Rival'}
        self.assertTrue(duels.invite(s, npc, 'duel:a'))
        self.assertTrue(inbox.delete(s, 'duel:a'))
        self.assertEqual(s.career_inbox[0]['duel_status'], 'declined')
        self.assertEqual(s.career_cash, 2000)
        self.assertTrue(duels.invite(s, npc, 'duel:b'))
        m = s.career_inbox[0]
        self.assertTrue(duels.accept(s, m))
        self.assertFalse(inbox.delete(s, m['id']))
        self.assertIn(m, inbox.visible(s))

    def test_monthly_reply_followup_once_and_affinity(self):
        s = profile()
        self.assertEqual(mail.affinity(s, 'a'), 0)
        self.assertEqual(s.career_mail_state['relations'], {})
        key = 'npc_month:2026-01'
        mail.send(s, key, 'Rival', 'Hello', 'Hi', 'npc', 'a', True)
        self.assertTrue(mail.reply(s, key, 'friendly'))
        self.assertFalse(mail.reply(s, key, 'taunt'))
        self.assertEqual(mail.affinity(s, 'a'), 8)
        self.assertEqual(s.career_inbox[0]['id'], key+':reply')
        self.assertFalse(s.career_inbox[0].get('replyable'))
        self.assertFalse(mail.reply(s, key+':reply', 'friendly'))
        mail.send(s, 'another', 'Rival', 'Hi', 'Hi', 'npc', 'a', True)
        inbox.delete(s, 'another')
        self.assertFalse(mail.reply(s, 'another', 'taunt'))

    def test_catalog_variants_validate(self):
        for key, rows in email_templates.load()['templates'].items():
            for row in rows:
                email_templates.validate_variant(key, row)


class InboxViewTests(unittest.TestCase):
    def setUp(self):
        if not pygame.font.get_init():
            pygame.font.init()
        self.s = profile()
        self.surface = pygame.Surface((1366, 768))
        self.patches = [patch.object(view, 'state', self.s),
                        patch.object(view, 'window', SimpleNamespace(game_surface=self.surface)),
                        patch.object(view, '_save')]
        for p in self.patches:
            p.start()
            self.addCleanup(p.stop)
        for i in range(20):
            mail.send(self.s, str(i), 'Some NPC', 'Message '+str(i), 'Long line of words. '*500, 'npc', 'a', True)
        view.open_inbox()

    def click(self, rect):
        self.s.game_mouse_pos = rect.center
        view.handle_event(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1))

    def test_scroll_filter_delete_and_draw(self):
        view.draw()
        self.s.game_mouse_pos = view.LIST.center
        view.handle_event(pygame.event.Event(pygame.MOUSEWHEEL, y=-3))
        self.assertGreater(view._ui_state.list_target, 0)
        view._ui_state.tick = pygame.time.get_ticks()-16
        view.draw()
        self.assertGreater(view._ui_state.list_scroll, 0)
        self.assertLess(view._ui_state.list_scroll, view._ui_state.list_target)
        self.click(view.UNREAD)
        self.assertTrue(view._ui_state.unread_only)
        first = view._visible()[1]
        self.click(view._rows()[1][0])
        self.assertEqual(view._selected(), first)
        self.assertTrue(first['read'])
        self.assertNotIn(first, view._visible())
        view.draw()
        self.s.game_mouse_pos = view.BODY_TEXT.center
        view.handle_event(pygame.event.Event(pygame.MOUSEWHEEL, y=-4))
        self.assertGreater(view._ui_state.body_target, 0)
        self.click(view.BODY_TRACK)
        self.assertEqual(view._ui_state.drag[0], 'body')
        self.s.game_mouse_pos = (view.BODY_TRACK.centerx, view.BODY_TRACK.bottom)
        view.handle_event(pygame.event.Event(pygame.MOUSEMOTION))
        self.assertEqual(view._ui_state.body_scroll, view._max_scroll('body'))
        view.handle_event(pygame.event.Event(pygame.MOUSEBUTTONUP, button=1))
        self.click(view.DELETE)
        view.draw()
        self.click(view.NO)
        self.assertFalse(first.get('deleted'))
        self.click(view.DELETE)
        self.click(view.YES)
        self.assertTrue(first['deleted'])
        self.assertIsNone(view._selected())
        self.click(view.ALL)
        self.assertNotIn(first, view._visible())
        view.draw()


    def test_brand_and_compact_footer_on_light_panel(self):
        welcome = next(m for m in self.s.career_inbox if m['id'] == 'welcome_inbox')
        self.assertEqual(welcome['sender'], 'S+Mail')
        welcome['sender'] = 'AceMail'
        view._select(welcome)
        self.assertEqual(view._sender(welcome), 'S+Mail')
        self.assertEqual(welcome['sender'], 'AceMail')
        delete_rect, close_rect = view._footer_buttons(welcome)
        self.assertEqual(delete_rect.top, view.BODY.bottom+12)
        self.assertEqual(delete_rect.top, close_rect.top)
        # Mimic a light custom panel; the old block must not paint over it.
        original = view._art.load
        def light_panel(path, size, *args, **kwargs):
            if path.endswith('/panel.png'):
                surface = pygame.Surface(size)
                surface.fill((170, 170, 170))
                return surface
            return original(path, size, *args, **kwargs)
        with patch.object(view._art, 'load', side_effect=light_panel):
            view.draw()
            self.assertEqual(self.surface.get_at((570, 700))[:3], (170, 170, 170))
            self.assertEqual(view._panel_ink(self.surface, 570, 700), view.INK)
        self.click(delete_rect)
        self.assertEqual(view._ui_state.confirm, welcome['id'])
        self.click(view.NO)
        self.click(close_rect)
        self.assertFalse(self.s.career_inbox_open)

    def test_room_for_relationship_and_replies(self):
        m = next(m for m in self.s.career_inbox if m.get('replyable'))
        delete_rect, close_rect = view._footer_buttons(m)
        self.assertGreater(delete_rect.top, max(rect.bottom for rect in view.REPLY))
        self.assertGreater(close_rect.top, max(rect.bottom for rect in view.REPLY))
        self.assertLess(close_rect.bottom, view.PANEL.bottom)
