"""Free Play launch panel for the isolated Silver Spring RPG."""
from solitaireplus.ui.artwork import scale_artwork
from solitaireplus.games.silver_spring_rpg import launcher


def wait_for_child(process, pump, tick):
    """Keep the parent responsive; never terminate a child that may be saving."""
    close_requested = False
    while process.poll() is None:
        close_requested = bool(pump()) or close_requested
        tick()
    return process.returncode, close_requested


class RPGPanel:
    def __init__(self):
        self.active = False
        self.error = ""
        self.art = None

    def open(self):
        self.active = True
        self.error = ""

    def draw(self, waiting=False):
        import pygame
        from solitaireplus.app import window, fonts, paths
        from solitaireplus.ui import buttons
        surface = window.game_surface
        surface.fill((20, 24, 30))
        if self.art is None:
            try:
                image = pygame.image.load(str(paths.asset("silver_spring_rpg", "img", "intro.png"))).convert()
                self.art = scale_artwork(image, (min(1050, int(image.get_width()*420/image.get_height())), 420))
            except (OSError, pygame.error):
                self.art = False
        if self.art is not False:
            surface.blit(self.art, self.art.get_rect(center=(683, 305)))
        def text(value, y, color=(235,235,235), font=None):
            rendered = (font or fonts.option_label_font).render(value, True, color)
            surface.blit(rendered, rendered.get_rect(center=(683,y)))
        text("SILVER SPRING RPG", 65, (231,199,126), fonts.options_title_font)
        if waiting:
            text("Silver Spring RPG is running", 568)
            text("Close the RPG window to return to Solitaire+.", 610, font=fonts.difficulty_detail_font)
        else:
            from solitaireplus.app import state
            scope = launcher.profile_scope(state.current_profile_slot, state.guest_mode or not state.profile_chosen)
            message = "Guest: saves last only for this RPG session." if scope == "guest" else f"Profile {state.current_profile_slot}: independent RPG saves."
            text(self.error or message, 555, (255,185,145) if self.error else (235,235,235), fonts.difficulty_detail_font)
            buttons.draw_button(pygame.Rect(373, 620, 300, 54), "Play RPG", font=fonts.option_label_font)
            buttons.draw_button(pygame.Rect(693, 620, 300, 54), "Back", font=fonts.option_label_font)

    def handle_event(self, event):
        import pygame
        from solitaireplus.app import state
        if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
            self.active = False
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1 and state.game_mouse_pos is not None:
            if pygame.Rect(693,620,300,54).collidepoint(state.game_mouse_pos):
                self.active = False
            elif pygame.Rect(373,620,300,54).collidepoint(state.game_mouse_pos):
                self.play()

    def play(self):
        import pygame
        from solitaireplus.app import state, window
        self.error = ""
        paused = False
        try:
            if pygame.mixer.get_init():
                paused = pygame.mixer.music.get_busy()
                if paused:
                    pygame.mixer.music.pause()
            self.draw(waiting=True)
            window.present()
            import tempfile
            scope = launcher.profile_scope(state.current_profile_slot, state.guest_mode or not state.profile_chosen)
            guest_directory = tempfile.TemporaryDirectory(prefix="solitaire-rpg-") if scope == "guest" else None
            clock = pygame.time.Clock()
            def pump():
                close = False
                for event in pygame.event.get():
                    if event.type == pygame.QUIT:
                        close = True
                return close
            try:
                process = launcher.launch(scope, guest_directory.name if guest_directory else None)
                code, close_requested = wait_for_child(process, pump, lambda: clock.tick(30))
            finally:
                if guest_directory is not None:
                    guest_directory.cleanup()
            if code != 0:
                self.error = f"RPG exited with code {code}. See the game logs."
            if close_requested:
                state.running = False
        except (OSError, ValueError):
            self.error = "Could not start Silver Spring RPG. Check the installation."
        finally:
            if paused:
                pygame.mixer.music.unpause()
            # Ignore clicks made in the other window while returning.
            pygame.event.clear([pygame.MOUSEBUTTONDOWN, pygame.MOUSEBUTTONUP, pygame.KEYDOWN, pygame.KEYUP])


panel = RPGPanel()
