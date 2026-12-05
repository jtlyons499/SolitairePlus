"""AceGames, the fictional career game library (no external web access)."""
from dataclasses import dataclass
from solitaireplus.games.silver_spring_rpg.menu_panel import RPGPanel


@dataclass(frozen=True)
class LibraryGame:
    key: str
    title: str
    genre: str
    description: tuple
    artwork: tuple


GAMES = (LibraryGame("silver_spring_rpg", "Silver Spring RPG",
                     "Singleplayer | Role-playing | Adventure",
                     ("Explore Silver Spring, recruit companions,",
                      "liberate locations and overthrow the Meter Lord."),
                     ("silver_spring_rpg", "img", "intro.png")),)
TABS = ("Library",)
URL = "https://www.acegames.biz"

# All coordinates use the existing 1366 x 768 logical canvas.
TAB_RECTS = ((80, 150, 190, 42), (280, 150, 190, 42), (480, 150, 190, 42))
PLAY_RECT = (908, 533, 278, 56)
BACK_RECT = (483, 707, 400, 45)


class AceGamesPage(RPGPanel):
    def __init__(self):
        super().__init__()
        self.tab = "Library"
        self._art_cache = {}

    def open(self):
        super().open()
        self.tab = "Library"

    def action_at(self, position):
        if position is None:
            return None
        def hit(rect):
            x, y, w, h = rect
            return x <= position[0] < x + w and y <= position[1] < y + h
        if hit(BACK_RECT):
            return "back"
        for tab, rect in zip(TABS, TAB_RECTS):
            if hit(rect):
                return tab
        if self.tab == "Library" and hit(PLAY_RECT):
            return "play"
        return None

    def activate(self, action):
        if action in TABS:
            self.tab = action
        elif action == "play" and self.tab == "Library":
            # Same profile scope, guest cleanup and audio restoration as Free Play.
            self.play()
        elif action == "back":
            from solitaireplus.app import state, state_names
            self.active = False
            state.current_state = state_names.STATE_CAREER_HUB

    def draw(self, waiting=False):
        import pygame
        from solitaireplus.app import window, fonts, paths, state
        from solitaireplus.career.web_pages import draw_career_browser_header
        surface = window.game_surface
        surface.fill((19, 29, 41))
        pygame.draw.rect(surface, (245, 245, 245), (0, 0, 1366, 64))
        draw_career_browser_header(URL)
        gold = (231, 199, 126)
        white = (235, 239, 244)
        muted = (167, 185, 199)
        def text(value, pos, font=None, color=white, center=False):
            img = (font or fonts.option_value_font).render(value, True, color)
            surface.blit(img, img.get_rect(center=pos) if center else pos)
        def button(rect, value, selected=False, enabled=True):
            r = pygame.Rect(rect)
            mouse = getattr(state, "mouse_pos", None)
            hover = enabled and mouse is not None and r.collidepoint(mouse)
            pygame.draw.rect(surface, (52, 91, 76) if hover else (43, 62, 80), r, border_radius=6)
            pygame.draw.rect(surface, gold if selected or hover else (83, 104, 121), r, 2, border_radius=6)
            text(value, r.center, color=white if enabled else muted, center=True)
        text("AceGames", (80, 81), fonts.options_title_font, gold)
        text("Your next adventure awaits.", (370, 99), color=muted)
        text(f"{len(GAMES)} game owned", (1100, 103), color=muted)
        for tab, rect in zip(TABS, TAB_RECTS):
            button(rect, tab, self.tab == tab, not waiting)
        pygame.draw.line(surface, (83, 104, 121), (80, 204), (1286, 204), 2)
        if self.tab == "Library":
            game = GAMES[0]
            pygame.draw.rect(surface, (35, 49, 64), (80, 225, 1206, 438), border_radius=10)
            artwork_rect = pygame.Rect(104, 251, 614, 385)
            pygame.draw.rect(surface, (24, 34, 43), artwork_rect, border_radius=6)
            if game.key not in self._art_cache:
                try:
                    img = pygame.image.load(str(paths.asset(*game.artwork))).convert()
                    scale = min(artwork_rect.w / img.get_width(), artwork_rect.h / img.get_height())
                    self._art_cache[game.key] = pygame.transform.smoothscale(img, (max(1, int(img.get_width()*scale)), max(1, int(img.get_height()*scale))))
                except (OSError, pygame.error):
                    self._art_cache[game.key] = None
            art = self._art_cache[game.key]
            if art is not None:
                surface.blit(art, art.get_rect(center=artwork_rect.center))
            else:
                text(game.title, artwork_rect.center, fonts.option_label_font, gold, True)
            text(game.title, (755, 257), fonts.option_label_font, gold)
            text(game.genre, (755, 310), fonts.difficulty_detail_font, muted)
            for i, line in enumerate(game.description):
                text(line, (755, 363 + 27*i), fonts.difficulty_detail_font)
            text("Owned | Installed | Free to play", (755, 440), color=(157, 216, 163))
            text("Shared character saves with Free Play", (755, 473), fonts.difficulty_detail_font, muted)
            button(PLAY_RECT, "RPG running..." if waiting else "PLAY GAME", True, not waiting)
            if waiting:
                text("Close the RPG to return to AceGames.", (755, 608), fonts.difficulty_detail_font, muted)
            elif self.error:
                text(self.error, (683, 680), fonts.difficulty_detail_font, (255, 180, 150), True)
        else:
            text(self.tab, (683, 335), fonts.options_title_font, gold, True)
            text("Coming soon", (683, 409), fonts.option_label_font, muted, True)
        button(BACK_RECT, "Return to Career Central", enabled=not waiting)


page = AceGamesPage()


def enter():
    page.open()


def leave():
    page.active = False


def draw():
    page.draw()


def handle_event(event):
    import pygame
    from solitaireplus.app import state, sounds
    if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
        page.activate("back")
    elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
        action = page.action_at(state.game_mouse_pos)
        if action is not None:
            sounds.audio.play_sound("button_click")
            page.activate(action)
