"""Wild West saloon social events, session-local and deterministic.

NPCs autonomously address one another at hand boundaries. Relationships are
directional and evolve based on individual dispositions. No career writes.
"""
from __future__ import annotations
from dataclasses import dataclass, field
from solitaireplus.games.poker.wild_west_reactions import disposition_for, npc_record
from solitaireplus.games.poker.wild_west_dialogue import load_conversations, authored_pool, default_relation, load_dialogue
from solitaireplus.games.poker.wild_west_dialogue_contract import format_line, is_placeholder, CONVERSATION_EFFECTS, CONVERSATION_CONTEXT

LINES = (
    ("ww_buck", "ww_silas", "Buck: Silas, keep those cards in the open.", "accuse"),
    ("ww_clara", "ww_buck", "Clara: Easy, Buck. Don\'t get ornery.", "calm"),
    ("ww_silas", "ww_elias", "Silas: Elias, you got a feelin\' to express?", "threaten"),
    ("ww_elias", "ww_clara", "Elias: Clara, you be calmer than a deputy on a Monday.", "praise"),
    ("ww_buck", "ww_elias", "Buck: Elias, I wouldn\'t put a cent on your honor.", "accuse"),
    ("ww_clara", "ww_silas", "Clara: Sheathe that salty demeanor, Silas.", "calm"),
    ("ww_silas", "ww_buck", "Silas: Hobble your lip, Buck.", "threaten"),
    ("ww_elias", "ww_buck", "Elias: You're quite the intellectual, Buck.", "praise"),
)

LINES = tuple((row['source'], row['target'], row['line'], row['kind'], row['relationship'], {k:row[k] for k in CONVERSATION_CONTEXT if k in row})
              for row in load_conversations([
    {'source': s, 'target': t, 'line': text, 'kind': k} for s, t, text, k in LINES
]))

@dataclass
class SaloonSocial:
    relationships: dict[tuple[str, str], int] = field(default_factory=dict)
    events: list[str] = field(default_factory=list)
    last_hand: int = 0
    last_speaker: str | None = None
    used_ambient: dict = field(default_factory=dict)

    def relationship(self, source: str, target: str) -> int:
        return self.relationships.get((source, target), 50)

    def _change(self, source: str, target: str, delta: int) -> None:
        self.relationships[(source, target)] = max(
            0, min(100, self.relationship(source, target) + delta)
        )

    def on_new_hand(self, table) -> str | None:
        hand = int(table.engine.hand_number)
        if hand <= self.last_hand:
            return None
        self.last_hand = hand
        self.last_speaker = None
        active = sorted(identity for identity,busted in zip(table.controller.npc_ids,table.engine.npc_busted)
                        if not busted and table.controller.social.participants[identity].alive)
        if len(active)<2:
            return None
        def relation(source,target):
            value=self.relationship(source,target)
            return 'friendly' if value>=65 else 'hostile' if value<=35 else 'neutral'
        def render(line,source,target):
            return format_line(line,source=npc_record(table,source).get('name',source),
                               target=npc_record(table,target).get('name',target),
                               player=getattr(table.controller,'player_display_name',table.controller.player_id))
        candidates=[]
        def add(index,source,target,lines,kind,fallback=False):
            for line in authored_pool(lines):
                text=render(line,source,target)
                candidates.append((index,source,target,line,text,kind,fallback))
        for index,row in enumerate(LINES):
            source,target,lines,kind=row[:4]
            required=row[4] if len(row)>4 else ('*' if source!='*' and target!='*' else default_relation(kind))
            context=row[5] if len(row)>5 else {}
            if kind=='greet' and hand>1 and context.get('phase','*')!='later':
                continue
            if context.get('phase','*') not in ('*','opening' if hand==1 else 'later'):
                continue
            for a in active:
                for b in active:
                    if a==b or source not in ('*',a) or target not in ('*',b) or required not in ('*',relation(a,b)):
                        continue
                    score=self.relationship(a,b)
                    if not context.get('relationship_min',0)<=score<=context.get('relationship_max',100):
                        continue
                    psychology=table.controller.psychology
                    if context.get('source_mood','*') not in ('*',psychology.state(a).mood):
                        continue
                    if context.get('target_mood','*') not in ('*',psychology.state(b).mood):
                        continue
                    add(index,a,b,lines,kind)
        # Existing ambient fallback lines stay usable with custom rosters. The actual
        # relationship chooses the tone, not just the source's aggression.
        data=load_dialogue('social_expansion.json',{},lambda v:isinstance(v,dict))
        for a in active:
            for b in active:
                if a==b: continue
                mood=relation(a,b)
                if mood=='friendly': continue
                kind='accuse' if mood=='hostile' else 'calm'
                add(len(LINES)+(kind=='calm'),a,b,data.get('ambient_'+kind,'[NPC CONVERSATION - PLACEHOLDER]'),kind,True)
        if not candidates: return None
        # Only autonomous hand-boundary chatter is throttled. Mechanical
        # disputes and confrontations use independent paths.
        def social_type(identity):
            return npc_record(table,identity).get('social_type','neutral')
        candidates=[c for c in candidates if social_type(c[1])!='quiet'
                    or (hand+sum(map(ord,c[1])))%5<2]
        if not candidates: return None
        # Avoid repeating the same utterance/template if any other matching authored
        # candidate exists. Prefer authored text over unfinished placeholders.
        authored=[c for c in candidates if not is_placeholder(c[3])]
        candidates=authored or candidates
        distinct=[c for c in candidates if c[3]!=getattr(self,'last_template',None) and c[4]!=getattr(self,'last_utterance',None)]
        candidates=distinct or candidates
        # Authored named/generic exchanges take precedence over ambient fallback
        # when a non-repeating choice is available.
        preferred=[c for c in candidates if not c[6]]
        candidates=preferred or candidates
        def rank(c):
            index,source,target,line,_,_,_=c
            weight=1.6 if social_type(source)=='chatty' else 1.0
            return (self.used_ambient.get((index,line),0),self.used_ambient.get((source,target),0)/weight,
                    (index-hand+1)%max(1,len(LINES)+2),source,target,line)
        index,source,target,template,line,kind,_=min(candidates,key=rank)
        personality=disposition_for(table,source)
        if kind in ('accuse','threaten'):
            self._change(source,target,-round(3+personality.aggression*4))
            self._change(target,source,-round(2+disposition_for(table,target).suspicion*3))
            table.controller.social.adjust_tension(3)
        elif kind=='calm':
            self._change(source,target,3)
            self._change(target,source,2)
            table.controller.social.adjust_tension(-2)
        elif kind in CONVERSATION_EFFECTS:
            _,outgoing,incoming,tension=CONVERSATION_EFFECTS[kind]
            self._change(source,target,outgoing)
            self._change(target,source,incoming)
            table.controller.social.adjust_tension(tension)
        else:
            self._change(source,target,4)
            self._change(target,source,3)
            table.controller.social.adjust_tension(-1)
        for key in ((index,template),(source,target)):
            self.used_ambient[key]=self.used_ambient.get(key,0)+1
        self.last_speaker=source
        self.last_template=template
        self.last_utterance=line
        self.events.append(line)
        self.events[:]=self.events[-12:]
        return line

    def most_strained(self) -> tuple[str, str, int] | None:
        if not self.relationships:
            return None
        pair = min(self.relationships, key=self.relationships.get)
        return (*pair, self.relationships[pair])
