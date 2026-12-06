"""Host-only NPC chat from public Hold'em events; never affects betting."""
import random
from solitaireplus.games.poker.npc_banter import ReplyPool
from solitaireplus.npc.personality import get_npc_traits


NPC_CHAT_COOLDOWN_MS = 5000
NPC_REPEAT_WINDOW_MS = 30000


def accept_npc_line(state, line, now):
    """One shared throttle for spontaneous and quick-chat dialogue."""
    normalized = ' '.join(str(line or '').split()).casefold()
    if not normalized or now < state.next_at:
        return False
    recent = {key: stamp for key, stamp in getattr(state, 'recent_lines', {}).items()
              if now - stamp < NPC_REPEAT_WINDOW_MS}
    state.recent_lines = recent
    if normalized in recent:
        return False
    recent[normalized] = now
    state.next_at = now + NPC_CHAT_COOLDOWN_MS
    return True


class RoomBanter:
    def __init__(self, pool=None, rng=None):
        self.pool = pool if pool is not None else ReplyPool()
        self.rng = rng if rng is not None else random.Random()
        self.hand = None
        self.seen = 0
        self.count = 0
        self.next_at = 0
        self.finished = False

    def poll(self, authority, now):
        game = authority.game
        if game is None:
            return []
        if self.hand != game.hand_number:
            self.hand = game.hand_number
            self.seen = self.count = 0
            self.finished = False
        events = game.hand_history.get_current_hand_events(self.hand)
        fresh = events[self.seen:]
        self.seen = len(events)
        triggers = [(e.get('type'), e.get('actor_index')) for e in fresh
                    if e.get('type') in ('check','call','bet','raise','fold','all_in')]
        if game.hand_complete and not self.finished:
            self.finished = True
            # Prefer a reaction to a winner, without examining private hands.
            triggers = [('showdown', i) for i in game.winner_indexes]
        if now < self.next_at or self.count >= 2:
            return []
        humans = set(authority.humans.values())
        for trigger, actor in reversed(triggers):
            if type(actor) is not int or not 0 <= actor < len(authority.names):
                continue
            candidates = [i for i in range(1, len(authority.names))
                          if i not in humans and i != actor and not game.npc_busted[i-1]
                          and i in game.hand_seat_indexes]
            if not candidates:
                continue
            weights = []
            for i in candidates:
                traits = get_npc_traits(game.npcs[i-1])
                weights.append(1 + traits['aggressiveness'] + traits['unpredictability'])
            responder = self.rng.choices(candidates, weights=weights, k=1)[0]
            chance = {'check':.12,'call':.20,'fold':.17,'bet':.28,'raise':.42,
                      'all_in':.55,'showdown':.48}[trigger]
            chance *= .65 + weights[candidates.index(responder)] / 25
            if self.rng.random() >= min(.85, chance):
                continue
            line = self.pool.choose(trigger, game.npcs[responder-1], authority.names[actor], self.rng)
            if accept_npc_line(self, line, now):
                self.count += 1
                return [(authority.names[responder], line)]
        return []
