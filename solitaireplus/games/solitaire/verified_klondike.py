"""Select independently shuffled Klondike deals with verified stock-pass limits."""
import random
from collections import deque
from solitaireplus.games.solitaire import race_deals

_recent = deque(maxlen=128)
from types import SimpleNamespace as _RuntimeNamespace

_runtime_state = _RuntimeNamespace()
_runtime_state._cache = None

def required_passes(deck, solution, draw=1):
    stock, waste, passes = list(deck[28:]), [], 1
    for kind, card, _, _ in solution:
        if not kind.startswith("r"):
            continue
        seen = set()
        while not waste or waste[-1] != card:
            key = (tuple(stock), tuple(waste))
            if key in seen:
                return None
            seen.add(key)
            if stock:
                waste.extend(stock[:draw])
                del stock[:draw]
            else:
                stock, waste = waste, []
                passes += 1
        waste.pop()
    return passes

def build_deal(limit):
    from solitaireplus.games.solitaire.card import Card
    if _runtime_state._cache is None:
        _runtime_state._cache = [(entry, required_passes(entry["deck"], entry["solution"]))
                  for entry in _expanded_pool()]
    eligible = [i for i, (_, passes) in enumerate(_runtime_state._cache)
                if passes is not None and (limit is None or passes <= limit)]
    if not eligible:
        raise ValueError("No verified deals for this stock-pass limit")
    candidates = [i for i in eligible if i not in _recent]
    if not candidates:
        _recent.clear()
        candidates = eligible
    rng = random.SystemRandom()
    index = rng.choice(candidates)
    _recent.append(index)
    entry, passes = _runtime_state._cache[index]
    black, red = rng.sample([0, 3], 2), rng.sample([1, 2], 2)
    if rng.randrange(2):
        black, red = red, black
    mapping = dict(zip((0, 3, 1, 2), black + red))
    def card(value):
        return Card(race_deals.SUITS[mapping[value // 13]], race_deals.RANKS[value % 13])
    columns, reserve, _ = race_deals.initial_state(entry["deck"])
    tableau = []
    for _, values in columns:
        column = [card(v) for v in values]
        column[-1].face_up = True
        tableau.append(column)
    return tableau, [card(v) for v in reversed(reserve)]

def _expanded_pool():
    from solitaireplus.app import paths
    import json
    return json.loads(paths.data("solitaire_verified_deals.json").read_text(encoding="utf-8"))["deals"]
