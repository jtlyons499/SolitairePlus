"""Readable six-seat table and host lobby; uses existing card/portrait art."""
import math
from collections import OrderedDict
import pygame
from mp_assets import remember
from mp_widgets import wooden_button,hand_type,TextInput
from mp_appearance import Appearance
from mp_profile import MultiplayerProfile
from mp_presentation import Presentation
from holdem_layout import SEAT_PANELS, HOLE_CARDS
from mp_showdown import payout_lines,compact_result,table_result,winning_card_keys,net_results,winning_cards_text
from mp_toast import LeaveToast
from mp_chat import MultiplayerChat
from room_quick_chat import QUICK_LINES, BubbleState
from npc_picker import NPCPicker
from solitaireplus.games.poker.holdem_ui import get_card_key as card_key,draw_holdem_glossy_button,get_holdem_fonts
from solitaireplus.games.poker.holdem_ui_options import HoldemSetup

# After a guest's local next-hand countdown ends, the host's new hand is still on its way.
STARTING_GRACE_MS=2000

class RoomView:
    def __init__(self,surface,assets,appearance=None,options=None,sound=None):
        self.appearance=appearance or Appearance(MultiplayerProfile());self.presentation=Presentation(self.appearance,options,sound);self.details=False;self.details_scroll=0;self.history_index=-1;self.mouse=(-1,-1);self.badge_rects=[];self.dragging=False;self.slider=None;self.minimum=0;self.maximum=0;self.log_scroll=0
        self.surface=surface;self.assets=assets;self.buttons=[];self.raise_amount=100;self.hand=-1;self.editing=False;self.amount_text='';self.bet_input=TextInput();self.leave_toast=LeaveToast();self.chat=MultiplayerChat();self.active_tab='log';self.quick_open=False;self.bubbles=BubbleState()
        # Surfaces reused across frames instead of rebuilt every draw (B84).
        self.setup=HoldemSetup(multiplayer=True);self.setup_owner=None
        self.npc_picker=NPCPicker()
        self._fonts={};self._card_cache=OrderedDict();self._panel_layers=OrderedDict();self._fill_layers=OrderedDict()
        try:
            fonts=get_holdem_fonts();self.font=fonts['small'];self.small=fonts['tiny'];self.large=fonts['title']
        except Exception:
            self.font=pygame.font.SysFont("georgia",23);self.small=pygame.font.SysFont("georgia",18);self.large=pygame.font.SysFont("georgia",29)
    def text(self,text,x,y,font=None,color=(246,237,207)):
        self.surface.blit((font or self.font).render(str(text),True,color),(x,y))
    def button(self,label,rect,action,enabled=True):
        rect=pygame.Rect(rect);width=self.small.size(label)[0]
        font=self.small if width<=rect.w-14 else self.button_font(max(12,int(18*(rect.w-14)/width)))
        draw_holdem_glossy_button(self.surface,rect,label,self.mouse,font,enabled,attention=enabled and action=='check_call')
        if enabled:self.buttons.append((rect,action))
    def wager_button(self,label,amount,rect,action,enabled,color):
        rect=pygame.Rect(rect)
        fill=color if enabled else (45,49,53)
        if enabled and rect.collidepoint(self.mouse):fill=tuple(min(255,c+22) for c in fill)
        pygame.draw.rect(self.surface,fill,rect,border_radius=9)
        pygame.draw.rect(self.surface,(220,190,125) if enabled else (95,103,106),rect,2,border_radius=9)
        ink=(255,247,224) if enabled else (160,165,165)
        for text,y,size in ((label,rect.y+4,19),(amount,rect.y+25,16)):
            if not text:continue
            font=self.button_font(size)
            image=font.render(text,True,ink)
            if image.get_width()>rect.w-12:image=pygame.transform.smoothscale(image,(rect.w-12,image.get_height()))
            self.surface.blit(image,image.get_rect(midtop=(rect.centerx,y)))
        if enabled:self.buttons.append((rect,action))
    def button_font(self,size):
        """The smaller Georgia for a label too wide for its button, built once per size."""
        font=self._fonts.get(size)
        if font is None:font=self._fonts[size]=pygame.font.SysFont('georgia',size)
        return font
    def is_text_entry_active(self):
        return bool(self.editing or self.chat.editing or self.setup.focus or self.npc_picker.seat is not None)
    def chat_rects(self):
        return (pygame.Rect(32,710,260,28),pygame.Rect(300,710,72,28))
    def apply_setup(self,table):
        values=self.setup.values(self.setup.amount(self.setup.buy_in))
        if values is None:return False
        stack,blind,interval,multiplier=values
        return table.authority.configure(stack=stack,small_blind=blind,interval=interval,multiplier=multiplier)
    def event(self,event,mouse,table):
        if self.quick_open:
            if event.type==pygame.KEYDOWN and event.key==pygame.K_ESCAPE:self.quick_open=False
            if event.type==pygame.MOUSEBUTTONDOWN and event.button==1:
                for i,line in enumerate(QUICK_LINES):
                    if pygame.Rect(482,253+i*44,402,39).collidepoint(mouse):
                        table.act('chat',line);break
                self.quick_open=False
            return True
        if (table.message.get('type') not in ('lobby','waiting','connecting') and not self.details
                and self.active_tab=='chat' and event.type==pygame.MOUSEBUTTONDOWN and event.button==1
                and pygame.Rect(209,618,163,28).collidepoint(mouse)):
            self.chat.close();self.quick_open=True;return True
        if self.npc_picker.event(event,mouse,table):return True
        if getattr(table,'hosting',False) and table.message.get('type')=='lobby':
            action=self.setup.event(event,mouse,692,300)
            if action=='apply':self.apply_setup(table);return True
            if action:return True
        log_tab=pygame.Rect(32,618,88,28);chat_tab=pygame.Rect(126,618,76,28)
        input_rect,send_rect=self.chat_rects()
        if table.message.get('type') not in ('lobby','waiting') and not self.details and event.type==pygame.MOUSEBUTTONDOWN and event.button==1:
            if log_tab.collidepoint(mouse):
                self.active_tab='log';self.chat.close();return True
            if chat_tab.collidepoint(mouse):
                self.active_tab='chat';return True
        if table.message.get('type') not in ('lobby','waiting') and not self.details and self.active_tab=='chat' and self.chat.event(event,mouse,table,input_rect,send_rect):
            return True
        if self.details:
            if event.type==pygame.KEYDOWN and event.key==pygame.K_ESCAPE:self.details=False
            elif event.type==pygame.MOUSEWHEEL:self.details_scroll=max(0,self.details_scroll-event.y)
            elif event.type==pygame.MOUSEBUTTONDOWN and event.button==1:
                for rect,action in self.buttons:
                    if not rect.collidepoint(mouse):continue
                    if action=='close_details':self.details=False
                    elif action=='history_prev':self.history_index=max(0,self.history_index-1);self.details_scroll=0
                    elif action=='history_next':self.history_index+=1;self.details_scroll=0
                    break
            return True
        if event.type==pygame.MOUSEWHEEL:
            if self.active_tab=='chat':
                self.chat.event(event,mouse,table,*self.chat_rects());return True
            if pygame.Rect(20,610,365,140).collidepoint(mouse):
                self.log_scroll=max(0,self.log_scroll+event.y);return True
            return False
        if event.type==pygame.MOUSEBUTTONUP or self.slider is None:self.dragging=False
        if event.type==pygame.MOUSEBUTTONDOWN and event.button==1 and self.slider and self.slider.collidepoint(mouse):self.dragging=True
        if self.dragging and event.type in (pygame.MOUSEMOTION,pygame.MOUSEBUTTONDOWN):
            fraction=max(0,min(1,(mouse[0]-self.slider.x)/self.slider.w))
            self.raise_amount=round(self.minimum+fraction*(self.maximum-self.minimum));return True
        if self.editing and event.type==pygame.KEYDOWN and getattr(event,'mod',0) & pygame.KMOD_CTRL:
            self.amount_text=self.bet_input.event(event,self.amount_text,9,digits=True);self.raise_amount=int(self.amount_text or 0);return True
        if event.type==pygame.TEXTINPUT and self.editing:
            self.amount_text=self.bet_input.event(event,self.amount_text,9,digits=True)
            self.raise_amount=int(self.amount_text or 0);return True
        if event.type==pygame.KEYDOWN and self.editing:
            if event.key==pygame.K_BACKSPACE:self.amount_text=self.amount_text[:-1];self.raise_amount=int(self.amount_text or 0)
            elif event.key in (pygame.K_RETURN,pygame.K_KP_ENTER):table.act('bet_raise',self.raise_amount);self.editing=False;pygame.key.stop_text_input()
            elif event.key==pygame.K_ESCAPE:self.editing=False;pygame.key.stop_text_input()
            return True
        if event.type==pygame.MOUSEBUTTONDOWN and event.button==1:
            for rect,action in self.buttons:
                if rect.collidepoint(mouse):
                    if action=='copy':
                        try:pygame.scrap.put_text(table.code)
                        except pygame.error:table.status='Room code: '+table.code
                    elif isinstance(action,tuple):
                        if action[0]=='npc':table.authority.configure(seat=action[1],delta=action[2])
                        elif action[0]=='npc_picker' and table.hosting and table.message.get('type')=='lobby':
                            self.setup.blur();self.npc_picker.open(table,action[1])
                        elif action[0]=='stack':table.authority.configure(stack=action[1])
                        elif action[0]=='amount':self.raise_amount=action[1]
                        elif action[0]=='allin':
                            if action[1]<=table.game.current_bet:table.act('check_call')
                            else:table.act('bet_raise',action[1])
                    elif action=='shuffle_npcs' and table.hosting and table.message.get('type')=='lobby':table.authority.shuffle_npc_seats()
                    elif action=='edit':self.editing=True;self.amount_text='';self.bet_input=TextInput();pygame.key.start_text_input()
                    elif action=='details':self.details=True;self.details_scroll=0;self.history_index=len(getattr(table,'payout_history',[]))-1
                    elif action=='raise':table.act('bet_raise',self.raise_amount)
                    elif action=='start' and table.hosting and table.message.get('type')=='lobby':
                        if self.apply_setup(table):
                            # Configuring the lobby advances the authority revision.
                            # Refresh the local view before issuing the start action.
                            table.apply(table.view(0))
                            table.act(action)
                    else:table.act(action)
                    return True
        return False
    def card(self,card,x,y,w=66,h=92,key=None,dimmed=False,highlight=False):
        image=self.assets.cards.get(card_key(card),self.assets.back) if card else self.assets.back
        # Winning cards must be face-up at their final positions even if a deal animation is still running.
        if highlight and card and not dimmed:hidden=False
        else:x,y,w,h,hidden=self.presentation.card_position(key,x,y,w,h,pygame.time.get_ticks())
        if w<=0:return  # staggered deal has not started yet
        if hidden:image=self.assets.back
        scaled,shadow=self.scaled_card(image,w,h)
        self.surface.blit(shadow,(x+4,y+5))
        self.surface.blit(scaled,(x,y))
        if dimmed:self.surface.blit(self.fill_layer((w,h),(24,28,32,105)),(x,y))
        if highlight and card and not hidden and not dimmed:
            rect=pygame.Rect(x,y,w,h)
            # Soft, cached exterior halo; leave the face artwork unobscured.
            glow_key=('winning_card_glow',w,h)
            glow=self._fill_layers.get(glow_key)
            if glow is None:
                glow=pygame.Surface((w+10,h+10),pygame.SRCALPHA)
                for inset,alpha in ((0,18),(1,28),(2,40),(3,55),(4,75)):
                    pygame.draw.rect(glow,(226,188,93,alpha),glow.get_rect().inflate(-2*inset,-2*inset),1,border_radius=max(3,10-inset))
                glow=remember(self._fill_layers,glow_key,glow)
            self.surface.blit(glow,(x-5,y-5))
            pygame.draw.rect(self.surface,(218,181,89),rect,2,border_radius=6)
    def scaled_card(self,image,w,h):
        """The card art scaled to w x h and its shadow, built once per image and size.

        The entry keeps the image alive, so its id cannot be reused by another surface."""
        key=(id(image),w,h);entry=self._card_cache.get(key)
        if entry is not None and entry[0] is image:
            self._card_cache.move_to_end(key);return entry[1],entry[2]
        # Single-player-style depth: a small shadow keeps cards readable over
        # custom felts and makes deal animations feel less flat.
        shadow=pygame.Surface((max(1,w),max(1,h)),pygame.SRCALPHA)
        pygame.draw.rect(shadow,(0,0,0,80),shadow.get_rect(),border_radius=max(3,w//12))
        entry=remember(self._card_cache,key,(image,pygame.transform.smoothscale(image,(w,h)),shadow))
        return entry[1],entry[2]
    def fit_text(self,text,x,y,width,font,color):
        """Keep long names and numeric labels inside their assigned panel."""
        text=str(text)
        if font.size(text)[0]>width:
            while text and font.size(text+'…')[0]>width:text=text[:-1]
            text+='…'
        self.text(text,x,y,font,color)
    def draw(self,table,mouse=None):
        if mouse is not None:self.mouse=mouse
        s=self.surface
        if table.message.get('type') in ('lobby','waiting'):
            s.fill((19,23,30))
        else:
            self.appearance.background(s)
        self.buttons=[];self.slider=None;self.leave_toast.sync(table)
        back=self.appearance.selected('back',self.assets.back.get_size())
        if back:self.assets.back=back
        logo=self.appearance.image('assets/poker/logos/texas_holdem.png',(225,76))
        if logo:s.blit(logo,(20,92))
        else:self.text('HOLD’EM',24,105,self.large)
        code_rect=pygame.Rect(20,15,310,40)
        self.text('Room Code: '+(table.code or '…'),24,23)
        if table.code:self.buttons.append((code_rect,'copy'))
        if code_rect.collidepoint(self.mouse) and table.code and not self.details:
            self.panel((350,20,120,30));self.text('copy code',361,23,self.small)
        self.text(table.status[:95],430,66,self.small)
        if table.failed:
            self.text('Connection ended. Leave and create/join a new room.',230,325,self.large);self.leave_toast.draw(s,self.small);return
        m=table.message
        if self.setup_owner is not table:
            self.setup.blur();self.setup.reset();self.setup_owner=table
        if m['type']!='lobby':self.setup.blur();self.npc_picker.close()
        if m['type']=='connecting':self.text('Connecting to relay…',440,325,self.large);self.leave_toast.draw(s,self.small);return
        if m['type'] in ('lobby','waiting'):
            self.draw_configuration(table,m)
            self.leave_toast.draw(s,self.small);return
        g=table.game;now=pygame.time.get_ticks()
        if self.presentation.hand!=g.hand_number:self.log_scroll=0
        self.presentation.update(g,now);self.badge_rects=[]
        self.appearance.felt(s,pygame.Rect(150,170,1066,446))
        # A single central board and pot strip, clear of the six seat panels.
        self.panel((500,296,386,48))
        stage=(g.current_stage or 'preflop').replace('_',' ').title()
        remaining=g.hands_until_blind_increase() if getattr(g,'blind_interval',0) else None
        label=f'Hand {g.hand_number} | {stage} | ${g.small_blind:,}/${g.big_blind:,}'
        if remaining is not None:label+=f' | Up in {remaining}'
        self.fit_text(label,512,299,362,self.button_font(17),(218,225,216))
        pot_label=('Last pot' if g.hand_complete else 'Pot')+f': ${g.pot if not g.hand_complete else g.last_resolved_pot:,}'
        self.fit_text(pot_label,512,319,275,self.button_font(21),(255,225,150))
        winning_keys=winning_card_keys(g)
        for i,card in enumerate(g.community_cards):self.card(card,416+i*108,350,100,140,key=('board',i),highlight=('board',i) in winning_keys)
        stacks=[g.player_stack,*g.npc_stacks];hands=[g.player_hand,*g.npc_hands]
        folded=[g.player_folded,*g.npc_folded];actions=[g.player_action_text,*g.npc_action_texts]
        physical=[m['physical_seat']]+[i for i in range(6) if i!=m['physical_seat']]
        for i,(x,y,w,h) in enumerate(SEAT_PANELS):
            active=g.current_actor==i and not g.hand_complete
            seat=m['seats'][physical[i]];name=g.names[i]
            # A folded local player's own cards remain visible; never reveal folded opponents.
            if (i==0 and hands[i]) or (not folded[i] and (hands[i] or i in g.hand_seat_indexes)):
                cx,cy,cw,ch,step=HOLE_CARDS[i]
                for j in range(2):self.card(hands[i][j] if len(hands[i])>j else None,cx+j*step,cy,cw,ch,key=('seat',i,j),dimmed=bool(folded[i]),highlight=('seat',i,j) in winning_keys)
            winner=g.hand_complete and i in g.winner_indexes
            panel=pygame.Rect(x,y,w,h);self.panel(panel,active)
            if winner:pygame.draw.rect(s,(138,228,128),panel,3,border_radius=10)
            avatar=pygame.Rect(x+5,y+4,62,62)
            if seat['kind']=='Human':
                public=table.public_profiles.get(seat.get('identity'),{})
                self.appearance.avatar(s,public,avatar,name)
                dot=(105,220,125) if seat.get('connected') else (205,83,76)
                pygame.draw.circle(s,dot,(avatar.right-5,avatar.bottom-5),7)
                pygame.draw.circle(s,(20,22,22),(avatar.right-5,avatar.bottom-5),7,2)
            elif i>0:self.assets.portrait(g.npcs[i-1],avatar)
            if active:pygame.draw.ellipse(s,(239,196,77),avatar,3)
            tx=x+74;available=w-82;name_font=self.button_font(19);stack_font=self.button_font(18)
            badge=pygame.Rect(tx,y+4,min(available,max(40,name_font.size(name)[0]+8)),22)
            self.badge_rects.append(badge)
            self.fit_text(name,tx,y+3,available,name_font,(246,237,207))
            self.fit_text(f'${stacks[i]:,}',tx,y+25,available,stack_font,(255,225,150))
            action=('Disconnected' if not seat['connected'] else 'Busted' if stacks[i]==0 and g.hand_complete else 'All in' if stacks[i]==0 and i in g.hand_seat_indexes else 'Sitting out' if physical[i] in m.get('resting_seats',[]) and i not in g.hand_seat_indexes else 'Folded' if folded[i] else actions[i])
            roles=[]
            if g.dealer_index==i:roles.append('D')
            if g.small_blind_index==i:roles.append('SB')
            if g.big_blind_index==i:roles.append('BB')
            status='WINNER' if winner else 'TO ACT' if active else action or 'Ready'
            if roles:status=' / '.join(roles)+' | '+status
            self.fit_text(status,tx,y+47,available,self.button_font(15),(157,239,155) if winner else (242,202,79) if active else (218,225,216))
        self.panel((20,610,365,140))
        chat_messages=m.get('chat_messages',[])
        chat_unread=self.chat.sync_unread(chat_messages,self.active_tab=='chat')
        draw_holdem_glossy_button(s,pygame.Rect(32,618,88,28),'GAME LOG',self.mouse,self.small,True,selected=self.active_tab=='log')
        draw_holdem_glossy_button(s,pygame.Rect(126,618,76,28),'CHAT'+(' •' if chat_unread else ''),self.mouse,self.small,True,selected=self.active_tab=='chat')
        if self.active_tab=='chat':
            self.button('Quick Chat',(209,618,163,28),'quick_chat')
        if self.active_tab=='log':
            self.button('Payout History',(209,618,163,28),'details',bool(getattr(table,'last_payout',None)) or g.hand_complete)
        self.button('Rejoin next hand' if m.get('sit_out') else 'Sit out next hand',(20,566,205,32),'sit_out',not table.pending)
        self.panel((920,566,420,38))
        description=hand_type(g)
        if description.endswith('-high'):description='High card: '+description[:-5]
        hand_label=self.font.render(description,True,(246,237,207))
        if hand_label.get_width()>390:hand_label=pygame.transform.smoothscale(hand_label,(390,hand_label.get_height()))
        s.blit(hand_label,hand_label.get_rect(midleft=(935,585)))
        if g.player_stack<=0 and (g.hand_complete or 0 not in g.hand_seat_indexes):
            if m.get('buyback_pending'):
                self.button('Buy back queued',(235,566,200,32),'buyback',False)
                self.text('Rejoining next hand',244,600,self.small,(242,202,79))
            else:
                self.button('Buy back $'+str(m.get('starting_stack',g.starting_stack)),(235,566,200,32),'buyback',not table.pending)
        if self.active_tab=='chat':
            input_rect,send_rect=self.chat_rects()
            self.chat.draw_messages(s,chat_messages,pygame.Rect(32,652,340,52),self.small,(218,225,216),(242,202,79),max_lines=2)
            self.panel(input_rect,self.chat.active)
            placeholder=self.chat.text if self.chat.text else 'Type a message…'
            color=(246,237,207) if self.chat.text else (150,165,160)
            shown_text=MultiplayerChat._fit(self.small,placeholder+('|' if self.chat.active else ''),input_rect.w-16)
            self.text(shown_text,input_rect.x+8,input_rect.y+5,self.small,color)
            draw_holdem_glossy_button(s,send_rect,'SEND',self.mouse,self.small,bool(self.chat.text.strip()))
        else:
            lines=m.get('public_log',g.get_hand_history_lines())
            font=self.button_font(17)
            wrapped=[]
            for line in lines:
                current=''
                for word in str(line).split():
                    candidate=(current+' '+word).strip()
                    if current and font.size(candidate)[0]>323:
                        wrapped.append(current);current=word
                    else:current=candidate
                if current:wrapped.append(current)
            self.log_scroll=min(self.log_scroll,max(0,len(wrapped)-4))
            end=len(wrapped)-self.log_scroll;shown=wrapped[max(0,end-4):end]
            clip=s.get_clip();s.set_clip(pygame.Rect(32,652,340,90))
            for j,line in enumerate(shown):self.text(line,35,652+j*21,font)
            s.set_clip(clip)
            if len(wrapped)>4:
                track=pygame.Rect(375,652,4,84)
                pygame.draw.rect(s,(64,79,77),track,border_radius=2)
                height=max(9,round(track.h*4/len(wrapped)))
                offset=round((track.h-height)*(1-self.log_scroll/max(1,len(wrapped)-4)))
                pygame.draw.rect(s,(190,204,195),(track.x,track.y+offset,track.w,height),border_radius=2)
        self.panel((920,610,420,140))
        if g.hand_complete:
            ready=m.get('ready_count',0);total=m.get('ready_total',1)
            summary=compact_result(g)
            for j,line in enumerate(summary):
                label=self.small.render(line,True,(246,237,207))
                if label.get_width()>385:label=pygame.transform.smoothscale(label,(385,label.get_height()))
                s.blit(label,(937,619+j*23))
            cards_text=winning_cards_text(g,winning_keys)
            if cards_text:self.fit_text('Best five: '+cards_text,937,667,385,self.button_font(17),(255,223,68))
            self.text(self.next_hand_text(table,m,now),937,690,self.button_font(16))
            net=net_results(g).get(0)
            if net is not None:self.fit_text(f'YOUR NET: {"+" if net>=0 else "-"}${abs(net):,}',937,714,385,self.button_font(22),(157,239,155) if net>0 else (245,150,140) if net<0 else (218,225,216))
        else:
            active=g.current_actor==0 and g.actor_needs_action(0) and not table.pending
            if active:
                turn_rect=pygame.Rect(920,530,420,30)
                s.blit(self.fill_layer(turn_rect.size,(125,91,18,225)),turn_rect)
                pygame.draw.rect(s,(242,202,79),turn_rect,2,border_radius=8)
                turn=self.small.render('YOUR TURN',True,(255,248,218));s.blit(turn,turn.get_rect(center=turn_rect.center))
            call=g.get_player_amount_to_call();minimum=g.get_minimum_raise_to() if g.current_bet else g.big_blind
            maximum=g.player_stack+g.player_round_bet
            if self.hand!=g.hand_number:self.hand=g.hand_number;self.raise_amount=minimum;self.editing=False;self.log_scroll=0
            self.raise_amount=min(maximum,max(minimum,self.raise_amount))
            canraise=active and (not g.current_bet or g.can_player_raise()) and maximum>g.current_bet
            self.wager_button('FOLD','',(930,617,99,49),'fold',active,(137,48,48))
            self.wager_button('CALL' if call else 'CHECK',f'${min(call,g.player_stack):,}' if call else 'No wager',(1036,617,133,49),'check_call',active,(139,104,35))
            self.wager_button('RAISE TO' if g.current_bet else 'BET',f'${self.raise_amount:,}',(1176,617,154,49),'raise',canraise,(42,105,71))
            self.minimum=min(minimum,maximum);self.maximum=maximum
            rail=pygame.Rect(940,687,230,10);pygame.draw.rect(s,(75,88,91),rail,border_radius=5)
            fraction=max(0,min(1,(self.raise_amount-self.minimum)/max(1,maximum-self.minimum)))
            if fraction:pygame.draw.rect(s,(188,157,80) if canraise else (100,105,105),(rail.x,rail.y,max(1,round(rail.w*fraction)),rail.h),border_radius=5)
            pygame.draw.circle(s,(231,205,139) if canraise else (130,138,140),(round(rail.x+rail.w*fraction),rail.centery),9)
            if canraise:self.slider=rail.inflate(0,18)
            else:self.dragging=False
            self.button(self.amount_text+'|' if self.editing else 'EDIT $',(1180,674,145,30),'edit',canraise)
            for j,(label,value) in enumerate((('MIN',minimum),('½ POT',max(minimum,g.current_bet+g.pot//2)),('POT',max(minimum,g.current_bet+g.pot)),('ALL IN',maximum))):
                action=('allin',maximum) if label=='ALL IN' else ('amount',value)
                self.button(label,(935+j*99,710,92,29),action,active if label=='ALL IN' else canraise)
        self.presentation.draw(s,g,now,self.small)
        if g.hand_complete:
            title,description=table_result(g)
            banner=pygame.Rect(405,494,510,50);s.blit(self.fill_layer(banner.size,(12,18,18,235)),banner)
            pygame.draw.rect(s,(235,190,70),banner,2,border_radius=12)
            for line,dy,font,color in ((title,13,self.button_font(21),(255,225,150)),(description,35,self.button_font(17),(246,237,207))):
                text=font.render(line,True,color)
                if text.get_width()>banner.w-30:text=pygame.transform.smoothscale(text,(banner.w-30,text.get_height()))
                s.blit(text,text.get_rect(center=(banner.centerx,banner.y+dy)))
        opts=self.presentation.options
        enabled=opts is None or opts.values.get('speech_bubbles',True)
        bubble=self.bubbles.update((id(table),m.get('generation')),chat_messages,g.names,now,enabled)
        if bubble and not self.details and not self.quick_open:
            index,line=bubble
            x,y,w,h=SEAT_PANELS[index]
            bx=max(8,min(1366-248,x+(w-240)//2));by=y-38 if index==0 else y+h+2
            rect=pygame.Rect(bx,by,240,34)
            self.panel(rect);self.fit_text(line,bx+8,by+8,224,self.button_font(16),(255,240,200))
        if self.quick_open:
            s.blit(self.fill_layer(s.get_size(),(0,0,0,150)),(0,0))
            self.panel((460,201,446,300));self.text('QUICK CHAT',482,215,self.large)
            for i,line in enumerate(QUICK_LINES):
                draw_holdem_glossy_button(s,pygame.Rect(482,253+i*44,402,39),line,self.mouse,self.small,True)
            self.text('Click outside or press Esc to close',482,480,self.small)
        if self.details:
            history=getattr(table,'payout_history',[])
            if history:
                self.history_index=max(0,min(self.history_index,len(history)-1))
                self.draw_details(history[self.history_index])
                self.button('Previous',(745,165,115,38),'history_prev',self.history_index>0)
                self.button('Next',(875,165,115,38),'history_next',self.history_index<len(history)-1)
            else:self.draw_details(getattr(table,'last_payout',None) or g)

        if m.get('waiting_names'):self.text('Joining next hand: '+', '.join(m['waiting_names']),390,748,self.small)
        self.leave_toast.draw(s,self.small)

    def draw_configuration(self,table,m):
        """Neutral setup screen; gameplay still uses the selected cosmetics."""
        s=self.surface
        gold=(230,197,127); muted=(173,184,197); ink=(235,238,242)
        heading=self.button_font(30); body=self.button_font(23); detail=self.button_font(19)
        self.text('TABLE CONFIGURATION' if m['type']=='lobby' else 'JOINING BETWEEN HANDS',430,115,heading,gold)
        for rect in ((32,190,620,480),(672,190,662,458)):
            pygame.draw.rect(s,(31,37,46),rect,border_radius=12)
            pygame.draw.rect(s,(74,85,98),rect,1,border_radius=12)
        self.text('TABLE SEATING',52,210,heading,gold)
        self.text('TABLE SETTINGS',692,210,heading,gold)
        if table.hosting and m['type']=='lobby' and any(seat['kind']=='NPC' for seat in m['seats']):
            self.button('Shuffle NPCs',(458,211,168,36),'shuffle_npcs')
        for i,seat in enumerate(m['seats']):
            y=267+i*62
            pygame.draw.rect(s,(40,47,57),(48,y,588,54),border_radius=7)
            name=str(seat['name'])
            while name and body.size(name)[0]>350:name=name[:-1]
            self.text(f'{i+1}. {name}',62,y+3,body,ink)
            status=('Connected' if seat['connected'] else 'Disconnected') if seat['kind']=='Human' else 'Computer player'
            self.text(status,90,y+30,detail,muted)
            if table.hosting and m['type']=='lobby' and seat['kind']=='NPC':
                self.button('Select NPC',(442,y+9,184,36),('npc_picker',i))
                if i not in table.authority.humans.values():
                    self.assets.portrait(table.authority.npcs[i-1],pygame.Rect(389,y+5,44,44))
        blind=m.get('small_blind',25);interval=m.get('blind_interval',0);multiplier=m.get('blind_multiplier',2.0)
        self.text('Applied settings',692,465,body,gold)
        self.text(f"Buy-in: ${m['starting_stack']:,}",692,505,body,ink)
        self.text(f'Blinds: ${blind:,} / ${blind*2:,}',692,542,body,ink)
        self.text(f'{multiplier:g}x every {interval} hands' if interval else 'Fixed blinds',692,579,body,muted)
        if table.hosting and m['type']=='lobby':
            self.setup.draw(s,self.mouse,detail,692,300)
            self.button('Start table',(860,665,260,40),'start',bool(table.code))
        else:
            self.text('Waiting for the host to start the table.',692,300,body,muted)
        if m.get('waiting_names'):
            names='Waiting: '+', '.join(m['waiting_names'])
            while names and detail.size(names)[0]>780:names=names[:-1]
            self.text(names,48,700,detail,muted)
        if self.npc_picker.seat is not None:self.npc_picker.draw(self,table)

    def panel(self,rect,active=False):
        rect=pygame.Rect(rect);self.surface.blit(self.panel_layer(rect.size),rect)
        pygame.draw.rect(self.surface,(230,190,72) if active else (144,165,159),rect,3 if active else 1,border_radius=10)

    def panel_layer(self,size):
        """panel()'s translucent rounded fill for one size, built once and reused."""
        layer=self._panel_layers.get(size)
        if layer is not None:self._panel_layers.move_to_end(size);return layer
        layer=pygame.Surface(size,pygame.SRCALPHA)
        pygame.draw.rect(layer,(12,23,25,220),layer.get_rect(),border_radius=10)
        return remember(self._panel_layers,size,layer)

    def fill_layer(self,size,color):
        """A translucent rectangle of one size and colour, built once and reused."""
        key=(tuple(size),tuple(color));layer=self._fill_layers.get(key)
        if layer is not None:self._fill_layers.move_to_end(key);return layer
        layer=pygame.Surface(size,pygame.SRCALPHA);layer.fill(color)
        return remember(self._fill_layers,key,layer)

    @classmethod
    def next_hand_text(cls,table,message,now):
        """The line under a finished hand: the countdown, then what the table waits for.

        A guest's own clock reaches the end of the countdown a moment before the host's new
        hand arrives (network delay plus a host frame), so for STARTING_GRACE_MS after that it
        says the hand is starting; only then (or at once on the host, which knows) is the
        table waiting for players."""
        seconds=cls.countdown_seconds(table,message,now)
        if seconds>0:return 'Next hand in '+str(seconds)+' seconds'
        until=getattr(table,'countdown_until',None)
        if (not getattr(table,'hosting',False) and isinstance(until,(int,float)) and not isinstance(until,bool)
                and math.isfinite(until) and now-until<STARTING_GRACE_MS):
            return 'Starting next hand…'
        return 'Waiting for players to rejoin'

    @staticmethod
    def countdown_seconds(table,message,now):
        """Whole seconds to the next hand.

        From the table's local countdown_until timestamp (same clock as pygame.time.get_ticks)
        when it has one, so the host need not bump the revision every second (B70);
        otherwise the host's next_hand_seconds, as older hosts send it."""
        until=getattr(table,'countdown_until',None)
        if isinstance(until,(int,float)) and not isinstance(until,bool) and math.isfinite(until):
            return max(0,math.ceil((until-now)/1000))
        seconds=message.get('next_hand_seconds',6)
        return seconds if isinstance(seconds,int) and not isinstance(seconds,bool) else 6

    def draw_details(self,g):
        s=self.surface;s.blit(self.fill_layer(s.get_size(),(0,0,0,185)),(0,0))
        self.panel((215,145,930,475));self.text('Payout History • Hand '+str(g.hand_number),240,163,self.large)
        self.button('Close',(1020,165,105,38),'close_details')
        lines=payout_lines(g)
        nets=net_results(g)
        if nets:
            lines=['NET RESULT (payouts + refunds − wagers):']+[f'{name}: {"+" if nets[i]>=0 else "-"}${abs(nets[i]):,}' for i,name in enumerate(g.names) if i in nets]+['']+lines
        lines+=['Revealed hands:']+[g.names[int(i)]+': '+hand for i,hand in getattr(g,'showdown_hands',{}).items()]
        lines.append('Amounts above distinguish gross payouts from net profit or loss.')
        # Wrap whole explanations rather than cutting names or hand kickers off.
        wrapped=[]
        for line in lines:
            words=line.split();current=''
            for word in words:
                candidate=(current+' '+word).strip()
                if self.small.size(candidate)[0]>850 and current:wrapped.append(current);current=word
                else:current=candidate
            wrapped.append(current)
        self.details_scroll=min(self.details_scroll,max(0,len(wrapped)-14))
        for j,line in enumerate(wrapped[self.details_scroll:self.details_scroll+14]):self.text(line,240,220+j*25,self.small)
        self.text(f'Lines {min(len(wrapped),self.details_scroll+1)}–{min(len(wrapped),self.details_scroll+14)} of {len(wrapped)} • Scroll for more • Esc closes',240,588,self.small)
