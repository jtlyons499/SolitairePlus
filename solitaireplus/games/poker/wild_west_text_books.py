"""Unified authoring files; legacy sections remain readable as fallback."""
import json
from pathlib import Path
from functools import lru_cache
from copy import deepcopy

SPEECH = 'wild_west_dialogue.json'
INTERFACE = 'wild_west_interface.json'
UI_KEYS = {'dealing_descriptions': None, 'table_interaction_labels': None, 'status_notices': None, 'blunders': None, 'confrontations': None, 'notifications': None, 'saloon_events': ('warning_75', 'warning_100')}

@lru_cache(maxsize=16)
def _read(path, mtime, size):
    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError(f'Duplicate JSON key: {key}')
            result[key] = value
        return result
    return json.loads(path.read_text(encoding='utf-8-sig'), object_pairs_hook=unique)

def read_json(path):
    stat = path.stat()
    return deepcopy(_read(path, stat.st_mtime_ns, stat.st_size))

def read_section(folder, filename):
    """Read consolidated section; absent sections use original files."""
    category = Path(filename).stem
    def section(book):
        path = folder / book
        if not path.exists():
            return None
        try:
            data = read_json(path)
        except (OSError,ValueError,UnicodeError) as exc:
            raise ValueError(f'{book}: {exc}') from exc
        if not isinstance(data, dict):
            raise ValueError(f'{book}: expected object')
        if category not in data:
            return None
        value = data[category]
        if not isinstance(value, dict) or 'entries' not in value:
            raise ValueError(f'{book}.{category}: expected entries')
        entries = value['entries']
        if data.get('_schema') != 2:
            return entries
        def extract(row):
            if not isinstance(row, dict) or 'dialogue' not in row:
                raise ValueError(f'{book}.{category}: expected dialogue record')
            return row['dialogue']
        if category in ('player_actions','npc_conversations') and book == SPEECH:
            if not isinstance(entries, list):
                raise ValueError(f'{book}.{category}: expected list')
            key = 'words' if category == 'player_actions' else 'line'
            ids = ('key','category') if category == 'player_actions' else ('kind',)
            result = []
            for row in entries:
                line = extract(row)
                if any(k not in row for k in ids):
                    raise ValueError(f'{book}.{category}: missing gameplay identifier')
                result.append({**{k:row[k] for k in ids}, **({k:row[k] for k in ('source','target','relationship','phase','source_mood','target_mood','relationship_min','relationship_max') if k in row} if category=='npc_conversations' else {}), key:line})
            return result
        if not isinstance(entries, dict):
            raise ValueError(f'{book}.{category}: expected object')
        return {k:extract(row) for k,row in entries.items()}
    if category == 'player_actions':
        speech = section(SPEECH)
        labels = section(INTERFACE)
        if speech is None:
            speech = read_json(folder / filename)
        if labels is not None:
            if not isinstance(labels, dict) or not isinstance(speech, list):
                raise ValueError('Invalid player action labels or speech')
            for row in speech:
                if isinstance(row, dict) and isinstance(row.get('key'), str) and row['key'] in labels:
                    row['label'] = labels[row['key']]
        return speech
    if category in UI_KEYS and UI_KEYS[category] is None:
        value = section(INTERFACE)
    elif category in UI_KEYS:
        speech, interface = section(SPEECH), section(INTERFACE)
        if speech is None and interface is None:
            value = None
        else:
            legacy = read_json(folder / filename) if speech is None or interface is None else {}
            if speech is None:
                speech = {k:v for k,v in legacy.items() if k not in UI_KEYS[category]}
            if interface is None:
                interface = {k:v for k,v in legacy.items() if k in UI_KEYS[category]}
            if not isinstance(speech, dict) or not isinstance(interface, dict):
                raise ValueError(f'{category}: expected objects')
            if speech.keys() & interface.keys():
                raise ValueError(f'{category}: duplicate speech/interface event')
            value = {**speech, **interface}
    else:
        value = section(SPEECH)
    return read_json(folder / filename) if value is None else value
