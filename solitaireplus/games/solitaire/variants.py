"""Independent rules for Yukon and Stalactites. No display dependencies."""
from copy import deepcopy
from solitaireplus.games.solitaire.deck import create_deck

RULE_TEXT = {
    'yukon': ('Very much like Klondike, but with no deck or stock from which to draw.',
              'Build four foundations from Ace to King by suit.',
              'Move any face-up group onto the opposite color, one rank higher.',
              'The other cards in the group need not be in sequence.',
              'Only Kings may lead groups into empty columns.',
              'There is no stock; move all 52 cards to foundations.'),
    'stalactites': ('A 1950 variant of Solitaire that later inspired Freecell.',
                   'Invented by lexicographers Albert Morehead and Geoffrey Mott-Smith.',
                   'Build four foundations of 13 cards, ignoring suit.',
                   'Choose increments of one or two before starting.',
                   'Ranks wrap around after King.',
                   'Only exposed tableau cards can move; no column-to-column moves.',
                   'Two reserve spaces hold one card each, playable only to foundations.')}

def pause_round(game, now):
    if getattr(game, 'variant_pause_ticks', None) is None:
        game.variant_pause_ticks = now


def resume_round(game, now):
    paused = getattr(game, 'variant_pause_ticks', None)
    if paused is not None:
        game.round_start_ticks += max(0, now - paused)
        game.variant_pause_ticks = None


def round_elapsed_ms(game, now):
    paused = getattr(game, 'variant_pause_ticks', None) if getattr(game, 'variant_board', None) is not None else None
    return max(0, (now if paused is None else paused) - game.round_start_ticks)


class VariantBoard:
    def __init__(self, variant, step=1, deck=None):
        if variant not in RULE_TEXT or step not in (1, 2):
            raise ValueError('Invalid solitaire variant or building step')
        self.variant, self.step = variant, step
        cards = list(create_deck() if deck is None else deepcopy(deck))
        if len(cards) != 52 or len({(c.suit,c.rank) for c in cards}) != 52:
            raise ValueError('Expected 52 distinct cards')
        self.foundations = [[] for _ in range(4)]
        self.reserve = [[], []]
        self.tableau = []
        self.moves = 0
        self.history = []
        if variant == 'yukon':
            for i in range(7):
                column = [cards.pop() for _ in range(1 if i == 0 else i+5)]
                for j,c in enumerate(column): c.face_up = j >= i
                self.tableau.append(column)
        else:
            for pile in self.foundations:
                c = cards.pop(); c.face_up = True; pile.append(c)
            for _ in range(8):
                column = [cards.pop() for _ in range(6)]
                for c in column: c.face_up = True
                self.tableau.append(column)
        self.initial = self.snapshot()

    def snapshot(self):
        return deepcopy((self.tableau,self.foundations,self.reserve,self.moves))

    def restore(self, snapshot):
        self.tableau,self.foundations,self.reserve,self.moves = deepcopy(snapshot)

    def restart(self):
        self.restore(self.initial); self.history.clear()

    def undo(self):
        if not self.history: return False
        self.restore(self.history.pop()); return True

    @property
    def won(self): return all(len(p)==13 for p in self.foundations)

    def pile(self, kind, index):
        piles = {'t':self.tableau,'f':self.foundations,'r':self.reserve}.get(kind, [])
        return piles[index] if 0 <= index < len(piles) else None

    def movable(self, source):
        """Whether a group can be picked up, regardless of destinations."""
        sk,si,pos = source
        pile = self.pile(sk,si)
        if self.won or pile is None or not 0 <= pos < len(pile): return False
        if self.variant == 'yukon':
            return sk == 't' and all(c.face_up for c in pile[pos:])
        return sk in ('t','r') and pos == len(pile)-1 and pile[pos].face_up

    def legal(self, source, dest):
        sk,si,pos = source; dk,di = dest
        a,b = self.pile(sk,si), self.pile(dk,di)
        if b is None or a is b or not self.movable(source): return False
        group = a[pos:]; c = group[0]
        if self.variant == 'stalactites':
            if sk not in ('t','r') or len(group)!=1: return False
            if dk=='r': return sk=='t' and not b
            return dk=='f' and 0<len(b)<13 and c.value == (b[-1].value-1+self.step)%13+1
        if sk!='t': return False
        if dk=='t': return c.value==13 if not b else b[-1].face_up and c.value+1==b[-1].value and c.is_red!=b[-1].is_red
        if dk=='f' and len(group)==1:
            return c.value==1 if not b else len(b)<13 and c.suit==b[-1].suit and c.value==b[-1].value+1
        return False

    def move(self, source, dest):
        if not self.legal(source,dest): return False
        self.history.append(self.snapshot())
        sk,si,pos=source; dk,di=dest
        a,b=self.pile(sk,si),self.pile(dk,di)
        b.extend(a[pos:]); del a[pos:]
        if sk=='t' and a: a[-1].face_up=True
        self.moves+=1
        return True

    def legal_moves(self):
        # Include actual card state, not just the move counter: undo, hints,
        # and callers that edit piles directly must never return stale moves.
        key = (self.variant, self.step, self.position_key((self.tableau,self.foundations,self.reserve)))
        cached = getattr(self, '_legal_cache', None)
        if cached is None or cached[0] != key:
            cached = (key, tuple(self._calculate_legal_moves()))
            self._legal_cache = cached
        return list(cached[1])

    def _calculate_legal_moves(self):
        sources = [('t',i,j) for i,p in enumerate(self.tableau) for j,c in enumerate(p) if c.face_up]
        if self.variant=='stalactites': sources += [('r',i,0) for i,p in enumerate(self.reserve) if p]
        dests = [('f',i) for i in range(4)]
        dests += [('t',i) for i in range(7)] if self.variant=='yukon' else [('r',i) for i in range(2)]
        return [(s,d) for s in sources for d in dests if self.legal(s,d)]

    @staticmethod
    def position_key(piles):
        return tuple(tuple((c.suit,c.rank,c.face_up) for c in p) for group in piles[:3] for p in group)

    def suggest_move(self, previous=None):
        """Prefer progress and avoid returning to a previously visited board."""
        visited={self.position_key(s) for s in self.history[-40:]}
        current=self.snapshot()
        candidates=[]
        for source,dest in self.legal_moves():
            if (source,dest)==previous: continue
            sk,si,j=source; pile=self.pile(sk,si)
            priority=0 if dest[0]=='f' else 1 if sk=='t' and j>0 and not pile[j-1].face_up else 2 if dest[0]=='r' else 3
            if dest[0]=='t' and j==0 and not self.pile(*dest): continue
            # Simulate using a snapshot so hints never mutate the live board or history.
            a,b=self.pile(sk,si),self.pile(*dest)
            b.extend(a[j:]); del a[j:]
            if sk=='t' and a: a[-1].face_up=True
            key=self.position_key((self.tableau,self.foundations,self.reserve))
            self.restore(current)
            if key not in visited: candidates.append((priority,source,dest))
        if not candidates: return None
        _,source,dest=min(candidates)
        return source,dest
