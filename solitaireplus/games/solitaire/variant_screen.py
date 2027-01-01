"""Interactive Yukon and Stalactites table, sharing the classic reward pipeline."""
from solitaireplus.games.poker.card_art import card_face_source, poker_card_back
from solitaireplus.ui.artwork import quality, scale_artwork
import pygame
from solitaireplus.games.solitaire.variants import VariantBoard, pause_round, resume_round
from solitaireplus.app import state, state_names, paths
from solitaireplus.app.lazy import lazy
from solitaireplus.ui.text import get_font
from solitaireplus.games.solitaire.card import CARD_WIDTH, CARD_HEIGHT
window=lazy('solitaireplus.app.window')
table=lazy('solitaireplus.games.solitaire.table')
free=lazy('solitaireplus.menus.free_play_select')
sounds=lazy('solitaireplus.app.sounds')
buttons=lazy('solitaireplus.ui.buttons')
fonts=lazy('solitaireplus.app.fonts')

MENU=pygame.Rect(10,588,56,56)
HINT=pygame.Rect(10,648,56,56)
UNDO=pygame.Rect(10,708,56,56)
PAUSE=[pygame.Rect(533,300+i*75,300,55) for i in range(4)]
YES=pygame.Rect(540,400,135,50)
NO=pygame.Rect(695,400,135,50)


def start(variant,step=1):
    g=table.game
    g.clear_challenge(); g.set_difficulty('normal')
    from solitaireplus.games.solitaire.assist import DEAL_MODE_VERIFIED
    if g.deal_mode == DEAL_MODE_VERIFIED:
        from solitaireplus.games.solitaire.verified_variants import build_board
        g.variant_board=build_board(variant,step)
    else:
        g.variant_board=VariantBoard(variant,step)
    g.variant_selection=None; g.variant_hint=None; g.variant_prompt=None; g.variant_drag=None
    g.variant_press=None; g.variant_last_click=None; g.variant_hint_notice=""
    g.round_won=False; g.round_summary=None; g.victory_animation=None
    g.auto_solving=False; g.round_start_ticks=pygame.time.get_ticks(); g.variant_pause_ticks=None
    g.move_count=0
    state.game_pause_menu_open=False; state.confirm_return_to_menu=False
    state.current_state=state_names.STATE_PLAYING
    sounds.audio.play_sound('card_shuffle')


def active(game=None):
    if game is None: game=table.game
    return isinstance(getattr(game,'variant_board',None), VariantBoard)


def text(surface,label,pos,size=28,color=(245,245,235)):
    image=get_font(None,size).render(label,True,color); surface.blit(image,pos)


def button(surface,rect,label,selected=False):
    pygame.draw.rect(surface,(100,83,48) if selected else (39,66,56),rect,border_radius=6)
    pygame.draw.rect(surface,(225,202,150),rect,2,border_radius=6)
    t=get_font(None,28).render(label,True,(255,255,245)); surface.blit(t,t.get_rect(center=rect.center))


def layout(board):
    # Fits the 1366x768 logical canvas even with 52 cards in one column.
    entries=[]; w,h=120,168
    for kind,piles,x0,spacing,y in [('f',board.foundations,760,145,48),('t',board.tableau,95,155 if len(board.tableau)==8 else 185,246)]:
        for i,p in enumerate(piles):
            x=x0+i*spacing
            if kind=='f':
                entries.append((kind,i,len(p)-1,pygame.Rect(x,y,w,h)))
            elif not p: entries.append((kind,i,-1,pygame.Rect(x,y,w,h)))
            else:
                stride=min(48, max(1,(748-y-h)//max(1,len(p)-1)))
                for j in range(len(p)): entries.append((kind,i,j,pygame.Rect(x,y+j*stride,w,h)))
    if board.variant=='stalactites':
        for i,p in enumerate(board.reserve): entries.append(('r',i,len(p)-1,pygame.Rect(95+i*145,48,w,h)))
    return entries


_scaled_cards = {}

def draw_card(surface,game,card,rect):
    if card is None:
        pygame.draw.rect(surface,(160,177,159),rect,2,border_radius=6); return
    image=card_face_source(game, game.get_card_image_key(card)) if card.face_up else poker_card_back(game)
    key=(id(image),rect.size)
    if key not in _scaled_cards:
        if len(_scaled_cards)>=256: _scaled_cards.clear()
        _scaled_cards[key]=(image,pygame.transform.smoothscale(image,rect.size))
    surface.blit(_scaled_cards[key][1],rect)


def draw():
    g=table.game; b=g.variant_board; s=window.game_surface
    if g.felt_surface is not None: s.blit(g.felt_surface,(0,0))
    else: s.fill((30,85,55))
    text(s,('YUKON SOLITAIRE' if b.variant=='yukon' else f'STALACTITES SOLITAIRE  |  BUILD BY {b.step}'),(20,15),32)
    elapsed = g.round_summary['elapsed_seconds'] if g.round_won and g.round_summary else g.get_elapsed_seconds()
    text(s,f'Moves: {b.moves}   Time: {elapsed//60:02}:{elapsed%60:02}',(930,8),26)
    text(s,'FOUNDATIONS',(760,25),23)
    if getattr(b,'verified_deal',False):
        text(s,'VERIFIED SOLVABLE',(20,52),20)
    if b.variant=='stalactites': text(s,'RESERVE',(95,219),23)
    entries=layout(b)
    drag=g.variant_drag
    pos=state.game_mouse_pos
    moving=[]
    for k,i,j,r in entries:
        p=b.pile(k,i)
        if drag and (k,i)==drag[:2] and j>=drag[2]:
            moving.append((p[j],r)); continue
        draw_card(s,g,p[j] if j>=0 else None,r)
        if k=='f' and b.variant=='stalactites': text(s,f'{len(p)}/13',(r.x,r.bottom+3),24)
        if (k,i,j)==g.variant_selection or (g.variant_hint and ((k,i,j)==g.variant_hint[0] or (k,i)==g.variant_hint[1])):
            pygame.draw.rect(s,(255,220,90),r,3,border_radius=6)
    for r,name in [(MENU,'menu'),(HINT,'hint'),(UNDO,'undo')]:
        pygame.draw.rect(s,(70,120,85) if pos and r.collidepoint(pos) else (50,110,75),r)
        pygame.draw.rect(s,(255,255,255),r,2)
        icon=asset_image('ui/gameplay/'+name+'_button_icon.png',(32,32))
        if icon: s.blit(icon,icon.get_rect(center=r.center))
    if moving and pos and g.variant_press:
        dx=pos[0]-g.variant_press[1][0]; dy=pos[1]-g.variant_press[1][1]
        for card,r in moving: draw_card(s,g,card,r.move(dx,dy))
    if g.variant_hint_notice: text(s,g.variant_hint_notice,(90,730),23)
    elif not g.round_won and not b.legal_moves(): text(s,'No legal moves. Undo or restart.',(90,730),23)
    if g.round_won:
        g.update_victory_animation()
        g.draw_victory_animation()
        return
    if g.variant_prompt:
        shade=pygame.Surface(s.get_size(),pygame.SRCALPHA); shade.fill((0,0,0,150)); s.blit(shade,(0,0))
        if g.variant_prompt=='pause':
            pygame.draw.rect(s,(35,85,60),pygame.Rect(443,210,480,405)); pygame.draw.rect(s,(255,255,255),pygame.Rect(443,210,480,405),3)
            title=fonts.options_title_font.render('PAUSED',True,(255,255,255)); s.blit(title,title.get_rect(center=(683,260)))
            for r,label in zip(PAUSE,['Resume','Options','Return to Career' if state.current_game_mode=='career' else 'Return to Free Play' if state.current_game_mode=='free' else 'Return to Menu','Restart Hand']): buttons.draw_button(r,label)
        else:
            pygame.draw.rect(s,(30,50,43),pygame.Rect(440,285,480,190),border_radius=12)
            text(s,'Abandon this game?' if g.variant_prompt=='return' else 'Restart the same deal?',(510,330),34)
            button(s,YES,'Yes'); button(s,NO,'Cancel')


_images={}
def asset_image(name,size):
    key=(name,size,quality())
    if key not in _images:
        path=paths.asset(name)
        if not path.is_file(): return None
        try: _images[key]=scale_artwork(pygame.image.load(str(path)).convert_alpha(),size)
        except (pygame.error,OSError): return None
    return _images[key]


def complete():
    g=table.game; b=g.variant_board
    if not b.won or g.round_won: return
    g.move_count=b.moves; elapsed=g.get_elapsed_seconds(); score=g.calculate_round_score(elapsed)
    g.round_won=True
    g.round_summary={'moves':b.moves,'elapsed_seconds':elapsed,**score,'score':score['total_score'],
                     'xp_earned':g.calculate_round_xp(score['total_score']),'remark':g.get_round_remark(elapsed),
                     'difficulty':'normal','challenge_id':None,'reward_multiplier':1.0,'stock_passes':1,'variant':b.variant}
    sounds.audio.play_sound('celebration_1')
    start_victory(g)


def start_victory(g, debug=False):
    """Cascade the actual variant deck from its own foundation positions."""
    b = g.variant_board
    rects = [r for k,i,j,r in layout(b) if k == 'f']
    foundations = b.foundations
    if debug:
        # Debug wins can occur mid-deal: gather every card exactly once.
        foundations = [list(pile) for pile in b.foundations]
        remaining = [card for pile in b.tableau + b.reserve for card in pile]
        for index, card in enumerate(remaining):
            foundations[index % 4].append(card)
    g.variant_drag = None
    g.variant_press = None
    g.variant_selection = None
    g.variant_hint = None
    g.variant_prompt = None
    g.variant_hint_notice = ''
    g.start_victory_animation(foundations, rects)


def request_hint(g,b):
    g.variant_hint=b.suggest_move(g.variant_hint)
    g.variant_hint_notice='' if g.variant_hint else 'No fresh hint. Try another move or undo.'


def commit(g,b,source,dest):
    pile=b.pile(source[0],source[1]); flips=source[0]=='t' and source[2]>0 and not pile[source[2]-1].face_up
    if not b.move(source,dest): return False
    sounds.audio.play_sound('card_move')
    if flips: sounds.audio.play_sound('card_flip')
    g.variant_selection=None; g.variant_hint=None; g.variant_hint_notice=''; g.variant_last_click=None
    complete(); return True


def handle_event(event):
    g=table.game; b=g.variant_board
    if g.round_won: return
    pos=state.game_mouse_pos
    if event.type==pygame.KEYDOWN:
        if event.key==pygame.K_ESCAPE:
            now=pygame.time.get_ticks()
            if g.variant_prompt=='pause':
                g.variant_prompt=None; resume_round(g,now)
            else:
                g.variant_prompt='pause'; pause_round(g,now)
            g.variant_press=None; g.variant_drag=None
        elif event.key==pygame.K_h and not g.variant_prompt: request_hint(g,b); sounds.audio.play_sound('button_click')
        return
    if event.type==pygame.MOUSEMOTION and g.variant_press and pos and not g.variant_prompt:
        source,origin=g.variant_press
        if source and (abs(pos[0]-origin[0])+abs(pos[1]-origin[1])>=5):
            if b.movable(source): g.variant_drag=source
        return
    def hit_at():
        return next(((k,i,j) for k,i,j,r in reversed(layout(b)) if r.collidepoint(pos)),None) if pos else None
    if event.type==pygame.MOUSEBUTTONUP and event.button==1:
        press=g.variant_press; drag=g.variant_drag; g.variant_press=None; g.variant_drag=None
        if not press or g.variant_prompt or not pos: return
        hit=hit_at()
        if drag:
            if hit and hit[:2]!=drag[:2]: commit(g,b,drag,hit[:2])
            return
        if not hit: g.variant_selection=None; return
        now=pygame.time.get_ticks(); last=g.variant_last_click
        if last and last[0]==hit and now-last[1]<=350:
            g.variant_last_click=None
            dest=next((d for src,d in b.legal_moves() if src==hit and d[0]=='f'),None)
            if dest and commit(g,b,hit,dest): return
        else: g.variant_last_click=(hit,now)
        if g.variant_selection and g.variant_selection!=hit and commit(g,b,g.variant_selection,hit[:2]): return
        g.variant_selection=hit if b.movable(hit) else None
        return
    if event.type!=pygame.MOUSEBUTTONDOWN or event.button!=1 or not pos: return
    g.variant_press=None; g.variant_drag=None
    if g.variant_prompt:
        sounds.audio.play_sound('button_click')
        if g.variant_prompt=='pause':
            if PAUSE[0].collidepoint(pos): g.variant_prompt=None; resume_round(g,pygame.time.get_ticks())
            elif PAUSE[1].collidepoint(pos):
                g.variant_prompt=None; state.options_return_state=state_names.STATE_PLAYING; state.current_state=state_names.STATE_OPTIONS
            elif PAUSE[2].collidepoint(pos): g.variant_prompt='return'
            elif PAUSE[3].collidepoint(pos): g.variant_prompt='restart'
        elif NO.collidepoint(pos): g.variant_prompt='pause'
        elif YES.collidepoint(pos):
            if g.variant_prompt=='restart':
                b.restart(); g.round_start_ticks=pygame.time.get_ticks(); g.variant_pause_ticks=None; g.variant_selection=None; g.variant_hint=None; g.variant_last_click=None; g.variant_hint_notice=''; sounds.audio.play_sound('card_shuffle')
            else:
                g.variant_board=None; g.variant_pause_ticks=None
                state.pending_career_activity_index=None; state.pending_career_activity_type=None; state.pending_career_challenge_id=None
                if state.current_game_mode=='career': state.current_state=state_names.STATE_CAREER_HUB
                elif state.current_game_mode=='free': free.leave_free_play_game()
                else: state.current_state=state_names.STATE_MENU
            g.variant_prompt=None
        return
    if MENU.collidepoint(pos): sounds.audio.play_sound('button_click'); g.variant_prompt='pause'; pause_round(g,pygame.time.get_ticks()); return
    if HINT.collidepoint(pos): sounds.audio.play_sound('button_click'); request_hint(g,b); return
    if UNDO.collidepoint(pos):
        sounds.audio.play_sound('button_click')
        if b.undo(): sounds.audio.play_sound('card_move')
        g.variant_selection=None; g.variant_hint=None; g.variant_last_click=None; g.variant_hint_notice=''; return
    g.variant_press=(hit_at(),pos)
