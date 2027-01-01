"""Seeded, non-mutating balance audit for the current Wild West roster."""
import argparse
from collections import Counter
from pathlib import Path
import random
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from solitaireplus.games.poker.wild_west_drinking import DrinkingSystem
from solitaireplus.games.poker.wild_west_roster import load_roster


def simulate(rows, trials=500, hands=10, offers=2, seed=1618, distrust=50):
    ids=[row['id'] for row in rows]
    rng=random.Random(seed)
    bands=Counter()
    per_npc={identity:Counter() for identity in ids}
    for _ in range(trials):
        system=DrinkingSystem(ids,rows,rng)
        peaks=dict.fromkeys(ids,0)
        for hand in range(1,hands+1):
            for _offer in range(offers):
                for identity in ids:
                    state=system.state(identity)
                    if system.willing(identity,distrust):
                        state.accept()
                    peaks[identity]=max(peaks[identity],state.level)
            system.settle(hand)
        for identity,peak in peaks.items():
            band='80-100' if peak>=80 else '60-79' if peak>=60 else '0-59'
            bands[band]+=1
            per_npc[identity][band]+=1
    return bands,per_npc


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--trials',type=int,default=500)
    parser.add_argument('--hands',type=int,default=10)
    parser.add_argument('--offers',type=int,default=2,help='Offers per NPC per hand')
    parser.add_argument('--seed',type=int,default=1618)
    parser.add_argument('--distrust',type=int,default=50)
    parser.add_argument('--per-npc',action='store_true')
    args=parser.parse_args()
    if min(args.trials,args.hands,args.offers)<1 or not 0<=args.distrust<=100:
        parser.error('trials, hands and offers must be positive; distrust 0–100')
    rows=load_roster(ROOT/'data/wild_west_npcs.json')['npcs']
    bands, per_npc=simulate(rows,args.trials,args.hands,args.offers,args.seed,args.distrust)
    total=sum(bands.values())
    print(f'{len(rows)} NPCs x {args.trials} trials = {total} NPC-runs; seed {args.seed}')
    print(f'{args.hands} hands, {args.offers} offers per NPC/hand, distrust {args.distrust}; decay 2, gain 10.')
    print('Peak before decay; assumes affordable offers and no independent hostile refusal.')
    for band in ('0-59','60-79','80-100'):
        print(f'{band}: {bands[band]} ({bands[band]/total:.2%})')
    if args.per_npc:
        for identity,c in per_npc.items():
            print(f'{identity}: 60-79 {c["60-79"]/args.trials:.1%}, 80-100 {c["80-100"]/args.trials:.1%}')


if __name__=='__main__':
    main()
