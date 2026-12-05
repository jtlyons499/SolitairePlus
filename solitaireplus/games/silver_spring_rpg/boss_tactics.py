"""Encounter-local boss rules; never mutate enemy templates or saved stats."""
from dataclasses import dataclass, field
from .combat_intent import CombatIntent

BOSSES = {'Cyborg Lincoln', 'Impatient Pharmacist', 'Jukebox Julie',
          'Meter Maestro', 'The Purple Line', 'Blackbeard, the Meter Pirate',
          'The System', 'Meter Lord'}
IMP = {'Meter Maestro', 'The Purple Line', 'Blackbeard, the Meter Pirate', 'The System', 'Meter Lord'}

@dataclass
class BossTactics:
    name: str
    flags: dict = field(default_factory=dict)
    healed: bool = False
    drone_used: bool = False
    hack_used: bool = False
    mode: str = ''
    phase: int = 1

    def prepare(self, intent, enemy, turn):
        self.mode = ''
        notes = []
        if self.name not in BOSSES:
            return intent, notes
        fraction = enemy['HP'] / max(1, enemy['MAX_HP'])
        attacks = [a for a in enemy['abilities'] if (a.get('kind') or 'attack').lower() == 'attack']
        def heavy():
            return CombatIntent.select(attacks[0], turn, heavy=True) if attacks else intent
        if self.name == 'Cyborg Lincoln':
            self.mode = 'armor' if turn % 3 == 1 else 'exposed' if turn % 3 == 2 else ''
        elif self.name == 'Impatient Pharmacist':
            if fraction <= .5 and not self.healed:
                intent = CombatIntent.select({'name':'Emergency Prescription','kind':'heal','amount':max(1, enemy['MAX_HP']//5)},turn,heavy=False)
            elif self.healed and turn % 3 == 0:
                intent = heavy()
        elif self.name == 'Jukebox Julie':
            if turn % 3 == 1: self.mode = 'armor'
            elif turn % 3 == 2: intent = heavy()
            else: self.mode = 'exposed'
        elif self.name == 'Meter Maestro' and turn % 3 == 0:
            intent = heavy(); self.mode = 'drain' if intent.heavy else ''
        elif self.name == 'The Purple Line':
            if turn % 3 == 2: self.mode = 'exposed'; intent = CombatIntent.select(None,turn)
            elif turn % 3 == 0: intent = heavy()
        elif self.name == 'Blackbeard, the Meter Pirate' and fraction <= .5 and turn % 2 == 0:
            intent = heavy()
        elif self.name == 'The System':
            self.mode = 'armor' if turn % 2 else 'exposed'
        elif self.name == 'Meter Lord':
            phase = 3 if fraction <= .33 else 2 if fraction <= .66 else 1
            if phase != self.phase:
                self.phase = phase; notes.append(f'Meter Lord enters phase {phase}!')
            if phase == 2 and turn % 2: self.mode = 'armor'
            if phase == 2 and not turn % 2: self.mode = 'exposed'
            if phase == 3 and turn % 2 == 0: intent = heavy()
        if self.name in IMP and self.flags.get('philly_hacker_ready') and intent.heavy and not self.hack_used:
            self.hack_used = True
            intent = CombatIntent.select(intent.action,turn,heavy=False)
            if self.mode == 'drain': self.mode = ''
            notes.append('Philly disrupts the first heavy attack!')
        if self.mode == 'armor': notes.append('Boss guard: direct attacks deal 35% less damage this turn.')
        if self.mode == 'exposed': notes.append('Boss exposed: direct attacks deal +3 damage this turn.')
        if self.mode == 'drain': notes.append('Resource disruption: an unguarded hit drains 2 SP.')
        if self.name == 'The Purple Line' and turn % 3 == 2: notes.append('The Purple Line charges its next attack.')
        return intent, notes

    def direct_damage(self, damage):
        if self.mode == 'armor': return max(1, damage * 65 // 100)
        if self.mode == 'exposed': return damage + 3
        return damage

    def drone_damage(self, enemy, turn):
        if self.name in IMP and self.flags.get('birdie_drone_ready') and turn >= 2 and not self.drone_used and enemy['HP'] > 1:
            self.drone_used = True
            return min(4, enemy['HP'] - 1)
        return 0

    def resolved(self, action):
        if action and action.get('name') == 'Emergency Prescription': self.healed = True

    def drain(self, hit, guarded):
        return 2 if self.mode == 'drain' and hit and not guarded else 0
