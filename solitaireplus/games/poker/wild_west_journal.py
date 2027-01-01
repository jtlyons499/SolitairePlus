"""Session-only saloon history and interaction memory."""
from dataclasses import dataclass, field


@dataclass(frozen=True)
class Incident:
    hand: int
    kind: str
    detail: str
    seat: int | None = None


@dataclass
class SaloonJournal:
    entries: list[Incident] = field(default_factory=list)
    memory: dict[tuple[str,str],int] = field(default_factory=dict)

    def record(self,hand,kind,detail,seat=None):
        self.entries.append(Incident(int(hand),kind,str(detail),seat))
        # All events are retained for the current run, including chat archived
        # by the paced feed. A new run releases the history.

    def count(self,npc_id,action):
        return self.memory.get((npc_id,action),0)

    def remember(self,npc_id,action):
        key=(npc_id,action)
        self.memory[key]=self.count(*key)+1
        return self.memory[key]


def relationship_label(score):
    if score <= 15: return 'Hostile'
    if score <= 35: return 'Distrustful'
    if score <= 64: return 'Neutral'
    if score <= 84: return 'Friendly'
    return 'Loyal'


def fresh_targets(busted, listener=0, subject=1):
    """Keep selections living and distinct; return -1 for missing seats."""
    live=[i for i,b in enumerate(busted) if not b]
    if listener not in live:
        listener=live[0] if live else -1
    if subject not in live or subject==listener:
        subject=next((i for i in live if i!=listener),-1)
    return listener,subject
