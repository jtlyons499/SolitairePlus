"""Searchable NPC dropdown overlay for the host's Hold'em configuration."""
import pygame
from mp_widgets import TextInput
from npc_selection import eligible_npcs


class NPCPicker:
    ROWS = 7
    PANEL = (414, 155, 538, 508)

    def __init__(self):
        self.seat = None
        self.query = ''
        self.scroll = 0
        self.input = TextInput()
        self.owner = None

    def open(self, table, seat):
        self.seat = seat
        self.owner = table.authority
        self.query = ''
        self.scroll = 0
        self.input = TextInput()
        pygame.key.start_text_input()

    def close(self):
        if self.seat is not None:
            pygame.key.stop_text_input()
        self.seat = None
        self.owner = None

    def valid(self, table):
        return (self.seat is not None and table.hosting and not table.failed and
                table.message.get('type') == 'lobby' and table.authority is self.owner and
                self.seat not in table.authority.humans.values() and table.authority.game is None)

    def choices(self, table):
        a = table.authority
        return eligible_npcs(a.roster, a.npcs, set(a.humans.values()), self.seat, self.query)

    def visible(self, table):
        choices = self.choices(table)
        self.scroll = max(0, min(self.scroll, max(0, len(choices) - self.ROWS)))
        return choices, choices[self.scroll:self.scroll + self.ROWS]

    def event(self, event, mouse, table):
        if self.seat is None:
            return False
        if not self.valid(table):
            self.close()
            return False
        if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
            self.close()
        elif event.type in (pygame.TEXTINPUT, pygame.KEYDOWN):
            value = self.input.event(event, self.query, 64)
            if value != self.query:
                self.query = value
                self.scroll = 0
        elif event.type == pygame.MOUSEWHEEL:
            self.scroll -= event.y
            self.visible(table)
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            if not pygame.Rect(self.PANEL).collidepoint(mouse) or pygame.Rect(894, 166, 42, 32).collidepoint(mouse):
                self.close()
            elif pygame.Rect(430, 247, 506, 34).collidepoint(mouse):
                if table.authority.choose_random_npc(self.seat):
                    self.close()
            else:
                _, visible = self.visible(table)
                for i, npc in enumerate(visible):
                    if pygame.Rect(430, 287 + i * 44, 506, 42).collidepoint(mouse):
                        if table.authority.choose_npc(self.seat, npc['id']):
                            self.close()
                        break
        return True

    def draw(self, view, table):
        if not self.valid(table):
            self.close()
            return
        s = view.surface
        gold = (230, 197, 127)
        ink = (235, 238, 242)
        muted = (173, 184, 197)
        body = view.button_font(23)
        detail = view.button_font(18)
        panel = pygame.Rect(self.PANEL)
        pygame.draw.rect(s, (19, 23, 30), panel, border_radius=10)
        pygame.draw.rect(s, gold, panel, 2, border_radius=10)
        view.text(f'Select NPC - Seat {self.seat + 1}', 430, 166, body, gold)
        view.text('X', 907, 170, body, ink)
        pygame.draw.rect(s, (40, 47, 57), (430, 207, 506, 34), border_radius=5)
        text = self.query or 'Type to search NPC names...'
        while text and body.size(text)[0] > 484:
            text = text[1:]
        view.text(text, 440, 211, body, ink if self.query else muted)
        pygame.draw.rect(s, (48, 83, 66), (430, 247, 506, 34), border_radius=5)
        view.text('Random NPC', 440, 252, body, ink)
        choices, visible = self.visible(table)
        current = table.authority.npcs[self.seat - 1]['id']
        for i, npc in enumerate(visible):
            rect = pygame.Rect(430, 287 + i * 44, 506, 42)
            selected = npc['id'] == current
            pygame.draw.rect(s, (54, 76, 66) if selected else (48, 58, 70) if rect.collidepoint(view.mouse) else (37, 44, 53), rect, border_radius=5)
            view.assets.portrait(npc, pygame.Rect(rect.x + 5, rect.y + 3, 36, 36))
            name = npc['name'] + (' (selected)' if selected else '')
            while name and body.size(name)[0] > 445:
                name = name[:-1]
            view.text(name, rect.x + 50, rect.y + 8, body, ink)
        if not visible:
            view.text('No matching NPCs', 440, 300, body, muted)
        view.text(f'{len(choices)} available | Scroll for more | Esc to close', 430, 616, detail, muted)
