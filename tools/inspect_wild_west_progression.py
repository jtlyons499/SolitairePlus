"""Read-only progression and balance diagnostics; never modifies saves."""
import argparse
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from solitaireplus.games.poker.wild_west_progression import (
    ProgressionStore, Boosts, level_for, next_threshold, owned_cosmetics, intoxication_dexterity)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--xp',type=int,help='hypothetical XP; does not save')
    p.add_argument('--inebriation',type=int,default=0,choices=range(101),metavar='0..100')
    p.add_argument('--boosts-off',action='store_true')
    p.add_argument('--save',type=Path,help='optional read-only alternate progression path')
    args=p.parse_args()
    if args.xp is not None and args.xp<0: p.error('XP cannot be negative')
    store=ProgressionStore(args.save)
    data=store.read()
    xp=data['xp'] if args.xp is None else args.xp
    enabled=(True if args.xp is not None else data['boosts_enabled']) and not args.boosts_off
    b=Boosts(level_for(xp),enabled)
    speed,window=intoxication_dexterity(args.inebriation)
    print('READ ONLY / hypothetical calculations' if args.xp is not None else f'READ ONLY: {store.path}')
    print(f'XP {xp:,} | Level {b.level} | Next cumulative XP {next_threshold(xp)} | Boosts {enabled}')
    print('Cosmetic entitlements:',', '.join(sorted(owned_cosmetics(xp))) or 'none')
    print('Detection probability example (baseline 50%):')
    for trick in ('peek','stack','expose','burn_swap'):
        print(f'  {trick}: {b.stealth(trick,.5):.2%}')
    print(f'Social: rumor x{b.social("rumor"):.2f}, defend/reconcile/praise x{b.social("defend"):.2f}, repair x{b.social("truce"):.2f}')
    print(f'Blunder example: 16 -> {b.blunder(16)} | Miss protection {b.has(5)} | Hypnotize {b.has(8)} | Launcher {b.has(10)}')
    print(f'Inebriation {args.inebriation}: speed x{speed:.3f}, raw shot window x{window:.3f}')
    print(f'Combined level+drink: speed x{speed*b.reaction:.3f}, reaction time x{1/(speed*b.reaction):.3f}, window x{window*b.window:.3f} before individual, mood, age and final bounds')

if __name__=='__main__':
    main()
