"""Batch 16.7: transactionally stage real cards before resuming betting.

No display, Career, persistence, or poker-engine dependencies in the rules.
A staged deal owns cards removed from the actual deck; invalid structures
cannot cross the commit boundary.
"""
from collections import Counter
from dataclasses import dataclass, field

STYLES = ('realistic', 'hybrid', 'automatic')
BURN = 'burn'
BOARD = 'board'


def destinations(stage, seats=(), dealer=0):
    if stage == 'preflop':
        seats = sorted(seats)
        clockwise = [s for s in seats if s > dealer] + [s for s in seats if s <= dealer]
        return tuple(clockwise * 2)
    if stage in ('flop', 'turn', 'river'):
        return (BURN,) + (BOARD,) * (3 if stage == 'flop' else 1)
    raise ValueError('Invalid dealing stage')


@dataclass
class DealStage:
    stage: str
    deck: list
    plan: tuple
    dealer: int = 0
    placements: list = field(default_factory=list)
    violations: list = field(default_factory=list)
    exposed: list = field(default_factory=list)
    initial_deck: list = field(init=False)
    tricks: set = field(default_factory=set)
    peeked: object = None

    def __post_init__(self):
        self.initial_deck = list(self.deck)
        if not self.plan or len(self.deck) < len(self.plan):
            raise ValueError('Insufficient cards for dealing stage')

    @property
    def expected(self):
        return self.plan[len(self.placements)] if len(self.placements) < len(self.plan) else None

    @property
    def complete(self):
        return len(self.placements) == len(self.plan)

    @property
    def valid(self):
        return self.complete and Counter(d for d, _ in self.placements) == Counter(self.plan)

    @property
    def allowed(self):
        return tuple(dict.fromkeys(self.plan + (BURN, BOARD)))

    def place(self, destination):
        if self.complete or destination not in self.allowed or not self.deck:
            return None
        if destination != self.expected:
            kind = 'skipped_burn' if self.expected == BURN else 'wrong_destination'
            self.violations.append(kind)
        card = self.deck.pop()
        self.placements.append((destination, card))
        self.peeked = None
        return card

    def expose(self):
        if not self.placements or self.stage != 'preflop':
            return False
        index = len(self.placements) - 1
        if index in self.exposed:
            return False
        self.exposed.append(index)
        self.violations.append('exposed_card')
        return True

    def cheat(self, kind, target=None):
        """Explicit player action; never automatically favor the player's hand."""
        if self.complete or kind in self.tricks or not self.deck:
            return False
        if kind == 'peek':
            self.peeked = self.deck[-1]
        elif kind == 'burn_swap' and self.expected == BURN and len(self.deck) >= 2:
            self.deck[-1], self.deck[-2] = self.deck[-2], self.deck[-1]
            self.peeked = None
        elif kind == 'stack' and self.stage == 'preflop':
            remaining = self.plan[len(self.placements):]
            if target not in remaining:
                return False
            offset = remaining.index(target)
            if not 0 < offset < len(self.deck):
                return False
            self.deck[-1], self.deck[-1-offset] = self.deck[-1-offset], self.deck[-1]
            self.peeked = None
        else:
            return False
        self.tricks.add(kind)
        return True

    def correct(self):
        """Reassign already drawn cards in draw order, then continue the stage."""
        self.placements[:] = [(dest, card) for dest, (_, card) in zip(self.plan, self.placements)]
        self.exposed.clear()

    def redeal(self):
        """Return all uncommitted cards, including reversing deck manipulation."""
        self.deck[:] = self.initial_deck
        self.placements.clear()
        self.exposed.clear()
        self.peeked = None
        # Keep violations and used tricks: redealing is not an escape from consequences.

    def fill(self):
        while not self.complete:
            self.place(self.expected)

    def grouped(self):
        if not self.valid:
            raise ValueError('Cannot commit an invalid deal')
        result = {}
        for destination, card in self.placements:
            result.setdefault(destination, []).append(card)
        return result


@dataclass
class DealerDispute:
    seat: int
    kind: str
    cheating: bool = False
    npc_dealer: bool = False
    witness: int | None = None
    dialogue: str = ''


@dataclass
class DealerSocial:
    grudges: dict = field(default_factory=dict)
    incidents: list = field(default_factory=list)
    warned: set = field(default_factory=set)
    caught: dict = field(default_factory=dict)
    journal: object = None

    def log(self, hand, code, seat=None):
        self.incidents.append((hand, code, seat))
        del self.incidents[:-100]
        if self.journal is not None:
            self.journal.record(hand, "dealing" if not code.startswith("gunfight") else "confrontation", code, seat)

    def notice(self, table, reputation, rng, *, cheating=False, trick=None):
        from solitaireplus.games.poker.wild_west_reactions import disposition_for, npc_record
        social = table.controller.social
        player_id = table.controller.player_id
        for i, npc_id in enumerate(table.controller.npc_ids):
            if table.engine.npc_busted[i] or not social.participants[npc_id].alive:
                continue
            npc = social.participants[npc_id]
            disposition = disposition_for(table,npc_id)
            suspicion = disposition.suspicion if disposition else 1
            distrust = npc.distrust.get(player_id, 50)
            trust = social.participants[player_id].trust
            probability = (.11 + distrust / 250 + reputation.tension_with(npc_id) / 300
                           + self.grudges.get(npc_id, 0) / 160 + self.caught.get(npc_id, 0) * .07
                           - trust / 500) * suspicion
            if cheating:
                probability += .13
            from solitaireplus.games.poker.wild_west_progression import boosts_for
            probability=boosts_for(table).stealth(trick,max(.04,min(.93,probability)))
            if rng.random() < probability:
                return i + 1
        return None

    def penalize(self, table, reputation, seat, *, cheating=False, severity=1):
        social = table.controller.social
        player = social.participants[table.controller.player_id]
        from solitaireplus.games.poker.wild_west_progression import boosts_for
        scale=boosts_for(table).blunder
        player.adjust_mistakes(scale(24 if cheating else 5 * severity))
        player.adjust_trust(scale(-12 if cheating else -2 * severity))
        social.adjust_tension(scale(14 if cheating else 3 * severity))
        if seat:
            npc_id = table.controller.npc_ids[seat - 1]
            social.participants[npc_id].adjust_distrust(table.controller.player_id, scale(25 if cheating else 5 * severity))
            reputation.change_tension(npc_id, scale(25 if cheating else 6 * severity))
            self.grudges[npc_id] = min(100, self.grudges.get(npc_id, 0) + scale(24 if cheating else 4 * severity))
            if cheating:
                self.caught[npc_id] = self.caught.get(npc_id, 0) + 1
                table.controller.psychology.caught_cheating(table,npc_id)
                if self.journal is not None:
                    self.journal.remember(npc_id, 'caught_cheating')

    def resolve(self, table, reputation, dispute, response):
        social = table.controller.social
        npc_id = table.controller.npc_ids[dispute.seat - 1]
        npc = social.participants[npc_id]
        player_id = table.controller.player_id
        if dispute.npc_dealer:
            delta = {'ignore': -2, 'correct': 1, 'redeal': 4, 'accuse': 12, 'threaten': 18}[response]
        else:
            delta = {'correct': -5, 'redeal': -3, 'deny': 8, 'accuse': 13, 'threaten': 18}[response]
            if dispute.cheating and response in ('correct', 'redeal'):
                delta = 2
        from solitaireplus.games.poker.wild_west_reactions import disposition_for, npc_record
        disposition = disposition_for(table,npc_id)
        if disposition:
            delta = round(delta * (disposition.aggression if delta > 0 else disposition.forgiveness))
        npc.adjust_distrust(player_id, delta)
        reputation.change_tension(npc_id, delta)
        social.adjust_tension(delta // 2)
        if delta >= 8:
            self.grudges[npc_id] = min(100, self.grudges.get(npc_id, 0) + delta)
        self.log(table.engine.hand_number, response, dispute.seat)


def trick_enabled(deal,name):
    if deal.complete: return False
    if name=='expose':
        return deal.stage=='preflop' and bool(deal.placements) and len(deal.placements)-1 not in deal.exposed
    if name in deal.tricks or not deal.deck: return False
    if name=='burn_swap': return deal.expected==BURN and len(deal.deck)>=2
    if name=='stack': return deal.stage=='preflop' and any(d!=deal.expected for d in deal.plan[len(deal.placements):])
    return name=='peek'


def hint_destination(deal,style,assistance):
    """Realistic mode never reveals a correct target, even with hints on."""
    return deal.expected if style=='hybrid' and assistance else None
