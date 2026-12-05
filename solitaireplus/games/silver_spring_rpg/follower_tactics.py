"""Encounter-local follower tactics and safe status refresh."""
from dataclasses import dataclass, field


def normalize_health(ally):
    level = max(1, int(ally.get('lvl', 1) or 1))
    base = max(8, 10 + level * 3, int(ally.get('base_hp') or 0))
    maximum = max(base, int(ally.get('max_hp') or 0))
    hp = ally.get('hp')
    hp = maximum if hp is None else max(0, min(maximum, int(hp)))
    ally.update(base_hp=base, max_hp=maximum, hp=hp,
                ko=bool(ally.get('ko')) or hp == 0)
    ally.setdefault('armor', 0)


def refresh_effect(effects, new):
    """Same source, target and modifier set refreshes rather than stacking."""
    matching = [e for e in effects if e.get('source') == new['source']
                and e.get('to_user') == new['to_user']
                and e.get('mods', {}).keys() == new['mods'].keys()]
    if matching:
        new['remaining'] = max([new['remaining']] + [e['remaining'] for e in matching])
        effects[:] = [e for e in effects if not any(e is m for m in matching)]
    effects.append(new)


@dataclass
class PartyTactics:
    used_aid: set = field(default_factory=set)
    guarding: set = field(default_factory=set)

    def choose(self, ally, player, enemy_hp, heavy):
        key = id(ally)
        if ally.get('ko') or ally.get('hp', 0) <= 0 or enemy_hp <= 0:
            return 'skip'
        if (ally.get('id') == 'sennessar' or ally.get('cls') == 'Battlemage') and key not in self.used_aid:
            if player['hp'] <= player['max_hp'] * .35 and player['max_hp'] - player['hp'] >= 3:
                self.used_aid.add(key)
                return 'aid'
        if heavy and ally['hp'] <= ally['max_hp'] * .4:
            self.guarding.add(key)
            return 'guard'
        return 'attack'

    def mitigate(self, ally, damage):
        return damage // 2 if id(ally) in self.guarding else damage
