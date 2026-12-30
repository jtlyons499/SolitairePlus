"""Batch 15.2.2: reproducible, diagnostic-only poker AI scenario sweep.

Run from the project root:
    python tools/poker_ai_behavior_report.py --trials 100 --out poker_ai_report

Calls the real shared decision/sizing functions, not graphical game loops.
This is *not* a complete hand simulation or an NPC wallet simulation.
"""
from __future__ import annotations

import argparse
import csv
import json
import random
import sys
from collections import Counter
from itertools import product
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from solitaireplus.games.poker.ai import (  # noqa: E402
    choose_poker_open_bet_amount,
    choose_poker_raise_to_amount,
    decide_poker_action,
)
from solitaireplus.games.poker.npc_inputs import (  # noqa: E402
    career_wealth_pressure,
    wealth_pressure,
)
from solitaireplus.npc.personality import LEGACY_TRAITS, TRAIT_NAMES  # noqa: E402

BUY_IN = 1000
PERSONALITIES = ("timid", "balanced", "aggressive")
CAREER_CASH = {"strained": 2000, "neutral": 10000, "wealthy": 100000}
STACKS = {"short": 350, "standard": 1000, "large": 2500}
HANDS = {"weak": 0.22, "medium": 0.52, "strong": 0.85}
FACING = {"free": 0, "affordable": 80, "expensive": 300}
SKILLS = {"low": 0.35, "high": 0.92}
OPPONENTS = {"heads_up": 1, "multiway": 3}
FIELDS = ("personality", "career", "table_stack", "hand", "facing", "skill", "opponents")


def scenarios():
    for values in product(PERSONALITIES, CAREER_CASH, STACKS, HANDS,
                          FACING, SKILLS, OPPONENTS):
        yield dict(zip(FIELDS, values))


def build_context(case):
    stack = STACKS[case["table_stack"]]
    amount = FACING[case["facing"]]
    max_raise = stack if amount else stack
    personality = case["personality"]
    return {
        "game": "texas_holdem", "stage": "flop", "position": "middle",
        "npc_identity": "behavior_test_npc",
        "personality_traits": dict(zip(TRAIT_NAMES, LEGACY_TRAITS[personality])),
        "skill_factor": SKILLS[case["skill"]],
        "hand_strength": HANDS[case["hand"]],
        "amount_to_call": amount, "stack": stack,
        "pot": 300 if not amount else (500 if amount == 80 else 600),
        "current_bet": amount, "current_round_bet": 0,
        "minimum_open_bet": 20, "maximum_open_bet": stack,
        "hard_maximum_open_bet": stack,
        "minimum_raise_size": 40,
        "minimum_raise_to": amount + 40,
        "maximum_raise_to": max_raise,
        "soft_maximum_raise_to": max_raise,
        "can_raise": stack > amount + 40,
        "opponents_remaining": OPPONENTS[case["opponents"]],
        "wealth_pressure": wealth_pressure(stack, BUY_IN),
        "wealth_ratio": stack / BUY_IN,
        "career_wealth_pressure": career_wealth_pressure(CAREER_CASH[case["career"]], BUY_IN),
        # No hidden cards, reads, learning or quick-chat: isolation is intentional.
    }


def evaluate(case, trials=100, seed=1522):
    """Paired trial seeds across scenarios reduce random comparison noise."""
    if trials < 1:
        raise ValueError("trials must be positive")
    context = build_context(case)
    actions = Counter()
    bluffs = 0
    sizes = []
    all_ins = 0
    invalid = 0
    for trial in range(trials):
        decision = decide_poker_action(case["personality"], context,
                                       random.Random(seed + trial))
        action = decision["action"]
        actions[action] += 1
        bluffs += bool(decision.get("bluff"))
        if action == "bet":
            size = choose_poker_open_bet_amount(context, decision["profile"],
                                                 context["hand_strength"], decision.get("bluff", False))
            legal = (context["amount_to_call"] == 0 and size is not None
                     and 1 <= size <= context["maximum_open_bet"])
        elif action == "raise":
            size = choose_poker_raise_to_amount(context, decision["profile"],
                                                 context["hand_strength"], decision.get("bluff", False))
            legal = (context["can_raise"] and size is not None
                     and context["current_bet"] < size <= context["maximum_raise_to"]
                     and (size >= context["minimum_raise_to"] or size == context["maximum_raise_to"]))
        else:
            size = None
            legal = (action in ("fold", "call", "check") and
                     (action != "check" or context["amount_to_call"] == 0) and
                     (action != "fold" or context["amount_to_call"] > 0) and
                     (action != "call" or context["amount_to_call"] > 0))
        invalid += not legal
        if size is not None:
            sizes.append(size)
            all_ins += (size >= context["stack"])
        elif action == "call":
            all_ins += (context["amount_to_call"] >= context["stack"])
    result = dict(case)
    result.update(trials=trials, **{f"{a}_pct": round(actions[a] * 100 / trials, 2)
                                     for a in ("check", "bet", "call", "fold", "raise")},
                  bluff_pct=round(bluffs * 100 / trials, 2),
                  average_wager=round(sum(sizes) / len(sizes), 2) if sizes else None,
                  wager_samples=len(sizes),
                  all_in_pct=round(all_ins * 100 / trials, 2),
                  illegal_decisions=invalid)
    return result


def summarize(rows):
    """Equal-weight scenario means, to avoid conflating case mix and behavior."""
    fields = ("bet_pct", "raise_pct", "call_pct", "fold_pct", "check_pct",
              "bluff_pct", "all_in_pct")
    result = []
    for personality, career in product(PERSONALITIES, CAREER_CASH):
        subset = [row for row in rows if row["personality"] == personality
                  and row["career"] == career]
        row = {"personality": personality, "career": career, "scenarios": len(subset)}
        row.update({k: round(sum(r[k] for r in subset) / len(subset), 2) for k in fields})
        sizes = [r for r in subset if r["average_wager"] is not None]
        row["average_wager"] = (round(sum(r["average_wager"] * r["wager_samples"]
                                             for r in sizes) / sum(r["wager_samples"] for r in sizes), 2)
                                if sizes else None)
        row["illegal_decisions"] = sum(r["illegal_decisions"] for r in subset)
        result.append(row)
    return result


def write_csv(path, rows):
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--trials", type=int, default=100,
                        help="paired decision samples per scenario (default: 100)")
    parser.add_argument("--seed", type=int, default=1522)
    parser.add_argument("--out", type=Path, default=Path("poker_ai_report"),
                        help="file prefix for .csv, _summary.csv and .json")
    args = parser.parse_args(argv)
    if args.trials < 1:
        parser.error("--trials must be at least 1")
    rows = [evaluate(case, args.trials, args.seed) for case in scenarios()]
    summary = summarize(rows)
    prefix = args.out
    prefix.parent.mkdir(parents=True, exist_ok=True)
    write_csv(Path(str(prefix) + ".csv"), rows)
    write_csv(prefix.with_name(prefix.name + "_summary.csv"), summary)
    payload = {"batch": "15.2.2", "trials_per_case": args.trials,
               "seed": args.seed, "scenarios": len(rows),
               "illegal_decisions": sum(r["illegal_decisions"] for r in rows),
               "notes": ["Shared decision engine only; no live table overrides or BMB refinement.",
                         "Bluff percentage measures explicit AI bluff flags, not all weak-hand bets.",
                         "Average wager measures bet sizes or raise-to totals, not profit."],
               "summary": summary}
    Path(str(prefix) + ".json").write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(f"Wrote {len(rows)} scenarios, {len(rows) * args.trials:,} decisions."
          f" Illegal decisions: {payload['illegal_decisions']}")
    print(f"Reports: {prefix.with_suffix('.csv')}, {prefix.with_name(prefix.name + '_summary.csv')}, {prefix.with_suffix('.json')}")
    for item in summary:
        print(f"{item['personality']:>10} {item['career']:>8} "
              f"bet={item['bet_pct']:5.1f}% raise={item['raise_pct']:5.1f}% "
              f"fold={item['fold_pct']:5.1f}% bluff={item['bluff_pct']:5.1f}%")
    return 1 if payload["illegal_decisions"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
