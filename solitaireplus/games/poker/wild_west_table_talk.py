"""Session-local table-wide conversation. No career or payment changes except whiskey."""
from dataclasses import dataclass, field
import random
from solitaireplus.games.poker.wild_west_dialogue_contract import (
    SONG_IDS, SOCIAL_TYPES, TABLE_ACTIONS, TABLE_LABELS, TABLE_REPLY_FIELDS, format_line,
)
from solitaireplus.games.poker.wild_west_dialogue import load_dialogue, player_line, authored_pool
from solitaireplus.games.poker.wild_west_reactions import npc_record, disposition_for
from solitaireplus.games.poker.wild_west_saloon import ACTION_BY_KEY, RESPONSES, buy_round, action_available

RANKS=('favorite','enjoys','likes','indifferent','dislikes','least_favorite')
RANK_EFFECT=(3,2,1,0,-2,-4)
SPEECH_CHANCE={'chatty':.85,'neutral':.60,'quiet':.30}
FATIGUE=(1.,.60,.25,0.,-.25,-.50)
HOSTILITY_DISTRUST=70
HOSTILITY_TENSION=65
AGGRESSIVE=1.7

def label(key):
    data=load_dialogue('table_interaction_labels.json',TABLE_LABELS,lambda v:isinstance(v,dict))
    value=data.get(key,TABLE_LABELS.get(key,key))
    return value if isinstance(value,str) else TABLE_LABELS.get(key,key)

def short_name(row):
    return row.get('short_name') or (str(row.get('name','Outlaw')).split() or ['Outlaw'])[0]

def alive_ids(table):
    c=table.controller
    return [i for i,b in zip(c.npc_ids,table.engine.npc_busted) if not b and c.social.participants[i].alive]

def available(table, action, allowed, reputation=None, song=None):
    if not allowed or not alive_ids(table) or action not in TABLE_ACTIONS:
        return False
    if action=='buy_round':
        return action_available(table,action,-1,-1,allowed,reputation)
    return action!='whistle' or song is None or song in SONG_IDS

@dataclass(frozen=True)
class Reaction:
    npc_id:str
    reply:str
    distrust_delta:int
    category:str

@dataclass(frozen=True)
class TableResult:
    player_line:str
    reactions:tuple
    spent:int=0

@dataclass
class TableTalk:
    rng:random.Random=field(default_factory=random.Random)
    fatigue:dict=field(default_factory=dict)
    smoking_permissions:dict=field(default_factory=dict)
    last_hand:int=0
    reply_cursors:dict=field(default_factory=dict)
    last_reply_by_npc:dict=field(default_factory=dict)
    last_reply:str=""

    def begin_hand(self, hand):
        if hand>self.last_hand:
            elapsed=hand-self.last_hand if self.last_hand else 0
            self.fatigue={k:max(0,v-elapsed) for k,v in self.fatigue.items() if v>elapsed}
            self.last_hand=hand

    def _line(self, controller, data, identity, key, **fields):
        values=data.get(key,['['+key.upper().replace('_',' ')+' - PLACEHOLDER]'])
        line=controller.dialogue_rotation.select(identity,'table:'+key,values)
        return format_line(line or '',**fields)

    def _reply(self, identity, key, variants, **fields):
        # A shared cursor avoids a chorus of identical first variants, while
        # the individual history avoids repeating that NPC's previous reply.
        choices=tuple(dict.fromkeys(format_line(v,**fields) for v in authored_pool(variants)))
        if not choices: return ''
        token=(key,tuple(authored_pool(variants)))
        start=self.reply_cursors.get(token,0)%len(choices)
        order=[(start+i)%len(choices) for i in range(len(choices))]
        prior=self.last_reply_by_npc.get(identity)
        candidates=([i for i in order if choices[i]!=prior and choices[i]!=self.last_reply]
                    or [i for i in order if choices[i]!=prior]
                    or [i for i in order if choices[i]!=self.last_reply]
                    or order)
        i=candidates[0]
        self.reply_cursors[token]=(i+1)%len(choices)
        self.last_reply=self.last_reply_by_npc[identity]=choices[i]
        return choices[i]

    def execute(self, table, reputation, action, song=None):
        if action=='whistle' and song not in SONG_IDS:
            raise ValueError('Choose a registered tune.')
        if not available(table,action,True,reputation,song):
            raise ValueError('That table action is unavailable.')
        c=table.controller; game=table.engine
        ids=alive_ids(table); self.begin_hand(game.hand_number)
        data=load_dialogue('table_interactions.json',{},lambda v:isinstance(v,dict))
        fields={'name':'','player':getattr(c,'player_display_name',c.player_id),'song':label('song_'+song) if song else ''}
        if action=='joke':
            # Existing action pool is retained; table-level substitutable fields have no single target.
            player=player_line(c,ACTION_BY_KEY['joke'],**{**fields,'target':'','listener':'','subject':''})
        else:
            player=self._line(c,data,c.player_id,action+'_player',**fields)
        if action=='buy_round':
            before=game.player_stack
            results=buy_round(table,emit_player=False)
            replies=[]
            for r in results:
                if r.accepted and reputation is not None:
                    reputation.after_chat(r.target_id,'whiskey','friendly',r.distrust_delta)
                # Buy round retains existing replies/price/refusal behavior.
                if not r.accepted or self.rng.random()<SPEECH_CHANCE.get(npc_record(table,r.target_id).get('social_type'),.6):
                    replies.append(Reaction(r.target_id,r.reply_line,r.distrust_delta,'whiskey'))
                else:
                    replies.append(Reaction(r.target_id,'',r.distrust_delta,'whiskey'))
            return TableResult(player,tuple(replies),before-game.player_stack)
        count=self.fatigue.get(action,0)
        self.fatigue[action]=min(6,count+1)
        replies=[]; total=0
        # Snapshot shared tension so earlier reactions cannot alter later classifications.
        table_tension=c.social.tension
        for identity in ids:
            row=npc_record(table,identity)
            person=c.social.participants[identity]
            social_type=row.get('social_type','neutral')
            if social_type not in SOCIAL_TYPES: social_type='neutral'
            dislike=row.get('dislikes_smoking',False)
            prior=person.distrust.get(c.player_id,50)
            personal=reputation.tension_with(identity) if reputation is not None else table_tension
            hostile=(prior>=HOSTILITY_DISTRUST or personal>=HOSTILITY_TENSION or table_tension>=80
                     or c.psychology.state(identity).mood in ('frustrated','resentful','intimidated'))
            aggressive=disposition_for(table,identity).aggression>=AGGRESSIVE
            irritable=hostile or aggressive
            scale={'chatty':3,'neutral':2,'quiet':1}[social_type]
            if action=='joke':
                effect=-2 if irritable else scale
                category='joke_hostile' if irritable else 'friendly'
            elif action=='whistle':
                preferences=row.get('song_preference',tuple(s for s in SONG_IDS if s!='baby_shark')+('baby_shark',))
                rank=list(preferences).index(song) if song in preferences else 3
                effect=RANK_EFFECT[rank]
                if hostile: effect=min(-2,effect)
                category='whistle_hostile' if hostile else 'whistle_'+RANKS[rank]
            elif action=='drum':
                effect=-2 if hostile else 0
                category='drum_hostile' if hostile else 'drum_neutral'
            elif action=='ask_smoke':
                effect=0
                self.smoking_permissions[identity]=not dislike
                category='ask_smoke_'+('hostile_' if hostile else '')+('dislike' if dislike else 'accept')
            elif action=='smoke':
                effect=-2 if hostile or dislike else 0
                if self.smoking_permissions.get(identity) is False: effect-=2
                category='smoke_upset' if hostile or dislike else 'smoke_accept'
            elif action=='philosophy':
                effect=-3 if irritable else {'chatty':3,'neutral':0,'quiet':-2}[social_type]
                category='philosophy_'+('hostile' if irritable else social_type)
            else: # frontier tale
                effect=-3 if irritable else scale
                category='frontier_tale_'+('hostile' if irritable else social_type)
            # Preserve negatives; repeated neutral drumming may annoy. Quiet tire earlier.
            if effect>0:
                fatigue_index=min(5,count+(1 if count>0 and social_type=='quiet' else -1 if count>0 and social_type=='chatty' else 0))
                factor=FATIGUE[fatigue_index]
                effect=round(effect*factor)
            elif action=='drum' and count>=2 and hostile:
                effect-=min(2,count-1)
            if action=='smoke' or action=='ask_smoke':
                # One cigarette consumes the remembered decision. Asking itself has no benefit.
                if action=='smoke': self.smoking_permissions.pop(identity,None)
            person.adjust_distrust(c.player_id,-effect)
            delta=person.distrust.get(c.player_id,50)-prior
            total-=delta
            if reputation is not None: reputation.change_tension(identity,delta)
            c.journal.remember(identity,'table_'+action)
            detail=label('song_'+song) if song else label(action)
            c.journal.record(game.hand_number,'social',f'{short_name(row)}: {detail}; distrust {delta:+d}')
            spoken=(action=='ask_smoke' or effect<0 or self.rng.random()<SPEECH_CHANCE[social_type])
            reply=''
            if spoken:
                reply_fields={**fields,'name':short_name(row)}
                if category=='friendly':
                    variants=row.get('responses',{}).get('joke') or row.get('responses',{}).get('friendly') or RESPONSES['friendly']
                    reply=self._reply(identity,'friendly',variants,**{**reply_fields,'target':short_name(row),'listener':short_name(row),'subject':''})
                else:
                    reply=self._reply(identity,category,data.get(category,['['+category.upper().replace('_',' ')+' - PLACEHOLDER]']),**reply_fields)
            replies.append(Reaction(identity,reply,delta,category))
        # Keep aggregate effects smaller than repeated individual friendly actions.
        c.social.participants[c.player_id].adjust_trust(max(-3,min(3,round(total/3))))
        c.social.adjust_tension(max(-4,min(4,-round(total/2))))
        return TableResult(player,tuple(replies))
