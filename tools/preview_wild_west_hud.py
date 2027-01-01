"""Run from project root: python tools/preview_wild_west_hud.py

Standalone visual smoke test for the Wild West HUD. Does not start a career
session, load saves, or alter any game data. ESC or window close exits.
"""
from pathlib import Path
import sys
from types import SimpleNamespace
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def main():
    import pygame
    from solitaireplus.games.poker.wild_west_overlay import draw_saloon_hud
    pygame.init()
    screen = pygame.display.set_mode((1280, 720), pygame.RESIZABLE)
    pygame.display.set_caption("Wild West Hold'em — HUD Preview (ESC to exit)")
    clock = pygame.time.Clock()
    sample = SimpleNamespace(survivors=5, table_tension=62,
                             player_trust=72, player_mistakes=34)
    running = True
    while running:
        for event in pygame.event.get():
            if event.type == pygame.QUIT or (event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE):
                running = False
        w, h = screen.get_size()
        screen.fill((35, 26, 17))
        pygame.draw.ellipse(screen, (92, 48, 29), (int(w*.08), int(h*.18), int(w*.84), int(h*.68)))
        pygame.draw.ellipse(screen, (39, 83, 59), (int(w*.10), int(h*.20), int(w*.80), int(h*.64)))
        font = pygame.font.Font(None, 42)
        small = pygame.font.Font(None, 27)
        screen.blit(font.render("WILD WEST HOLD'EM", True, (237, 213, 169)), (35, 25))
        screen.blit(small.render("Layout preview only — not yet a playable poker table", True, (237, 213, 169)), (35, 70))
        draw_saloon_hud(screen, sample, pygame_module=pygame)
        pygame.display.flip()
        clock.tick(30)
    pygame.quit()


if __name__ == "__main__":
    main()
