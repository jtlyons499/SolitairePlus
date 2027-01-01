"""Editable Wild West dialogue JSON loader with safe, validated fallbacks.

The JSON files are user-owned after the first installation. Load once per run;
malformed entries produce a diagnostic and revert to source-code defaults.
"""
from __future__ import annotations
import json
from pathlib import Path
from copy import deepcopy
from solitaireplus.games.poker.wild_west_dialogue_contract import (
    ACTIONS, CONVERSATION_KINDS, CONVERSATION_EFFECTS, conversation_context_error,
    MESSAGE_FIELDS, SOCIAL_FIELDS, RESPONSE_CATEGORIES, valid_context_key, fields_in,
    format_line, is_placeholder,
)
import hashlib
import os
import tempfile
from solitaireplus.app import paths
from solitaireplus.app.runtime_support import user_data_dir

from solitaireplus.games.poker.wild_west_text_books import read_section

DIALOGUE_DIR = Path(__file__).with_name('wild_west_dialogue')
_DEFAULT_DIR = DIALOGUE_DIR
_GOOD = {}
_STATUS = {}
_SEED = paths.data('wild_west_dialogue_recovery.json')

def recovery_status():
    failures=[f"{key}: {value}" for (folder,key),value in _STATUS.items()
              if folder==str(DIALOGUE_DIR.resolve()) and value!='current']
    return '; '.join(failures) if failures else 'Dialogue: current'

def _cache_path():
    scope=hashlib.sha256(str(paths.root()).encode()).hexdigest()[:16]
    return user_data_dir()/'dialogue_recovery'/scope/'last_valid.json'

def _strict_pool(value,allowed):
    values=[value] if isinstance(value,str) else value
    return (isinstance(values,list) and bool(values)
            and all(isinstance(v,str) and v.strip() and fields_in(v)<=set(allowed) for v in values))

def _valid_section(filename,data,canonical):
    # Legacy standalone partial fixtures remain supported. Canonical books must
    # supply all required event IDs and only valid pools/fields before caching.
    category=Path(filename).stem
    if not canonical:
        return
    if category in MESSAGE_FIELDS:
        expected=MESSAGE_FIELDS[category]
        if not isinstance(data,dict) or not expected.keys()<=data.keys():
            raise ValueError('Missing required message event')
        if category in ('table_interaction_labels','dealing_descriptions') and any(not isinstance(data[k],str) for k in expected):
            raise ValueError('Interface labels must be single strings')
        if any(not _strict_pool(data[k],v) for k,v in expected.items()):
            raise ValueError('Invalid message pool or fields')
    elif category=='player_actions':
        if not isinstance(data,list) or not all(isinstance(row,dict) for row in data):
            raise ValueError('Invalid action rows')
        if len(data)!=len(ACTIONS) or {row.get('key') for row in data}!=set(ACTIONS):
            raise ValueError('Missing or duplicate action ID')
        for row in data:
            if row.get('category')!=ACTIONS[row['key']] or not isinstance(row.get('label'),str) or not row['label'].strip() or not _strict_pool(row.get('words'),SOCIAL_FIELDS):
                raise ValueError('Invalid action label, category or pool')
    elif category=='npc_responses':
        if not isinstance(data,dict) or not set(RESPONSE_CATEGORIES)<=data.keys() or any(not _strict_pool(data[k],SOCIAL_FIELDS) for k in RESPONSE_CATEGORIES):
            raise ValueError('Invalid response categories/pools')
    elif category=='npc_conversations':
        if not isinstance(data,list): raise ValueError('Invalid conversation list')
        for row in data:
            if not isinstance(row,dict) or row.get('kind') not in CONVERSATION_KINDS or conversation_context_error(row) or not _strict_pool(row.get('line'),('source','target','player')):
                raise ValueError('Invalid conversation row')
            a,b=row.get('source','*'),row.get('target','*')
            if not all(isinstance(v,str) and v.strip() for v in (a,b)) or (a==b and a!='*') or row.get('relationship','*') not in ('*','friendly','neutral','hostile'):
                raise ValueError('Invalid conversation selectors')
    elif category=='reputation_dialogue':
        if not isinstance(data,dict) or any(not valid_context_key(k) or not _strict_pool(v,SOCIAL_FIELDS) for k,v in data.items()):
            raise ValueError('Invalid reputation dialogue')

def _disk_read(path):
    from solitaireplus.games.poker.wild_west_text_books import read_json
    data=read_json(path)
    return data if isinstance(data,dict) else {}

def _remember_valid(filename,content,token):
    if _GOOD.get(token)==content: return
    _GOOD[token]=deepcopy(content)
    if DIALOGUE_DIR!=_DEFAULT_DIR: return
    tmp=None
    try:
        path=_cache_path()
        try: data=_disk_read(path)
        except (OSError,ValueError,TypeError): data={}
        if data.get(filename)==content: return
        data[filename]=content
        path.parent.mkdir(parents=True,exist_ok=True)
        with tempfile.NamedTemporaryFile(mode='w',encoding='utf-8',dir=path.parent,delete=False) as stream:
            tmp=stream.name
            json.dump(data,stream,ensure_ascii=False,indent=2)
        os.replace(tmp,path)
    except (OSError,ValueError,TypeError) as exc:
        print(f'[Wild West dialogue] Could not update recovery cache: {exc}')
    finally:
        if tmp and os.path.exists(tmp):
            try: os.unlink(tmp)
            except OSError: pass

def _recover(filename,token,validate,canonical):
    candidates=[('last valid in memory',_GOOD.get(token))]
    if DIALOGUE_DIR==_DEFAULT_DIR:
        for label,path in (('last valid on disk',_cache_path()),('installation snapshot',_SEED)):
            try: candidates.append((label,_disk_read(path).get(filename)))
            except (OSError,ValueError,TypeError): pass
    for label,value in candidates:
        if value is None: continue
        try:
            _valid_section(filename,value,canonical)
            if validate and not validate(value): continue
            _STATUS[token]=label
            return deepcopy(value)
        except (ValueError,TypeError): pass
    return None


def load_dialogue(filename, fallback, validate=None):
    token=(str(DIALOGUE_DIR.resolve()),filename)
    canonical=DIALOGUE_DIR==_DEFAULT_DIR or any((DIALOGUE_DIR/book).exists() for book in ('wild_west_dialogue.json','wild_west_interface.json'))
    try:
        content=read_section(DIALOGUE_DIR,filename)
        if validate and not validate(content):
            raise ValueError('JSON structure does not match the expected dialogue schema')
        _valid_section(filename,content,canonical)
        _remember_valid(filename,content,token)
        _STATUS[token]='current'
        return content
    except (OSError, UnicodeError, ValueError, TypeError) as exc:
        prior=_STATUS.get(token)
        recovered=_recover(filename,token,validate,canonical)
        if recovered is None:
            _STATUS[token]='built-in fallback'
        if prior!=_STATUS[token]:
            print(f'[Wild West dialogue] {filename}: {exc}; using {_STATUS[token]}.')
        return recovered if recovered is not None else deepcopy(fallback)


def load_action_data(fallback):
    # Fixed gameplay keys/categories; invalid rows never wipe unrelated writing.
    data=load_dialogue('player_actions.json',fallback,lambda x:isinstance(x,list))
    rows={}
    for row in data:
        if not isinstance(row,dict):
            continue
        key=row.get('key')
        if not isinstance(key,str) or key in rows:
            continue
        rows[key]=row
    result=[]
    for base in fallback:
        row=rows.get(base['key'],{})
        merged=dict(base)
        if isinstance(row.get('label'),str) and row['label'].strip():
            merged['label']=row['label']
        if pool(row.get('words')):
            merged['words']=row['words']
        result.append(merged)
    return result


def load_response_data(fallback):
    data=load_dialogue('npc_responses.json',fallback,lambda x:isinstance(x,dict))
    result={}
    for k,base in fallback.items():
        rows=data.get(k)
        valid=pool(rows)
        result[k]=valid or base
    return result


def load_conversations(fallback):
    data=load_dialogue('npc_conversations.json',fallback,lambda x:isinstance(x,list))
    result=[]
    for row in data:
        if not isinstance(row,dict) or not pool(row.get('line')) or row.get('kind') not in CONVERSATION_KINDS or conversation_context_error(row):
            continue
        source,target=row.get('source','*'),row.get('target','*')
        relation=row.get('relationship','*' if source!='*' and target!='*' else default_relation(row['kind']))
        if not all(isinstance(v,str) and v.strip() for v in (source,target)) or (source==target and source!='*') or relation not in ('*','friendly','neutral','hostile'):
            continue
        result.append(dict(row,source=source,target=target,relationship=relation))
    return result


def default_relation(kind):
    return CONVERSATION_EFFECTS[kind][0] if kind in CONVERSATION_EFFECTS else {'accuse':'hostile','threaten':'hostile','calm':'neutral','praise':'friendly'}[kind]


def pool(value):
    if isinstance(value,str):
        value=[value]
    if not isinstance(value,(list,tuple)):
        return []
    return list(dict.fromkeys(v for v in value if isinstance(v,str) and v.strip()))


def authored_pool(value):
    variants=pool(value)
    return [line for line in variants if not is_placeholder(line)] or variants


def dialogue_message(category, key, fallback, *, rotation=None, preview=False, **kwargs):
    content = load_dialogue(category+'.json',{},lambda x:isinstance(x,dict))
    values=authored_pool(content.get(key)) or authored_pool(fallback)
    rendered=[format_line(line,**kwargs) for line in values]
    if preview:
        return rendered[0] if rendered else ''
    return (rotation or MESSAGE_ROTATION).select(category,key,rendered) or ''


class DialogueRotation:
    """Cycle every authored variant per NPC and event, without random starvation."""
    def __init__(self):
        self.counts={}
        self.last={}

    def select(self, identity, key, variants, start=0):
        variants=authored_pool(variants)
        if not variants:
            return None
        token=(identity,key)
        count=self.counts.get(token,0)
        index=(start+count)%len(variants)
        if len(variants)>1 and variants[index]==self.last.get(token):
            count+=1
            index=(start+count)%len(variants)
        self.counts[token]=count+1
        self.last[token]=variants[index]
        return variants[index]


MESSAGE_ROTATION=DialogueRotation()

def reset_message_rotation():
    MESSAGE_ROTATION.counts.clear()
    MESSAGE_ROTATION.last.clear()


def player_line(controller, action, **fields):
    rendered=[format_line(line,**fields) for line in authored_pool(action.words)]
    return controller.dialogue_rotation.select(controller.player_id,'player:'+action.key,rendered) or ''
