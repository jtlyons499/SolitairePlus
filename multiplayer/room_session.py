"""Main-thread room coordinator; relay routes only explicitly targeted views."""
import copy
import queue
import uuid
from types import SimpleNamespace
from mp_profile import clean_public, winning_xp
from room_protocol import ClientGame, clean_name, countdown_offset, PROTOCOL_NOTICE, ROOM_PROTOCOL
from solitaireplus.games.poker.holdem_ui import get_card_key
from net_client import open_peer
from room_table import RoomAuthority
from room_quick_chat import quick_reply
from club_session import ClubSession
from club_transport import ClubLobbyAuthority, LIVE_MODES
from party_authority import make_party_authority

CHAT_MODES={'holdem','blind_mans_bluff','roulette'}

def _clean_chat(value):
    printable = "".join(c for c in str(value or "") if c.isprintable() or c.isspace())
    return " ".join(printable.split())[:160]

from mp_showdown import net_results

class RoomTable:
    def __init__(self,name,hosting,address,code='',profile=None,mode='holdem'):
        if profile:profile.data['name']=clean_name(name)
        self.profile=profile;self.public_profiles={};self.session_id=str(uuid.uuid4());self.reward_hand=0;self.participants={};self.awards={};self.profile_sent=False;self.public_log=[];self.log_hand=0;self.log_actions=[];self.log_stage=None;self.notices_seen=0;self.last_payout=None;self.payout_history=[]
        if profile:self.public_profiles[0]=profile.public() if hosting else {}
        self.name=clean_name(name);self.hosting=hosting;self.identity=0 if hosting else None;self.mode=mode if hosting else None
        self.peer=open_peer(hosting,address,self.name,code,version=2)
        self.club = ClubSession(self.name, lambda selected, host: (RoomAuthority(host) if selected == 'holdem' else make_party_authority(selected, host))) if hosting and mode == 'club' else None
        self.club_generation = 0 if self.club is not None else None
        self.authority = (ClubLobbyAuthority(self.club) if self.club is not None else
                          (RoomAuthority(self.name) if mode in (None,'holdem') else make_party_authority(mode,self.name))) if hosting else None
        self.game=ClientGame();self.message={'type':'connecting'};self.status='Connecting to relay…';self.failed=False;self.last_sent=-1;self.pending=False;self.leave_notice='';self.leave_notice_seq=0;self.chat_messages=[];self.chat_seq=0
        # now: this machine's clock at the last update(); countdown_until: when the host's next-hand
        # (or roulette) countdown ends on that clock (B70); version_notice: set once if the host's
        # messages carry another room protocol; host_leave_seq: the last host leave notice shown.
        self.now=0;self.countdown_until=None;self.version_notice='';self.host_leave_seq=0
    @property
    def code(self):return self.peer.code
    def close(self):self.peer.close()
    def send_stamped(self,message):
        """Host to guests: every message carries the room protocol stamp."""
        message['protocol']=ROOM_PROTOCOL
        return self.peer.send(message)
    def check_protocol(self,m):
        """Guest: warn once (as a notice) if the host's messages carry another protocol; play goes on."""
        if m.get('protocol')==ROOM_PROTOCOL or getattr(self,'version_notice',''):return
        self.version_notice=PROTOCOL_NOTICE
        self.leave_notice=PROTOCOL_NOTICE;self.leave_notice_seq=getattr(self,'leave_notice_seq',0)+1
    def update(self,now):
        if self.failed:return
        self.now=now
        while True:
            try:m=self.peer.inbox.get_nowait()
            except queue.Empty:break
            kind=m.get('type')
            if kind=='disconnected':
                self.failed=True;self.pending=False;self.status=m.get('text','Disconnected')
                return
            elif kind=='status':self.status=m.get('text','Connecting')
            elif kind in ('room','joined'):
                self.identity=m['identity'];self.peer.code=m['code'];self.last_sent=-1
                if self.profile and not self.hosting:self.peer.send({'type':'action','action':'profile','profile':self.profile.public()})
            elif kind=='peer_joined' and self.hosting:
                identity=m['identity']
                if self.club is not None:
                    accepted = (self.club.join(identity, clean_name(m['name'])) if self.mode != 'club'
                                else self.authority.join(identity, clean_name(m['name'])))
                    if not accepted:
                        # The relay permits six peers, but some card games permit only four.
                        # Use a targeted, existing ack envelope; the guest closes its own connection.
                        self.send_stamped({'type':'ack','target':identity,'club_join_rejected':True})
                        continue
                else:
                    self.authority.join(identity,clean_name(m['name']))
                self.last_sent=-1
                for owner,value in self.public_profiles.items():self.send_profile(owner,value,[identity])
            elif kind=='peer_left' and self.hosting:
                identity=m['identity']
                if self.club is not None and identity not in self.club.members:
                    # A rejected join or duplicate departure is not a room member leaving.
                    continue
                leaving=clean_name(self.authority.connections.get(identity,'Player'))
                if self.club is not None and self.mode != 'club':
                    self.club.leave(identity)
                else:
                    self.authority.leave(identity)
                if self.club is not None:
                    self.public_profiles.pop(identity,None)
                self.last_sent=-1
                self.leave_notice_seq+=1;self.leave_notice=f'{leaving} left the game.'
                for target in list(self.authority.connections):
                    if target:
                        notice={'type':'ack','target':target,'leave_notice':self.leave_notice,'leave_seq':self.leave_notice_seq}
                        if self.club is not None:notice['left_identity']=identity
                        self.send_stamped(notice)
            elif kind in ('lobby','state','waiting','party_state') and not self.hosting:
                self.check_protocol(m);self.apply(m)
            elif kind=='action' and self.hosting:
                who=m.get('sender')
                if m.get('action')=='profile':
                    value=clean_public(m.get('profile'))
                    if value and who in self.authority.connections:
                        self.public_profiles[who]=value;self.send_profile(who,value)
                    continue
                if m.get('action')=='chat':
                    # Chat rides the existing action envelope but is intentionally
                    # ack-free. A chat ack could otherwise clear the client's
                    # pending flag for an unrelated betting action.
                    if self.club is None or (type(m.get('generation')) is int and m['generation'] == self.club.generation):
                        if self.append_chat(who,m.get('amount','')):self.last_sent=-1
                    continue
                self.collect_awards()
                if self.club is not None:
                    ok = self.club.act(who, m.get('action'), m.get('amount', 0),
                                       m.get('revision'), m.get('generation'))
                else:
                    ok=self.authority.act(who,m.get('action'),m.get('amount',0),m.get('revision'))
                self.collect_awards()
                ack = {'type':'ack','target':who,'ok':ok}
                if self.club is not None: ack['generation'] = m.get('generation')
                self.send_stamped(ack);self.last_sent=-1
            elif kind=='ack' and m.get('club_join_rejected') is True and not self.hosting:
                self.failed=True;self.pending=False
                self.status='Selected game is full. Rejoin after the host returns to the lobby.'
                self.peer.close()
                return
            elif kind=='ack' and 'public_profile' in m:
                value=clean_public(m['public_profile'])
                if value:self.public_profiles[m['owner']]=value
            elif kind=='ack' and 'leave_notice' in m:
                self.leave_notice=str(m.get('leave_notice','Player left the game.'))[:96]
                # The host numbers its leave notices; each new one shows once. Counted apart from
                # leave_notice_seq (the toast's counter), which the version notice also uses.
                shown=getattr(self,'host_leave_seq',0)
                try:seq=int(m.get('leave_seq',shown+1))
                except (TypeError,ValueError):seq=shown+1
                if seq>shown:
                    self.host_leave_seq=seq;self.leave_notice_seq+=1
                    left=m.get('left_identity')
                    if type(left) is int and left>0:self.public_profiles.pop(left,None)
            elif kind=='ack':
                if self.club_generation is not None and m.get('generation') != self.club_generation:
                    continue
                self.pending=False
                if not m.get('ok'):self.status='Table changed; try again after the next update'
        if self.hosting and not self.failed and self.code:
            self.collect_awards();self.collect_banter(now);self.authority.update(now);self.collect_awards();self.collect_banter(now)
            if self.last_sent!=self.authority.revision:
                # B84: the host's own view, like the guests', is rebuilt only when the revision
                # moves; last_sent=-1 forces it after chat, joins, profiles and XP awards.
                self.apply(self.view(0))
                sent=True
                for identity in self.authority.connections:
                    if identity:
                        m=self.view(identity);m['target']=identity
                        sent=self.send_stamped(m) and sent
                if sent:self.last_sent=self.authority.revision
    def select_club_game(self, mode, generation):
        if not self.hosting or self.club is None or self.failed or not self.code or mode not in LIVE_MODES:
            return False
        if not self.club.select_game(0, mode, generation):
            return False
        self.reset_game_state()
        self.authority = self.club.authority
        self.mode = mode
        self.session_id = self.club.session_id
        # Apply the new generation through the snapshot reset path.
        self.last_sent = -1
        self.apply(self.view(0))
        return True

    def return_to_club(self, generation, *, confirmed=False):
        if not self.hosting or self.club is None or self.failed or not self.code:
            return False
        if confirmed is not True or type(generation) is not int or generation != self.club.generation or self.club.authority is None:
            return False
        self.collect_awards()
        if not self.club.return_to_club(0, generation, confirmed=True):
            return False
        self.authority = ClubLobbyAuthority(self.club)
        self.mode = 'club'
        self.last_sent = -1
        self.apply(self.view(0))
        return True

    def reset_game_state(self):
        # Keep the peer, profiles, chat and earned XP; discard game-local state.
        self.game = ClientGame()
        self.reward_hand = 0
        self.tracked_hand = None
        self.participants = {}
        self.public_log = []
        self.log_hand = 0
        self.log_actions = []
        self.log_stage = None
        self.notices_seen = 0
        self.last_payout = None
        self.payout_history = []
        self.countdown_until = None

    def apply(self,m):
        incoming = m.get('generation')
        if m.get('club_room') is True:
            if type(incoming) is not int or incoming < 0:
                return
            if getattr(self, 'club_generation', None) is not None and incoming < self.club_generation:
                return
            if incoming != self.club_generation:
                self.reset_game_state()
            self.club_generation = incoming
        elif getattr(self, 'club_generation', None) is not None:
            return
        self.message=m;self.pending=False
        # B70: a countdown arrives as a 'starts at' time on the host clock (countdown_at) plus the
        # host clock when the message was built (host_now); count it down on this machine's clock.
        offset=countdown_offset(m)
        self.countdown_until=None if offset is None else getattr(self,'now',0)+offset
        announced=m.get('mode')
        if announced:
            self.mode=announced
        if (self.mode in (None,'holdem') or m.get('club_room') is True) and self.profile:
            previous=self.profile.data['xp']
            for award in m.get('xp_awards',[]):self.profile.award(award)
            if previous!=self.profile.data['xp']:self.refresh_profile()
        if m['type']=='state' and self.mode in (None,'holdem'):
            self.mode='holdem'
            self.game.apply(m)
            if self.game.hand_complete:
                self.last_payout=SimpleNamespace(**copy.deepcopy(dict(names=self.game.names,last_pot_awards=self.game.last_pot_awards,last_refunds=getattr(self.game,'last_refunds',{}),result_text=self.game.result_text,showdown_hands=self.game.showdown_hands,hand_number=self.game.hand_number,hand_net_results=net_results(self.game))))
                if not hasattr(self,'payout_history'):self.payout_history=[]
                if not self.payout_history or self.payout_history[-1].hand_number!=self.game.hand_number:
                    self.payout_history.append(self.last_payout);self.payout_history=self.payout_history[-30:]
            self.status='Your turn' if self.game.current_actor==0 else 'Waiting for other seats'
        elif m['type']=='lobby':
            self.status='Host chooses a game' if self.mode == 'club' else 'Host configures the room and starts the game'
        elif m['type']=='party_state':
            phase=m.get('phase','')
            self.status={
                'round':f"Race to {m.get('target', 24)}", 'round_result':'Round complete', 'match_result':'Match complete',
                'betting':'Place your bets' if self.mode=='roulette' else 'Betting',
                'spinning':'Wheel spinning', 'result':'Round complete', 'finished':'Table finished',
            }.get(phase, 'Multiplayer game')
        else:self.status=m.get('text','Waiting for next hand')
    def act(self,action,amount=0):
        if self.failed:return False
        revision=self.message.get('revision',0)
        if action=='chat':
            if self.mode not in CHAT_MODES:return False
            if self.hosting:
                ok=self.append_chat(0,amount)
                if ok:self.last_sent=-1
                return ok
            # Chat should not lock betting controls while waiting for an ack.
            message={'type':'action','action':'chat','amount':amount,'revision':revision}
            if self.club_generation is not None:message['generation']=self.club_generation
            return self.peer.send(message)
        if self.pending:return False
        if self.hosting:
            self.collect_awards()
            ok=(self.club.act(0, action, amount, revision, self.club.generation)
                if self.club is not None else self.authority.act(0,action,amount,revision))
            self.collect_awards()
            if ok:self.last_sent=-1
        else:
            message={'type':'action','action':action,'amount':amount,'revision':revision}
            if self.club_generation is not None:message['generation']=self.club_generation
            ok=self.peer.send(message);self.pending=ok
        return ok

    def collect_banter(self,now):
        if self.mode not in (None,'holdem') or not isinstance(self.authority,RoomAuthority):return
        for name,text in self.authority.banter.poll(self.authority,now):
            text=_clean_chat(text)
            if not text:continue
            self.chat_seq+=1
            self.chat_messages.append({'seq':self.chat_seq,'name':clean_name(name),'text':text})
            self.chat_messages=self.chat_messages[-50:]
            self.last_sent=-1

    def append_chat(self,identity,text):
        if self.mode not in CHAT_MODES or self.authority is None or identity not in self.authority.connections:return False
        text=_clean_chat(text)
        if not text:return False
        self.chat_seq+=1
        self.chat_messages.append({'seq':self.chat_seq,'name':clean_name(self.authority.connections.get(identity,'Player')),'text':text})
        self.chat_messages=self.chat_messages[-50:]
        if self.mode=='holdem' and isinstance(self.authority,RoomAuthority):
            reply=quick_reply(self.authority,identity,text,self.now)
            if reply:
                name,line=reply
                self.chat_seq+=1
                self.chat_messages.append({'seq':self.chat_seq,'name':clean_name(name),'text':_clean_chat(line)})
                self.chat_messages=self.chat_messages[-50:]
        return True

    def send_profile(self, owner, value, recipients=None):
        recipients=self.authority.connections if recipients is None else recipients
        for target in recipients:
            if target:self.send_stamped({'type':'ack','target':target,'owner':owner,'public_profile':value})

    def refresh_profile(self):
        if not self.profile:return
        if self.hosting:
            self.public_profiles[0]=self.profile.public();self.send_profile(0,self.profile.public())
        elif self.identity is not None:
            self.peer.send({'type':'action','action':'profile','profile':self.profile.public()})

    def collect_awards(self):
        if self.mode not in (None,'holdem') or self.authority is None:return
        g=self.authority.game
        if not g:return
        if getattr(self,'tracked_hand',None)!=g.hand_number:
            self.tracked_hand=g.hand_number;self.participants=dict(self.authority.humans)
        if not g.hand_complete or self.reward_hand==g.hand_number:return
        self.reward_hand=g.hand_number
        for identity,xp in winning_xp(g,self.participants,self.participants).items():
            self.awards.setdefault(identity,[]).append({'id':f'{self.session_id}:{g.hand_number}','xp':xp})
            self.awards[identity]=self.awards[identity][-200:]
        self.last_sent=-1

    def view(self,identity):
        if self.mode == 'club':
            message = self.authority.view(identity)
            message['xp_awards'] = list(self.awards.get(identity, []))
            return message
        if self.mode not in (None,'holdem'):
            message=self.authority.view(identity)
            message['mode']=self.mode
            if self.mode in CHAT_MODES:message['chat_messages']=list(self.chat_messages)
            if self.club is not None:
                message.update(club_room=True, generation=self.club.generation, game_session_id=self.club.session_id)
            for owner,seat in self.authority.humans.items():
                if 0<=seat<len(message.get('seats',[])):message['seats'][seat]['identity']=owner
            return message
        for notice in self.authority.table_notices[self.notices_seen:]:self.public_log.append(notice)
        self.notices_seen=len(self.authority.table_notices)
        self.collect_log()
        message=self.authority.view(identity)
        message['mode']='holdem'
        message['public_log']=self.public_log[-100:]
        message['chat_messages']=list(self.chat_messages)
        message['chips_added']=self.authority.chips_added
        message['xp_awards']=self.awards.get(identity,[])
        if self.club is not None:
            message.update(club_room=True, generation=self.club.generation, game_session_id=self.club.session_id)
        for owner,seat in self.authority.humans.items():message['seats'][seat]['identity']=owner
        return message

    def collect_log(self):
        if self.mode not in (None,'holdem') or self.authority is None:return
        g=self.authority.game
        if not g:return
        if self.log_hand!=g.hand_number:
            self.log_hand=g.hand_number;self.log_actions=['']*6;self.log_stage=None
            self.public_log.append(f'Hand {g.hand_number} • Blinds ${g.small_blind}/${g.big_blind}')
        if self.log_stage!=g.current_stage:
            self.log_stage=g.current_stage
            if g.community_cards:
                self.public_log.append(g.current_stage.title()+': '+' '.join(get_card_key(c) for c in g.community_cards))
        actions=[g.player_action_text,*g.npc_action_texts]
        for i,action in enumerate(actions):
            if action and action!=self.log_actions[i]:self.public_log.append(f'{self.authority.names[i]}: {action}')
        self.log_actions=list(actions);self.public_log=self.public_log[-100:]
