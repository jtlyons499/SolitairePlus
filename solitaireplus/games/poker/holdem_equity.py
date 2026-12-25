"""Bounded Hold'em equity sampling from the acting seat's visible cards only."""
import random
from collections import Counter


def _straight(ranks):
    ranks = set(ranks)
    if 14 in ranks:
        ranks.add(1)
    return next((high for high in range(14, 4, -1)
                 if all(high-i in ranks for i in range(5))), 0)


def rank_seven(cards):
    """Comparable best-five score from five to seven (rank, suit) pairs."""
    counts = Counter(r for r, s in cards)
    ranks = sorted(counts, reverse=True)
    suits = {}
    for r, s in cards:
        suits.setdefault(s, []).append(r)
    flush = next((sorted(rs, reverse=True) for rs in suits.values() if len(rs)>=5), [])
    if flush and (high := _straight(flush)):
        return (8, high)
    quads = [r for r in ranks if counts[r] == 4]
    if quads:
        return (7, quads[0], next(r for r in ranks if r != quads[0]))
    trips = [r for r in ranks if counts[r]>=3]
    if trips:
        pair = next((r for r in ranks if r != trips[0] and counts[r]>=2), 0)
        if pair:
            return (6, trips[0], pair)
    if flush:
        return (5, *flush[:5])
    if high := _straight(ranks):
        return (4, high)
    if trips:
        return (3, trips[0], *[r for r in ranks if r != trips[0]][:2])
    pairs = [r for r in ranks if counts[r]>=2]
    if len(pairs)>=2:
        return (2, *pairs[:2], next(r for r in ranks if r not in pairs[:2]))
    if pairs:
        return (1, pairs[0], *[r for r in ranks if r != pairs[0]][:3])
    return (0, *ranks[:5])


def _card(card):
    from solitaireplus.games.poker import core
    return (core.RANK_VALUES[card['rank']], card['suit'])


def estimate_equity(hole, board, opponents, samples=64, rng=None, *, ranges=None):
    """Uniform unknown-card equity, including fractional shares of ties."""
    own = tuple(map(_card, hole)); public = tuple(map(_card, board))
    known = own + public
    if len(own)!=2 or len(public) not in (0,3,4,5) or len(set(known))!=len(known):
        raise ValueError('Invalid visible cards')
    if not 1 <= opponents <= 4:
        raise ValueError('Expected one to four opponents')
    rng = rng if rng is not None else random.Random()
    deck = [(r,s) for r in range(2,15) for s in ('Clubs','Diamonds','Hearts','Spades') if (r,s) not in known]
    n = max(1,min(256,int(samples)))
    if ranges is not None and len(ranges) != opponents:
        raise ValueError("Range count must match opponents")
    missing = 5-len(public); share=0.0
    for _ in range(n):
        if ranges is None or not any(ranges):
            draw = rng.sample(deck, missing+2*opponents)
            runout = public+tuple(draw[:missing])
            hands = [tuple(draw[missing+2*i:missing+2*i+2]) for i in range(opponents)]
        else:
            available = list(deck)
            hands = []
            # Rotate sampling order to avoid systematically favoring a seat.
            order = list(range(opponents)); rng.shuffle(order)
            for i in order:
                pair = sample_holding(available, public, ranges[i], rng)
                hands.append(tuple(pair))
                for card in pair:
                    available.remove(card)
            runout = public+tuple(rng.sample(available, missing))
        hero = rank_seven(own+runout)
        scores = [rank_seven(hand+runout) for hand in hands]
        if hero>=max(scores):
            share += 1/(1+scores.count(hero))
    return share/n


def sample_budget(npc, context, playoff=False):
    tier = npc.get('skill_tier','mid')
    skill = context.get('skill_factor',0)
    if playoff or tier=='elite' or skill>=.85:
        return 128
    if tier=='strong' or skill>=.72:
        return 64
    return 0


def refine_decision(decision, context, equity):
    """Conservative equity guardrails; existing personality controls aggression."""
    result=dict(decision)
    cost=min(max(0,context.get('amount_to_call',0)), max(0,context.get('stack',0)))
    pot=max(0,context.get('pot',0))
    odds=cost/max(1,pot+cost)
    # Uniform ranges overestimate equity against selective bettors. Apply a
    # discount and allow a sampling margin; do not treat estimates as exact EV.
    stage=context.get('stage'); adjusted=equity*(.96 if context.get("equity_weighted_ranges") else (.88 if stage=='preflop' else .93))
    risk=cost/max(1,context.get('stack',1))
    margin=.07 + .03*risk
    blind=max(1,context.get('minimum_open_bet',250))
    cheap = cost <= 2*blind and risk <= .04 and odds <= .20
    # Lower only the fold-to-call threshold; expensive wagers and bad calls
    # keep the original guardrails. Personality still controls raises.
    call_margin = (.025 if stage == 'preflop' else .02) if cheap else margin
    traits = result.get('profile', {}).get('trait_units', {})
    if cheap:
        call_margin += .015 * max(0., traits.get('caution', .5)-.5)

    # Side pots and multiway all-ins require eligible-pot accounting. Keep the
    # original policy when the caller reports that situation.
    if cost and not context.get('equity_sidepot_risk'):
        if adjusted < odds-margin and result.get('action') in ('call','raise'):
            result.update(action='fold',bluff=False)
        elif adjusted > odds+call_margin and result.get('action')=='fold' and (stage=='river' or risk<=.12):
            result.update(action='call',bluff=False)
    result.update(equity=equity,equity_pot_odds=odds,equity_call_ev=equity*(pot+cost)-cost)
    return result


def playoff_budget(round_number):
    return (96, 96, 128, 128, 192, 192, 256, 256)[max(1, min(8, int(round_number))) - 1]


def range_pressure(round_bet, blind, raised, stage):
    """Public wagering only; blinds alone are not evidence of strength."""
    if raised:
        return min(.85, .42 + .06 * max(0, round_bet / max(1, blind) - 2))
    if stage == 'preflop' and round_bet <= blind:
        return 0.0
    return .18 if round_bet > 0 else 0.0


def holding_quality(hole, board):
    a, b = sorted(hole, reverse=True)
    high, low = a[0], b[0]
    pre = min(1., .12 + .32*(high-2)/12 + .18*(low-2)/12
              + .32*(high == low) + .08*(a[1] == b[1])
              + .07*(high-low <= 2))
    if not board:
        return pre
    score = rank_seven(tuple(hole)+tuple(board))
    # The score describes visible made hands only; never use future runout.
    return min(1., .15*pre + .70*min(1., score[0]/3) + .15*score[1]/14)


def sample_holding(deck, board, pressure, rng):
    """Bounded rejection sampler; even loose bluffs retain nonzero probability."""
    pressure = max(0., min(.85, pressure))
    for _ in range(3):
        pair = rng.sample(deck, 2)
        if not pressure or rng.random() < 1-pressure + pressure*holding_quality(pair, board):
            return pair
    return rng.sample(deck, 2)


def tournament_decision(decision, context, equity, round_number, hands, stacks, seat, last_raiser=None):
    """Individual qualification incentives, using only public stacks and sampled equity.

    This is a bounded policy adjustment, not a solver or coordinated team strategy.
    """
    result = dict(decision)
    cutoff = 3 if round_number <= 2 else 2 if round_number <= 6 else 1
    rivals = sorted((v for i, v in enumerate(stacks) if i != seat), reverse=True)
    if len(rivals) < cutoff or context.get('equity_sidepot_risk'):
        return result
    own = stacks[seat]
    boundary = rivals[cutoff-1]
    gap = own - boundary
    from solitaireplus.career import poker_playoffs
    minimum, maximum = poker_playoffs.hand_limits(round_number)
    urgency = max(0., min(1., (hands/maximum-.55)/.45))
    blind = max(1, context.get('minimum_open_bet', 250))
    cushion = max(4*blind, .08*sum(stacks))
    secure = gap > cushion
    cost = min(context.get('amount_to_call', 0), context.get('stack', 0))
    pot = max(0, context.get('pot', 0))
    odds = cost/max(1,pot+cost)
    risk = cost/max(1,context.get('stack', 1))
    edge = equity*(.96 if context.get('equity_weighted_ranges') else .90)-odds
    action = result.get('action')
    # Protect a qualifying cushion, but never abandon very strong holdings.
    if secure and urgency > .50 and equity < .78:
        if cost and risk > .12 and edge < .04 + .10*urgency:
            result.update(action='fold', bluff=False)
        elif action in ('raise','bet') and equity < .54 and urgency > .65:
            result.update(action='call' if cost else 'check', bluff=False)
    # A trailing seat may take a positive-equity opportunity near the cutoff.
    elif gap <= 0 and urgency > .35:
        if cost and action == 'fold' and edge > .08 and risk <= .25 + .35*urgency:
            result.update(action='call', bluff=False)
        elif context.get('can_raise') and equity >= .62 and action in ('call','check'):
            # Pressure the relevant boundary, not a particular human player.
            if not cost or (last_raiser is not None and last_raiser != seat
                            and 0 <= last_raiser < len(stacks)
                            and stacks[last_raiser] >= boundary and edge > .15):
                result.update(action='raise' if context.get('current_bet',0) else 'bet', bluff=False)
    # Cash-out first becomes possible after the minimum hand is completed.
    # Add a modest, value-oriented push on the three preceding hands only.
    # This is independent of the existing end-of-round urgency and never
    # overturns a fold or weakens the side-pot / expensive-call guardrails.
    remaining = minimum - hands
    if 1 <= remaining <= 3 and context.get('can_raise'):
        pressure = (4 - remaining) / 3
        # Leaders need stronger holdings to risk their qualifying cushion.
        threshold = .65 - .06 * pressure + (.10 if secure else 0.)
        if (result.get('action') in ('call', 'check')
                and equity >= threshold and risk <= .12
                and (not cost or edge >= .16)):
            result.update(action='raise' if context.get('current_bet', 0) else 'bet',
                          bluff=False)
    result.update(tournament_cutoff=cutoff, tournament_gap=gap, tournament_urgency=urgency)
    return result
