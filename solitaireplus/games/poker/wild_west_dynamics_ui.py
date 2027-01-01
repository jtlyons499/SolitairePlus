"""One compact, optional intervention prompt for NPC-only conflicts."""
import pygame
from solitaireplus.games.poker.holdem_ui_state import get_holdem_fonts
from solitaireplus.games.poker.holdem_ui_widgets import draw_modern_button, draw_translucent_panel

PANEL=pygame.Rect(353,240,660,284)
CHOICE_RECTS={
    'calm':pygame.Rect(378,375,300,46),
    'neutral':pygame.Rect(688,375,300,46),
    'support_source':pygame.Rect(378,431,300,46),
    'support_target':pygame.Rect(688,431,300,46),
}


def choice_at(pos):
    if pos is None:
        return None
    return next((choice for choice,rect in CHOICE_RECTS.items() if rect.collidepoint(pos)),None)


def draw_standoff(surface,mouse,source,target,seconds):
    fonts=get_holdem_fonts()
    veil=pygame.Surface(surface.get_size(),pygame.SRCALPHA)
    veil.fill((8,11,13,130))
    surface.blit(veil,(0,0))
    draw_translucent_panel(surface,PANEL,(25,29,28,255),border_color=(208,150,77),border_width=2,radius=12)
    def centered(value,y,kind='small',color=(231,216,184)):
        font=fonts[kind]
        image=font.render(value,True,color)
        # Long custom NPC names must remain within the prompt.
        if image.get_width()>PANEL.width-35:
            value=value[:max(1,int(len(value)*(PANEL.width-45)/image.get_width()))]+'…'
            image=font.render(value,True,color)
        surface.blit(image,image.get_rect(center=(PANEL.centerx,y)))
    centered('NPC STANDOFF',272,'title',(255,207,130))
    centered(f'{source} vs. {target}',314,'name')
    centered('Intervene or remain neutral.',347)
    labels={'calm':'CALM BOTH','neutral':'STAY OUT',
            'support_source':f'SUPPORT {source.split()[0]}','support_target':f'SUPPORT {target.split()[0]}'}
    for key,rect in CHOICE_RECTS.items():
        draw_modern_button(surface,rect,labels[key],mouse,fonts['small'],enabled=True,
                           accent_color=(136,94,48) if key!='neutral' else (65,79,76))
    centered(f'Neutral in {max(0,seconds)}s',500,'tiny')
