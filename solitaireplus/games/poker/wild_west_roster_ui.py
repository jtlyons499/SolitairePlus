"""Paged roster selection on the fixed logical Wild West surface."""
import pygame
from solitaireplus.app import paths
from solitaireplus.games.poker.wild_west_dealing_ui import text, PANEL, ROSTER_BUTTON
from solitaireplus.games.poker.wild_west_skin import button
from solitaireplus.games.poker.holdem_ui_widgets import draw_translucent_panel
from solitaireplus.games.poker.wild_west_roster import DEFAULT_IDS

MODE_RECTS={mode:pygame.Rect(218+i*309,192,295,42)
            for i,mode in enumerate(('default','random','custom'))}
ROWS=tuple(pygame.Rect(218+(i%2)*464,250+(i//2)*58,450,53) for i in range(8))
PREV=pygame.Rect(218,544,105,36)
NEXT=pygame.Rect(332,544,105,36)
REROLL=pygame.Rect(218,544,219,36)
BACK=pygame.Rect(854,544,139,36)
APPLY=pygame.Rect(1007,544,140,36)


def roster_click(selector,pos):
    if pos is None: return None
    for mode,rect in MODE_RECTS.items():
        if rect.collidepoint(pos):
            selector.choose_mode(mode)
            return None
    ids=selector.visible_ids
    if selector.mode=='random' and REROLL.collidepoint(pos):
        selector.reroll()
        return None
    for identity,rect in zip(ids[selector.page*8:selector.page*8+8],ROWS):
        if rect.collidepoint(pos):
            selector.toggle(identity)
            return None
    if selector.mode=='custom' and PREV.collidepoint(pos):
        selector.page=max(0,selector.page-1)
    elif selector.mode=='custom' and NEXT.collidepoint(pos):
        selector.page=min((len(ids)-1)//8,selector.page+1)
    elif BACK.collidepoint(pos): return 'back'
    elif APPLY.collidepoint(pos) and selector.ready: return 'apply'
    return None


def draw_roster(surface,mouse,selector):
    from solitaireplus.npc.game_portraits import get_npc_portrait_surface
    draw_translucent_panel(surface,PANEL,(21,28,31,255),border_color=(185,140,73),border_width=2,radius=12)
    text(surface,'SELECT OUTLAWS',218,140,'title')
    ids=selector.visible_ids
    for mode,rect in MODE_RECTS.items():
        enabled=mode!='default' or all(i in selector.records for i in DEFAULT_IDS)
        button(surface,rect,mode.upper(),mouse,enabled,mode==selector.mode)
        if mode==selector.mode:
            pygame.draw.rect(surface,(237,192,96),rect,3,border_radius=7)
    selected=DEFAULT_IDS if selector.mode=='default' else selector.selected if selector.mode=='custom' else selector.random_ids
    for identity,rect in zip(ids[selector.page*8:selector.page*8+8],ROWS):
        row=selector.records[identity]
        chosen=identity in selected
        pygame.draw.rect(surface,(48,61,49) if chosen else (34,42,44),rect,border_radius=7)
        pygame.draw.rect(surface,(232,189,98) if chosen else (93,102,103),rect,2,border_radius=7)
        npc=dict(row)
        if npc.get('portrait'): npc['portrait']=str(paths.resolve(npc['portrait']))
        try:
            portrait=get_npc_portrait_surface(npc,44)
            if portrait is not None:
                surface.blit(portrait,(rect.x+5,rect.y+4))
        except (pygame.error,OSError,AttributeError,KeyError,TypeError,ValueError):
            pass
        from solitaireplus.games.poker.wild_west_skin import text_fit,saloon_fonts
        text_fit(surface,row['name'],pygame.Rect(rect.x+57,rect.y+3,rect.w-160,24),saloon_fonts()['small'])
        text_fit(surface,row['disposition'],pygame.Rect(rect.x+57,rect.y+28,rect.w-160,20),saloon_fonts()['tiny'])
        if chosen: text(surface,'SELECTED',rect.right-95,rect.y+18,'tiny')
    message={'default':'Original four outlaws','random':'Preview: these four outlaws will be seated on Apply.',
             'custom':f'{len(selector.selected)}/4 selected • click a character to add or remove'}[selector.mode]
    text(surface,message,218,496,'small')
    if selector.mode=='random':
        button(surface,REROLL,'RE-ROLL',mouse)
    elif selector.mode=='custom':
        button(surface,PREV,'PREV',mouse,selector.page>0)
        button(surface,NEXT,'NEXT',mouse,(selector.page+1)*8<len(ids))
        text(surface,f'Page {selector.page+1}/{(len(ids)+7)//8}',450,553,'tiny')
    button(surface,BACK,'BACK',mouse)
    button(surface,APPLY,'APPLY',mouse,selector.ready)
