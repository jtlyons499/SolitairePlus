"""Read-only Wild West dialogue checker. Run directly from the project root."""
import argparse
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from solitaireplus.games.poker.wild_west_dialogue_contract import (
    SONG_IDS, SOCIAL_TYPES, ACTIONS, RESPONSE_CATEGORIES, MESSAGE_FIELDS, SOCIAL_FIELDS, CONVERSATION_KINDS,
    CONTEXT_ACTIONS, ROSTER_RESPONSE_KEYS, VERSION, valid_context_key, fields_in, is_placeholder, conversation_context_error,
)


from solitaireplus.games.poker.wild_west_text_books import read_section, read_json, UI_KEYS, SPEECH, INTERFACE

def unique_pairs(pairs):
    result={}
    for k,v in pairs:
        if k in result:
            raise ValueError(f'Duplicate JSON key: {k}')
        result[k]=v
    return result


def audit(root):
    folder=root/'solitaireplus/games/poker/wild_west_dialogue'
    errors=[]; warnings=[]; placeholders=[]
    canonical=any((folder/book).exists() for book in ('wild_west_dialogue.json','wild_west_interface.json'))
    required=errors if canonical else warnings
    invalid_books=set()
    # Parse each physical canonical book once. Logical legacy aliases can
    # depend on one or both books; don't echo the same syntax error for all.
    for book in (SPEECH,INTERFACE):
        physical=folder/book
        if not physical.exists(): continue
        try:
            if not isinstance(read_json(physical),dict):
                raise ValueError('Expected an object')
        except (OSError,ValueError,UnicodeError) as exc:
            invalid_books.add(book)
            errors.append(f'{book}: {exc}')
    def read(path,kind):
        if path.parent==folder:
            category=path.stem
            depends=({SPEECH,INTERFACE} if category=='player_actions' or category in UI_KEYS and UI_KEYS[category] is not None
                     else {INTERFACE} if category in UI_KEYS else {SPEECH})
            if depends & invalid_books: return None
        try:
            data=read_section(folder,path.name) if path.parent==folder else json.loads(path.read_text(encoding='utf-8-sig'),object_pairs_hook=unique_pairs)
            if not isinstance(data,kind):
                raise ValueError(f'Expected {kind.__name__}')
            return data
        except (OSError,ValueError,UnicodeError) as exc:
            errors.append(f'{path.name}: {exc}')
            return None
    def line(value,label,allowed):
        if not isinstance(value,str) or not value.strip():
            errors.append(f'{label}: expected a nonempty string')
            return
        if is_placeholder(value):
            placeholders.append(label)
        try:
            unknown=fields_in(value)-set(allowed)
            if unknown:
                errors.append(f'{label}: unsupported fields {", ".join(sorted(unknown))}')
        except ValueError as exc:
            errors.append(f'{label}: {exc}')
    def variants(value,label,allowed):
        if isinstance(value,str):
            line(value,label,allowed)
            return
        if not isinstance(value,list) or not value:
            errors.append(f'{label}: expected a nonempty list of strings')
        else:
            for i,text in enumerate(value):
                line(text,f'{label}[{i}]',allowed)
    roster_path=root/'data/wild_west_npcs.json'
    roster=read(roster_path,dict)
    ids=set()
    if roster is not None:
        rows=roster.get('npcs')
        if not isinstance(rows,list):
            errors.append('wild_west_npcs.json: expected npcs list')
        else:
            ids={r.get('id') for r in rows if isinstance(r,dict) and isinstance(r.get('id'),str)}
            for r in rows:
                if not isinstance(r,dict):
                    errors.append('wild_west_npcs.json: invalid NPC record')
                    continue
                identity=r.get('id')
                if 'short_name' in r and (not isinstance(r['short_name'],str) or not r['short_name'].strip()):
                    errors.append(f'roster {identity}: invalid short_name')
                if r.get('social_type','neutral') not in SOCIAL_TYPES:
                    errors.append(f'roster {identity}: invalid social_type')
                if type(r.get('dislikes_smoking',False)) is not bool:
                    errors.append(f'roster {identity}: dislikes_smoking must be boolean')
                songs=r.get('song_preference',list(SONG_IDS))
                if not isinstance(songs,list) or len(songs)!=len(SONG_IDS) or not all(isinstance(s,str) for s in songs) or set(songs)!=set(SONG_IDS):
                    errors.append(f'roster {identity}: song_preference must rank all six song IDs exactly once')
                if 'age' in r and (type(r['age']) is not int or r['age']<18):
                    errors.append(f'roster {identity}: age must be an integer >=18')
                relationships=r.get('relationships',{})
                if not isinstance(relationships,dict):
                    errors.append(f'roster {identity}: relationships must be an object')
                else:
                    for target,score in relationships.items():
                        if target not in ids or target==identity or type(score) is not int or not 0<=score<=100:
                            errors.append(f'roster {identity}.{target}: invalid relationship target or score')
                responses=r.get('responses',{})
                if not isinstance(responses,dict):
                    errors.append(f'roster {r.get("id")}: responses must be an object')
                    continue
                for k,v in responses.items():
                    label=f'roster {r.get("id")}.{k}'
                    if k not in ROSTER_RESPONSE_KEYS:
                        warnings.append(f'{label}: no registered event')
                    allowed=('source','target','helper','player') if k.startswith('drama_') else ('name','player') if k.startswith('challenge_') else SOCIAL_FIELDS
                    variants(v,label,allowed)
    for category,expected in MESSAGE_FIELDS.items():
        data=read(folder/(category+'.json'),dict)
        if data is None:
            continue
        for k,fields in expected.items():
            if k not in data:
                required.append(f'{category}.{k}: missing; recovery/fallback will be used')
            else:
                if category in ('table_interaction_labels','dealing_descriptions'):
                    line(data[k],f'{category}.{k}',fields)
                else:
                    variants(data[k],f'{category}.{k}',fields)
        for k in data.keys()-expected.keys():
            warnings.append(f'{category}.{k}: no registered event')
    data=read(folder/'player_actions.json',list)
    if data is not None:
        seen=set()
        for i,row in enumerate(data):
            label=f'player_actions[{i}]'
            if not isinstance(row,dict) or not isinstance(row.get('key'),str):
                errors.append(f'{label}: invalid row')
                continue
            k=row['key']
            if k in seen:
                errors.append(f'{label}: duplicate action {k}')
            seen.add(k)
            if k not in ACTIONS:
                warnings.append(f'{label}: unknown action {k}')
            elif row.get('category')!=ACTIONS[k]:
                errors.append(f'{label}: category is fixed at {ACTIONS[k]}')
            line(row.get('label'),label+'.label',())
            variants(row.get('words'),label+'.words',SOCIAL_FIELDS)
        for k in ACTIONS.keys()-seen:
            required.append(f'player_actions.{k}: missing; recovery/fallback will be used')
    data=read(folder/'npc_responses.json',dict)
    if data is not None:
        for k in RESPONSE_CATEGORIES:
            if k not in data:
                required.append(f'npc_responses.{k}: missing; recovery/fallback will be used')
            else:
                variants(data[k],f'npc_responses.{k}',SOCIAL_FIELDS)
        for k in data.keys()-set(RESPONSE_CATEGORIES):
            warnings.append(f'npc_responses.{k}: no registered category; use per-NPC responses for action-specific lines')
    data=read(folder/'npc_conversations.json',list)
    if data is not None:
        for i,row in enumerate(data):
            label=f'npc_conversations[{i}]'
            if not isinstance(row,dict):
                errors.append(f'{label}: invalid row')
                continue
            a,b=row.get('source','*'),row.get('target','*')
            if not isinstance(a,str) or not isinstance(b,str) or (a==b and a!='*') or (a!='*' and a not in ids) or (b!='*' and b not in ids):
                errors.append(f'{label}: source/target must be distinct existing NPC IDs or *')
            if row.get('relationship','*') not in ('*','friendly','neutral','hostile'):
                errors.append(f'{label}: unsupported relationship filter')
            if row.get('kind') not in CONVERSATION_KINDS:
                errors.append(f'{label}: unsupported conversation kind')
            context_error=conversation_context_error(row)
            if context_error: errors.append(f'{label}: {context_error}')
            variants(row.get('line'),label+'.line',('source','target','player'))
    data=read(folder/'reputation_dialogue.json',dict)
    if data is not None:
        for k,v in data.items():
            label=f'reputation_dialogue.{k}'
            if not valid_context_key(k):
                errors.append(f'{label}: invalid NPC|event|mood|relationship|subject relationship rule')
            elif k.split('|')[0]!='*' and k.split('|')[0] not in ids:
                warnings.append(f'{label}: NPC ID not in roster')
            variants(v,label,SOCIAL_FIELDS)
    return errors,warnings,placeholders


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root',type=Path,default=ROOT)
    parser.add_argument('--report',action='store_true',help='List stable dialogue event IDs and supported fields')
    parser.add_argument('--strict',action='store_true',help='Exit nonzero on warnings or unfinished placeholders as well')
    args=parser.parse_args()
    if args.report:
        print(f'Dialogue contract v{VERSION}')
        for category,rows in MESSAGE_FIELDS.items():
            source=INTERFACE if category in UI_KEYS and UI_KEYS[category] is None else f'{SPEECH} + {INTERFACE}' if category in UI_KEYS else SPEECH
            print(f'\n{category}  ({source})')
            for key,fields in rows.items():
                print('  '+key+'   '+', '.join('{'+x+'}' for x in fields))
        print('\nPlayer actions:',', '.join(ACTIONS))
        print('Response categories:',', '.join(RESPONSE_CATEGORIES))
        print('Contextual events:',', '.join(CONTEXT_ACTIONS))
        print('Per-NPC response keys:',', '.join(ROSTER_RESPONSE_KEYS))
    errors,warnings,placeholders=audit(args.root)
    for title,rows in (('ERROR',errors),('WARNING',warnings),('PLACEHOLDER',placeholders)):
        for row in rows:
            print(f'{title}: {row}')
    qualifier=' (incomplete: resolve errors before counting all placeholders)' if errors else ''
    print(f'\n{len(errors)} errors | {len(warnings)} warnings | {len(placeholders)} detected placeholders{qualifier}')
    return int(bool(errors or (args.strict and (warnings or placeholders))))


if __name__=='__main__':
    raise SystemExit(main())
