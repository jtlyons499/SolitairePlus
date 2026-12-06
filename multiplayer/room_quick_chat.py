"""Local transient chat display and host-owned social replies."""
from solitaireplus.games.poker.quick_chat import QUICK_CHAT_LABELS, _existing_response_for
from solitaireplus.npc.personality import get_npc_traits
from room_banter import accept_npc_line

KEYS=('nice_hand','well_played','easy_win','bored','great_hand')
QUICK_LINES=tuple(QUICK_CHAT_LABELS[k] for k in KEYS)


def quick_reply(authority, identity, text, now):
    game=authority.game
    if game is None or text not in QUICK_LINES or identity not in authority.humans:return None
    banter=authority.banter
    if now < getattr(banter,'quick_next_at',0) or now < banter.next_at:return None
    if getattr(banter,'quick_hand',None)!=game.hand_number:
        banter.quick_hand=game.hand_number;banter.quick_count=0
    if banter.quick_count>=2:return None
    key=KEYS[QUICK_LINES.index(text)]
    humans=set(authority.humans.values())
    candidates=[i for i in game.hand_seat_indexes if 0<i<len(authority.names) and i not in humans and not game.npc_busted[i-1]]
    if not candidates:return None
    i=banter.rng.choice(candidates)
    traits=get_npc_traits(game.npcs[i-1])
    line=_existing_response_for(key,traits,.5,banter.rng)
    if not accept_npc_line(banter,line,now):return None
    banter.quick_next_at=now+5000;banter.quick_count+=1
    return authority.names[i],line


class BubbleState:
    def __init__(self):
        self.session=None;self.seq=0;self.current=None;self.until=0
    def update(self,session,messages,names,now,enabled=True):
        latest=messages[-1] if messages else {}
        seq=latest.get('seq',0)
        if self.session!=session:
            self.session=session;self.seq=seq;self.current=None
        elif seq>self.seq:
            self.seq=seq;self.current=None
            name=latest.get('name');matches=[i for i,n in enumerate(names) if n==name]
            if enabled and len(matches)==1:
                self.current=(matches[0],str(latest.get('text','')));self.until=now+3500
        if not enabled or now>=self.until:self.current=None
        return self.current
