"""Polished Wild West-only overlays on the unchanged production Hold'em table.

Coordinates are in the game's fixed 1366x768 logical surface, independent of
window scaling. All text and buttons use the standard production poker widgets.
"""
from __future__ import annotations
import pygame
from solitaireplus.app import state
from solitaireplus.games.poker.wild_west_inspection import live_relations, trait_adjectives

from solitaireplus.games.poker.holdem_ui_state import get_holdem_fonts
from solitaireplus.games.poker.holdem_ui_widgets import (
    draw_modern_button, draw_holdem_glossy_button, draw_translucent_panel, blit_text_fit,
)
from solitaireplus.games.poker.wild_west_saloon import ACTIONS, DIRECT_ADDITIONS, DISCUSS_ACTIONS, action_available
from solitaireplus.games.poker.wild_west_journal import relationship_label
from solitaireplus.games.poker.wild_west_dialogue import dialogue_message
from solitaireplus.games.poker.wild_west_view import betting_button_labels
from solitaireplus.games.poker.wild_west_skin import texture_status
from solitaireplus.games.poker.wild_west_table_talk import available as table_available, label as table_label, short_name
from solitaireplus.games.poker.wild_west_dialogue_contract import TABLE_ACTIONS, SONG_IDS
from solitaireplus.games.poker.wild_west_reactions import disposition_for, npc_record

FOLD_RECT = pygame.Rect(940, 622, 88, 40)
CHECK_RECT = pygame.Rect(1034, 622, 82, 40)
CALL_RECT = pygame.Rect(1122, 622, 88, 40)
RAISE_RECT = pygame.Rect(1216, 622, 113, 40)
WW_FEED_RECT = pygame.Rect(18, 568, 410, 182)
WW_AMMO_RECT = pygame.Rect(18, 530, 410, 32)
WW_FEED_TABS = {'log':pygame.Rect(30,578,100,28),
                'chat':pygame.Rect(138,578,76,28),
                'quick':pygame.Rect(222,578,110,28)}
SALOON_TALK_RECT = WW_FEED_TABS['quick']
WW_FEED_INNER = pygame.Rect(30,614,386,124)
CHAT_PANEL = pygame.Rect(230, 112, 650, 535)
CHAT_CLOSE = pygame.Rect(CHAT_PANEL.right-40,CHAT_PANEL.y+12,28,28)
CHAT_TABS = {k:pygame.Rect(CHAT_PANEL.x+15+i*155,CHAT_PANEL.y+51,150,34)
             for i,k in enumerate(('direct','about','table','relationships'))}
TABLE_RECTS={k:pygame.Rect(CHAT_PANEL.x+16+(i%2)*309,CHAT_PANEL.y+140+(i//2)*66,300,54) for i,k in enumerate(TABLE_ACTIONS)}
HYPNOTIZE_RECT=pygame.Rect(CHAT_PANEL.x+16,CHAT_PANEL.y+409,300,54)
SONG_RECTS={k:pygame.Rect(CHAT_PANEL.x+16+(i%2)*309,CHAT_PANEL.y+140+(i//2)*66,300,54) for i,k in enumerate(SONG_IDS)}
SONG_BACK=pygame.Rect(CHAT_PANEL.x+16,CHAT_PANEL.y+365,140,40)
CHAT_TARGET_RECTS = tuple(pygame.Rect(CHAT_PANEL.x+16+i*155,CHAT_PANEL.y+123,150,36)
                          for i in range(4))
SUBJECT_RECTS = tuple(pygame.Rect(CHAT_PANEL.x+16+i*155,CHAT_PANEL.y+200,150,36)
                      for i in range(4))
DIRECT_LABELS={a.key:a.label for a in ACTIONS if a.key!='joke'}
DIRECT_LABELS.update(DIRECT_ADDITIONS)
DIRECT_LABELS.update(whiskey='Offer Whiskey ($5)',reload='Reload Revolver')
DIRECT_RECTS={k:pygame.Rect(CHAT_PANEL.x+16+(i%3)*205,CHAT_PANEL.y+187+(i//3)*52,197,43)
              for i,k in enumerate(DIRECT_LABELS)}
INFLUENCE_RECTS={k:pygame.Rect(CHAT_PANEL.x+16+(i%3)*205,CHAT_PANEL.y+293+(i//3)*51,197,43)
                 for i,k in enumerate(DISCUSS_ACTIONS)}
HUD_RECT = pygame.Rect(17, 8, 420, 79)
DRAW_PANEL = pygame.Rect(315, 194, 736, 369)
DRAW_CONFIRM_RECT = pygame.Rect(432, 486, 226, 49)
DRAW_CANCEL_RECT = pygame.Rect(710, 486, 226, 49)
PORTRAIT_RECTS = tuple(pygame.Rect(x - 52, y, 72, 72)
                       for x, y in ((180,325), (450,120), (900,120), (1090,325)))


def get_action_at(pos):
    if pos is None:
        return None
    for key, rect in (('fold', FOLD_RECT), ('check', CHECK_RECT), ('call', CALL_RECT), ('raise', RAISE_RECT)):
        if rect.collidepoint(pos):
            return key
    return None


def get_chat_at(pos, target_index=0, mode='direct'):
    """Hidden tabs have no active hitboxes."""
    if pos is None or not CHAT_PANEL.collidepoint(pos):
        return None
    if CHAT_CLOSE.collidepoint(pos):
        return ('close', None)
    for tab,rect in CHAT_TABS.items():
        if rect.collidepoint(pos):
            return ('tab',tab)
    if mode in ('direct','about'):
        for idx,rect in enumerate(CHAT_TARGET_RECTS):
            if rect.collidepoint(pos):
                return ('target',idx)
    if mode=='about':
        for idx,rect in enumerate(SUBJECT_RECTS):
            if rect.collidepoint(pos):
                return ('subject',idx)
    if mode=='songs':
        if SONG_BACK.collidepoint(pos): return ('tab','table')
        for key,rect in SONG_RECTS.items():
            if rect.collidepoint(pos): return ('song',key)
    if mode=='table':
        if HYPNOTIZE_RECT.collidepoint(pos): return ('table_action','hypnotize')
        for key,rect in TABLE_RECTS.items():
            if rect.collidepoint(pos): return ('table_action',key)
    actions=DIRECT_RECTS if mode=='direct' else INFLUENCE_RECTS if mode=='about' else {}
    for action,rect in actions.items():
        if rect.collidepoint(pos):
            return ('action',action)
    return ('inside',None)


def _text(surface, text, x, y, *, color=(237, 224, 192), size='small'):
    img = get_holdem_fonts()[size].render(text, True, color)
    surface.blit(img, (x, y))


def _bar(surface, x, y, w, value, color):
    rect = pygame.Rect(x, y, w, 7)
    pygame.draw.rect(surface, (63, 65, 67), rect, border_radius=3)
    value = max(0, min(100, value))
    if value:
        pygame.draw.rect(surface, color, (x, y, round(w * value / 100), 7), border_radius=3)


def _wrap(text, font, width, max_lines=None):
    """Word-wrap at native font resolution. Never squash to unreadable size."""
    if '\n' in str(text):
        lines=[]
        for paragraph in str(text).split('\n'):
            lines.extend(_wrap(paragraph,font,width) or [''])
        return lines if max_lines is None else lines[:max_lines]
    words = str(text).split()
    lines = []
    current = ''
    for word in words:
        trial = (current + ' ' + word).strip()
        if font.size(trial)[0] <= width:
            current = trial
        else:
            if current:
                lines.append(current)
            current = word
            while font.size(current)[0] > width and len(current) > 1:
                split = len(current) - 1
                while split > 1 and font.size(current[:split])[0] > width:
                    split -= 1
                lines.append(current[:split]); current = current[split:]
    if current:
        lines.append(current)
    return lines if max_lines is None else lines[:max_lines]


def draw_status(surface, table, status, mouse, reputation=None):
    social = table.controller.social
    player = social.participants[table.controller.player_id]
    draw_translucent_panel(surface, HUD_RECT, (20, 24, 26, 235),
                           border_color=(195, 146, 78), border_width=2, radius=10)
    _text(surface, 'WILD WEST  |  SALOON', 29, 15, color=(250, 204, 126))
    live = len(social.surviving_ids())
    _text(surface, f'{live} OUTLAWS', 334, 17, color=(228, 226, 215), size='tiny')
    for idx, (label, value, color) in enumerate((
        ('TRUST', player.trust, (99, 172, 119)),
        ('BLUNDERS', player.mistakes, (209, 91, 74)),
        ('TENSION', social.tension, (218, 160, 85)),
    )):
        x = 29 + idx * 137
        _text(surface, label, x, 39, size='tiny')
        digits = get_holdem_fonts()['tiny'].render(f'{value:3d}', True, (237, 224, 192))
        surface.blit(digits, (x + 115 - digits.get_width(), 40))
        _bar(surface, x, 64, 115, value, color)

    # Suppress production poker's XP/cashout information on Wild West only.
    pygame.draw.rect(surface, (24, 28, 34), WW_AMMO_RECT, border_radius=6)
    if reputation is not None:
        recovery = ('  |  RECOVERING' if getattr(reputation,'recover_until_hand',0) >= table.engine.hand_number else '')
        from solitaireplus.games.poker.wild_west_progression import boosts_for
        weapon='ROCKETS' if boosts_for(table).has(10) else 'AMMO'
        desc = f'NOTORIETY {reputation.notoriety}   |   {weapon} {reputation.rounds}/6{recovery}'
    else:
        desc = 'WILD WEST  |  Independent stakes'
    blit_text_fit(surface,desc,get_holdem_fonts()['small'],(217,196,156),WW_AMMO_RECT.inflate(-16,-4))
    if status:
        box = pygame.Rect(548, 8, 333, 55)
        draw_translucent_panel(surface, box, (17, 23, 28, 220),
                               border_color=(145, 117, 75), border_width=1, radius=9)
        for i, line in enumerate(_wrap(status, get_holdem_fonts()['small'], box.width - 28, 2)):
            _text(surface, line, box.x + 14, box.y + 9 + i * 23, size='small')


def get_feed_tab_at(pos):
    return next((key for key,rect in WW_FEED_TABS.items() if pos and rect.collidepoint(pos)),None)


def _feed_layout(run, log, chat):
    font = get_holdem_fonts()['small']
    inner = WW_FEED_INNER
    step = max(font.get_linesize(),font.size('Ag')[1])+2
    count = max(1,(inner.height-12)//step)
    feed, messages = (run.chat_feed,chat) if state.holdem_active_tab=='chat' else (run.log_feed,log)
    feed.update(messages,lambda msg:_wrap(msg,font,inner.width-28),count,
                (inner.width,step,font.size('Ag')))
    return font,step,count,feed


def scroll_wild_west_feed(run, log, chat, amount):
    _,_,count,feed = _feed_layout(run,log,chat)
    feed.wheel(amount,count)


def draw_wild_west_feed(surface, mouse, run, log, chat, *, locked=False):
    draw_translucent_panel(surface,WW_FEED_RECT,(18,24,27,240),
                           border_color=(185,192,196),border_width=2,radius=10)
    font,step,count,feed = _feed_layout(run,log,chat)
    for key,label in (('log','Game Log'),('chat','Chat'),('quick','Quick Chat')):
        selected = run.chat_open if key=='quick' else state.holdem_active_tab==key
        draw_holdem_glossy_button(surface,WW_FEED_TABS[key],label,mouse,font,
                                  enabled=not locked,selected=selected,
                                  attention=key=='chat' and state.holdem_chat_unread)
    queued=len(run.dialogue_feed.pending)
    archived=run.dialogue_feed.archived
    if queued or archived:
        # The reserved 82px space never overlaps the tabs. Archive count is
        # cumulative; those events are still visible under HISTORY.
        font_small=get_holdem_fonts()['tiny']
        if queued:
            blit_text_fit(surface,f'{queued} queued',font_small,(237,224,192),pygame.Rect(335,578,85,14),padding=1)
        if archived:
            blit_text_fit(surface,f'{archived} history',font_small,(190,177,144),pygame.Rect(335,592 if queued else 585,85,14),padding=1)
    inner=WW_FEED_INNER
    pygame.draw.rect(surface,(3,6,8),inner,border_radius=6)
    old_clip=surface.get_clip()
    surface.set_clip(old_clip.clip(inner.inflate(-10,-8)))
    try:
        rows=feed.visible(count) or (['No saloon talk yet.'] if state.holdem_active_tab=='chat' else [])
        for i,line in enumerate(rows):
            surface.blit(font.render(line,True,(244,240,229)),(inner.x+9,inner.y+5+i*step))
        maximum=feed.maximum(count)
        if maximum:
            rail=pygame.Rect(inner.right-10,inner.y+6,4,inner.height-12)
            pygame.draw.rect(surface,(57,65,67),rail,border_radius=2)
            height=max(10,round(rail.height*count/len(feed.rows)))
            y=rail.y+round((rail.height-height)*(1-feed.scroll/maximum))
            pygame.draw.rect(surface,(155,169,174),(rail.x,y,rail.width,height),border_radius=2)
    finally:
        surface.set_clip(old_clip)
    if locked and get_feed_tab_at(mouse):
        tip='Button locked while still dealing'
        width=get_holdem_fonts()['tiny'].size(tip)[0]+20
        box=pygame.Rect(inner.x,WW_AMMO_RECT.y-30,width,27)
        draw_translucent_panel(surface,box,(20,25,28,245),border_color=(185,140,73),border_width=1,radius=6)
        _text(surface,tip,box.x+10,box.y+5,size='tiny')

def draw_betting_row(surface, game, mouse):
    # Completely cover normal combined CHECK/CALL action row, then draw the
    # Wild West-specific four-button row with the same production widgets.
    pygame.draw.rect(surface, (9, 19, 20), pygame.Rect(937, 619, 395, 46), border_radius=8)
    font = get_holdem_fonts()['small']
    can_act = game.can_player_act_now()
    due = game.get_player_amount_to_call()
    from solitaireplus.games.poker.holdem_ui_controls import get_holdem_bet_amount
    wager = get_holdem_bet_amount(game)
    can_raise = game.can_player_raise()
    all_in_call = due >= game.player_stack and due > 0 and game.player_stack > 0
    call_label, wager_label = betting_button_labels(game, wager)

    def amount_button(rect, labels, enabled, accent):
        title, amount = labels
        if not amount:
            draw_modern_button(surface,rect,title,mouse,font,enabled=enabled,accent_color=accent)
            return
        # The native one-line button became too narrow in the four-button
        # Wild West layout. Give label and amount their own lines instead of
        # shrinking a long "RAISE TO $2,500" into unreadable text.
        draw_modern_button(surface,rect,'',mouse,font,enabled=enabled,accent_color=accent)
        color=(244,240,229) if enabled else (155,155,160)
        title_rect=pygame.Rect(rect.x,rect.y+1,rect.width,19)
        amount_rect=pygame.Rect(rect.x,rect.y+19,rect.width,19)
        blit_text_fit(surface,title,get_holdem_fonts()['tiny'],color,title_rect,padding=5)
        blit_text_fit(surface,amount,font,color,amount_rect,padding=5)

    draw_modern_button(surface, FOLD_RECT, 'FOLD', mouse, font, enabled=can_act, accent_color=(185,45,45))
    # Check is deliberately clickable while facing a bet to create etiquette mistakes.
    draw_modern_button(surface, CHECK_RECT, 'CHECK', mouse, font, enabled=can_act,
                       accent_color=(112,93,53) if due else (157,137,56))
    amount_button(CALL_RECT,call_label,can_act,(162,126,50))
    amount_button(RAISE_RECT,wager_label,can_act and (can_raise or all_in_call),(45,125,80))


def draw_saloon_talk_button(surface, mouse, opened, enabled=True):
    draw_holdem_glossy_button(surface, SALOON_TALK_RECT, 'Quick Chat', mouse,
                              get_holdem_fonts()['small'], enabled=enabled, selected=opened)


def _chat_button(surface,rect,label,mouse,enabled=True,selected=False):
    font=get_holdem_fonts()['tiny']
    while len(label)>1 and font.size(label)[0]>rect.width-12:
        label=label[:-1]
    draw_holdem_glossy_button(surface,rect,label,mouse,font,enabled=enabled,selected=selected)


def draw_dialogue_menu(surface, table, mouse, selected_target, available, subject_index=1,
                       mode='direct', world=None, reputation=None, moves_left=3):
    if not table:
        return
    x,y=CHAT_PANEL.topleft
    draw_translucent_panel(surface, CHAT_PANEL, (18,27,30,252),
                           border_color=(219,168,93), border_width=2,radius=12)
    _text(surface,'SALOON INSPECTOR' if mode=='debug' else 'SALOON TALK',x+16,y+15,color=(255,206,134))
    _chat_button(surface,CHAT_CLOSE,'X',mouse)
    for k,rect in CHAT_TABS.items():
        _chat_button(surface,rect,{'direct':'Direct','about':'Discuss','table':table_label('table_tab'),'relationships':'Relationships'}[k],mouse,selected=k==mode or (k=='table' and mode=='songs'))
    names=[short_name(npc) for npc in table.engine.npcs]
    ids=table.controller.npc_ids
    alive=[not b and table.controller.social.participants[i].alive for i,b in zip(ids,table.engine.npc_busted)]
    listener_ok=0<=selected_target<len(names) and alive[selected_target]
    subject_ok=0<=subject_index<len(names) and alive[subject_index] and subject_index!=selected_target
    if mode in ('direct','about'):
        _text(surface,'Speaking to',x+16,y+99,size='tiny')
        for idx,(name,rect) in enumerate(zip(names,CHAT_TARGET_RECTS)):
            _chat_button(surface,rect,name,mouse,alive[idx],idx==selected_target)
    if mode=='direct':
        if listener_ok:
            identity=ids[selected_target]
            memory=table.controller.psychology.state(identity)
            distrust=table.controller.social.participants[identity].distrust.get(table.controller.player_id,50)
            _text(surface,f'{memory.mood.title()}  |  Distrust {distrust}/100'+('  |  Truce' if memory.truce else ''),x+16,y+165,size='tiny',color=(221,190,140))
        for action,rect in DIRECT_RECTS.items():
            label=DIRECT_LABELS[action]
            from solitaireplus.games.poker.wild_west_progression import boosts_for
            if boosts_for(table).has(10):
                if action=="draw_revolver": label="Draw Rocket Launcher"
                elif action=="reload": label="Reload Launcher"
            enabled=action_available(table,action,selected_target,subject_index,available,reputation)
            _chat_button(surface,rect,label,mouse,enabled)
        hovered=next((k for k,r in DIRECT_RECTS.items() if mouse and r.collidepoint(mouse)),None)
        if hovered and listener_ok and table.controller.psychology.refused(table,ids[selected_target],hovered):
            _text(surface,'May refuse this interaction.',x+16,y+450,size='tiny',color=(232,155,115))
    elif mode in ('table','songs'):
        _text(surface,table_label('choose_song' if mode=='songs' else 'table_prompt'),x+16,y+99,size='small')
        if mode=='songs':
            for song,rect in SONG_RECTS.items():
                _chat_button(surface,rect,table_label('song_'+song),mouse,table_available(table,'whistle',available,reputation,song))
            _chat_button(surface,SONG_BACK,table_label('song_back'),mouse)
        else:
            count=sum(live and not table.controller.psychology.refused(table,identity,'whiskey') for identity,live in zip(ids,alive))
            for action,rect in TABLE_RECTS.items():
                title=table_label(action)
                if action=='buy_round': title+=f' (${5*count})'
                _chat_button(surface,rect,title,mouse,table_available(table,action,available,reputation))
            progress=getattr(table.controller,'progression',None)
            if progress and progress.boosts.has(8):
                _chat_button(surface,HYPNOTIZE_RECT,'Hypnotize (Used)' if progress.hypnotize_used else 'Hypnotize (Once per run)',mouse,available and not progress.hypnotize_used and any(alive))
            elif progress:
                _chat_button(surface,HYPNOTIZE_RECT,'Hypnotize (Level 8 / Boosts)',mouse,False)
    elif mode=='about':
        _text(surface,'Speaking about',x+16,y+176,size='tiny')
        for idx,(name,rect) in enumerate(zip(names,SUBJECT_RECTS)):
            _chat_button(surface,rect,name,mouse,alive[idx] and idx!=selected_target,idx==subject_index)
        if listener_ok and subject_ok:
            a,b=names[selected_target],names[subject_index]
            sentence=f'Talking to {a} about {b}'
            score=world.relationship(ids[selected_target],ids[subject_index]) if world else 50
            info=f'{a} → {b}: {relationship_label(score)} ({score})'
        else:
            sentence='Choose two different surviving outlaws.'
            info=''
        for j,line in enumerate(_wrap(sentence,get_holdem_fonts()['small'],610,1)):
            _text(surface,line,x+16,y+247)
        for line in _wrap(info,get_holdem_fonts()['tiny'],610,1):
            _text(surface,line,x+16,y+269,size='tiny',color=(221,190,140))
        for action,rect in INFLUENCE_RECTS.items():
            _chat_button(surface,rect,DISCUSS_ACTIONS[action],mouse,action_available(table,action,selected_target,subject_index,available,reputation))
        help_lines={
            'rumor':'Lower the listener’s opinion of the other outlaw.',
            'defend':'Improve the listener’s opinion of the other outlaw.',
            'reconcile':'Improve opinions in both directions.',
            'praise':'Improve the listener’s opinion of the other outlaw.',
            'mock':'Mocking a friend of the listener may backfire.',
            'question':'Raise doubts about honesty; may backfire.',
            'take_side':'Support the listener against the other outlaw.',
        }
        hovered=next((k for k,r in INFLUENCE_RECTS.items() if mouse and r.collidepoint(mouse)),None)
        if hovered:
            _text(surface,help_lines[hovered],x+16,y+460,size='tiny')
    elif mode=='relationships' and world:
        _text(surface,'Rows show each outlaw’s opinion of the column outlaw.',x+16,y+99,size='tiny')
        left=x+132
        for j,name in enumerate(names):
            _text(surface,name[:13],left+j*125,y+139,size='tiny')
        for i,name in enumerate(names):
            _text(surface,name[:13],x+16,y+181+i*67,size='tiny')
            for j,_ in enumerate(names):
                rect=pygame.Rect(left+j*125,y+169+i*67,119,59)
                if i==j or not alive[i] or not alive[j]:
                    draw_translucent_panel(surface,rect,(28,34,36,255),border_color=(58,64,65),border_width=1,radius=6)
                    _text(surface,'—',rect.x+48,rect.y+18,size='small')
                    continue
                score=world.relationship(ids[i],ids[j])
                col=(200,100,90) if score<36 else (106,177,120) if score>=65 else (180,164,129)
                draw_translucent_panel(surface,rect,(28,34,36,255),border_color=col,border_width=1,radius=6)
                _text(surface,str(score),rect.x+8,rect.y+6,color=col)
                _text(surface,relationship_label(score),rect.x+8,rect.y+32,size='tiny')
        _text(surface,'Opposite directions can have different scores.',x+16,y+450,size='tiny')
    elif mode=='debug':
        player=table.controller.player_id
        journal=table.controller.journal
        _text(surface,'Session only • F8 closes inspector',x+16,y+92,size='tiny')
        from solitaireplus.games.poker.wild_west_dialogue import recovery_status
        from solitaireplus.games.poker.wild_west_skin import text_fit
        text_fit(surface,texture_status()+' | '+recovery_status(),pygame.Rect(x+16,y+109,610,16),get_holdem_fonts()['tiny'])
        for i,npc in enumerate(table.engine.npcs):
            identity=ids[i]; d=disposition_for(table,identity)
            distrust=table.controller.social.participants[identity].distrust.get(player,50)
            personal=reputation.tension_with(identity) if reputation else 0
            row=y+130+i*70
            _text(surface,f'{names[i][:25]}  |  distrust {distrust}  |  tension {personal}',x+16,row)
            from solitaireplus.games.poker.wild_west_drinking import impairment
            drink=table.controller.drinking.state(identity)
            chance=drink.chance(distrust) if not table.controller.psychology.refused(table,identity,'whiskey') else 0.
            c=table.controller.duel_components(identity)
            stats=f"Drink {drink.level}/100 | Accepted {drink.accepted} / Declined {drink.declined} | Willing {chance:.0%} | Error +{impairment(drink.level):.0%} | Taste {drink.taste:+.2f}"
            speed=f"Speed {c['speed']:.2f}: base {c['base_speed']:.2f} × mood {c['mood_speed']:.2f} × age {c['age']:.2f} × drink {c['drink_speed']:.2f} × boost {c['boost_speed']:.2f}"
            window=f"Window {c['window']:.2f}: base {c['base_window']:.2f} × mood {c['mood_window']:.2f} × drink {c['drink_window']:.2f} × boost {c['boost_window']:.2f}"
            for j,value in enumerate((stats,speed,window)):
                text_fit(surface,value,pygame.Rect(x+16,row+20+j*16,610,16),get_holdem_fonts()['tiny'])
        progress=getattr(table.controller,'progression',None)
        if progress:
            from solitaireplus.games.poker.wild_west_progression import level_for
            data=progress.store.summary(); b=progress.boosts
            lines=[f"Global XP {data['xp']} | Level {level_for(data['xp'])} | Run level {b.level} | Boosts {'On' if b.enabled else 'Off'}",
                   f"Peek {'+5%' if b.has(2) else '0%'} | Stack/Expose {'+10%' if b.has(4) else '0%'} | Swap {'+10%' if b.has(5) else '0%'} | Blunder {'-25%' if b.has(9) else '0%'}",
                   f"Rumor x{b.social('rumor'):.2f} | Support x{b.social('defend'):.2f} | Repair x{b.social('truce'):.2f} | Miss {'used' if progress.miss_used else 'ready' if b.has(5) else 'locked'} | Hypnotize {'used' if progress.hypnotize_used else 'ready' if b.has(8) else 'locked'}"]
            for i,line in enumerate(lines):
                text_fit(surface,line,pygame.Rect(x+16,y+421+i*19,610,18),get_holdem_fonts()['tiny'])
    _text(surface,f'{moves_left}/3 social moves remaining',x+16,CHAT_PANEL.bottom-29,
          color=(196,174,135),size='tiny')


def draw_hover_distrust(surface, table, social_world, mouse, reputation=None):
    if mouse is None:
        return
    idx = next((i for i,rect in enumerate(PORTRAIT_RECTS)
                if rect.collidepoint(mouse) and i<len(table.engine.npcs)),None)
    if idx is None:
        return
    npc=table.engine.npcs[idx]
    controller=table.controller
    identity=controller.npc_ids[idx]
    outlaw=controller.social.participants[identity]
    name=short_name(npc)
    names={key:short_name(row) for key,row in zip(controller.npc_ids,table.engine.npcs)}
    names[controller.player_id]=getattr(controller,'player_display_name','Player')
    font=get_holdem_fonts()['tiny']
    width=min(400,surface.get_width()-16)
    rows=[]
    def line(value,color=(237,224,192)):
        for part in _wrap(value,font,width-24):
            rows.append(('text',part,color))
    def bar(value,color):
        rows.append(('bar',value,color))
    title_color=(248,217,162)
    if not outlaw.alive or table.engine.npc_busted[idx]:
        fate=controller.npc_fates.get(identity,{})
        cause=fate.get('cause','busted')
        if cause=='gunned':
            value=f'Gunned down at age {npc.get("age","—")} by {names.get(fate.get("killer"),"Unknown")}'
        elif cause=='departed':
            value='Left voluntarily'
        else:
            value='Went broke and left'
        line(f'{name} | {value}',title_color)
    else:
        skill={'mid':'Medium','low':'Low','high':'High'}.get(npc.get('skill_tier'),str(npc.get('skill_tier','—')).title())
        line(f'{name} | Age: {npc.get("age","—")} | Skill: {skill} | Playstyle: {str(npc.get("game_personality","—")).title()}',title_color)
        line(f'Personality: {disposition_for(table,identity).name}')
        distrust=outlaw.distrust.get(controller.player_id,50)
        line(f'Distrust of you: {distrust}/100')
        bar(distrust,(218,94,83))
        if reputation is not None:
            personal=reputation.tension_with(identity)
            line(f'Personal tension: {personal}/100')
            bar(personal,(220,157,79))
        relations=live_relations(table,social_world,identity)
        if relations:
            other,value=relations[0]
            line(f'Lowest Relation: {names.get(other,other)} ({value}/100)',(220,218,207))
            if len(relations)>1:
                line('Others: '+' | '.join(f'{names.get(other,other)} {value}/100' for other,value in relations[1:]),(189,193,193))
        memory=controller.psychology.state(identity)
        line(f'Status: {memory.mood.title()}'+(' | Truce' if memory.truce else ''))
        line(f'Grudge vs Player: {memory.grudge}/100')
        profile=controller.effective_confrontation_profile(identity)
        line('Duel Dexterity:',title_color)
        line(f'{profile.reaction:.2f}x Reaction Speed | {profile.aim_window:.2f}x Player Shot Window')
        line(' | '.join(trait_adjectives(npc)),(220,218,207))
    step=max(font.get_linesize(),font.size('Ag')[1])+3
    height=20+sum(step if kind=='text' else 11 for kind,_,_ in rows)
    x=max(8,min(surface.get_width()-width-8,mouse[0]+22))
    y=max(8,min(surface.get_height()-height-8,mouse[1]+18))
    popup=pygame.Rect(x,y,width,height)
    draw_translucent_panel(surface,popup,(23,26,27,247),border_color=(208,161,87),border_width=2,radius=9)
    clip=surface.get_clip()
    surface.set_clip(clip.clip(popup.inflate(-8,-6)))
    try:
        y+=10
        for kind,value,color in rows:
            if kind=='text':
                _text(surface,value,x+12,y,color=color,size='tiny')
                y+=step
            else:
                _bar(surface,x+12,y,width-24,value,color)
                y+=11
    finally:
        surface.set_clip(clip)

# ==================================================
# 16.5 — Modal showdown declarations and run end
# ==================================================
DEATH_NEW_RUN_RECT = pygame.Rect(546, 421, 274, 45)
DECLARATION_PANEL = pygame.Rect(367, 158, 632, 432)
DECLARATION_BUTTONS = tuple(
    pygame.Rect(390 + (i % 3) * 200, 289 + (i // 3) * 81, 184, 60)
    for i in range(9)
)


def get_declaration_at(pos):
    if pos is None:
        return None
    return next((i for i, rect in enumerate(DECLARATION_BUTTONS)
                 if rect.collidepoint(pos)), None)


def draw_declaration_panel(surface, mouse):
    from solitaireplus.games.poker.wild_west_165_rules import HAND_RANKS
    veil = pygame.Surface(surface.get_size(), pygame.SRCALPHA)
    veil.fill((9, 11, 13, 210))
    surface.blit(veil, (0, 0))
    draw_translucent_panel(surface, DECLARATION_PANEL, (20, 23, 25, 250),
                           border_color=(213, 162, 89), border_width=3, radius=14)
    title = get_holdem_fonts()['title'].render('DECLARE YOUR HAND', True, (249, 214, 145))
    surface.blit(title, title.get_rect(center=(DECLARATION_PANEL.centerx, 207)))
    _text(surface, 'Choose before the cards are scored. Wrong claims provoke the table.',
          DECLARATION_PANEL.x + 26, 251, color=(231, 217, 197))
    for idx, (rank, rect) in enumerate(zip(HAND_RANKS, DECLARATION_BUTTONS)):
        draw_modern_button(surface, rect, rank, mouse, get_holdem_fonts()['small'],
                           enabled=True, accent_color=(128, 94, 43))
        _text(surface, str(idx + 1), rect.x + 8, rect.y + 6,
              color=(203, 199, 184), size='tiny')
    _text(surface, 'Choose with the mouse or press 1–9. Poker rules still decide the winner.',
          DECLARATION_PANEL.x + 25, DECLARATION_PANEL.bottom - 33,
          color=(205, 200, 188), size='tiny')


def draw_death_overlay(surface, mouse, *, dead, career=False):
    # Draw after normal table but below the duel cutscene: no leaked bets.
    panel = pygame.Rect(399, 231, 570, 260)
    veil = pygame.Surface(surface.get_size(), pygame.SRCALPHA)
    veil.fill((5, 5, 6, 182))
    surface.blit(veil, (0, 0))
    draw_translucent_panel(surface, panel, (20, 20, 21, 252),
                           border_color=(176, 87, 68) if dead else (211, 172, 88),
                           border_width=3, radius=15)
    label = dialogue_message('status_notices','death_title' if dead else 'victory_title','YOUR STORY ENDS HERE' if dead else 'LAST OUTLAW STANDING',preview=True)
    title = get_holdem_fonts()['title'].render(label, True,
                        (244, 146, 125) if dead else (242, 213, 152))
    surface.blit(title, title.get_rect(center=(panel.centerx, panel.y + 62)))
    detail = dialogue_message('status_notices','death_detail' if dead else 'victory_detail','Your Wild West run is over. Ordinary career progress is untouched.' if dead else 'You survived the saloon. Ride again whenever you choose.',preview=True)
    if career:
        from solitaireplus.games.poker.wild_west_career import WIN_CASH,LOSS_CASH
        detail=f'Career result: {LOSS_CASH if dead else WIN_CASH:+,} cash. Return to settle the event.'
    for i, line in enumerate(_wrap(detail, get_holdem_fonts()['small'], panel.width - 55, 2)):
        txt = get_holdem_fonts()['small'].render(line, True, (231, 218, 195))
        surface.blit(txt, txt.get_rect(center=(panel.centerx, panel.y + 123 + i * 25)))
    draw_modern_button(surface, DEATH_NEW_RUN_RECT, 'RETURN TO CAREER' if career else 'NEW RUN', mouse,
                       get_holdem_fonts()['small'], enabled=True,
                       accent_color=(154, 102, 57))


# 16.6 — Unprovoked multi-outlaw draw confirmation

def draw_draw_warning(surface, mouse, target_name, armed_names, rounds=6, warning_lines=None):
    veil = pygame.Surface(surface.get_size(), pygame.SRCALPHA)
    veil.fill((8, 8, 11, 216))
    surface.blit(veil, (0, 0))
    draw_translucent_panel(surface, DRAW_PANEL, (32, 25, 23, 250),
                           border_color=(219, 143, 76), border_width=3, radius=13)
    title = get_holdem_fonts()['title'].render('UNPROVOKED DRAW', True, (255, 171, 111))
    surface.blit(title, title.get_rect(center=(DRAW_PANEL.centerx, DRAW_PANEL.y+47)))
    msg = warning_lines[0] if warning_lines is not None else dialogue_message('confrontations','unprovoked_warning',
        'You have not earned a personal duel with {name}. Drawing now will provoke {count} armed outlaw(s). One miss may end your run.',
        name=target_name,count=len(armed_names),rounds=rounds,preview=True)
    lines = _wrap(msg, get_holdem_fonts()['small'], DRAW_PANEL.width - 56, max_lines=3)
    for i,line in enumerate(lines):
        _text(surface, line, DRAW_PANEL.x+28, DRAW_PANEL.y+100+i*25,
              color=(238, 217, 193))
    _text(surface, warning_lines[1] if warning_lines is not None else dialogue_message('notifications','shots_remaining','Rounds remaining: {rounds}/6',rounds=rounds,preview=True),
          DRAW_PANEL.x+28,DRAW_PANEL.y+174,size='tiny')
    names = ', '.join(armed_names)
    for i,line in enumerate(_wrap('ARMED: ' + names, get_holdem_fonts()['small'],
                                 DRAW_PANEL.width-56, max_lines=2)):
        _text(surface, line, DRAW_PANEL.x+28, DRAW_PANEL.y+205+i*23,
              color=(247, 179, 127))
    draw_modern_button(surface, DRAW_CONFIRM_RECT, 'DRAW ANYWAY', mouse,
                       get_holdem_fonts()['small'], enabled=True,
                       accent_color=(169, 61, 44))
    draw_modern_button(surface, DRAW_CANCEL_RECT, 'HOLSTER', mouse,
                       get_holdem_fonts()['small'], enabled=True,
                       accent_color=(73, 119, 94))
