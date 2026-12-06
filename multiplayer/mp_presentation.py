"""Client-local Hold'em presentation.

The room authority owns every poker value.  This module is deliberately limited
 to animation, sound edges, and cosmetic chip/card movement so multiplayer can
feel like the single-player table without delaying or mutating network state.
"""
import math
import random
import pygame

from holdem_layout import POSITIONS, BET_POINTS, POT_POINT

CHIP_ASSETS=(
    'assets/poker/chip_blue.png',
    'assets/poker/chip_green.png',
    'assets/poker/chip_red.png',
    'assets/poker/chip_yellow.png',
    'assets/poker/chip_black.png',
)


class Presentation:
    def __init__(self,appearance,options=None,sound=None):
        self.appearance=appearance;self.options=options;self.sound=sound or (lambda key:None)
        self.hand=None;self.previous_bets=[0]*6;self.previous_actions=['']*6
        self.previous_folded=[False]*6;self.community=0;self.stage=None;self.complete=False
        self.starts={};self.flights=[];self.win_sound_at=0;self.win_sound_hand=None

    @property
    def enabled(self):return self.options is None or self.options.values['animations']

    @property
    def scale(self):
        return {'slow':1.6,'normal':1,'fast':.55}.get(self.options.values['motion'],1) if self.options else 1

    def _chip_sound(self):
        self.sound(random.choice(('chips_1','chips_2','chips_3')))

    @staticmethod
    def _action_sound_kind(text):
        text=(text or '').strip().lower()
        if text.startswith('checked'):return 'check'
        if text.startswith(('called','bet','raised','all in')):return 'chips'
        if text.startswith('folded'):return 'fold'
        return None

    def update(self,game,now):
        bets=[game.player_round_bet,*game.npc_round_bets]
        actions=[game.player_action_text,*game.npc_action_texts]
        folded=[game.player_folded,*game.npc_folded]

        if self.hand!=game.hand_number:
            self.hand=game.hand_number
            self.starts={('seat',i,j):now+i*65+j*90 for i in range(6) for j in range(2)}
            self.previous_bets=[0]*6;self.previous_actions=['']*6;self.previous_folded=[False]*6
            self.community=0;self.stage=game.current_stage;self.complete=False;self.flights=[]
            self.win_sound_at=0;self.win_sound_hand=None
            # Match single-player: one clear card sound at the beginning of a hand.
            self.sound('card_draw')

        if self.stage is not None and game.current_stage!=self.stage:
            # A repeated action word (for example Checked on two streets) is a
            # new event after the betting round changes.
            self.previous_actions=['']*6

        action_chip_seats=set();chip_sound_played=False
        for i,(old,new) in enumerate(zip(self.previous_actions,actions)):
            if not new or new==old:continue
            kind=self._action_sound_kind(new)
            if kind=='check':self.sound('check')
            elif kind=='chips':
                if not chip_sound_played:self._chip_sound();chip_sound_played=True
                action_chip_seats.add(i)
            elif kind=='fold' and not self.previous_folded[i]:self.sound('card_move')
        # The folded flag also catches snapshots where action text has already advanced.
        for i,(was,is_folded) in enumerate(zip(self.previous_folded,folded)):
            if is_folded and not was and not (actions[i]!=self.previous_actions[i] and self._action_sound_kind(actions[i])=='fold'):
                self.sound('card_move')

        # Animate money moving to the betting points.  Blinds/antes still make
        # a chip sound even though they do not produce an action-text edge.
        for i,(old,new) in enumerate(zip(self.previous_bets,bets)):
            if new>old:
                self.flights.append((now,POSITIONS[i],BET_POINTS[i],max(1,new-old)))
                if i not in action_chip_seats and not chip_sound_played:self._chip_sound();chip_sound_played=True
            elif old and new<old:
                self.flights.append((now,BET_POINTS[i],POT_POINT,old-new))

        # Every newly revealed street uses the same card-draw cue as the
        # single-player Hold'em table.  Showdown adds the face-up flip cue.
        new_cards=len(game.community_cards)-self.community
        if new_cards>0:
            for i in range(self.community,len(game.community_cards)):
                self.starts[('board',i)]=now+(i-self.community)*120
            self.sound('card_draw')

        if game.hand_complete and not self.complete:
            for i,amount in enumerate(bets):
                if amount:self.flights.append((now,BET_POINTS[i],POT_POINT,amount))
            # Aggregate actual awards, including split and side pots.
            payouts={}
            for pot in getattr(game,'last_pot_awards',[]):
                winners=pot.get('winners',[])
                share=pot.get('share',pot.get('amount',0)//max(1,len(winners)))
                for j,i in enumerate(winners):
                    payouts[i]=payouts.get(i,0)+share+(j<pot.get('remainder',0))
            if not payouts:
                winners=game.winner_indexes
                share,extra=divmod(getattr(game,'last_resolved_pot',0),max(1,len(winners)))
                payouts={i:share+(j<extra) for j,i in enumerate(winners)}
            for i,amount in payouts.items():
                if amount>0:self.flights.append((now+round(350*self.scale),POT_POINT,POSITIONS[i],amount))
            self.sound('card_flip')
            if 0 in game.winner_indexes:
                self.win_sound_at=now+450;self.win_sound_hand=game.hand_number
            else:
                if not chip_sound_played:self._chip_sound();chip_sound_played=True

        if self.win_sound_at and now>=self.win_sound_at and self.win_sound_hand==game.hand_number:
            self.sound('hand_win');self.win_sound_at=0

        self.previous_bets=list(bets);self.previous_actions=list(actions);self.previous_folded=list(folded)
        self.community=len(game.community_cards);self.stage=game.current_stage;self.complete=game.hand_complete
        self.flights=[f for f in self.flights if now-f[0]<650*self.scale]

    def card_position(self,key,x,y,w,h,now):
        if not self.enabled or key not in self.starts:return x,y,w,h,False
        elapsed=now-self.starts[key]
        if elapsed<0:return x,y,0,h,True
        progress=max(0,min(1,elapsed/(430*self.scale)))
        if progress>=1:return x,y,w,h,False
        # Slide at full width, then turn the card in place at the end of the deal.
        travel=min(1,progress/.72);ease=1-(1-travel)**3
        left=round(685+(x-685)*ease);top=round(327+(y-327)*ease)
        flip=max(0,(progress-.72)/.28)
        width=max(2,round(w*abs(1-2*flip)))
        return left+(w-width)//2,top,width,h,flip<.5

    def chip(self,surface,point,count=1,amount=0):
        # Give large wagers a visibly richer stack instead of five identical
        # green chips.  This is cosmetic only; authoritative amounts are text.
        level=min(len(CHIP_ASSETS)-1,max(0,int(math.log10(max(1,amount))) if amount else count-1))
        for j in range(min(4,max(1,count))):
            asset=CHIP_ASSETS[max(0,level-j//2)]
            image=self.appearance.image(asset,(25,25)) if self.appearance else None
            x,y=point[0]+j*3,point[1]-j*3
            if image:surface.blit(image,(x,y))
            else:
                pygame.draw.circle(surface,(75,151,86),(round(x+12),round(y+12)),12)
                pygame.draw.circle(surface,(243,232,201),(round(x+12),round(y+12)),10,2)

    def draw(self,surface,game,now,font):
        for i,amount in enumerate([game.player_round_bet,*game.npc_round_bets]):
            if amount and not game.hand_complete:
                self.chip(surface,BET_POINTS[i],1+int(math.log10(max(1,amount))),amount)
                label=font.render(f'${amount:,}',True,(251,241,206))
                shadow=font.render(f'${amount:,}',True,(0,0,0))
                point=BET_POINTS[i]
                label_rect=label.get_rect(midtop=(point[0]+17,point[1]+26))
                label_rect.clamp_ip(surface.get_rect())
                surface.blit(shadow,label_rect.move(1,1))
                surface.blit(label,label_rect)
        pot_amount=game.pot if not game.hand_complete else game.last_resolved_pot
        if pot_amount:
            self.chip(surface,POT_POINT,3+min(3,int(math.log10(max(1,pot_amount)))),pot_amount)
        if self.enabled:
            for start,origin,target,amount in self.flights:
                if now<start:continue
                t=max(0,min(1,(now-start)/(650*self.scale)));t=t*t*(3-2*t)
                self.chip(surface,(origin[0]+(target[0]-origin[0])*t,origin[1]+(target[1]-origin[1])*t),2,amount)
