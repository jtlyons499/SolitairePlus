"""Session-local emotional state and significant memories for Wild West only."""
from dataclasses import dataclass, field

from solitaireplus.games.poker.wild_west_dialogue import load_dialogue, pool, authored_pool
from solitaireplus.games.poker.wild_west_dialogue_contract import format_line, is_placeholder, valid_context_key
from solitaireplus.games.poker.wild_west_reactions import disposition_for, npc_record


def clamp(value):
    return max(0, min(100, value))


DEFAULT_LINES = {
    '*|refuse_whiskey|*|*|*': '[WHISKEY REFUSED - PLACEHOLDER]',
    '*|refuse_talk|*|*|*': '[CONVERSATION REFUSED - PLACEHOLDER]',
    '*|demand_apology|*|*|*': '[DEMAND APOLOGY - PLACEHOLDER]',
    '*|challenge_accusation|*|*|*': '[CHALLENGE ACCUSATION - PLACEHOLDER]',
    '*|nice_hand|frustrated|*|*': '[FRUSTRATED NICE HAND REPLY - PLACEHOLDER]',
    '*|whiskey|intimidated|*|*': '[INTIMIDATED WHISKEY REPLY - PLACEHOLDER]',
    '*|defend_reply|*|*|friendly': '[DEFENDING FRIEND REPLY - PLACEHOLDER]',
    '*|truce_reply|*|hostile|*': '[HOSTILE TRUCE REPLY - PLACEHOLDER]',
}


def valid_lines(data):
    return isinstance(data, dict) and all(
        isinstance(k, str) and len(k.split('|')) == 5 and isinstance(v, str)
        and bool(v.strip()) for k, v in data.items())


@dataclass
class OutlawMemory:
    frustration: int = 0
    confidence: int = 0
    fear: int = 0
    goodwill: int = 0
    grudge: int = 0
    loss_streak: int = 0
    exposed_claims: int = 0
    truce: bool = False
    supported: set = field(default_factory=set)
    support_count: int = 0
    claimed_hand: int = 0

    @property
    def mood(self):
        if self.fear >= 55: return 'intimidated'
        if self.grudge >= 45: return 'resentful'
        if self.frustration >= 45: return 'frustrated'
        if self.confidence >= 40: return 'confident'
        if self.goodwill >= 25: return 'warm'
        return 'calm'


class SaloonPsychology:
    def __init__(self, ids):
        self.states = {identity: OutlawMemory() for identity in ids}
        raw = load_dialogue('reputation_dialogue.json', DEFAULT_LINES, lambda x:isinstance(x,dict))
        self.lines = {**DEFAULT_LINES, **{k:v for k,v in raw.items() if valid_context_key(k) and pool(v)}}
        self.hand = self.settled_hand = 0
        self.starting = {}
        self.departed_chips = 0
        self.departed = set()

    def state(self, identity):
        return self.states[identity]

    @staticmethod
    def name(table, identity):
        return npc_record(table, identity).get('name', identity)

    def note(self, table, identity, message):
        table.controller.journal.record(table.engine.hand_number, 'reputation',
                                        f'{self.name(table, identity)}: {message}')

    @staticmethod
    def live(table, identity):
        i = table.controller.npc_ids.index(identity)
        return not table.engine.npc_busted[i] and table.controller.social.participants[identity].alive

    def relation(self, table, identity):
        distrust = table.controller.social.participants[identity].distrust.get(table.controller.player_id, 50)
        if distrust >= 70: return 'hostile'
        if distrust <= 30: return 'friendly'
        return 'neutral'

    def reply(self, table, identity, action, fallback, subject_relation='neutral', **fields):
        context = (identity, action, self.state(identity).mood, self.relation(table, identity), subject_relation)
        matches = []
        for key, line in self.lines.items():
            parts = key.split('|')
            if len(parts) == 5 and all(p == '*' or p == v for p, v in zip(parts, context)):
                # NPC-specific and action-specific rules take precedence at equal specificity.
                weight = (sum(p != '*' for p in parts), parts[0] != '*', parts[1] != '*')
                matches.append((weight, key, line))
        if not matches:
            return fallback
        # A more specific placeholder must not shadow a less specific authored rule.
        authored=[m for m in matches if any(not is_placeholder(v) for v in pool(m[2]))]
        if not authored and fallback and not is_placeholder(fallback):
            return fallback
        _,key,line=max(authored or matches,key=lambda m:(m[0],m[1]))
        return table.controller.dialogue_rotation.select(identity,'context:'+key,[format_line(v,**fields) for v in authored_pool(line)]) or fallback

    def begin_hand(self, table):
        game = table.engine
        if self.hand == game.hand_number:
            return
        self.hand = game.hand_number
        self.starting = {identity: game.npc_stacks[i] + game.npc_hand_contributions[i]
                         for i, identity in enumerate(table.controller.npc_ids) if self.live(table, identity)}
        for memory in self.states.values():
            memory.frustration = clamp(memory.frustration - 5)
            memory.confidence = clamp(memory.confidence - 5)
            memory.fear = clamp(memory.fear - 4)
            memory.goodwill = clamp(memory.goodwill - 3)

    def break_truce(self, table, identity):
        memory = self.state(identity)
        if memory.truce:
            memory.truce = False
            memory.grudge = clamp(memory.grudge + 30)
            table.controller.social.participants[identity].adjust_distrust(table.controller.player_id, 12)
            self.note(table, identity, 'Truce broken')

    def direct(self, table, identity, action, accepted=True):
        from solitaireplus.games.poker.wild_west_progression import boosts_for
        factor=boosts_for(table).social(action)
        m = self.state(identity)
        if action in ('stare', 'revolver'):
            self.break_truce(table, identity)
            m.fear = clamp(m.fear + round(12 / max(.35, npc_record(table, identity).get('courage', 1))))
            m.frustration = clamp(m.frustration + 8)
        elif action == 'truce' and accepted:
            m.truce = True
            m.goodwill = clamp(m.goodwill + round(12*factor))
            self.note(table, identity, 'Truce accepted')
        elif action == 'apologize' and accepted:
            m.grudge = clamp(m.grudge - round(8*factor))
            m.fear = clamp(m.fear - round(12*factor))
            m.frustration = clamp(m.frustration - round(10*factor))
        elif action == 'big_hand':
            m.claimed_hand = table.engine.hand_number
        elif action in ('whiskey', 'tip_hat', 'joke', 'nice_hand'):
            scale=1/max(1,table.controller.journal.count(identity,'whiskey')) if action=='whiskey' else 1
            m.goodwill = clamp(m.goodwill + round(6*scale))
            m.frustration = clamp(m.frustration - round(3*scale))

    def refused(self, table, identity, action):
        m = self.state(identity)
        if self.relation(table, identity) == 'hostile' and (m.grudge >= 45 or m.fear >= 75):
            if action == 'whiskey': return 'refuse_whiskey'
            if action not in ('apologize', 'truce', 'stare', 'revolver'):
                return 'demand_apology' if m.grudge >= 45 else 'refuse_talk'
        return None

    def support(self, table, identity, subject=None):
        m = self.state(identity)
        m.goodwill = clamp(m.goodwill + 12)
        m.support_count += 1
        if subject is not None:
            m.supported.add(subject)

    def criticize(self, table, listener, subject):
        m = self.state(listener)
        if subject in m.supported:
            m.supported.remove(subject)
            m.grudge = clamp(m.grudge + 22)
            m.support_count = max(0,m.support_count-1)
            table.controller.social.participants[listener].adjust_distrust(table.controller.player_id, 8)
            self.note(table, listener, 'Remembered contradiction / betrayal')
            self.break_truce(table, listener)

    def caught_cheating(self, table, identity):
        self.break_truce(table, identity)
        from solitaireplus.games.poker.wild_west_progression import boosts_for
        m = self.state(identity)
        m.grudge = clamp(m.grudge + boosts_for(table).blunder(26))
        self.note(table, identity, 'Remembered detected cheating')

    def witness_elimination(self, table, world, victim, aggressor):
        for identity, m in self.states.items():
            if identity == victim or not self.live(table, identity):
                continue
            m.fear = clamp(m.fear + 16)
            if world.relationship(identity, victim) >= 65:
                m.grudge = clamp(m.grudge + (35 if aggressor == 'player' else 15))
                table.controller.social.participants[identity].adjust_distrust(table.controller.player_id, 10 if aggressor == 'player' else 4)
                self.note(table, identity, f'Remembers loss of {self.name(table, victim)}')
                if aggressor == 'player':
                    self.break_truce(table, identity)

    def settle(self, table, world):
        game = table.engine
        if not game.hand_complete or self.hand != game.hand_number or self.settled_hand == self.hand:
            return
        self.settled_hand = self.hand
        winners = {table.controller.npc_ids[i-1] for i in game.winner_indexes if 0 < i <= len(table.controller.npc_ids)}
        # Public showdown event only; a weak shown hand is an exposed boast,
        # not proof of what the player held or believed at an earlier street.
        events = game.get_hand_history_events() if hasattr(game, 'get_hand_history_events') else []
        weak_show = any(isinstance(e, dict) and e.get('type') == 'showdown_hand' and e.get('hand_number') == self.hand
                        and e.get('actor_index') == 0 and str(e.get('hand_name', '')).lower() in ('high card', 'pair', 'one pair')
                        for e in events)
        for i, identity in enumerate(table.controller.npc_ids):
            if identity not in self.starting or not self.live(table, identity):
                continue
            m = self.state(identity)
            prior = m.mood
            net = game.npc_stacks[i] - self.starting[identity]
            record = npc_record(table, identity)
            impulsive = record.get('impulsiveness', 1)
            if net < 0:
                m.loss_streak += 1
                amount = 8 + min(24, round(-net * 80 / max(1, self.starting[identity])))
                amount += 8 if m.loss_streak >= 3 else 0
                amount += 8 if any(world.relationship(identity, w) <= 35 for w in winners if w != identity) else 0
                m.frustration = clamp(m.frustration + round(amount * max(.5, impulsive)))
                m.confidence = clamp(m.confidence - 8)
            elif net > 0:
                m.loss_streak = 0
                m.frustration = clamp(m.frustration - 15)
                m.confidence = clamp(m.confidence + 17)
            if weak_show and m.claimed_hand == self.hand:
                m.exposed_claims += 1
                if m.exposed_claims >= 2:
                    m.grudge = clamp(m.grudge + 8)
                    table.controller.social.participants[identity].adjust_distrust(table.controller.player_id, 5)
                self.note(table, identity, 'Remembered weak hand after public boast')
            if prior != m.mood:
                self.note(table, identity, f'Mood: {m.mood}')

    def personality(self, table, identity, current):
        m = self.state(identity)
        row = npc_record(table, identity)
        if m.mood == 'intimidated':
            return 'timid'
        if m.mood == 'frustrated' and row.get('impulsiveness', 1) >= 1:
            return 'aggressive'
        if m.mood == 'confident' and current == 'balanced' and disposition_for(table, identity).aggression >= 1:
            return 'opportunist'
        return current

    def maybe_depart(self, table):
        game = table.engine
        if not game.hand_complete or getattr(game, 'deal', None) is not None or game.player_busted or self.departed:
            return None
        live = [identity for identity in self.states if self.live(table, identity)]
        if len(live) <= 2:
            return None
        for identity in live:
            m = self.state(identity)
            if (m.frustration >= 85 and m.loss_streak >= 4 and m.fear >= 40
                    and npc_record(table, identity).get('courage', 1) < .8):
                from solitaireplus.games.poker.wild_west_165_rules import eliminate_gunned_npc
                i = table.controller.npc_ids.index(identity)
                self.departed_chips += game.npc_stacks[i]
                eliminate_gunned_npc(table, i, cause="departed")
                self.departed.add(identity)
                self.note(table, identity, 'Left voluntarily with remaining chips')
                return identity
        return None
