"""Modal for a player-facing NPC warning. No independent state or timer."""
import pygame
from solitaireplus.games.poker.holdem_ui_state import get_holdem_fonts
from solitaireplus.games.poker.holdem_ui_widgets import draw_modern_button, draw_translucent_panel

PANEL = pygame.Rect(335,229,696,310)
CHOICES = {'apologize':pygame.Rect(365,440,302,49),
           'face':pygame.Rect(699,440,302,49)}


def challenge_choice_at(pos):
    return next((key for key,rect in CHOICES.items() if pos is not None and rect.collidepoint(pos)),None)


def draw_challenge(surface, mouse, challenge, name, now):
    fonts = get_holdem_fonts()
    veil = pygame.Surface(surface.get_size(),pygame.SRCALPHA)
    veil.fill((8,11,13,175))
    surface.blit(veil,(0,0))
    draw_translucent_panel(surface,PANEL,(25,29,28,255),
                           border_color=(208,150,77),border_width=2,radius=12)

    def centered(text,y,font_key='small',color=(231,216,184)):
        font=fonts[font_key]
        while len(text)>1 and font.size(text)[0]>PANEL.width-48:
            text=text[:-1]
        image=font.render(text,True,color)
        surface.blit(image,image.get_rect(center=(PANEL.centerx,y)))

    centered('CONFRONTATION',267,'title',(255,200,120))
    centered(name,315,'name')
    centered('Receptive to an apology' if challenge.can_appease else 'Unreceptive to an apology',
             363,'small',(143,198,139) if challenge.can_appease else (234,141,114))
    centered('If time runs out, the confrontation begins.',400,'tiny')
    for key,rect in CHOICES.items():
        draw_modern_button(surface,rect,'APOLOGIZE [1]' if key=='apologize' else 'FACE CHALLENGE [2]',
                           mouse,fonts['small'],enabled=True,
                           accent_color=(68,101,77) if key=='apologize' else (139,86,49))
    centered(f'{challenge.seconds_remaining(now)}s remaining',515,'tiny')
