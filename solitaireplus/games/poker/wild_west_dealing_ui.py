"""Wild West 16.7 modal dealing station using the native Hold'em card art/widgets."""
from dataclasses import dataclass, field
import random
import pygame
from solitaireplus.games.poker.holdem_ui_state import holdem_exit_rect, holdem_action_panel_rect
from solitaireplus.games.poker.wild_west_skin import saloon_fonts as get_holdem_fonts
from solitaireplus.games.poker.holdem_ui_widgets import draw_translucent_panel
from solitaireplus.games.poker.holdem_ui_cards import draw_card_face, draw_card_back
from solitaireplus.games.poker.wild_west_dealing import DealStage, destinations, STYLES, BURN, BOARD, trick_enabled, hint_destination
from solitaireplus.games.poker.holdem import RANKS, SUITS
from solitaireplus.games.poker.wild_west_dealing_preferences import save_style

PANEL = pygame.Rect(183, 119, 1000, 480)
SETTINGS = pygame.Rect(1030, 20, 138, 38)
INCIDENTS = pygame.Rect(890, 20, 130, 38)
DECK = pygame.Rect(230, 272, 76, 104)
BACK = pygame.Rect(1007, 543, 140, 36)
SETUP_PANEL = pygame.Rect(122,73,1122,624)
BOOST_BUTTON = pygame.Rect(900,90,190,38)
REWARDS_BUTTON = pygame.Rect(1098,90,102,38)
SETUP_BACK = pygame.Rect(984,591,216,42)
ROSTER_BUTTON = pygame.Rect(166,591,232,42)
PRACTICE = pygame.Rect(410,591,250,42)
START = pygame.Rect(672,591,300,42)
DESCRIPTION_RECT = pygame.Rect(166,242,1034,142)
FEEDBACK = pygame.Rect(218, 543, 198, 36)
REPAIR = pygame.Rect(424, 543, 240, 36)
LIVE_DECK = pygame.Rect(454, 428, 86, 114)
LIVE_BURN = pygame.Rect(850, 428, 65, 86)
ASSISTANCE=pygame.Rect(166,395,280,34)
LIVE_TRICKS = {k:pygame.Rect(939+(i%2)*198,647+(i//2)*32,190,30)
              for i,k in enumerate(('peek','burn_swap','stack','expose'))}
LIVE_REPAIR = pygame.Rect(939,711,388,30)
STAGES = ('preflop', 'flop', 'turn', 'river')
HISTORY_FILTERS={k:pygame.Rect(218+i*228,188,218,34)
                 for i,k in enumerate(('all','dialogue','narration','incidents'))}
HISTORY_ROWS=11
def history_events(entries,kind):
    return [e for e in reversed(entries) if kind=='all' or
            (kind=='incidents' and e.kind not in ('dialogue','narration')) or e.kind==kind]

STYLE_RECTS = {style: pygame.Rect(166 + i * 350, 182, 332, 46) for i, style in enumerate(STYLES)}
TRICKS = {name: pygame.Rect(219 + i * 185, 471, 172, 40)
          for i, name in enumerate(('peek', 'burn_swap', 'stack', 'expose'))}
TRICK_LABELS = {'peek': 'PEEK', 'burn_swap': 'SWAP BURN', 'stack': 'STACK DECK', 'expose': 'EXPOSE CARD'}
RESPONSES = {name: pygame.Rect(221 + i * 183, 475, 174, 43)
             for i, name in enumerate(('correct', 'deny', 'redeal', 'accuse', 'threaten'))}
NPC_RESPONSES = {**{k: v for k, v in RESPONSES.items() if k != 'deny'}, 'ignore': RESPONSES['deny']}
LABELS = {'preflop': 'HOLE CARDS', 'flop': 'FLOP', 'turn': 'TURN', 'river': 'RIVER',
          'wrong_destination': 'Incorrect destination', 'skipped_burn': 'Skipped burn',
          'exposed_card': 'Exposed hole card', 'caught_peek': 'Detected peek',
          'caught_burn_swap': 'Detected burn manipulation', 'caught_stack': 'Detected stacked deal',
          'peek': 'Peek', 'burn_swap': 'Burn manipulation', 'stack': 'Stacked deal',
          'correct': 'Corrected', 'deny': 'Denied', 'redeal': 'Redealt stage', 'accuse': 'Accused',
          'threaten': 'Threatened', 'ignore': 'Ignored', 'npc_error': 'NPC dealing error',
          'repair': 'Corrected invalid deal', 'defended': 'Defended dealer',
          'gunfight': 'Gunfight', 'gunfight_survived': 'Gunfight survived', 'gunfight_lost': 'Run lost'}


def text(surface, value, x, y, size='small', color=(237, 224, 192)):
    font = get_holdem_fonts()[size]
    surface.blit(font.render(str(value), True, color), (x, y))


TRICK_HELP={'peek':'Look at the top card before dealing.',
            'burn_swap':'Exchange the top two cards before burning.',
            'stack':'Choose a different recipient for the next card.',
            'expose':'Reveal the most recently dealt hole card.'}




def dealer_control_help(mouse,repair,settings):
    if mouse and repair.collidepoint(mouse):
        return 'Correct misplaced cards or reset staged cards.'
    if mouse and settings is not None and settings.collidepoint(mouse):
        return 'Select a different dealing mechanic.'
    return None


def button(surface, rect, label, mouse, enabled=True, selected=False, wooden=False):
    if wooden:
        from solitaireplus.games.poker.wild_west_skin import button as themed_button
        themed_button(surface,rect,label,mouse,enabled,selected)
    else:
        from solitaireplus.games.poker.holdem_ui_widgets import draw_modern_button
        draw_modern_button(surface,rect,label,mouse,get_holdem_fonts()['small'],enabled=enabled)
        if selected: pygame.draw.rect(surface,(237,192,96),rect,2,border_radius=5)


def slots(deal):
    dests = list(dict.fromkeys(deal.plan))
    if deal.stage == 'preflop':
        dests += [BURN, BOARD]
    if len(dests) <= 2:
        return {d: pygame.Rect(490 + i * 262, 272, 228, 132) for i, d in enumerate(dests)}
    return {d: pygame.Rect(345 + (i % 4) * 198, 218 + (i // 4) * 110, 188, 100)
            for i,d in enumerate(dests)}


def live_slots(deal):
    # Same logical coordinates as the production Hold'em card renderer.
    coords={0:pygame.Rect(574,500,218,174),
            BURN:LIVE_BURN, BOARD:pygame.Rect(409,282,548,138)}
    for i,(x,y) in enumerate(((180,325),(450,120),(900,120),(1090,325)),1):
        coords[i]=pygame.Rect(x+8,y-56,108,62)
    return {d:coords[d] for d in deal.allowed}


def destination_name(destination, names):
    return {BURN: 'BURN PILE', BOARD: 'COMMUNITY'}.get(destination, names.get(destination, 'Seat'))


def draw_burn_pile(surface,back_art,count,*,outline=False):
    if count<=0: return
    for offset in reversed(range(min(count,3))):
        x,y=LIVE_BURN.x-offset*3,LIVE_BURN.y-offset*3
        if back_art is not None:
            draw_card_back(surface,back_art,x,y,width=62,height=86)
        else:
            pygame.draw.rect(surface,(72,86,100),(x,y,62,86),border_radius=5)
    if outline:
        pygame.draw.rect(surface,(186,175,139),LIVE_BURN,2,border_radius=6)
    rect=pygame.Rect(925,465,104,27)
    draw_translucent_panel(surface,rect,(20,25,28,248),border_color=(185,140,73),border_width=1,radius=5)
    text(surface,f'BURN · {count}',rect.x+6,rect.y+5,'tiny')


@dataclass
class DealerPanel:
    mode: str = 'setup'
    dragging: bool = False
    stack_select: bool = False
    feedback: bool = True
    assistance: bool = False
    log_offset: int = 0
    log_filter: str = 'all'
    log_max: int = 0
    description_offset: int = 0
    description_max: int = 0
    log_cache_key: tuple | None = None
    log_rows: list = field(default_factory=list)
    log_events_count: int = 0
    practice: DealStage | None = None
    practice_index: int = 0
    practice_deck: list = field(default_factory=list)
    note: str = ''
    card_move: tuple | None = None

    def reset_input(self):
        self.dragging = self.stack_select = False
        self.card_move = None

    def open_practice(self):
        self.practice_deck = [{'rank': r, 'suit': s} for s in SUITS for r in RANKS]
        random.shuffle(self.practice_deck)
        self.practice_index = 0
        self.practice = DealStage('preflop', self.practice_deck, destinations('preflop', range(5)))
        self.mode, self.note = 'practice', ''
        self.reset_input()

    def advance_practice(self):
        if self.practice_index == 3:
            self.mode = 'setup'
            self.practice = None
            self.note = 'Practice complete.'
            return
        self.practice_index += 1
        stage = STAGES[self.practice_index]
        self.practice = DealStage(stage, self.practice_deck, destinations(stage))
        self.note = ''
        self.reset_input()

    def set_style(self, game, style):
        game.dealing_style = style
        self.description_offset = 0
        try:
            save_style(style)
            self.note = 'Saved. Applies from the next hand.'
        except OSError:
            self.note = 'Could not save preference; applies for this session.'

    def click_mode(self, pos, game):
        if pos is None:
            return None
        if self.mode in ('setup', 'settings'):
            for style, rect in STYLE_RECTS.items():
                if rect.collidepoint(pos):
                    self.set_style(game, style)
                    return None
            if ASSISTANCE.collidepoint(pos):
                self.assistance=not self.assistance
                return None
            if self.mode == 'setup' and PRACTICE.collidepoint(pos):
                self.open_practice()
            elif self.mode == 'setup' and START.collidepoint(pos):
                self.mode = ''
                return 'start'
            elif SETUP_BACK.collidepoint(pos):
                if self.mode == 'setup':
                    return 'exit'
                self.mode = ''
        elif self.mode == 'log':
            if BACK.collidepoint(pos):
                self.mode = ''
            else:
                for kind,rect in HISTORY_FILTERS.items():
                    if rect.collidepoint(pos):
                        self.log_filter=kind
                        self.log_offset=0
                        break
        return None

    def action(self, event, pos, deal, style, dispute=None):
        """Translate intentional UI input; no betting or career updates here."""
        live = self.mode != 'practice' and dispute is None
        deck_rect = LIVE_DECK.inflate(14,13) if live else DECK
        back_rect = holdem_exit_rect if live else BACK
        repair_rect = LIVE_REPAIR if live else REPAIR
        tricks = LIVE_TRICKS if live else TRICKS
        targets = live_slots(deal) if live else slots(deal)
        if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
            self.reset_input()
            return ('back', None)
        if pos is None:
            if event.type == pygame.MOUSEBUTTONUP:
                self.dragging = False
            return None
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            if back_rect.collidepoint(pos):
                return ('back', None)
            if dispute:
                for action, rect in (NPC_RESPONSES if dispute.npc_dealer else RESPONSES).items():
                    if rect.collidepoint(pos):
                        return ('resolve', action)
                return None
            if self.mode == 'practice' and FEEDBACK.collidepoint(pos):
                self.feedback = not self.feedback
                return None
            if repair_rect.collidepoint(pos):
                return ('repair', None)
            if self.mode != 'practice':
                for action, rect in tricks.items():
                    if rect.collidepoint(pos):
                        if not trick_enabled(deal,action):
                            return None
                        if action == 'stack' and deal.stage == 'preflop':
                            self.stack_select = not self.stack_select
                            return None
                        return ('trick', action)
            if self.stack_select:
                for dest, rect in targets.items():
                    if isinstance(dest,int) and rect.collidepoint(pos):
                        self.stack_select = False
                        return ('stack',dest)
                self.stack_select = False
                return None
            if deck_rect.collidepoint(pos) and not deal.complete:
                self.dragging = True
        if event.type == pygame.MOUSEBUTTONUP and event.button == 1 and self.dragging:
            self.dragging = False
            for dest, rect in targets.items():
                if rect.collidepoint(pos):
                    return ('place', dest)
            if style == 'hybrid' and deck_rect.collidepoint(pos):
                return ('place', deal.expected)
        return None

    def record_move(self, destination):
        self.card_move = (destination, pygame.time.get_ticks())

    def render_setup(self, surface, mouse, game, roster_mode=None):
        from solitaireplus.games.poker.wild_west_skin import text_fit
        from solitaireplus.games.poker.wild_west_dialogue import dialogue_message
        from solitaireplus.games.poker.wild_west_presentation import _wrap
        def setup_button(surface,rect,label,mouse,enabled=True,selected=False):
            button(surface,rect,label,mouse,enabled,selected,wooden=self.mode=='setup')
        text(surface,'WILD WEST HOLD’EM' if self.mode=='setup' else 'DEAL SETTINGS',166,96,'setup_title' if self.mode=='setup' else 'title')
        if self.mode=='setup' and hasattr(game,'wild_west_progression'):
            from solitaireplus.games.poker.wild_west_progression import level_for,next_threshold,THRESHOLDS
            info=game.wild_west_progression.store.summary()
            xp=info['xp']; level=level_for(xp); goal=next_threshold(xp)
            text_fit(surface,f'Player Level: {level}   |   Player XP: {xp:,} / {goal:,}' if goal else f'Player Level: {level}   |   Player XP: {xp:,} (MAX)',pygame.Rect(560,86,331,28),get_holdem_fonts()['small'])
            bar=pygame.Rect(562,120,327,8)
            pygame.draw.rect(surface,(65,65,59),bar,border_radius=4)
            fraction=1.0 if goal is None else (xp-THRESHOLDS[level-1])/(goal-THRESHOLDS[level-1])
            pygame.draw.rect(surface,(205,161,83),(bar.x,bar.y,round(bar.w*fraction),bar.h),border_radius=4)
            setup_button(surface,BOOST_BUTTON,'Gameplay Boosts: '+('On' if info['boosts_enabled'] else 'Off'),mouse,selected=info['boosts_enabled'])
            setup_button(surface,REWARDS_BUTTON,'Rewards',mouse)
        text(surface,'DEALING STYLE',166,151,'name')
        text(surface,'Applies from the next hand',940,153,'small')
        for style,rect in STYLE_RECTS.items():
            setup_button(surface,rect,style.upper(),mouse,selected=game.dealing_style==style)
        draw_translucent_panel(surface,DESCRIPTION_RECT,(13,19,21,255),
                               border_color=(123,105,72),border_width=1,radius=7)
        text(surface,game.dealing_style.upper(),182,252,'name')
        description=dialogue_message('dealing_descriptions',game.dealing_style,
                    '[DEALING STYLE DESCRIPTION - PLACEHOLDER]',preview=True)
        font=get_holdem_fonts()['small']
        step=max(font.size('Ag')[1],font.get_linesize())+3
        area=pygame.Rect(182,280,998,91)
        count=max(1,area.h//step)
        lines=_wrap(description,font,area.w-15)
        self.description_max=max(0,len(lines)-count)
        self.description_offset=max(0,min(self.description_offset,self.description_max))
        clip=surface.get_clip()
        surface.set_clip(clip.clip(area))
        try:
            for i,line in enumerate(lines[self.description_offset:self.description_offset+count]):
                text(surface,line,area.x,area.y+i*step)
        finally:
            surface.set_clip(clip)
        if self.description_max:
            text(surface,'Scroll for more',1077,254,'tiny')
        setup_button(surface,ASSISTANCE,'HYBRID HINTS: '+('ON' if self.assistance else 'OFF'),mouse)
        text(surface,'Optional next-seat guidance in Hybrid mode only.',463,403,'tiny')
        if self.mode=='setup':
            from solitaireplus.npc.game_portraits import get_npc_portrait_surface
            mode=(roster_mode or 'default').upper()
            text(surface,'SEATED OUTLAWS  |  '+mode,166,445,'name')
            for i,npc in enumerate(game.npcs):
                rect=pygame.Rect(166+i*260,474,249,82)
                pygame.draw.rect(surface,(39,46,46),rect,border_radius=7)
                pygame.draw.rect(surface,(101,107,104),rect,1,border_radius=7)
                try:
                    portrait=get_npc_portrait_surface(npc,52)
                    if portrait is not None:
                        surface.blit(portrait,(rect.x+9,rect.y+15))
                except (pygame.error,OSError,AttributeError,KeyError,TypeError,ValueError):
                    pass
                text_fit(surface,npc.get('full_name',npc.get('name','Outlaw')),
                         pygame.Rect(rect.x+70,rect.y+9,rect.w-82,32),font)
                text_fit(surface,npc.get('disposition',''),
                         pygame.Rect(rect.x+70,rect.y+44,rect.w-82,23),get_holdem_fonts()['tiny'])
            setup_button(surface,ROSTER_BUTTON,'SELECT OUTLAWS',mouse)
            setup_button(surface,PRACTICE,'PRACTICE DEALING',mouse)
            can_start=True
            if getattr(game,'wild_west_career',False):
                from solitaireplus.app import state
                from solitaireplus.games.poker.wild_west_career import LOSS_CASH
                can_start=state.career_cash>=abs(LOSS_CASH)
            setup_button(surface,START,'START RUN',mouse,enabled=can_start)
        setup_button(surface,SETUP_BACK,'BACK',mouse)
        note=self.note
        if self.mode=="setup" and hasattr(game,"wild_west_progression") and not game.wild_west_progression.store.summary()["valid"]:
            note="Progression file unreadable. XP cannot be saved until repaired; original retained."
        if self.mode=='setup' and getattr(game,'wild_west_career',False):
            from solitaireplus.games.poker.wild_west_career import WIN_CASH,LOSS_CASH
            career=f'Career Action Event | Victory +${WIN_CASH:,} | Defeat / abandon -${abs(LOSS_CASH):,} | Practice and Back before Start are free.'
            text_fit(surface,career,pygame.Rect(166,561,1034,24),get_holdem_fonts()['tiny'])
            if state.career_cash<abs(LOSS_CASH): note=f'Requires ${abs(LOSS_CASH):,} Career cash to start. Practice and Back remain available.'
        text_fit(surface,note,pygame.Rect(166,644,1034,27),get_holdem_fonts()['tiny'])

    def render_rewards(self,surface,mouse,game):
        from solitaireplus.games.poker.wild_west_progression import REWARDS,THRESHOLDS,level_for
        from solitaireplus.games.poker.wild_west_skin import text_fit
        draw_translucent_panel(surface,SETUP_PANEL,(21,28,31,252),border_color=(185,140,73),border_width=2,radius=12)
        xp=game.wild_west_progression.store.summary()['xp']; level=level_for(xp)
        text(surface,'WILD WEST REWARDS',166,91,'title')
        text(surface,f'LEVEL {level}  |  {xp:,} XP',962,99,'small')
        font=get_holdem_fonts()['small']; tiny=get_holdem_fonts()['tiny']
        for i,(threshold,lines) in enumerate(zip(THRESHOLDS,REWARDS)):
            col,row=divmod(i,5)
            rect=pygame.Rect(166+col*524,147+row*85,510,77)
            earned=i+1<=level
            draw_translucent_panel(surface,rect,(31,40,39,255),border_color=(178,147,80) if earned else (76,77,75),border_width=1,radius=6)
            text_fit(surface,f'Level {i+1}  |  {threshold:,} XP  |  '+('Earned' if earned else 'Locked'),pygame.Rect(rect.x+10,rect.y+5,490,23),font)
            for j,line in enumerate(lines):
                text_fit(surface,line,pygame.Rect(rect.x+10,rect.y+29+j*20,490,20),tiny)
        button(surface,SETUP_BACK,'BACK',mouse,wooden=True)
        text_fit(surface,'Cosmetics remain owned with gameplay boosts disabled. New bonuses apply to the next run.',pygame.Rect(166,602,800,25),tiny)

    def draw(self, surface, mouse, game, names, fronts, back_art, social, dispute=None, dialogue='', roster_mode=None):
        if self.mode=='rewards':
            self.render_rewards(surface,mouse,game)
            return
        if self.mode == '' and game.deal is not None and dispute is None:
            self.draw_live(surface,mouse,game,names,fronts,back_art)
            return
        draw_translucent_panel(surface, SETUP_PANEL if self.mode in ('setup','settings') else PANEL, (21,28,31,252), border_color=(185,140,73),border_width=2,radius=12)
        if self.mode in ('setup','settings'):
            self.render_setup(surface, mouse, game, roster_mode)
            return
        if self.mode == 'log':
            text(surface, 'SALOON HISTORY', 218,145,'title')
            if social.journal is not None:
                from solitaireplus.games.poker.wild_west_presentation import _wrap
                for key,rect in HISTORY_FILTERS.items():
                    button(surface,rect,key.upper(),mouse,selected=self.log_filter==key)
                font=get_holdem_fonts()['small']
                area=pygame.Rect(219,231,925,276)
                step=max(font.size('Ag')[1],font.get_linesize())+3
                visible=max(1,area.h//step)
                cache_key=(id(social.journal),len(social.journal.entries),self.log_filter,step,font.size('Ag'))
                if self.log_cache_key!=cache_key:
                    events=history_events(social.journal.entries,self.log_filter)
                    self.log_rows=[]
                    for event in events:
                        detail=LABELS.get(event.detail,event.detail)
                        if event.seat is not None:
                            detail+=' · '+names.get(event.seat,'Table')
                        prefix=f'H{event.hand}  |  {event.kind.upper()}  |  '
                        color=(196,180,144) if event.kind=='narration' else (237,224,192)
                        self.log_rows.extend((line,color) for line in _wrap(prefix+detail,font,area.w-12))
                    self.log_events_count=len(events)
                    self.log_cache_key=cache_key
                rows=self.log_rows
                self.log_max=max(0,len(rows)-visible)
                self.log_offset=max(0,min(self.log_offset,self.log_max))
                clip=surface.get_clip()
                surface.set_clip(clip.clip(area))
                try:
                    for i,(line,color) in enumerate(rows[self.log_offset:self.log_offset+visible]):
                        text(surface,line,area.x,area.y+i*step,'small',color)
                finally:
                    surface.set_clip(clip)
                if not rows:
                    text(surface,'No matching events.',219,240)
                if self.log_max:
                    track=pygame.Rect(area.right-5,area.y,5,area.h)
                    pygame.draw.rect(surface,(72,78,80),track,border_radius=2)
                    thumb=max(12,round(area.h*visible/len(rows)))
                    y=area.y+round((area.h-thumb)*self.log_offset/self.log_max)
                    pygame.draw.rect(surface,(203,170,108),(track.x,y,5,thumb),border_radius=2)
                text(surface,f'{self.log_events_count} events · scroll for earlier lines',219,515,'tiny')
            else:
                for i,(hand,code,seat) in enumerate(reversed(social.incidents[-12:])):
                    text(surface,f'Hand {hand} · {LABELS.get(code,code)} · {names.get(seat,"Table")}',219,200+i*25)
            if not social.incidents and (social.journal is None or not social.journal.entries):
                text(surface,'No incidents recorded.',219,242)
            button(surface,BACK,'BACK',mouse)
            return
        deal = self.practice if self.mode == 'practice' else game.deal
        if deal is None:
            return
        text(surface, f'{"PRACTICE" if self.mode == "practice" else "DEALER"}  |  {LABELS[deal.stage]}',218,140,'title')
        text(surface, f'{len(deal.placements)} / {len(deal.plan)} cards  ·  {game.hand_dealing_style.upper() if self.mode != "practice" else "TRAINING"}', 218,180)
        if self.mode == 'practice' and self.feedback and deal.expected is not None:
            text(surface, 'Next: '+destination_name(deal.expected,names),610,180,color=(138,210,153))
        elif self.stack_select:
            text(surface, 'Select a recipient for the next card.',610,180)
        if dispute:
            title = 'NPC DEALING ERROR' if dispute.npc_dealer else 'DEALING DISPUTE'
            text(surface,title,218,216,'name',color=(234,121,105))
            text(surface,f'{names.get(dispute.seat,"Table")} · {LABELS.get(dispute.kind,dispute.kind)}',218,252)
            from solitaireplus.games.poker.wild_west_presentation import _wrap
            for i,line in enumerate(_wrap(dialogue,get_holdem_fonts()['small'],920,5)):
                text(surface,line,218,283+i*22)
            text(surface,'Resolve the dispute before betting resumes.',218,401)
            for response, rect in (NPC_RESPONSES if dispute.npc_dealer else RESPONSES).items():
                button(surface,rect,response.upper(),mouse)
            button(surface,BACK,'EXIT',mouse)
            return
        if back_art is not None:
            draw_card_back(surface,back_art,DECK.x,DECK.y,width=DECK.w,height=DECK.h)
        else:
            pygame.draw.rect(surface,(72,86,100),DECK,border_radius=5)
        text(surface,'DECK',DECK.x+10,DECK.bottom+8)
        if deal.peeked is not None:
            text(surface, f'{deal.peeked["rank"]} {deal.peeked["suit"]}',219,414)
        for dest,rect in slots(deal).items():
            pygame.draw.rect(surface,(37,48,50),rect,border_radius=6)
            pygame.draw.rect(surface,(111,102,80),rect,1,border_radius=6)
            text(surface,destination_name(dest,names)[:21],rect.x+8,rect.y+5,'tiny')
            stored = [(j,c) for j,(d,c) in enumerate(deal.placements) if d==dest]
            if len(stored)>4:
                text(surface, f'{len(stored)} cards',rect.right-70,rect.y+5,'tiny')
            for i,(index,card) in enumerate(stored[-4:]):
                x,y=rect.x+8+i*32,rect.y+27
                if self.card_move and self.card_move[0]==dest and index==len(deal.placements)-1:
                    factor=min(1,(pygame.time.get_ticks()-self.card_move[1])/150)
                    x=int(DECK.x+(x-DECK.x)*factor); y=int(DECK.y+(y-DECK.y)*factor)
                if dest==BOARD or dest==0 or index in deal.exposed:
                    draw_card_face(surface,card,x,y,fronts,width=42,height=59)
                elif back_art is not None:
                    draw_card_back(surface,back_art,x,y,width=42,height=59)
                else:
                    pygame.draw.rect(surface,(84,96,111),(x,y,42,59),border_radius=3)
        if self.dragging and mouse is not None and back_art is not None:
            draw_card_back(surface,back_art,mouse[0]-24,mouse[1]-34,width=48,height=67)
        if self.mode != 'practice':
            for name, rect in TRICKS.items():
                enabled=trick_enabled(deal,name)
                button(surface,rect,TRICK_LABELS[name],mouse,enabled)
        else:
            button(surface,FEEDBACK,'FEEDBACK: '+('ON' if self.feedback else 'OFF'),mouse)
        tip=dealer_control_help(mouse,REPAIR,None)
        if tip or self.note:
            text(surface,(tip or self.note)[:95],219,519,'tiny')
        button(surface,REPAIR,'CORRECT / RESET DEAL',mouse)
        button(surface,BACK,'BACK' if self.mode=='practice' else 'EXIT',mouse)


    def draw_live(self,surface,mouse,game,names,fronts,back_art):
        deal=game.deal
        targets=live_slots(deal)
        def back(x,y,w,h):
            if back_art is not None:
                draw_card_back(surface,back_art,x,y,width=w,height=h)
            else:
                pygame.draw.rect(surface,(72,86,100),(x,y,w,h),border_radius=5)
        # Every drop zone remains visible, without revealing the correct recipient
        # in Realistic mode. Hover means drop location, not correctness.
        now=pygame.time.get_ticks()
        for dest,rect in targets.items():
            hovered=self.dragging and mouse is not None and rect.collidepoint(mouse)
            hint=dest==hint_destination(deal,game.hand_dealing_style,self.assistance)
            flash=self.card_move and self.card_move[0]==dest and now-self.card_move[1]<350
            strong=hovered or hint or flash or (self.stack_select and isinstance(dest,int))
            color=(245,202,116) if strong else (186,175,139)
            pygame.draw.rect(surface,color,rect,3 if strong else 2,border_radius=6)
        # Offset the same card artwork to suggest a deck rather than a lone card.
        pygame.draw.rect(surface,(17,23,28),LIVE_DECK.inflate(14,13),border_radius=8)
        pygame.draw.rect(surface,(232,194,110),LIVE_DECK.inflate(14,13),2,border_radius=8)
        for offset in (6,3,0):
            back(LIVE_DECK.x-offset,LIVE_DECK.y-offset,LIVE_DECK.w,LIVE_DECK.h)
        if deal.peeked:
            draw_card_face(surface,deal.peeked,LIVE_DECK.x,LIVE_DECK.y,fronts,width=LIVE_DECK.w,height=LIVE_DECK.h)
        # Burn cards from completed streets stay visible during the next manual stage.
        burned=len(game.burn_cards)
        for offset in reversed(range(min(burned,3))):
            back(LIVE_BURN.x-offset*3,LIVE_BURN.y-offset*3,62,86)
        for label,rect in ((f'DECK · {len(deal.deck)}',pygame.Rect(334,465,108,27)),
                           (f'BURN · {burned+sum(d==BURN for d,_ in deal.placements)}',pygame.Rect(925,465,104,27))):
            draw_translucent_panel(surface,rect,(20,25,28,248),border_color=(185,140,73),border_width=1,radius=5)
            text(surface,label,rect.x+6,rect.y+5,'tiny')
        counts={}
        for index,(dest,card) in enumerate(deal.placements):
            rect=targets[dest]
            i=counts.get(dest,0)
            counts[dest]=i+1
            if dest==BOARD:
                position=min(4,len(game.community_cards)+i)
                x,y,w,h=rect.x+112*position,rect.y,100,138
            elif dest==BURN:
                x,y,w,h=rect.x,rect.y,62,86
            elif dest==0:
                x,y,w,h=rect.x+92*min(i,1),rect.y,126,174
            else:
                x,y,w,h=rect.x+44*min(i,1),rect.y,64,88
            if self.card_move and index==len(deal.placements)-1 and self.card_move[0]==dest and (not isinstance(dest,int) or dest==0):
                t=min(1,(pygame.time.get_ticks()-self.card_move[1])/150)
                x=int(LIVE_DECK.x+(x-LIVE_DECK.x)*t)
                y=int(LIVE_DECK.y+(y-LIVE_DECK.y)*t)
            # NPC nameplates begin 62 pixels into the normal card region;
            # clip staged cards at that same boundary so names stay readable.
            clip=surface.get_clip()
            if isinstance(dest,int) and dest!=0 and y>=rect.y and y<rect.bottom:
                surface.set_clip(clip.clip(pygame.Rect(0,0,surface.get_width(),rect.bottom)))
            try:
                if dest in (BOARD,0) or index in deal.exposed:
                    draw_card_face(surface,card,x,y,fronts,width=w,height=h)
                else:
                    back(x,y,w,h)
            finally:
                surface.set_clip(clip)
        # Dealer controls replace (rather than overlay) the inactive betting controls.
        draw_translucent_panel(surface,holdem_action_panel_rect,(21,28,31,255),
                               border_color=(185,140,73),border_width=2,radius=12)
        heading=f'{LABELS[deal.stage]}  |  {len(deal.placements)}/{len(deal.plan)}'
        text(surface,heading,939,617,'small')
        if self.stack_select:
            text(surface,'Choose seat',1179,620,'tiny')
        for k,rect in LIVE_TRICKS.items():
            enabled=trick_enabled(deal,k)
            button(surface,rect,TRICK_LABELS[k],mouse,enabled)
        button(surface,LIVE_REPAIR,'CORRECT / RESET DEAL',mouse)
        hovered=next((k for k,r in LIVE_TRICKS.items() if mouse and r.collidepoint(mouse)),None)
        instruction=('Select a seat for the next card.' if self.stack_select else
                     'Click deck or drag cards.' if game.hand_dealing_style=='hybrid' else
                     'Drag a card from deck to a destination.')
        if hint_destination(deal,game.hand_dealing_style,self.assistance) is not None and not self.stack_select:
            instruction='Next: '+destination_name(deal.expected,names)
        if self.dragging and mouse is not None:
            drop=next((dest for dest,rect in targets.items() if rect.collidepoint(mouse)),None)
            if drop is not None:
                instruction='Release card: '+destination_name(drop,names)
        message=instruction if self.dragging else dealer_control_help(mouse,LIVE_REPAIR,None) or (TRICK_HELP[hovered] if hovered else self.note or instruction)
        if deal.complete and not deal.valid:
            message='Invalid distribution. Correct/reset deal; dealer chip passes next hand.'
        font=get_holdem_fonts()['tiny']
        lines=[]; line=''
        for word in message.split():
            if font.size((line+' '+word).strip())[0]>392 and line:
                lines.append(line); line=word
            else: line=(line+' '+word).strip()
        if line: lines.append(line)
        draw_translucent_panel(surface,pygame.Rect(925,552,420,52),(20,25,28,245),
                               border_color=(185,140,73),border_width=1,radius=6)
        for i,line in enumerate(lines[:2]):
            text(surface,line,939,557+i*19,'tiny')
        progress=len(deal.placements)/max(1,len(deal.plan))
        pygame.draw.rect(surface,(69,67,60),(939,595,392,4),border_radius=2)
        if progress:
            pygame.draw.rect(surface,(219,173,96),(939,595,round(392*min(1,progress)),4),border_radius=2)
        if self.dragging and mouse is not None:
            back(mouse[0]-35,mouse[1]-48,70,96)
