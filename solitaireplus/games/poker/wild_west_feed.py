"""Session-local presentation queue and scroll anchoring (no pygame dependency).

Gameplay effects and journal events are committed at the original call sites.
Only the visible delivery is paced; no sleeps, threads, or deferred game moves.
"""
from collections import deque
from dataclasses import dataclass, field
import random


def message_delay(text):
    """75% of the 16.17 delay; 1.125–4.5 seconds."""
    return round(.75 * max(1500, min(6000, 1100 + 55 * len(str(text)))))


@dataclass(frozen=True)
class FeedLine:
    speaker: str
    message: str
    ambient: bool = False
    identity: str | None = None


@dataclass
class DialogueFeed:
    pending: deque = field(default_factory=deque)
    next_at: int = 0
    archived: int = 0
    limit: int = 12

    @property
    def busy(self):
        return bool(self.pending)

    def archive(self, predicate=lambda item:True):
        """Suppress visual delivery, never remove the already-recorded journal."""
        kept=deque(item for item in self.pending if not predicate(item))
        count=len(self.pending)-len(kept)
        self.pending=kept
        self.archived+=count
        return count

    def post(self, speaker, message, now, publish, *, urgent=False,
             ambient=False, identity=None, exchange=False):
        if not message:
            return
        if urgent:
            # Critical facts are never queued; don't continually extend the
            # conversation's waiting period by several seconds during spam.
            publish(speaker,message)
            self.next_at=max(self.next_at,now+min(450,message_delay(message)))
            return
        if exchange:
            # An explicit new player action supersedes older undelivered
            # conversation. Prior replies remain in History, visibly counted.
            self.archive()
            publish(speaker,message)
            self.next_at=now+message_delay(message)
            return
        entry=FeedLine(speaker,message,ambient,identity)
        if any(x.speaker==speaker and x.message==message and x.identity==identity for x in self.pending):
            self.archived+=1
            return
        if len(self.pending)>=self.limit:
            old=next((x for x in self.pending if x.ambient),None)
            if old is None and ambient:
                self.archived+=1
                return
            if old is None:
                old=next((x for x in self.pending if x.speaker!='You'),self.pending[0])
            self.pending.remove(old)
            self.archived+=1
        self.pending.append(entry)
        self.pump(now,publish)

    def pump(self, now, publish):
        """Deliver at most one line per tick, even after a long frame/pause."""
        if self.pending and now>=self.next_at:
            item=self.pending.popleft()
            publish(item.speaker,item.message)
            self.next_at=now+message_delay(item.message)
            return True
        return False


@dataclass
class ScrollFeed:
    """Anchor to the same visual rows on new content, unless following bottom."""
    messages: tuple = ()
    groups: list = field(default_factory=list)
    rows: list = field(default_factory=list)
    scroll: int = 0
    layout: object = None

    def update(self, messages, wrap, visible, layout=None):
        messages = tuple(messages)
        if messages != self.messages or layout != self.layout:
            old = self.messages
            # A bounded history can lose entries from the front as it appends.
            # Find the length of its unchanged suffix/new prefix.
            overlap = min(len(old), len(messages))
            while overlap and old[-overlap:] != messages[:overlap]:
                overlap -= 1
            groups = [list(wrap(m)) for m in messages]
            if self.scroll and overlap and layout == self.layout:
                appended = sum(map(len, groups[overlap:]))
                self.scroll += appended
            self.messages, self.groups, self.layout = messages, groups, layout
            self.rows = [line for group in groups for line in group]
        self.scroll = max(0, min(self.scroll, self.maximum(visible)))

    def maximum(self, visible):
        return max(0, len(self.rows) - max(1, visible))

    def wheel(self, amount, visible):
        self.scroll = max(0, min(self.maximum(visible), self.scroll + int(amount)))

    def visible(self, count):
        end = len(self.rows) - self.scroll
        return self.rows[max(0, end - count):end]


@dataclass
class AmbientCadence:
    """Variable hand gaps plus a wall-clock guard, evaluated at game events."""
    rng: random.Random = field(default_factory=random.Random)
    next_hand: int = 1
    next_at: int = 0
    attempted_hand: int = 0

    def ready(self, hand, now, *, busy=False, active=True):
        if not active or busy or hand < self.next_hand or now < self.next_at:
            return False
        if hand <= self.attempted_hand:
            return False
        self.attempted_hand = hand
        self.next_hand = hand + self.rng.randint(1, 3)
        self.next_at = now + self.rng.randint(12000, 24000)
        return True
