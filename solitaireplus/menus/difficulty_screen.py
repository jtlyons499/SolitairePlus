"""Career solitaire variant and classic difficulty selection."""
import pygame
from random import Random
from solitaireplus.games.solitaire.card import Card
from solitaireplus.games.solitaire.deck import SUITS, RANKS, deal_tableau
from types import SimpleNamespace
from solitaireplus.app import state,state_names
from solitaireplus.app.settings import DIFFICULTY_RULES, solitaire_difficulty_description
from solitaireplus.app.lazy import lazy
from solitaireplus.games.solitaire.variants import RULE_TEXT, VariantBoard
from solitaireplus.games.solitaire import variant_screen as vs
from solitaireplus.ui.text import get_font
window=lazy('solitaireplus.app.window'); table=lazy('solitaireplus.games.solitaire.table'); free_play_select=lazy('solitaireplus.menus.free_play_select'); sounds=lazy('solitaireplus.app.sounds')
VARIANTS=('classic','yukon','stalactites')
LABELS=('Classic Solitaire','Yukon Solitaire','Stalactites Solitaire')
DIFFICULTIES=tuple((key, DIFFICULTY_RULES[key]['name'], solitaire_difficulty_description(key))
                   for key in ('easy','normal','hard','very_hard','extreme'))
variant='classic'; difficulty=1; step=1; expanded=False; info=False; preview=None
variant_rects=[pygame.Rect(25,155+i*82,305,65) for i in range(3)]
difficulty_rect=pygame.Rect(25,410,305,54)
difficulty_back_rect=pygame.Rect(25,700,170,48)
start_rect=pygame.Rect(560,635,440,70)
info_rect=pygame.Rect(1050,552,250,50)
step_rects=[pygame.Rect(25,410+i*60,305,50) for i in range(2)]
# Legacy names kept for imports by external tooling.
difficulty_easy_rect,difficulty_normal_rect,difficulty_hard_rect,difficulty_very_hard_rect,difficulty_extreme_rect=[pygame.Rect(25,464+i*42,305,42) for i in range(5)]
options_rects=(difficulty_easy_rect,difficulty_normal_rect,difficulty_hard_rect,difficulty_very_hard_rect,difficulty_extreme_rect)

def choose(value):
    global variant,expanded,info,preview
    variant=value; expanded=False; info=False; preview=None


def menu_button(surface,rect,label,selected=False):
    hovered=state.game_mouse_pos is not None and rect.collidepoint(state.game_mouse_pos)
    name='button_selected.png' if selected else 'button_hover.png' if hovered else 'button_normal.png'
    image=vs.asset_image('ui/solitaire_select/'+name,rect.size) or vs.asset_image('ui/menu_ui/'+name,rect.size)
    if image is None: vs.button(surface,rect,label,selected); return
    surface.blit(image,rect)
    t=get_font(None,28).render(label,True,(255,255,245)); surface.blit(t,t.get_rect(center=rect.center))


def draw():
    global preview
    s=window.game_surface; s.fill((24,34,31))
    bg=vs.asset_image('ui/solitaire_select/background.png',s.get_size()) or vs.asset_image('ui/solitaire_difficulty.png',s.get_size())
    if bg: s.blit(bg,(0,0))
    t=get_font(None,78).render('PLAY SOLITAIRE',True,(232,211,165)); s.blit(t,t.get_rect(center=(683,72)))
    for v,r,label in zip(VARIANTS,variant_rects,LABELS): menu_button(s,r,label,v==variant)
    panel=pygame.Rect(355,150,975,465); pygame.draw.rect(s,(34,51,44),panel,border_radius=10); pygame.draw.rect(s,(180,164,120),panel,2,border_radius=10)
    preview_title = 'Classic Solitaire (Klondike)' if variant == 'classic' else LABELS[VARIANTS.index(variant)]
    vs.text(s, preview_title, (385, 170), 38)
    if info:
        rules=RULE_TEXT.get(variant,('Build foundations from Ace to King by suit.','Build tableau columns downward in alternating colors.','Only Kings can fill empty columns.','Draw cards from the stock when necessary.'))
        for i,line in enumerate(rules): vs.text(s,line,(385,235+i*43),29)
    elif (shot:=vs.asset_image('ui/solitaire_select/preview_'+('klondike' if variant=='classic' else variant)+'.png',(640,360))) is not None:
        s.blit(shot,(522,190))
    else:
        # Miniature of the actual board layout, using the shared card art.
        if preview is None:
            deck=[Card(s,r) for s in SUITS for r in RANKS]
            Random(314).shuffle(deck)
            if variant=='classic':
                preview=SimpleNamespace(variant='classic',tableau=deal_tableau(deck),foundations=[[] for _ in range(4)],reserve=[])
                preview.pile=lambda k,i: {'t':preview.tableau,'f':preview.foundations}[k][i]
            else: preview=VariantBoard(variant,step,deck)
        for k,i,j,r in vs.layout(preview):
            target=pygame.Rect(480+int(r.x*.51),205+int(r.y*.43),int(r.w*.43),int(r.h*.43))
            p=preview.pile(k,i); vs.draw_card(s,table.game,p[j] if j>=0 else None,target)
        if variant=='classic':
            back=table.game.get_card_back_surface(); s.blit(pygame.transform.smoothscale(back,(52,72)),(490,226)); pygame.draw.rect(s,(160,177,159),pygame.Rect(550,226,52,72),2)
    menu_button(s,info_rect,'Show Preview' if info else 'How to Play')
    if variant=='classic':
        menu_button(s,difficulty_rect,DIFFICULTIES[difficulty][1])
        arrow=vs.asset_image('ui/solitaire_select/arrow_down.png',(24,24))
        if arrow: s.blit(arrow,(296,425))
        else: pygame.draw.polygon(s,(230,230,220),[(297,431),(317,431),(307,443)])
        if expanded:
            for i,r in enumerate(options_rects): menu_button(s,r,DIFFICULTIES[i][1],i==difficulty)
        else:
            bounds=pygame.Rect(25,474,305,160)
            panel_image=vs.asset_image('ui/solitaire_select/difficulty_panel.png',bounds.size)
            if panel_image: s.blit(panel_image,bounds)
            else:
                shade=pygame.Surface(bounds.size,pygame.SRCALPHA); shade.fill((20,20,20,90)); s.blit(shade,bounds); pygame.draw.rect(s,(200,195,165),bounds,2)
            for i,line in enumerate(DIFFICULTIES[difficulty][2]): vs.text(s,line,(35,480+i*30),27)
    elif variant=='stalactites':
        for i,r in enumerate(step_rects): menu_button(s,r,f'Build by {i+1}',step==i+1)
    menu_button(s,difficulty_back_rect,'Back'); menu_button(s,start_rect,'START GAME',True)


def handle_event(event):
    global difficulty,expanded,info,step,preview
    if event.type!=pygame.MOUSEBUTTONDOWN or event.button!=1 or state.game_mouse_pos is None:return
    pos=state.game_mouse_pos
    if any(r.collidepoint(pos) for r in [*variant_rects,difficulty_back_rect,start_rect,info_rect,*((difficulty_rect,*options_rects) if variant=="classic" else step_rects if variant=="stalactites" else ())]): sounds.audio.play_sound("button_click")
    if variant=='classic' and expanded:
        for i,r in enumerate(options_rects):
            if r.collidepoint(pos): difficulty=i; expanded=False; return
        expanded=False
        if difficulty_rect.collidepoint(pos):return
    for v,r in zip(VARIANTS,variant_rects):
        if r.collidepoint(pos):
            choose(v)
            return
    if variant=='classic' and difficulty_rect.collidepoint(pos): expanded=True; return
    if variant=='stalactites':
        for i,r in enumerate(step_rects):
            if r.collidepoint(pos):step=i+1;preview=None;return
    if info_rect.collidepoint(pos):info=not info;return
    if difficulty_back_rect.collidepoint(pos):
        if state.current_game_mode=='career':
            state.pending_career_activity_index=None;state.pending_career_activity_type=None;state.pending_career_challenge_id=None
            table.game.clear_challenge();state.current_state=state_names.STATE_CAREER_HUB
        elif state.current_game_mode=='free':
            free_play_select.finish_free_play_sandbox(); state.current_state=state_names.STATE_FREE_PLAY_SELECT
        else:state.current_state=state_names.STATE_MODE_SELECT
        choose("classic")
    elif start_rect.collidepoint(pos):
        if variant=='classic':
            table.game.set_difficulty(DIFFICULTIES[difficulty][0]);table.game.new_game();state.current_state=state_names.STATE_PLAYING
        else:vs.start(variant,step)
        choose("classic")

draw_difficulty_screen=draw
