"""Session-only NPC social arcs. Evaluated at completed hands, never per frame.

No pygame, Career, player gunfight, or external services. The existing social
relationship scores remain the source of truth; a rivalry merely tracks the
progress of one developing dispute. All chip changes happen after settlement.
"""
from dataclasses import dataclass, field
from itertools import permutations
import random

from solitaireplus.games.poker.wild_west_reactions import disposition_for, npc_record
from solitaireplus.games.poker.wild_west_165_rules import eliminate_gunned_npc

MIN_DRAMA_HAND = 3
CONFLICT_COOLDOWN = 4
CHOICES = ('calm','support_source','support_target','neutral')


@dataclass
class Rivalry:
    source: str
    target: str
    stage: int
    started_hand: int
    stage_hand: int
    defended_by: str | None = None


@dataclass(frozen=True)
class DramaEvent:
    kind: str
    source: str
    target: str
    helper: str | None = None
    eliminated: str | None = None
    choice: str | None = None


@dataclass
class SaloonDrama:
    rng: random.Random = field(default_factory=random.Random)
    rivalry: Rivalry | None = None
    pending: DramaEvent | None = None
    last_hand: int = 0
    cooldown_until: int = 0
    removed_chips: int = 0
    last_event: DramaEvent | None = None

    @staticmethod
    def survivors(table):
        return [identity for index,identity in enumerate(table.controller.npc_ids)
                if not table.engine.npc_busted[index]
                and table.controller.social.participants[identity].alive]

    @staticmethod
    def settled(table):
        return (table.engine.hand_complete and getattr(table.engine,'deal',None) is None
                and not table.engine.player_busted and table.engine.hand_number>0)

    def name(self,table,identity):
        return npc_record(table,identity).get('name',identity)

    def _record(self,table,event,detail=''):
        self.last_event=event
        names=f'{self.name(table,event.source)} / {self.name(table,event.target)}'
        if event.helper:
            names+=f' | {self.name(table,event.helper)}'
        table.controller.journal.record(table.engine.hand_number,'npc conflict' if event.kind in
            ('argument','warning','standoff','stand_down','gunfight','mediated','defended') else 'npc social',
            f'{event.kind.replace("_"," ").title()}: {names}'+(f' | {detail}' if detail else ''))
        return event

    def _change(self,table,world,source,target,delta):
        old=world.relationship(source,target)
        world._change(source,target,delta)
        new=world.relationship(source,target)
        if new!=old:
            table.controller.journal.record(table.engine.hand_number,'relationship',
                f'{self.name(table,source)} → {self.name(table,target)}: {old} → {new}')

    def _temper(self,table,identity):
        d=disposition_for(table,identity)
        row=npc_record(table,identity)
        return d.aggression, d.forgiveness, row.get('impulsiveness',1),row.get('courage',1)

    def _risk(self,table,world,source,target):
        ag,forgive,impulse,courage=self._temper(table,source)
        score=world.relationship(source,target)
        return (50-score)*.8 + ag*9 + impulse*4 + courage*3 - forgive*5

    def _close_arc(self,hand):
        self.pending=None
        self.rivalry=None
        self.cooldown_until=max(self.cooldown_until,hand+CONFLICT_COOLDOWN)

    def _mediator(self,table,world,live,source,target):
        candidates=[]
        for other in live:
            if other in (source,target):
                continue
            ag,forgive,_,_=self._temper(table,other)
            affinity=max(world.relationship(other,source),world.relationship(other,target))
            if forgive>=1.15 and affinity>=55 and ag<1.25:
                candidates.append((forgive+affinity/100,other))
        return max(candidates)[1] if candidates else None

    def _ambient(self,table,world,live):
        pairs=list(permutations(live,2))
        source,target=self.rng.choice(pairs)
        d=disposition_for(table,source)
        score=world.relationship(source,target)
        row=npc_record(table,source)
        social=row.get('sociability',1)
        # Relationships, suspicion, social aggression and sociability influence
        # the direction of the interaction; no forced hostility.
        friendly=max(.10,min(.9,.49+(score-50)/160+(social-1)*.16
                             +(d.forgiveness-1)*.13-(d.aggression-1)*.13
                             -(d.suspicion-1)*.07))
        if self.rng.random()<friendly:
            kind='bond' if score<65 else 'alliance'
            self._change(table,world,source,target,5 if kind=='bond' else 3)
            self._change(table,world,target,source,3)
            table.controller.social.adjust_tension(-1)
        else:
            kind='friction'
            self._change(table,world,source,target,-max(2,round(3+d.aggression*2)))
            self._change(table,world,target,source,-2)
            table.controller.social.adjust_tension(2)
        return self._record(table,DramaEvent(kind,source,target))

    def advance(self,table,world,*,allow_ambient=None):
        """At most once per settled hand; replaying a frame cannot advance an arc."""
        if not self.settled(table):
            return None
        hand=table.engine.hand_number
        if self.pending is not None or hand<=self.last_hand:
            return None
        self.last_hand=hand
        live=self.survivors(table)
        if len(live)<2:
            self.rivalry=None
            return None
        arc=self.rivalry
        if arc is not None and (arc.source not in live or arc.target not in live):
            self._close_arc(hand)
            arc=None
        if arc is not None:
            a,b=arc.source,arc.target
            low=min(world.relationship(a,b),world.relationship(b,a))
            if low>=40 or hand-arc.started_hand>=6:
                self._change(table,world,a,b,4)
                self._change(table,world,b,a,4)
                table.controller.social.adjust_tension(-4)
                self._close_arc(hand)
                return self._record(table,DramaEvent('stand_down',a,b),'Rivalry cooled')
            helper=self._mediator(table,world,live,a,b)
            if helper is not None and self.rng.random() < .27:
                self._change(table,world,a,b,10)
                self._change(table,world,b,a,7)
                self._change(table,world,a,helper,4)
                self._change(table,world,b,helper,4)
                table.controller.social.adjust_tension(-5)
                self._close_arc(hand)
                return self._record(table,DramaEvent('mediated',a,b,helper),'NPC intervention')
            # An ally may publicly take the target's side once per dispute.
            # Their support can create a second strained relationship later.
            defenders=[other for other in live if other not in (a,b)
                       and world.relationship(other,b)>=70
                       and npc_record(table,other).get('courage',1)>=.6]
            if arc.defended_by is None and defenders and self.rng.random()<.32:
                helper=max(defenders,key=lambda other:world.relationship(other,b))
                arc.defended_by=helper
                self._change(table,world,b,helper,7)
                self._change(table,world,helper,a,-8)
                self._change(table,world,a,helper,-4)
                table.controller.social.adjust_tension(3)
                return self._record(table,DramaEvent('defended',a,b,helper),'Ally supported target')
            if arc.stage==1:
                if low<=32:
                    arc.stage=2
                    arc.stage_hand=hand
                    self._change(table,world,a,b,-5)
                    self._change(table,world,b,a,-3)
                    table.controller.social.adjust_tension(4)
                    return self._record(table,DramaEvent('warning',a,b))
            elif hand>arc.stage_hand:
                ag,forgive,impulse,courage=self._temper(table,a)
                ag2,_,_,courage2=self._temper(table,b)
                if low<=24 and max(courage,courage2)>=.5 and max(ag,ag2)>=.7:
                    self.pending=DramaEvent('standoff',a,b)
                    return self._record(table,self.pending)
            # Unresolved arguments do not instantly force a fight; give
            # players a chance to repair the relationship on subsequent hands.
            return None
        if hand>=MIN_DRAMA_HAND and hand>self.cooldown_until:
            pairs=[(a,b) for a,b in permutations(live,2)
                   if world.relationship(a,b)<=32]
            if pairs:
                a,b=max(pairs,key=lambda pair:(self._risk(table,world,*pair),pair))
                self.rivalry=Rivalry(a,b,1,hand,hand)
                self._change(table,world,a,b,-4)
                self._change(table,world,b,a,-2)
                table.controller.social.adjust_tension(4)
                return self._record(table,DramaEvent('argument',a,b))
        # Ordinary chatter is deliberately less frequent than hand-start lines.
        if (hand%2==0 if allow_ambient is None else allow_ambient):
            return self._ambient(table,world,live)
        return None

    def resolve(self,table,world,choice='neutral'):
        """Resolve one standoff after settlement. Never touches the active pot.

        NPCs can back down, or one can leave the table. Uninvolved witnesses
        react to the winner according to their relationship with the loser.
        """
        if choice not in CHOICES:
            raise ValueError('Unknown standoff choice')
        event=self.pending
        if event is None or not self.settled(table):
            return None
        hand=table.engine.hand_number
        a,b=event.source,event.target
        live=self.survivors(table)
        if a not in live or b not in live:
            self._close_arc(hand)
            return None
        social=table.controller.social
        player=table.controller.player_id
        ag,forgive,impulse,courage=self._temper(table,a)
        ag2,forgive2,impulse2,courage2=self._temper(table,b)
        pa=social.participants[a]; pb=social.participants[b]
        distrust=(pa.distrust.get(player,50)+pb.distrust.get(player,50))/2
        low=min(world.relationship(a,b),world.relationship(b,a))
        chance=.43+(forgive+forgive2-2)*.12-(ag+ag2-2)*.08-(impulse+impulse2-2)*.06
        chance+=(low-15)/110
        if choice=='calm':
            chance+=(100-distrust)/125
        elif choice!='neutral':
            favored,other=(a,b) if choice=='support_source' else (b,a)
            social.participants[favored].adjust_distrust(player,-5)
            social.participants[other].adjust_distrust(player,8)
            table.controller.journal.remember(favored,'supported')
            table.controller.journal.remember(other,'criticized')
            table.controller.psychology.support(table,favored)
            table.controller.psychology.break_truce(table,other)
            chance-=.05
        profile_a=table.controller.confrontation_profile(a)
        profile_b=table.controller.confrontation_profile(b)
        chance+=(profile_a.restraint+profile_b.restraint-1)*.14
        chance=max(.06,min(.93,chance))
        if self.rng.random()<chance:
            self._change(table,world,a,b,14 if choice=='calm' else 7)
            self._change(table,world,b,a,11 if choice=='calm' else 5)
            social.adjust_tension(-7)
            if choice=='calm':
                pa.adjust_distrust(player,-3); pb.adjust_distrust(player,-3)
                table.controller.journal.remember(a,'mediated')
                table.controller.journal.remember(b,'mediated')
                table.controller.psychology.support(table,a,b)
                table.controller.psychology.support(table,b,a)
            self._close_arc(hand)
            return self._record(table,DramaEvent('stand_down',a,b,choice=choice),
                                f'Player choice: {choice}')
        # This is a game outcome roll, not a simulation of firearm tactics.
        # Courage and impulsiveness influence who persists; poker skill does not.
        weight_a=max(.1,.5+courage+ag*.35+impulse*.25)*profile_a.resolve
        weight_b=max(.1,.5+courage2+ag2*.35+impulse2*.25)*profile_b.resolve
        # This outcome roll has no timing window. Intoxication only affects its existing contest weights.
        from solitaireplus.games.poker.wild_west_progression import intoxication_dexterity
        weight_a *= intoxication_dexterity(table.controller.drinking.state(a).level)[0]
        weight_b *= intoxication_dexterity(table.controller.drinking.state(b).level)[0]
        winner,loser=(a,b) if self.rng.random()<weight_a/(weight_a+weight_b) else (b,a)
        idx=table.controller.npc_ids.index(loser)
        self.removed_chips+=table.engine.npc_stacks[idx]
        eliminate_gunned_npc(table,idx,killer=winner)
        table.controller.journal.record(hand,'elimination',self.name(table,loser))
        for witness in live:
            if witness in (a,b):
                continue
            affinity=world.relationship(witness,loser)
            delta=-12 if affinity>=65 else 3 if affinity<=15 else -5
            self._change(table,world,witness,winner,delta)
            table.controller.journal.remember(witness,'witnessed_conflict')
        social.adjust_tension(12)
        self._close_arc(hand)
        return self._record(table,DramaEvent('gunfight',winner,loser,eliminated=loser,choice=choice),
                            f'Player choice: {choice}')
