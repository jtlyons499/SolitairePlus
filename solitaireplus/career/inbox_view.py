"""Career email overlay. Optional PNG skins are independent of message data."""
import pygame
from solitaireplus.app import state, paths
from solitaireplus.app.lazy import lazy
from solitaireplus.career import inbox, correspondence, duels
import copy
from solitaireplus.ui.image_cache import ImageCache
from solitaireplus.ui.text import get_font

window=lazy('solitaireplus.app.window')
fonts=lazy('solitaireplus.app.fonts')
sounds=lazy('solitaireplus.app.sounds')
career_saving=lazy('solitaireplus.career.career_saving')
hub=lazy('solitaireplus.career.hub_screen')
_art=ImageCache(paths.root(), maximum=64)
PANEL=pygame.Rect(133,64,1100,640)
BODY=pygame.Rect(555,153,650,455)
CLOSE=pygame.Rect(1045,642,160,42)
PREV=pygame.Rect(155,642,112,42)
NEXT=pygame.Rect(278,642,112,42)
UP=pygame.Rect(1159,163,36,32)
DOWN=pygame.Rect(1159,547,36,32)
REPLY=[pygame.Rect(570+i*208,609,198,30) for i in range(3)]
PAGE_SIZE=7
INK=(20,20,20)
SECONDARY_INK=(65,65,65)



def _skin(s,rect,name,fill,border=(200,210,195),width=1):
    image=_art.load('assets/career/email/'+name+'.png',rect.size)
    if image is None:
        pygame.draw.rect(s,fill,rect); pygame.draw.rect(s,border,rect,width)
    else:
        s.blit(image,rect)


def _button(s,rect,label,font=None,fit_reply=False):
    font=font or fonts.option_value_font
    hovered=state.game_mouse_pos is not None and rect.collidepoint(state.game_mouse_pos)
    _skin(s,rect,'button_hover' if hovered else 'button',(210,225,230) if hovered else (232,240,243))
    if fit_reply and font.size(label)[0]>rect.width-8:
        for size in (24,22,20,18,16):
            candidate=get_font(None,size)
            if candidate.get_height()<=rect.height-4:
                font=candidate
                if font.size(label)[0]<=rect.width-8: break
    t=font.render(_fit(label,font,rect.width-8),True,INK); s.blit(t,t.get_rect(center=rect.center))


def _arrow_button(s,rect,up):
    hovered=state.game_mouse_pos is not None and rect.collidepoint(state.game_mouse_pos)
    _skin(s,rect,'button_hover' if hovered else 'button',(210,225,230) if hovered else (232,240,243))
    x,y=rect.center; direction=-1 if up else 1
    pygame.draw.polygon(s,INK,[(x-8,y-4*direction),(x+8,y-4*direction),(x,y+5*direction)])


def _reply_tooltip(s,rect,label,font):
    lines=wrap(label,font,480)
    step=font.get_linesize()+2
    width=max(font.size(line)[0] for line in lines)+20
    height=len(lines)*step+16
    left=max(BODY.left,min(rect.centerx-width//2,BODY.right-width))
    box=pygame.Rect(left,rect.top-height-6,width,height)
    pygame.draw.rect(s,(245,240,224),box,border_radius=5)
    pygame.draw.rect(s,INK,box,1,border_radius=5)
    for i,line in enumerate(lines):
        s.blit(font.render(line,True,INK),(box.x+10,box.y+8+i*step))


def _rows():
    return [(pygame.Rect(155,153+i*66,385,59),m) for i,m in enumerate(state.career_inbox[state.career_inbox_page*PAGE_SIZE:state.career_inbox_page*PAGE_SIZE+PAGE_SIZE])]


from types import SimpleNamespace as _StateHolder
_ui_state = _StateHolder()
_ui_state._selected_index = -1


def _selected():
    messages = state.career_inbox
    key = state.career_inbox_selected
    if key is None: return None
    if 0 <= _ui_state._selected_index < len(messages) and messages[_ui_state._selected_index]['id'] == key:
        return messages[_ui_state._selected_index]
    for i, m in enumerate(messages):
        if m['id'] == key:
            _ui_state._selected_index = i
            return m
    _ui_state._selected_index = -1
    return None


def _save():
    try: career_saving.auto_save_career()
    except OSError: hub.career_hub_controls.show_message('Could not save inbox changes.',pygame.time.get_ticks())


def _select(m):
    state.career_inbox_selected=m['id']; state.career_inbox_body_scroll=0
    if not m['read']:
        m['read']=True; _save()


def open_inbox(selected=None):
    inbox.welcome(state)
    duels.expire(state)
    state.career_inbox_open=True; state.career_inbox_page=0; state.career_inbox_selected=None; state.career_inbox_body_scroll=0
    if selected:
        for i,m in enumerate(state.career_inbox):
            if m['id']==selected:
                state.career_inbox_page=i//PAGE_SIZE; _select(m); break


def _fit(text,font,width):
    if font.size(text)[0]<=width: return text
    while text and font.size(text+'...')[0]>width: text=text[:-1]
    return text+'...'


def wrap(value,font,width):
    """Respect paragraphs and split overlong words, including custom report text."""
    result=[]
    for paragraph in value.split('\n'):
        current=''
        for word in paragraph.split():
            trial=(current+' '+word).strip()
            if font.size(trial)[0]<=width: current=trial; continue
            if current: result.append(current); current=''
            while word and font.size(word)[0]>width:
                cut=len(word)
                while cut>1 and font.size(word[:cut])[0]>width: cut-=1
                result.append(word[:cut]); word=word[cut:]
            current=word
        result.append(current)
    return result


_ui_state._line_cache = None


def _message_lines(m,font):
    # Key on the actual text and font, not message ID: profiles can reuse IDs.
    body=m['body']
    if _ui_state._line_cache is not None and _ui_state._line_cache[0] is font and _ui_state._line_cache[1] == body:
        return _ui_state._line_cache[2]
    original_body = body
    # Old Windows fonts may lack the arrow glyphs; preserve the direction in a readable fallback.
    if hasattr(font,'metrics'):
        for char,replacement in [('↑','UP '),('↓','DOWN ')]:
            if char in body and not font.metrics(char)[0]: body=body.replace(char,replacement)
    lines = tuple(wrap(body,font,577))
    _ui_state._line_cache = (font, original_body, lines)
    return lines


def _limit(m,font):
    return max(0,len(_message_lines(m,font))-max(1,(BODY.bottom-18-235)//max(20,font.get_linesize()+2))) if m else 0


def _scroll(amount):
    state.career_inbox_body_scroll=max(0,min(_limit(_selected(),fonts.difficulty_detail_font),getattr(state,'career_inbox_body_scroll',0)+amount))


def _duel_unavailable(m):
    from solitaireplus.npc.manager import NPCS
    return duels.unavailable_reason(state, m, NPCS)


def draw():
    s=window.game_surface; font=fonts.difficulty_detail_font
    shade=pygame.Surface(s.get_size(),pygame.SRCALPHA); shade.fill((0,0,0,180)); s.blit(shade,(0,0))
    _skin(s,PANEL,'panel',(175,175,175),(45,45,45),3)
    title=fonts.option_label_font.render(f'CAREER EMAIL ({inbox.unread(state)} unread)',True,(255,226,120)); s.blit(title,title.get_rect(center=(683,104)))
    def line(text,x,y,color=INK,f=font): s.blit(f.render(text,True,color),(x,y))
    for rect,m in _rows():
        selected=m['id']==state.career_inbox_selected
        kind='row_selected' if selected else 'row_unread' if not m['read'] else 'row_normal'
        _skin(s,rect,kind,(220,231,243) if selected else (224,236,246) if not m['read'] else (239,241,244))
        line(_fit(('* ' if not m['read'] else '')+m['subject'],font,rect.width-16),rect.x+8,rect.y+6)
        line(_fit(m['sender']+('  |  '+m['date'] if m.get('date') else ''),font,rect.width-16),rect.x+8,rect.y+31,SECONDARY_INK)
    m=_selected()
    kind=m.get('kind','system') if m else 'system'
    if kind not in ('system','npc','notice','leaderboard','finance','spam','duel'): kind='system'
    # Per-message type skins let report windows use separate custom artwork.
    art=None
    if m and m.get('artwork'):
        name=correspondence.copy.artwork_name(m['artwork'])
        if name: art=_art.load('assets/career/email/'+name,BODY.size)
    if art is None: art=_art.load('assets/career/email/message_'+kind+'.png',BODY.size)
    if art is None and kind=='duel': art=_art.load('assets/career/email/message_system.png',BODY.size)
    if art is None: _skin(s,BODY,'message',(224,220,220))
    else: s.blit(art,BODY)
    if m:
        line(_fit(m['subject'],fonts.option_value_font,577),570,165,f=fonts.option_value_font)
        line(_fit('From: '+m['sender'],font,577),570,194,SECONDARY_INK)
        if m.get('date'): line(m['date'],570,215,SECONDARY_INK)
        lines=_message_lines(m,font); step=max(20,font.get_linesize()+2); capacity=max(1,(BODY.bottom-18-235)//step)
        limit=max(0,len(lines)-capacity); scroll=min(max(0,getattr(state,'career_inbox_body_scroll',0)),limit); state.career_inbox_body_scroll=scroll
        oldclip=s.get_clip(); s.set_clip(pygame.Rect(570,235,577,capacity*step))
        for i,value in enumerate(lines[scroll:scroll+capacity]): line(value,570,235+i*step)
        s.set_clip(oldclip)
        if limit:
            _arrow_button(s,UP,True); _arrow_button(s,DOWN,False)
            line(f'{scroll+1}/{limit+1}',1100,585,SECONDARY_INK)
        if m.get('kind') == 'duel':
            if m.get('duel_status') == 'pending':
                reason = _duel_unavailable(m)
                if reason: line(_fit(reason,font,REPLY[0].width-4),REPLY[0].x,REPLY[0].y+4)
                else: _button(s,REPLY[0],'Accept duel',font)
                _button(s,REPLY[1],'Decline',font)
            else: line('Duel status: '+m.get('duel_status','Unavailable'),570,616)
        elif m.get('replyable') and not m.get('reply'):
            hover=None
            for rect,label in zip(REPLY,(correspondence.copy.reply_label(k,m) for k,_,_ in correspondence.REPLIES)):
                _button(s,rect,label,font,fit_reply=True)
                if state.game_mouse_pos and rect.collidepoint(state.game_mouse_pos) and font.size(label)[0]>rect.width-8:
                    hover=(rect,label)
            if hover: _reply_tooltip(s,*hover,font)
        elif m.get('reply'):
            label=correspondence.copy.reply_label(m['reply'],m)
            line(_fit('Reply sent: '+label,font,620),570,616,INK)
    else: line('Select a message to read it.',570,180)
    _button(s,PREV,'Previous',font); _button(s,NEXT,'Next',font); _button(s,CLOSE,'Close')
    line(f'Page {state.career_inbox_page+1}/{max(1,(len(state.career_inbox)+PAGE_SIZE-1)//PAGE_SIZE)}',410,654)


def _page(amount):
    state.career_inbox_page=max(0,min(max(0,(len(state.career_inbox)-1)//PAGE_SIZE),state.career_inbox_page+amount))


def handle_event(event):
    if event.type==pygame.KEYDOWN:
        if event.key==pygame.K_ESCAPE: state.career_inbox_open=False
        elif event.key in (pygame.K_UP,pygame.K_PAGEUP): _scroll(-3 if event.key==pygame.K_UP else -12)
        elif event.key in (pygame.K_DOWN,pygame.K_PAGEDOWN): _scroll(3 if event.key==pygame.K_DOWN else 12)
        return
    pos=state.game_mouse_pos
    if event.type==pygame.MOUSEWHEEL:
        if pos is not None and pos[0]<BODY.left: _page(-event.y)
        else: _scroll(-event.y*3)
        return
    if event.type!=pygame.MOUSEBUTTONDOWN or pos is None: return
    if event.button in (4,5):
        if pos[0]<BODY.left: _page(-1 if event.button==4 else 1)
        else: _scroll(-3 if event.button==4 else 3)
        return
    if event.button!=1: return
    if CLOSE.collidepoint(pos): state.career_inbox_open=False
    elif PREV.collidepoint(pos): _page(-1)
    elif NEXT.collidepoint(pos): _page(1)
    elif UP.collidepoint(pos): _scroll(-3)
    elif DOWN.collidepoint(pos): _scroll(3)
    else:
        m=_selected()
        if m and m.get('kind') == 'duel' and m.get('duel_status') == 'pending':
            if REPLY[0].collidepoint(pos):
                if not _duel_unavailable(m): _launch_duel(m)
                return
            if REPLY[1].collidepoint(pos):
                if duels.decline(state,m): _save()
                return
        if m and m.get('replyable') and not m.get('reply'):
            for rect,option in zip(REPLY,correspondence.REPLIES):
                if rect.collidepoint(pos):
                    if correspondence.reply(state,m['id'],option[0]): sounds.audio.play_sound('button_click'); _save()
                    return
        for rect,m in _rows():
            if rect.collidepoint(pos): _select(m); break


def _launch_duel(m):
    from solitaireplus.npc.manager import NPCS
    from solitaireplus.games.cards import score_four_screen as sf
    from solitaireplus.app import state_names
    npc = next((n for n in NPCS if str(n.get('id')) == m.get('sender_id')),None)
    if npc is None or state.guest_mode or state.current_profile_slot is None or state.career_cash < m.get('wager',0):
        hub.career_hub_controls.show_message('Duel unavailable: check funds, opponent and save slot.',pygame.time.get_ticks()); return
    if duels.npc_balance(state,npc) < m.get('wager',0):
        hub.career_hub_controls.show_message('Opponent cannot afford this wager.',pygame.time.get_ticks()); return
    if m.get("duel_game") == "solitaire":
        _launch_solitaire_duel(m, npc); return
    if m.get("duel_game") in ('texas_holdem', 'five_card_draw', 'seven_card_stud'):
        _launch_poker_duel(m, npc); return
    previous = (state.career_cash,copy.deepcopy(state.career_mail_state),dict(m))
    if not duels.accept(state,m,npc): return
    try:
        sf.score_four_game.start_competitive_session(skill_tier=npc.get('skill_tier','mid'),rating=npc.get('career_ratings',{}).get('score_four'))
        if not career_saving.auto_save_career(accept_recovery=True): raise OSError('Save unavailable')
    except Exception:
        state.career_cash,state.career_mail_state,old = previous; m.clear(); m.update(old)
        hub.career_hub_controls.show_message('Duel could not start or save.',pygame.time.get_ticks()); return
    sf.score_four_game.duel_id=m['id']; sf.score_four_game.duel_wager=m['wager']
    state.score_four_opponent_npc=npc
    state.career_inbox_open=False; state.current_state=state_names.STATE_SCORE_FOUR


def _launch_solitaire_duel(m, npc):
    from solitaireplus.career.events import event_screen
    from solitaireplus.games.solitaire import head_to_head_screen
    from solitaireplus.app import state_names
    previous = (state.career_cash, copy.deepcopy(state.career_mail_state), dict(m))
    old_selection = (state.head_to_head_opponents, state.head_to_head_selected_index)
    if not duels.accept(state, m, npc): return
    try:
        state.head_to_head_opponents = [npc]
        state.head_to_head_selected_index = 0
        if not event_screen.begin_selected_head_to_head_race():
            raise RuntimeError('Race unavailable')
        event_screen.head_to_head_race.duel_id = m['id']
        if not career_saving.auto_save_career(accept_recovery=True): raise OSError('Save unavailable')
    except Exception:
        state.career_cash, state.career_mail_state, old = previous
        m.clear(); m.update(old)
        head_to_head_screen.restore_head_to_head_game_settings()
        event_screen.head_to_head_race.reset()
        state.head_to_head_opponents, state.head_to_head_selected_index = old_selection
        state.current_game_mode = 'career'
        state.current_state = state_names.STATE_CAREER_HUB
        state.career_event_has_activity = False
        hub.career_hub_controls.show_message('Duel could not start or save.', pygame.time.get_ticks()); return
    state.career_event_entry = None
    state.career_inbox_open = False



def _launch_poker_duel(m, npc):
    from solitaireplus.games.poker import holdem_screen, five_card_draw_screen, seven_card_stud_screen
    from solitaireplus.app import state_names
    starters = {"texas_holdem": holdem_screen.start_texas_holdem_session,
                "five_card_draw": five_card_draw_screen.start_five_card_draw_session,
                "seven_card_stud": seven_card_stud_screen.start_seven_card_stud_session}
    previous = (state.career_cash, copy.deepcopy(state.career_mail_state), dict(m))
    if not duels.accept(state, m, npc): return
    try:
        if not starters[m['duel_game']](starting_stack=m['wager'], opponents=[npc], duel_id=m['id']):
            raise RuntimeError('Poker duel unavailable')
        if not career_saving.auto_save_career(accept_recovery=True): raise OSError('Save unavailable')
    except Exception:
        state.career_cash, state.career_mail_state, original = previous
        m.clear(); m.update(original)
        state.current_state = state_names.STATE_CAREER_HUB
        state.career_event_has_activity = False
        hub.career_hub_controls.show_message('Duel could not start or save.', pygame.time.get_ticks()); return
    state.career_event_entry = None
    state.career_event_has_activity = False
    state.career_inbox_open = False
