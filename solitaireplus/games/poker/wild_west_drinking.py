"""Session-only drinking balance. No UI, saves, or hidden-card information.

This is a fictional game system, not a model of real-world intoxication.
"""
from dataclasses import dataclass
import math
import random

DRINK_GAIN = 10
HAND_DECAY = 2
WILLINGNESS_INTERCEPT = -.8
TASTE_SD = 3.3
IMPAIRMENT_POINTS = ((0,0.),(20,0.),(30,.05),(40,.10),(50,.15),
                     (60,.22),(70,.30),(80,.60),(100,.60))
SOCIAL_WEIGHT = {'chatty':1.4,'neutral':1.,'quiet':.45}


def clamp_level(level):
    return max(0, min(100, int(level)))


def impairment(level):
    """Relative increase, linearly interpolated between explicit balance points."""
    level = clamp_level(level)
    for (a,x),(b,y) in zip(IMPAIRMENT_POINTS,IMPAIRMENT_POINTS[1:]):
        if level <= b:
            return x+(y-x)*(level-a)/(b-a)
    return .60


def trait_willingness(row):
    """Positive coefficients correspond to willingness, not refusal."""
    return (.65*(1-row.get('suspicion',1))+.28*(1-row.get('courage',1))+
            .50*(row.get('impulsiveness',1)-1)+.42*(row.get('manipulability',1)-1)+
            .40*(row.get('sociability',1)-1)+.22*(row.get('aggression',1)-1)+
            (-.18 if row.get('dislikes_smoking',False) else .18))


@dataclass
class DrinkingState:
    taste: float = 0.
    level: int = 0
    accepted: int = 0
    declined: int = 0
    last_chatter: int = -100

    def chance(self, distrust=50):
        # Two introductory drinks; an existing hostile refusal remains separate.
        if self.level >= 100:
            return 0.
        if self.accepted < 2:
            return 1.
        z = (WILLINGNESS_INTERCEPT + self.taste
             -.50*max(0,self.accepted-2)-.045*max(0,self.level-20)
             -.025*(distrust-50))
        return 1/(1+math.exp(-max(-60,min(60,z))))

    def accept(self):
        if self.level >= 100:
            raise ValueError('Outlaw already at maximum intoxication')
        self.level = clamp_level(self.level+DRINK_GAIN)
        self.accepted += 1

    def decay(self):
        self.level = clamp_level(self.level-HAND_DECAY)


class DrinkingSystem:
    def __init__(self, ids, rows, rng=None):
        self.rng = rng if rng is not None else random.Random()
        by_id = {identity:row for identity,row in zip(ids,rows) if isinstance(row,dict)}
        self.states = {i:DrinkingState(trait_willingness(by_id.get(i,{}))+
                                      self.rng.gauss(0,TASTE_SD)) for i in ids}
        # Separate chatter RNG: opening UI and remark selection cannot reroll drinks.
        self.chatter_rng = random.Random(self.rng.getrandbits(64))
        self.last_settled = 0

    def state(self, identity):
        return self.states[identity]

    def settle(self, hand):
        if hand <= self.last_settled:
            return False
        self.last_settled = hand
        for state in self.states.values():
            state.decay()
        return True

    def willing(self, identity, distrust):
        """One random draw per actual probabilistic offer; previews never call this."""
        chance=self.state(identity).chance(distrust)
        return chance>=1 or (chance>0 and self.rng.random()<chance)

    def ambient(self, table):
        """One rare remark at an existing ambient conversation opportunity."""
        hand=table.engine.hand_number
        candidates=[]
        for identity,row,busted in zip(table.controller.npc_ids,table.engine.npcs,table.engine.npc_busted):
            state=self.state(identity)
            if busted or not table.controller.social.participants[identity].alive:
                continue
            key=chatter_key(state.level)
            if key and hand-state.last_chatter>=3:
                weight=SOCIAL_WEIGHT.get(row.get('social_type','neutral'),1.)
                weight*=.7+state.level/100
                candidates.append((identity,key,weight))
        if not candidates:
            return None
        # Aggregate chance capped at 32%, regardless of number of intoxicated NPCs.
        chance=min(.32,.10*sum(c[2] for c in candidates))
        if self.chatter_rng.random()>=chance:
            return None
        identity,key,_=self.chatter_rng.choices(candidates,weights=[c[2] for c in candidates],k=1)[0]
        self.state(identity).last_chatter=hand
        return identity,key


def chatter_key(level):
    if level<20: return None
    if level<30: return 'mild'
    if level<60: return 'moderate'
    if level<80: return 'heavy'
    return 'extreme'


def large_error_probability(skill):
    """Baseline upper/lower tail mass of the existing uniform appraisal noise."""
    return .06+.12*(1-max(0.,min(1.,float(skill))))


def appraisal_noise(sample, width, skill, increase):
    """Remap the same random sample to increase the chance of large appraisal
    errors by the specified relative amount, without modifying sober RNG draws.
    The baseline uniform distribution and legal poker choice logic are preserved.
    """
    if width<=0 or increase<=0:
        return sample
    p=large_error_probability(skill)
    q=min(1.,p*(1+increase))
    magnitude=min(1.,abs(sample)/width)
    # Uniform magnitude [0,1]; map the upper q portion onto the original p tail.
    boundary=1-q
    if magnitude<boundary:
        mapped=magnitude*(1-p)/max(1e-12,boundary)
    else:
        mapped=(1-p)+(magnitude-boundary)*p/max(1e-12,q)
    return math.copysign(mapped*width,sample)


def dealer_error_probability(level):
    return .045*(1+impairment(level))


def drink_line(table, identity, key):
    """Each speaker has its own rotation; normal authoring and fallback apply."""
    from solitaireplus.games.poker.wild_west_dialogue import load_dialogue, authored_pool
    from solitaireplus.games.poker.wild_west_dialogue_contract import format_line
    from solitaireplus.games.poker.wild_west_reactions import npc_record
    row=npc_record(table,identity)
    data=load_dialogue('intoxication.json',{},lambda v:isinstance(v,dict))
    variants=authored_pool(data.get(key)) or ['[INTOXICATION '+key.upper()+' - PLACEHOLDER]']
    value=table.controller.dialogue_rotation.select(identity,'intoxication:'+key,variants,
                start=table.controller.npc_ids.index(identity))
    return format_line(value or '',name=row.get('name',identity),
                       player=getattr(table.controller,'player_display_name',table.controller.player_id))
