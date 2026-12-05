"""Headless balance harness for the actual Silver Spring RPG combat loop."""
import argparse
from collections import Counter
from copy import deepcopy
import csv
import hashlib
import json
import os
from pathlib import Path
import random
import sys
import tempfile
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
STATS = ('STR','DEX','STAM','INT','WIS','CHR')
STRATEGIES = ('random','aggressive','tactical')

class TurnLimit(Exception):
    pass

class Tracked(dict):
    def __init__(self, values, key):
        super().__init__(values)
        self.key = key
        self.damage = self.healing = 0
    def __setitem__(self, key, value):
        if key == self.key and key in self:
            delta = value - self[key]
            self.damage += max(0, -delta)
            self.healing += max(0, delta)
        super().__setitem__(key, value)

class SilentUI:
    def clear_player_bars(self): pass
    def say(self, *args): pass
    def wait(self, *args): pass
    def clear(self): pass


def noop(*args, **kwargs): pass


def trial(game, cls, level, enemy_name, strategy, seed, max_turns=100, items=True, difficulty='normal'):
    """Fresh solo character, no quest flags, full health, deterministic stat allocation."""
    rng = random.Random(seed)
    policy = random.Random(seed ^ 0x53494D)
    p = Tracked(deepcopy(game.make_player(cls, 'Simulation')), 'hp')
    game.grant_class_starters(p, p["class"])
    if not items: p['inventory'] = []
    effects = []
    state = {'player':p,'class_key':cls,'effects':effects,'followers':[], 'flags':{},'location':'MCP','_options':{'difficulty':difficulty}}
    enemy = None
    turns = 0
    actions = Counter()
    used = 0
    chosen_item = None
    best_stat = max(STATS, key=lambda s: p[s])
    original_enemy = game.make_enemy
    def make_enemy(tpl=None):
        nonlocal enemy
        enemy = Tracked(original_enemy(tpl),'HP')
        return enemy
    def choose(prompt, options):
        nonlocal turns, chosen_item, used
        options = {str(k).lower():str(v) for k,v in options}
        if prompt.startswith('Pick '): return str(STATS.index(best_stat)+1)
        if prompt.startswith('Choose your action'):
            if turns >= max_turns: raise TurnLimit()
            turns += 1
            attacks = [k for k in ('a','z','p','k') if k in options]
            attacks += [str(i+1) for i,w in enumerate(p['weapons']) if w['kind']=='attack' and str(i+1) in options]
            valid = attacks + [str(i+1) for i,w in enumerate(p['weapons']) if w['kind']=='support' and str(i+1) in options]
            heals = [(i,w) for i,w in enumerate(p['weapons']) if w.get('heal',0)>0 and str(i+1) in options]
            consumables = [(i,w) for i,w in enumerate(p['inventory']) if w.get('qty',1)>0 and w.get('type') in ('heal','attack')]
            chosen_item = None
            if strategy == 'random':
                key = policy.choice(valid + ['d'] + (['i'] if consumables else []))
                if key=='i': chosen_item = policy.choice(consumables)[0]
            else:
                def score(k):
                    # Decision heuristic only; outcomes are calculated by run_combat.
                    if k in ('a','z','p','k'):
                        effective = game.calc_current_stats(p,effects,for_user=True)
                        stat = {'a':'STR','z':'STAM','p':'CHR','k':max(('INT','DEX','STR'),key=lambda s:effective[s])}[k]
                        raw = game.difficulty_damage(game.compute_damage(effective[stat],p['lvl'],10,2), difficulty)
                        value = max(1,min(int(raw*1.05)-game.calc_current_stats({'armor':enemy['ARMOR']},effects,for_user=False)['armor'],8+p['lvl']*2))
                        kind = 'magic' if k=='k' else 'physical'
                    else:
                        w=p['weapons'][int(k)-1]
                        # Avoid any side effects from inspecting consumable weapons.
                        if w['name'].startswith('Spectral Sword'): return 0
                        raw=game.weapon_damage(game.calc_current_stats(p,effects,for_user=True),w,[])
                        raw=int(raw*({'easy':1.15,'hard':.9}.get(difficulty,1)))
                        value=max(1,min(int(max(0,raw-game.calc_current_stats({'armor':enemy['ARMOR']},effects,for_user=False)['armor'])*1.05)+1,8+p['lvl']*2))
                        kind=game.weapon_damage_type(w)
                    if kind in enemy.get('resists',[]): value=max(1,int(value*.5))
                    elif kind in enemy.get('weak',[]): value=max(1,int(value*1.5))
                    if strategy == 'tactical' and k.isdigit():
                        name = p['weapons'][int(k)-1]['name']
                        combo = game.COMBOS.get(p['class'].lower())
                        if combo and name == combo[1] and f"Combo: {name} +" in prompt:
                            value += combo[2]
                    return value + (2 if k == "k" else 0)
                key=max(attacks,key=score)
                if strategy=='tactical' and p['hp'] <= p['max_hp']*.45 and p['max_hp']-p['hp']>=5:
                    potions=[(i,w) for i,w in consumables if w['type']=='heal']
                    if heals: key=str(max(heals,key=lambda pair:pair[1]['heal'])[0]+1)
                    elif potions: key='i'; chosen_item=potions[0][0]
                elif strategy=='tactical' and 'HEAVY:' in prompt and enemy['HP']>score(key):
                    combo = game.COMBOS.get(p['class'].lower())
                    setup = next((str(i+1) for i,w in enumerate(p['weapons']) if combo and w['name']==combo[0] and str(i+1) in options and w['kind']=='support'), None)
                    key=setup if setup and p['class'].lower() in ('rogue','thief','dandy') and p['hp'] > 6 else 'd'
                elif strategy=='tactical' and turns==1:
                    buffs=[str(i+1) for i,w in enumerate(p['weapons']) if w['kind']=='support' and 'effect' in w and str(i+1) in options]
                    if buffs: key=buffs[0]
                    elif p['class'].lower() == 'mage':
                        staff=next((str(i+1) for i,w in enumerate(p['weapons']) if w['name']=='Silver Staff' and str(i+1) in options),None)
                        if staff: key=staff
                if strategy=='tactical' and key in attacks and enemy['HP']>score(key):
                    attack_items=[(i,w) for i,w in consumables if w['type']=='attack']
                    if attack_items and turns%3==1: key='i'; chosen_item=attack_items[0][0]
            actions[options[key]] += 1
            return key
        if 'Inventory (Coins:' in prompt and chosen_item is not None:
            used += 1
            return str(chosen_item+1)
        if prompt.startswith('Use on'): return 's'
        raise RuntimeError(f'Unexpected combat prompt: {prompt!r}')
    hooks=dict(rng=rng,state=state,ui=SilentUI(),read_menu=choose,make_enemy=make_enemy,
               wait=noop,_end_music=noop,_play_combat_loop=noop,_play_ambient_for_location=noop,
               play_sfx=noop,play_sfx_any=noop,_death_prompt_load=lambda:False,print=noop)
    with patch.multiple(game,create=True,**hooks):
        while p['lvl']<level: game.level_up(p,cls)
        game._ensure_player_core(p)
        p.damage=p.healing=0
        # Exclude post-victory progression from encounter measurements, but retain victory branch.
        with patch.object(game,'maybe_award_weapon',noop), patch.object(game,'maybe_drop_crafting_junk',noop):
            # Fresh XP is zero; victory cannot trigger a level up in the current engine.
            try:
                won=game.run_combat(p,cls,effects,enemy_name=enemy_name)
                outcome='win' if won else 'loss'
            except TurnLimit: outcome='timeout'
    # Level-one grace respawn grants 1 HP; exclude it from healing and remaining combat HP.
    grace = outcome=='loss' and state['flags'].get('used_grace',False)
    return dict(outcome=outcome,turns=turns,damage_dealt=enemy.damage,damage_received=p.damage,healing=p.healing-int(grace),remaining_hp=0 if grace else p['hp'],items_used=used,actions=dict(actions))


def aggregate(rows):
    n=len(rows)
    counts=Counter(r['outcome'] for r in rows)
    actions=Counter()
    for r in rows: actions.update(r['actions'])
    result=dict(trials=n,wins=counts['win'],losses=counts['loss'],timeouts=counts['timeout'],win_rate=round(100*counts['win']/n,2))
    for k in ('turns','damage_dealt','damage_received','healing','remaining_hp','items_used'):
        result['avg_'+k]=round(sum(r[k] for r in rows)/n,3)
    result['actions']=json.dumps(actions,sort_keys=True)
    return result


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--class',dest='cls',default='all')
    parser.add_argument('--level',type=int,nargs='+',default=[1])
    parser.add_argument('--enemy',default='regular',help='regular, all, or exact template name')
    parser.add_argument('--strategy',choices=('all',)+STRATEGIES,default='all')
    parser.add_argument('--trials',type=int,default=100)
    parser.add_argument('--seed',type=int,default=42)
    parser.add_argument('--max-turns',type=int,default=100)
    parser.add_argument('--difficulty',choices=('easy','normal','hard'),default='normal')
    parser.add_argument('--no-items',action='store_true')
    parser.add_argument('--csv',type=Path)
    a=parser.parse_args(argv)
    if a.trials<1 or a.max_turns<1 or any(l<1 for l in a.level): parser.error('positive trials, levels and max-turns required')
    # Import in isolated guest directory; never touch real profile saves or preferences.
    with tempfile.TemporaryDirectory(prefix='ssr-sim-') as folder, patch.dict(os.environ,{'SOLITAIRE_RPG_SAVE_SCOPE':'guest','SOLITAIRE_RPG_GUEST_DIR':folder,'PYGAME_HIDE_SUPPORT_PROMPT':'1'}):
        from solitaireplus.games.silver_spring_rpg import main as game
        classes=list(game.CLASSES) if a.cls=='all' else [next((k for k,v in game.CLASSES.items() if v['name'].casefold()==a.cls.casefold()),a.cls)]
        if any(c not in game.CLASSES for c in classes): parser.error('Unknown class')
        enemies=[e['name'] for e in game.ENEMIES if a.enemy=='all' or (a.enemy=='regular' and not e.get('unique')) or e['name'].casefold()==a.enemy.casefold()]
        if not enemies: parser.error('Unknown enemy')
        strategies=STRATEGIES if a.strategy=='all' else (a.strategy,)
        output=[]
        for c in classes:
            for level in a.level:
                for name in enemies:
                    for strategy in strategies:
                        # Same seed sequence across strategies, distinct encounter groups.
                        base=int.from_bytes(hashlib.sha256(f'{a.seed}:{c}:{level}:{name}'.encode()).digest()[:8],'big')
                        rows=[trial(game,c,level,name,strategy,base+i,a.max_turns,not a.no_items,a.difficulty) for i in range(a.trials)]
                        row=dict(cls=game.CLASSES[c]['name'],level=level,enemy=name,strategy=strategy,seed=a.seed,difficulty=a.difficulty,items=not a.no_items,max_turns=a.max_turns,**aggregate(rows))
                        output.append(row)
                        print(f'{row["cls"]:7} L{level:<2} {name:28} {strategy:10} {row["win_rate"]:6.2f}% wins | {row["avg_turns"]:6.2f} turns | {row["timeouts"]} timeouts')
        if a.csv:
            a.csv.parent.mkdir(parents=True,exist_ok=True)
            with a.csv.open('w',newline='',encoding='utf-8') as f:
                writer=csv.DictWriter(f,fieldnames=list(output[0])); writer.writeheader(); writer.writerows(output)
    return 0

if __name__=='__main__': raise SystemExit(main())
