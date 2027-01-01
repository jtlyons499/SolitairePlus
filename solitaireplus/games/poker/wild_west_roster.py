"""Editable, validated Wild West roster; no Career database integration."""
from copy import deepcopy
import json
import math
import random
from solitaireplus.app import paths

DEFAULT_IDS = ('ww_buck','ww_clara','ww_silas','ww_elias')
DEFAULT_ROWS = [
    dict(id=i, name=n, age=a, poker_aggression=p, game_personality=g,
         skill_tier='mid', portrait='', disposition=d, suspicion=s,
         forgiveness=f, aggression=h, sociability=1.0, manipulability=1.0,
         relationships={}, responses={}, impulsiveness=1.0, courage=1.0)
    for i,n,a,p,g,d,s,f,h in (
        ('ww_buck','Buck Hollister',37,.8,'aggressive','Proud',1.2,.8,1.3),
        ('ww_clara','Clara Hayes',32,.25,'timid','Patient',.5,1.5,.3),
        ('ww_silas','Silas Boone',44,.9,'aggressive','Volatile',1.7,.4,1.8),
        ('ww_elias','Elias Whitmore',53,.55,'opportunist','Calculating',1,1,.7),
    )
]
DEFAULT_CONFIG = dict(mode='default', custom_ids=list(DEFAULT_IDS), npcs=DEFAULT_ROWS)


def validate_roster(config):
    if not isinstance(config, dict) or config.get('mode') not in ('default','random','custom'):
        raise ValueError('Invalid roster mode')
    rows = config.get('npcs')
    if not isinstance(rows,list) or len(rows)<4:
        raise ValueError('At least four NPC records are required')
    records = {}
    from solitaireplus.games.poker.ai import POKER_PERSONALITY_PROFILES, POKER_SKILL_FACTORS
    for row in rows:
        if not isinstance(row,dict):
            raise ValueError('Invalid NPC record')
        identity = row.get('id')
        if not isinstance(identity,str) or not identity.strip() or identity=='player' or identity in records:
            raise ValueError('NPC IDs must be distinct, nonempty and not player')
        merged = dict(DEFAULT_ROWS[0], id=identity, relationships={}, responses={},
                      disposition='Neutral', suspicion=1., forgiveness=1., aggression=1.,
                      name=identity, portrait='')
        merged.update(deepcopy(row))
        for key in ('name','disposition','portrait'):
            if not isinstance(merged[key],str) or (key!='portrait' and not merged[key].strip()):
                raise ValueError(f'{identity}: invalid {key}')
        if not isinstance(merged['age'],int) or merged['age']<18:
            raise ValueError(f'{identity}: invalid age')
        for key,maximum in [('poker_aggression',1),('suspicion',3),('forgiveness',3),('aggression',3),('sociability',3),('manipulability',3),('impulsiveness',3),('courage',3)]:
            val=merged[key]
            if not isinstance(val,(int,float)) or not math.isfinite(val) or not 0<=val<=maximum:
                raise ValueError(f'{identity}: invalid {key}')
        if merged['game_personality'] not in POKER_PERSONALITY_PROFILES or merged['skill_tier'] not in POKER_SKILL_FACTORS:
            raise ValueError(f'{identity}: unknown poker personality or skill')
        from solitaireplus.games.poker.wild_west_dialogue_contract import SONG_IDS, SOCIAL_TYPES
        if 'short_name' in merged and (not isinstance(merged['short_name'],str) or not merged['short_name'].strip()):
            raise ValueError(f'{identity}: invalid short_name')
        if merged.get('social_type','neutral') not in SOCIAL_TYPES:
            raise ValueError(f'{identity}: invalid social_type')
        if type(merged.get('dislikes_smoking',False)) is not bool:
            raise ValueError(f'{identity}: dislikes_smoking must be boolean')
        songs=merged.get('song_preference',list(SONG_IDS))
        if not isinstance(songs,list) or len(songs)!=len(SONG_IDS) or not all(isinstance(x,str) for x in songs) or set(songs)!=set(SONG_IDS):
            raise ValueError(f'{identity}: song_preference must rank each of the six song IDs exactly once')
        relations=merged['relationships']
        if not isinstance(relations,dict) or any(not isinstance(v,int) or not 0<=v<=100 for v in relations.values()):
            raise ValueError(f'{identity}: relationship scores must be 0–100')
        responses=merged['responses']
        if not isinstance(responses,dict) or any(not ((isinstance(v,str) and v.strip()) or (isinstance(v,list) and v and all(isinstance(s,str) and s.strip() for s in v))) for v in responses.values()):
            raise ValueError(f'{identity}: response entries must be nonempty strings or lists of strings')
        records[identity]=merged
    for identity,row in records.items():
        if any(k not in records or k==identity for k in row['relationships']):
            raise ValueError(f'{identity}: unknown relationship target')
    selected = config.get('custom_ids',[])
    if config['mode']=='custom' and (not isinstance(selected,list) or len(selected)!=4 or
            any(not isinstance(x,str) or x not in records for x in selected) or len(set(selected))!=4):
        raise ValueError('Custom mode needs four different existing IDs')
    if config['mode']=='random' and 'preview_ids' in config:
        preview=config['preview_ids']
        if (not isinstance(preview,list) or len(preview)!=4 or
                any(not isinstance(i,str) or i not in records for i in preview) or len(set(preview))!=4):
            raise ValueError('Random preview needs four distinct existing IDs')
    if config['mode']=='default' and any(i not in records for i in DEFAULT_IDS):
        raise ValueError('Default mode needs the original four IDs')
    return records


def load_roster(path=None):
    path = path or paths.data('wild_west_npcs.json')
    try:
        config=json.loads(path.read_text(encoding='utf-8'))
        validate_roster(config)
        return config
    except (OSError, ValueError, TypeError) as exc:
        print(f'[Wild West roster] {exc}; using default roster.')
        return deepcopy(DEFAULT_CONFIG)


def select_roster(config, rng=None):
    records=validate_roster(config)
    mode=config['mode']
    ids=DEFAULT_IDS if mode=='default' else (config['custom_ids'] if mode=='custom' else
                                             (config.get('preview_ids') or (rng or random).sample(list(records),4)))
    selected=[deepcopy(records[i]) for i in ids]
    for row in selected:
        if row['portrait']:
            row['portrait']=str(paths.resolve(row['portrait']))
        row['base_personality']=row['game_personality']
    return selected


class RosterSelection:
    """A temporary pregame selection. Never writes the user's JSON."""
    def __init__(self,config,current_ids):
        self.config=deepcopy(config)
        self.records=validate_roster(config)
        self.mode=config['mode']
        self.selected=[]
        self.random_ids=(list(current_ids) if self.mode=='random' and len(current_ids)==4
                         and len(set(current_ids))==4 and all(i in self.records for i in current_ids)
                         else random.sample(list(self.records),4))
        self.page=0

    def reroll(self,rng=None):
        rng=rng or random
        ids=list(self.records)
        if len(ids)==4:
            self.random_ids=list(reversed(self.random_ids))
        else:
            # Guarantee a different roster, not just a different order.
            old=set(self.random_ids)
            sample=rng.sample(ids,4)
            if set(sample)==old:
                sample[-1]=rng.choice([i for i in ids if i not in old])
            self.random_ids=sample
        self.page=0

    @property
    def visible_ids(self):
        if self.mode=='random': return self.random_ids
        if self.mode=='default': return [i for i in DEFAULT_IDS if i in self.records]
        return list(self.records)

    def choose_mode(self,mode):
        if mode not in ('default','random','custom'):
            return
        if mode=='default' and not all(i in self.records for i in DEFAULT_IDS):
            return
        self.mode=mode
        self.page=0

    def toggle(self,identity):
        if self.mode!='custom' or identity not in self.records:
            return
        if identity in self.selected:
            self.selected.remove(identity)
        elif len(self.selected)<4:
            self.selected.append(identity)

    @property
    def ready(self):
        return self.mode!='custom' or len(self.selected)==4

    def result(self):
        if not self.ready:
            raise ValueError('Choose exactly four outlaws')
        config=deepcopy(self.config)
        config['mode']=self.mode
        config.pop('preview_ids',None)
        if self.mode=='custom':
            config['custom_ids']=list(self.selected)
        elif self.mode=='random':
            config['preview_ids']=list(self.random_ids)
        validate_roster(config)
        return config
