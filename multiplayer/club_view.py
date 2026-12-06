"""Card Club lobby renderer. The caller owns networking and dispatches intents."""
import pygame
from club_lobby import ClubLobby, GAME_LABELS
from club_session import ClubSession, MODE_CAPACITY


class ClubView:
    def __init__(self):
        self.model = ClubLobby()
        self.buttons = []
        self.title = pygame.font.Font(None, 48)
        self.font = pygame.font.Font(None, 30)
        self.small = pygame.font.Font(None, 23)

    def sync(self, snapshot, identity, code):
        self.model.sync(snapshot, identity, code)
        self.buttons.clear()

    def _text(self, surface, value, pos, font=None, color=(238, 232, 214), center=False):
        image = (font or self.font).render(str(value), True, color)
        surface.blit(image, image.get_rect(center=pos) if center else pos)

    def _panel(self, surface, rect, fill, border=(100, 128, 123), width=1):
        rect = pygame.Rect(rect)
        pygame.draw.rect(surface, fill, rect, border_radius=10)
        pygame.draw.rect(surface, border, rect, width, border_radius=10)
        return rect

    def _button(self, surface, rect, label, action, mouse, enabled=True):
        rect = pygame.Rect(rect)
        self._panel(surface, rect, (48, 103, 76) if enabled else (47, 55, 59),
                    (242, 208, 114) if enabled and rect.collidepoint(mouse) else (105, 128, 120), 2)
        self._text(surface, label, rect.center, self.small, center=True)
        if enabled:
            self.buttons.append((rect, action))

    def draw(self, surface, mouse, *, preview=False):
        self.buttons.clear()
        surface.fill((15, 29, 30))
        gold = (242, 208, 114)
        self._text(surface, 'MULTIPLAYER CARDS', (683, 100), self.title, gold, True)
        self._panel(surface, (48, 130, 380, 540), (24, 45, 42), width=2)
        self._text(surface, 'ROOM CODE', (72, 154), color=gold)
        self._text(surface, self.model.code or 'Connecting...', (72, 191), self.title)
        self._button(surface, (276, 184, 126, 45), 'COPY CODE', 'copy', mouse, bool(self.model.code))
        self._text(surface, f'PLAYERS  {len(self.model.members)}/6', (72, 253), color=gold)
        for row, (identity, name) in enumerate(self.model.members[:6]):
            y = 292 + row * 53
            self._panel(surface, (68, y, 340, 45), (32, 57, 51))
            suffix = ' (Host)' if identity == 0 else ''
            if identity == self.model.identity:
                suffix += ' (You)'
            # Clip long names without obscuring the role suffix.
            label = str(name)
            while label and self.small.size(label + suffix)[0] > 314:
                label = label[:-1]
            self._text(surface, label + suffix, (82, y + 12), self.small)
        self._panel(surface, (450, 130, 868, 540), (24, 45, 42), width=2)
        self._text(surface, 'CHOOSE A GAME', (474, 153), color=gold)
        for index, (mode, (title, description)) in enumerate(GAME_LABELS.items()):
            x, y = 474 + (index % 2) * 413, 202 + (index // 2) * 144
            enabled = self.model.hosting and mode in self.model.available
            selected = self.model.selected == mode
            rect = self._panel(surface, (x, y, 397, 128), (39, 73, 62) if selected else (32, 56, 52),
                               gold if selected or (enabled and pygame.Rect(x, y, 397, 128).collidepoint(mouse)) else (100, 128, 123), 3 if selected else 1)
            self._text(surface, title, (x + 18, y + 18), color=gold if selected else (238, 232, 214))
            self._text(surface, description, (x + 18, y + 53), self.small)
            status = f'Up to {MODE_CAPACITY[mode]} seats' if mode in self.model.available else ('Too many connected players' if len(self.model.members) > MODE_CAPACITY[mode] else 'Coming soon')
            self._text(surface, status, (x + 18, y + 87), self.small, (170, 197, 185))
            if enabled:
                self.buttons.append((rect, ('select', mode)))
        intent = self.model.configure_intent()
        label = 'Configure ' + GAME_LABELS[self.model.selected][0] if intent else ('Select a game' if self.model.hosting else 'Waiting for host')
        self._button(surface, (474, 520, 820, 58), label, 'configure', mouse, intent is not None)
        if preview:
            self._text(surface, 'Room membership stays the same between games.', (884, 615), self.small, center=True)
        self._button(surface, (48, 690, 220, 48), 'LEAVE ROOM', 'leave', mouse)
        if preview:
            self._text(surface, 'LOCAL PREVIEW - no network connection', (683, 716), self.small, gold, True)

    def click(self, pos):
        for rect, action in self.buttons:
            if rect.collidepoint(pos):
                if isinstance(action, tuple):
                    self.model.select(action[1])
                    return None
                if action == 'configure':
                    return self.model.configure_intent()
                if action == 'copy':
                    return {'type': 'copy_code', 'code': self.model.code}
                if action == 'leave':
                    return {'type': 'leave_room'}
        return None


def preview():
    """Offline preview only; does not open a relay or read/write profiles."""
    pygame.init()
    try:
        surface = pygame.display.set_mode((1366, 768), pygame.SCALED)
        pygame.display.set_caption('Multiplayer Cards - offline layout preview')
        room = ClubSession('Host', None)
        room.join(1, 'Friend')
        view = ClubView()
        identity = 0
        clock = pygame.time.Clock()
        status = 'H: host / guest view   2-6: player count   Esc: quit'
        running = True
        while running:
            view.sync(room.view(identity), identity, 'DEMO01')
            # Draw before processing clicks so hitboxes always match the frame.
            view.draw(surface, pygame.mouse.get_pos(), preview=True)
            view._text(surface, status, (683, 750), view.small, center=True)
            pygame.display.flip()
            for event in pygame.event.get():
                if event.type == pygame.QUIT or (event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE):
                    running = False
                elif event.type == pygame.KEYDOWN and event.key == pygame.K_h:
                    identity = 1 if identity == 0 else 0
                elif event.type == pygame.KEYDOWN and pygame.K_2 <= event.key <= pygame.K_6:
                    count = event.key - pygame.K_0
                    for i in range(2, 6):
                        if i < count:
                            room.join(i, f'Friend {i}')
                        elif i in room.members:
                            room.leave(i)
                elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                    intent = view.click(event.pos)
                    if intent and intent['type'] == 'leave_room':
                        running = False
                    elif intent and intent['type'] == 'club_select':
                        status = 'Selection intent: ' + GAME_LABELS[intent['mode']][0] + ' (live integration next)'
                    elif intent and intent['type'] == 'copy_code':
                        try:
                            pygame.scrap.put_text(intent['code'])
                            status = 'Demo code copied'
                        except pygame.error:
                            status = 'Clipboard unavailable'
            clock.tick(30)
    finally:
        pygame.quit()


if __name__ == '__main__':
    preview()
