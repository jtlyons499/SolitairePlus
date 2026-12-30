"""Editable Wild West dialogue JSON loader with safe, validated fallbacks.

The JSON files are user-owned after the first installation. Load once per run;
malformed entries produce a diagnostic and revert to source-code defaults.
"""
from __future__ import annotations
import json
from pathlib import Path

DIALOGUE_DIR = Path(__file__).with_name('wild_west_dialogue')


def load_dialogue(filename, fallback, validate=None):
    path = DIALOGUE_DIR / filename
    try:
        content = json.loads(path.read_text(encoding='utf-8'))
        if validate and not validate(content):
            raise ValueError('JSON structure does not match the expected dialogue schema')
        return content
    except (OSError, UnicodeError, ValueError, TypeError) as exc:
        print(f'[Wild West dialogue] {filename}: {exc}; using built-in fallback.')
        return fallback


def load_action_data(fallback):
    def valid(data):
        return (isinstance(data,list) and len(data)>=len(fallback)
                and all(isinstance(row,dict)
                        and all(isinstance(row.get(k),str) and row[k] for k in ('key','label','words','category'))
                        for row in data)
                and len(set(row['key'] for row in data)) == len(data)
                and set(row['key'] for row in fallback).issubset(set(row['key'] for row in data)))
    return load_dialogue('player_actions.json',fallback,valid)


def load_response_data(fallback):
    def valid(data):
        return (isinstance(data,dict) and all(k in data and isinstance(data[k],list)
                and len(data[k])>=len(v) and all(isinstance(x,str) for x in data[k])
                for k,v in fallback.items()))
    return load_dialogue('npc_responses.json',fallback,valid)


def load_conversations(fallback):
    required = ('source','target','line','kind')
    def valid(data):
        return (isinstance(data,list) and bool(data) and all(isinstance(row,dict)
                and all(isinstance(row.get(k),str) for k in required) for row in data))
    return load_dialogue('npc_conversations.json',fallback,valid)


def dialogue_message(category, key, fallback, **kwargs):
    content = load_dialogue(category+'.json',{},lambda x:isinstance(x,dict))
    line = content.get(key, fallback)
    if not isinstance(line,str):
        line = fallback
    try:
        return line.format(**kwargs)
    except (KeyError, ValueError, IndexError):
        return fallback.format(**kwargs)
