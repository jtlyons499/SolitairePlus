"""Non-recursive poker banter, based solely on public action and personality."""
import json
import random
from solitaireplus.app import paths
from solitaireplus.npc import personality


class ReplyPool:
    def __init__(self, path=None):
        self.path = path if path is not None else paths.data("poker_chat_responses.json")
        self.lines = {}
        try:
            with open(self.path, encoding="utf-8") as source:
                value = json.load(source)
            if isinstance(value, dict):
                self.lines = value
        except (OSError, ValueError):
            pass

    def choose(self, trigger, npc, speaker, rng):
        group = self.lines.get(trigger, {})
        if not isinstance(group, dict):
            return None
        style = str(npc.get("game_personality", "balanced"))
        # Trait values remain relevant even for NPCs with a legacy archetype.
        traits = personality.get_npc_traits(npc)
        if traits.get("unpredictability", 0) >= 8:
            style = "unpredictable"
        elif traits.get("aggressiveness", 0) >= 8:
            style = "aggressive"
        elif traits.get("caution", 0) >= 8:
            style = "timid"
        options = group.get(style, [])
        if not isinstance(options, list) or not options:
            options = group.get("balanced", [])
        if not isinstance(options, list):
            return None
        options = [line for line in options if isinstance(line, str) and line.strip()]
        if not options:
            return None
        # Only this placeholder is supported; arbitrary braces stay literal.
        return rng.choice(options).replace("{speaker}", speaker).strip()[:180]


class TableBanter:
    def __init__(self, pool=None, rng=None):
        self.pool = pool if pool is not None else ReplyPool()
        self.rng = rng if rng is not None else random.Random()
        self.next_at = 0
        self.last_hand = None
        self.count = 0

    def reply(self, game, speaker, trigger, now, npc_delay):
        if trigger not in self.pool.lines or now < self.next_at:
            return None
        if game.hand_number != self.last_hand:
            self.last_hand = game.hand_number
            self.count = 0
        if self.count >= 2:
            return None
        names = [game.get_table_player_name(i+1) for i in range(len(game.npcs))]
        # Do not mistake a human or ambiguous duplicate label for a speaker.
        if names.count(speaker) != 1:
            return None
        candidates = [i for i, name in enumerate(names)
                      if name != speaker and not game.npc_busted[i]]
        if not candidates:
            return None
        chance = {"check": .12, "call": .20, "fold": .17, "bet": .28,
                  "raise": .42, "all_in": .55, "showdown": .36, "bust": .48}.get(trigger, .20)
        if self.rng.random() >= chance:
            return None
        responder = self.rng.choice(candidates)
        line = self.pool.choose(trigger, game.npcs[responder], speaker, self.rng)
        if not line:
            return None
        delay = max(180, int(npc_delay * .55))
        self.next_at = now + max(1700, int(npc_delay * 2.6))
        self.count += 1
        return names[responder], line, delay
