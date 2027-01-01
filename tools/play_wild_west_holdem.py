"""Wild West Hold'em — first playable standalone production-engine table.
Run from project root: python tools/play_wild_west_holdem.py
No save, career wallet, rating or career-screen entry point is used.
"""
from __future__ import annotations
from pathlib import Path
import sys
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from solitaireplus.games.poker.wild_west_engine import create_wild_west_table
from solitaireplus.games.poker.wild_west_view import build_saloon_view
from solitaireplus.games.poker.wild_west_actions import resolve_player_action, player_mistake_warning
from solitaireplus.games.poker.wild_west_reactions import record_player_etiquette, opponent_distrust
from solitaireplus.games.poker.wild_west_social import SaloonSocial

OUTLAWS = (
    {"id": "ww_buck", "name": "Buck Hollister"},
    {"id": "ww_clara", "name": "Clara Hayes"},
    {"id": "ww_silas", "name": "Silas Boone"},
    {"id": "ww_elias", "name": "Elias Whitmore"},
)


def new_table():
    return create_wild_west_table(list(OUTLAWS), npc_ids=[x["id"] for x in OUTLAWS])


def pump_table(engine, *, limit=160):
    """Resolve NPC turns / completed streets, stopping at human decisions.

    A bounded pump prevents infinite loops on unexpected engine states. It
    never invents a user action or modifies career state.
    """
    for _ in range(limit):
        if engine.hand_complete:
            return "complete"
        if engine.is_betting_round_complete():
            engine.advance_after_betting_round()
            continue
        if engine.current_actor == 0 and engine.can_player_act_now():
            return "player"
        if engine.current_actor != 0:
            before = (engine.current_actor, engine.current_stage, engine.pot,
                      engine.current_bet, engine.hand_complete)
            engine.run_next_npc_action()
            after = (engine.current_actor, engine.current_stage, engine.pot,
                     engine.current_bet, engine.hand_complete)
            if before == after and not engine.is_betting_round_complete():
                return "stalled"
            continue
        return "stalled"
    return "stalled"


def next_hand_or_restart(table):
    """Advance a surviving player's game, or start a fresh run after elimination.

    Busting out ends the CURRENT Wild West run. A new run resets its chips
    and isolated social state; no career data is touched.
    """
    game = table.engine
    if not game.hand_complete:
        return table, "Wait for this hand to finish."
    if game.table_is_over():
        if game.player_stack <= 0:
            fresh = new_table()
            if not fresh.engine.start_hand():
                return table, "Unable to start another Wild West run."
            return fresh, "You were eliminated. New Wild West run started."
        # No NPCs remain: the player has won the saloon.
        fresh = new_table()
        if not fresh.engine.start_hand():
            return table, "Unable to start another Wild West run."
        return fresh, "Last outlaw standing! New Wild West run started."
    if game.start_hand():
        return table, "New hand dealt."
    return table, "Could not deal the next hand."


def card_label(card):
    if not card:
        return "?"
    symbols = {"Spades":"♠", "Hearts":"♥", "Diamonds":"♦", "Clubs":"♣"}
    return str(card.get("rank", "?")) + symbols.get(card.get("suit"), "?")


def run():
    import pygame
    from solitaireplus.games.poker.wild_west_overlay import draw_saloon_hud
    pygame.init()
    window = pygame.display.set_mode((1280, 760), pygame.RESIZABLE)
    pygame.display.set_caption("Wild West Hold'em — Playable Saloon")
    clock = pygame.time.Clock()
    table = new_table()
    game = table.engine
    if not game.start_hand():
        raise RuntimeError("Could not start opening hand")
    state = pump_table(game)
    saloon = SaloonSocial()
    note = saloon.on_new_hand(table) or "Play with the buttons or keyboard. Wild West stats stay separate."
    raise_amount = "40"
    dragging = False
    running = True
    gold=(219,181,108); ivory=(242,226,195); muted=(175,173,163)
    def font(sz, bold=False):
        return pygame.font.SysFont("georgia", max(12, int(sz)), bold=bold)
    def text(value, x, y, size=22, color=ivory, bold=False, center=False):
        image=font(size,bold).render(str(value),True,color)
        window.blit(image,(int(x-image.get_width()/2 if center else x),int(y)))
    def button(rect, title, *, enabled=True, tint=(54,73,65), size=19):
        pygame.draw.rect(window,tint if enabled else (57,56,54),rect,border_radius=9)
        pygame.draw.rect(window,gold if enabled else (94,89,82),rect,2,border_radius=9)
        text(title,rect.centerx,rect.centery-size*.55,size,ivory if enabled else muted,center=True)
    def card(card, x, y, width=72, height=103, *, back=False):
        r=pygame.Rect(int(x),int(y),int(width),int(height))
        pygame.draw.rect(window,(242,238,226) if not back else (32,65,131),r,border_radius=7)
        pygame.draw.rect(window,(201,183,149),r,2,border_radius=7)
        if back:
            inner=r.inflate(-11,-11)
            pygame.draw.rect(window,(18,42,101),inner,border_radius=3)
            pygame.draw.rect(window,(221,228,240),inner,2,border_radius=3)
            text('✦',r.centerx,r.centery-16,30,(233,232,215),center=True)
            return
        symbols={"Spades":"♠","Hearts":"♥","Diamonds":"♦","Clubs":"♣"}
        suit=symbols.get(card.get('suit'),'?') if isinstance(card,dict) else '?'
        rank=str(card.get('rank','?')) if isinstance(card,dict) else '?'
        color=(179,48,55) if suit in ('♥','♦') else (30,34,41)
        text(rank, r.left+8,r.top+7,23,color,True)
        text(suit,r.centerx,r.centery-21,42,color,center=True)
        text(suit,r.right-23,r.bottom-27,19,color)
    def legal_state():
        if state!='player' or game.hand_complete:
            return False,False,False,False
        due=game.get_player_amount_to_call()
        return True,due==0,due>0,game.player_stack>due
    def bet_bounds():
        due=max(0,int(game.get_player_amount_to_call()))
        minimum=max(1,int(game.current_bet+max(game.big_blind,game.last_raise_size or game.big_blind)))
        maximum=max(minimum,int(game.player_stack+game.player_round_bet))
        return min(minimum,maximum),maximum
    def amount_from_slider(mx,rect):
        lo,hi=bet_bounds()
        return str(int(round(lo+(hi-lo)*max(0,min(1,(mx-rect.x)/max(1,rect.width))))))
    def perform(command):
        nonlocal state,note
        if command=='next':
            if game.hand_complete:
                return 'next'
            note='Finish the current hand first.'
            return None
        if state!='player':
            note='Wait for your turn.'
            return None
        try:
            ok,note=resolve_player_action(table,command,raise_amount,player_turn=True)
        except (ValueError,TypeError) as exc:
            ok,note=False,str(exc)
        reactions=record_player_etiquette(table,command,ok,note)
        if reactions:
            note += " " + reactions[0]
        if ok:
            state=pump_table(game)
        return None
    while running:
        w,h=window.get_size()
        w=max(w,800);h=max(h,580)
        sx=w/1280;sy=h/760
        # Layout scales from a 1280 x 760 design reference.
        def R(x,y,rw,rh):
            return pygame.Rect(round(x*sx),round(y*sy),round(rw*sx),round(rh*sy))
        buttons={
            'fold':R(754,653,94,47),'check':R(854,653,94,47),
            'call':R(954,653,94,47),'bet':R(1054,653,94,47),
            'raise':R(1154,653,94,47),'next':R(840,653,265,47),
            'min':R(758,715,70,29),'half':R(834,715,70,29),
            'pot':R(910,715,70,29),'max':R(986,715,70,29),
            'exit':R(856,26,95,37),
        }
        slider=R(760,610,350,15)
        for event in pygame.event.get():
            if event.type==pygame.QUIT:
                running=False
            elif event.type==pygame.KEYDOWN:
                if event.key==pygame.K_ESCAPE:
                    running=False
                elif event.key==pygame.K_n and game.hand_complete:
                    previous=table
                    table,note=next_hand_or_restart(table);game=table.engine;state=pump_table(game)
                    if table is not previous: saloon=SaloonSocial()
                    event_line=saloon.on_new_hand(table)
                    if event_line: note=event_line
                elif event.key==pygame.K_BACKSPACE:
                    raise_amount=raise_amount[:-1]
                elif event.key==pygame.K_x:
                    raise_amount=''
                elif event.unicode.isdigit() and len(raise_amount)<9:
                    raise_amount+=event.unicode
                elif event.key in (pygame.K_f,pygame.K_k,pygame.K_c,pygame.K_b,pygame.K_r):
                    command={pygame.K_f:'fold',pygame.K_k:'check',pygame.K_c:'call',pygame.K_b:'bet',pygame.K_r:'raise'}[event.key]
                    perform(command)
            elif event.type==pygame.MOUSEBUTTONDOWN and event.button==1:
                pos=event.pos
                if buttons['exit'].collidepoint(pos):
                    running=False
                elif game.hand_complete:
                    if buttons['next'].collidepoint(pos):
                        previous=table
                        table,note=next_hand_or_restart(table);game=table.engine;state=pump_table(game)
                        if table is not previous: saloon=SaloonSocial()
                        event_line=saloon.on_new_hand(table)
                        if event_line: note=event_line
                else:
                    ready,can_check,can_call,can_raise=legal_state()
                    for command in ('fold','check','call','bet','raise'):
                        if ready and buttons[command].collidepoint(pos):
                            perform(command);break
                    else:
                        if slider.collidepoint(pos) and ready:
                            dragging=True;raise_amount=amount_from_slider(pos[0],slider)
                        elif ready:
                            lo,hi=bet_bounds()
                            for command,amount in [('min',lo),('half',int((lo+hi)/2)),('pot',min(hi,max(lo,game.pot))),('max',hi)]:
                                if buttons[command].collidepoint(pos):
                                    raise_amount=str(amount);break
            elif event.type==pygame.MOUSEBUTTONUP and event.button==1:
                dragging=False
            elif event.type==pygame.MOUSEMOTION and dragging:
                raise_amount=amount_from_slider(event.pos[0],slider)
        window.fill((19,24,34))
        pygame.draw.ellipse(window,(115,72,40),R(112,135,1060,450))
        pygame.draw.ellipse(window,(44,105,75),R(128,149,1028,422))
        pygame.draw.ellipse(window,(152,190,151),R(133,154,1018,412),2)
        text("WILD WEST HOLD'EM",24*sx,20*sy,30*min(sx,sy),gold,True)
        text(f'Hand {game.hand_number} · {game.current_stage.upper()} · Pot ${game.pot:,}',24*sx,65*sy,19*min(sx,sy))
        text(f'Blinds ${game.small_blind:,} / ${game.big_blind:,}',24*sx,94*sy,16*min(sx,sy),muted)
        button(buttons['exit'],'EXIT',size=17*min(sx,sy))
        seats=[(270,194),(630,154),(850,280),(850,460)]
        for i,npc in enumerate(OUTLAWS):
            x,y=seats[i]
            rx,ry=x*sx,y*sy
            status='BUST' if game.npc_busted[i] else ('FOLD' if game.npc_folded[i] else (game.npc_action_texts[i] or 'In hand'))
            badge=R(x-112,y-7,225,60)
            pygame.draw.rect(window,(21,27,34),badge,border_radius=8)
            pygame.draw.rect(window,(140,115,78),badge,2,border_radius=8)
            text(npc['name'],rx,ry,17*min(sx,sy),ivory,True,center=True)
            text(f'${game.npc_stacks[i]:,} · {status[:19]}',rx,ry+27*sy,15*min(sx,sy),muted,center=True)
            npc_id, distrust, temperament = opponent_distrust(table)[i]
            danger_color=(226,106,94) if distrust>=70 else ((232,193,110) if distrust>=45 else (126,205,147))
            text(f'{temperament} · Distrust {distrust}%',rx,ry+48*sy,12*min(sx,sy),danger_color,center=True)
            if not game.npc_busted[i] and not game.npc_folded[i] and not game.hand_complete:
                for k in range(2):card(None,(x-38+k*40)*sx,(y-95)*sy,39*sx,56*sy,back=True)
        board=game.community_cards
        cw,ch=67*sx,96*sy
        startx=640*sx-(5*cw+4*8*sx)/2
        for i in range(5):
            if i<len(board):card(board[i],startx+i*(cw+8*sx),320*sy,cw,ch)
            else:
                r=pygame.Rect(round(startx+i*(cw+8*sx)),round(320*sy),round(cw),round(ch))
                pygame.draw.rect(window,(30,77,55),r,border_radius=7)
                pygame.draw.rect(window,(108,151,117),r,2,border_radius=7)
        text(f'POT  ${game.pot:,}',640*sx,280*sy,22*min(sx,sy),ivory,True,center=True)
        for i,c in enumerate(game.player_hand):card(c,(540+i*82)*sx,470*sy,75*sx,106*sy)
        text(f'YOU · ${game.player_stack:,}',640*sx,582*sy,20*min(sx,sy),ivory,True,center=True)
        # Bottom control strip: no overlap with the notification area.
        pygame.draw.rect(window,(16,22,29),R(0,632,1280,128))
        ready,can_check,can_call,can_raise=legal_state()
        if game.hand_complete:
            button(buttons['next'],'NEW RUN' if game.table_is_over() else 'NEXT HAND',size=19*min(sx,sy))
            text((game.result_text or 'Hand complete')[:85],25*sx,673*sy,16*min(sx,sy),ivory)
        else:
            button(buttons['fold'],'FOLD',enabled=ready,tint=(137,51,50),size=17*min(sx,sy))
            button(buttons['check'],'CHECK',enabled=ready,tint=(151,111,48),size=15*min(sx,sy))
            button(buttons['call'],'CALL',enabled=ready,tint=(151,111,48),size=15*min(sx,sy))
            button(buttons['bet'],'BET',enabled=ready,tint=(48,116,82),size=15*min(sx,sy))
            button(buttons['raise'],'RAISE',enabled=ready,tint=(48,116,82),size=15*min(sx,sy))
            pygame.draw.rect(window,(69,72,76),slider,border_radius=7)
            lo,hi=bet_bounds()
            try:value=int(raise_amount)
            except ValueError:value=lo
            pct=max(0,min(1,(value-lo)/max(1,hi-lo)))
            pygame.draw.circle(window,(180,205,232),(round(slider.x+pct*slider.width),slider.centery),max(6,round(9*min(sx,sy))))
            text(f'Bet / raise-to: ${raise_amount or "0"}  ·  To call: ${game.get_player_amount_to_call():,}',760*sx,579*sy,16*min(sx,sy),ivory)
            for key in ('min','half','pot','max'):
                button(buttons[key],key.upper() if key!='half' else '1/2',enabled=ready,size=14*min(sx,sy))
        pygame.draw.rect(window,(24,31,38),R(16,648,715,101),border_radius=8)
        warning=player_mistake_warning(table)
        text('TABLE ACTIVITY',29*sx,658*sy,17*min(sx,sy),gold,True)
        strained=saloon.most_strained()
        if strained:
            text(f'Rivalry: {strained[0][3:].title()} / {strained[1][3:].title()} · {strained[2]} trust',
                 29*sx,736*sy,12*min(sx,sy),muted)
        if warning:text(warning[:83],29*sx,685*sy,14*min(sx,sy),(250,146,119))
        text(note[:91],29*sx,(713 if warning else 692)*sy,15*min(sx,sy),ivory)
        if state=='stalled':text('TABLE STALLED: report this state',29*sx,732*sy,14*min(sx,sy),(250,146,119))
        view=build_saloon_view(table)
        draw_saloon_hud(window,view,pygame_module=pygame)
        pygame.display.flip()
        clock.tick(30)
    pygame.quit()
    return 0


if __name__=="__main__":
    raise SystemExit(run())
