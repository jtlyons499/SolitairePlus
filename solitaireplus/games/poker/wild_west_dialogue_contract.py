"""Wild West dialogue contract v1: append-only event IDs and named fields.

Existing JSON filenames, keys, and formats are preserved. New event IDs may
be added; existing IDs must remain supported or be mapped to a compatibility
alias. This module contains no creative dialogue.
"""
from string import Formatter

VERSION = 1
ACTIONS = {
    'tip_hat':'polite','joke':'friendly','nice_hand':'polite','whiskey':'friendly',
    'stare':'threat','revolver':'threat','bored':'pressure','big_hand':'bluff',
    'draw_revolver':'gunfight',
}
RESPONSE_CATEGORIES = ('polite','friendly','threat','pressure','bluff')
DISCUSS = ('rumor','defend','reconcile','praise','mock','question','take_side')
DIRECT = ('apologize','truce')
DRAMA = ('bond','alliance','friction','argument','warning','standoff','mediated','stand_down','gunfight','defended')
MOODS = ('calm','warm','confident','frustrated','resentful','intimidated')
RELATIONS = ('neutral','friendly','hostile')
# Additional kinds use modest, explicit relationship/tension deltas.
# Old kinds retain the original personality-dependent behavior in SaloonSocial.
CONVERSATION_EFFECTS = {
    'greet': ('neutral', 1, 1, 0),
    'joke': ('friendly', 2, 2, -1),
    'tease': ('friendly', 1, 0, 0),
    'apologize': ('hostile', 2, 3, -2),
    'reconcile': ('hostile', 4, 4, -2),
    'reassure': ('neutral', 3, 2, -1),
    'warn': ('neutral', -1, -1, 1),
    'insult': ('hostile', -4, -4, 2),
    'taunt': ('hostile', -3, -4, 2),
    'support': ('friendly', 4, 3, -1),
}
CONVERSATION_KINDS = ('accuse','calm','threaten','praise',*CONVERSATION_EFFECTS)
CONVERSATION_CONTEXT = ('phase','source_mood','target_mood','relationship_min','relationship_max')

def conversation_context_error(row):
    if row.get('phase','*') not in ('*','opening','later'):
        return 'phase must be *, opening or later'
    for key in ('source_mood','target_mood'):
        if row.get(key,'*') not in ('*',*MOODS):
            return f'{key} must be * or a registered mood'
    lo,hi=row.get('relationship_min',0),row.get('relationship_max',100)
    if type(lo) is not int or type(hi) is not int or not 0<=lo<=hi<=100:
        return 'relationship_min/max must be integers 0–100 with min <= max'
    return None
CONTEXT_ACTIONS = (*tuple(k for k in ACTIONS if k!='draw_revolver'),
                   'refuse_whiskey','refuse_talk','demand_apology','challenge_accusation',
                   'apologize_reply','truce_reply','truce_declined',
                   *(k+'_reply' for k in DISCUSS),'mock_backfire','question_backfire')
SOCIAL_FIELDS = ('name','target','listener','subject','player')
SONG_IDS = ('drunken', 'robin_hood', 'beethoven', 'baby_shark', 'battle_hymn', 'old_macdonald')
SOCIAL_TYPES = ('chatty','neutral','quiet')
TABLE_ACTIONS = ('buy_round', 'joke', 'whistle', 'drum', 'ask_smoke', 'smoke', 'philosophy', 'frontier_tale')
TABLE_REPLY_FIELDS = {'joke_hostile': ('name', 'player'), 'ask_smoke_dislike': ('name', 'player'), 'ask_smoke_accept': ('name', 'player'), 'ask_smoke_hostile_dislike': ('name', 'player'), 'ask_smoke_hostile_accept': ('name', 'player'), 'smoke_accept': ('name', 'player'), 'smoke_upset': ('name', 'player'), 'philosophy_player': ('name', 'player'), 'philosophy_chatty': ('name', 'player'), 'philosophy_neutral': ('name', 'player'), 'philosophy_quiet': ('name', 'player'), 'philosophy_hostile': ('name', 'player'), 'frontier_tale_player': ('name', 'player'), 'frontier_tale_chatty': ('name', 'player'), 'frontier_tale_neutral': ('name', 'player'), 'frontier_tale_quiet': ('name', 'player'), 'frontier_tale_hostile': ('name', 'player'), 'buy_round_player': ('name', 'player'), 'whistle_player': ('song', 'name', 'player'), 'drum_player': ('name', 'player'), 'ask_smoke_player': ('name', 'player'), 'smoke_player': ('name', 'player'), 'drum_neutral': ('name', 'player'), 'drum_hostile': ('name', 'player'), 'whistle_favorite': ('song', 'name', 'player'), 'whistle_enjoys': ('song', 'name', 'player'), 'whistle_likes': ('song', 'name', 'player'), 'whistle_indifferent': ('song', 'name', 'player'), 'whistle_dislikes': ('song', 'name', 'player'), 'whistle_least_favorite': ('song', 'name', 'player'), 'whistle_hostile': ('song', 'name', 'player')}
TABLE_LABELS = {'buy_round': 'Buy a round', 'joke': 'Crack a joke', 'whistle': 'Whistle a tune', 'drum': 'Drum on the table', 'ask_smoke': 'Can I smoke?', 'smoke': 'Smoke a cigarette', 'philosophy': 'Lecture about philosophy', 'frontier_tale': 'Recount a tale from the frontier', 'song_drunken': 'Drunken Sailor', 'song_robin_hood': 'Robin Hood Theme (1973)', 'song_beethoven': 'Beethoven’s 9th', 'song_baby_shark': 'Baby Shark', 'song_battle_hymn': 'Battle Hymn of the Republic', 'song_old_macdonald': 'Old MacDonald', 'table_tab': 'Table', 'song_back': 'Back', 'choose_song': 'Choose a tune', 'table_prompt': 'Address everyone seated at the table.'}
INTOXICATION_FIELDS={k:('name','player') for k in ('declined','mild','moderate','heavy','extreme')}
DEALING_DESCRIPTION_FIELDS={k:() for k in ('realistic','hybrid','automatic')}
MESSAGE_FIELDS = {
    'intoxication': INTOXICATION_FIELDS,
    'dealing_descriptions': DEALING_DESCRIPTION_FIELDS,
    'table_interactions': TABLE_REPLY_FIELDS,
    'table_interaction_labels': {k:() for k in TABLE_LABELS},
    'status_notices': {'eliminated': (), 'hand_settled': (), 'departure_log': ('name',), 'departure_status': ('name',), 'empty_revolver_talk': (), 'empty_revolver_draw': (), 'backed_down': ('name',), 'gunfight_survived': (), 'wait_turn': (), 'moves_used': (), 'reload_done': (), 'outlaw_absent': (), 'comment_backfired': (), 'declaration_required': (), 'initial_status': (), 'death_title': (), 'victory_title': (), 'death_detail': (), 'victory_detail': ()},
    'blunders': {k:() for k in ('fold_4','fold_6','fold_8','blunder_check','blunder_call','blunder_wager')},
    'confrontations': {
        'player_draw':('name',),'npc_draw':('name',),'unprovoked_warning':('name','count','rounds'),
        'recovery':(),'gunfight_hit':('name',),'gunfight_loss':(),'gunfight_win':(),
        'gunfight_killed':('name',),'reload':(),'full_ammo':(),
    },
    'notifications': {'last_outlaw':(),'run_over':(),'shots_remaining':('rounds',),'table_warn':()},
    'dealing': {k:('name','player') for k in ('wrong_destination','skipped_burn','exposed_card',
        'caught_peek','caught_burn_swap','caught_stack','npc_error','defended','correct','redeal','deny','accuse','threaten','ignore')},
    'npc_dynamics': {k:('source','target','helper','player') for k in DRAMA},
    'challenge_dialogue': {k:('name','player') for k in ('warning','calmed','rejected')},
    'saloon_events': {'declaration':('rank',),'declaration_correct':('rank',),
        'declaration_wrong':('rank',),'blunder_reaction':('disposition',),
        'warning_75':(),'warning_100':(),'departure':('name','player')},
    'social_expansion': {**{k:SOCIAL_FIELDS for k in ('rumor','rumor_reply','defend','defend_reply','reconcile','reconcile_reply')},
                         **{k:('source','target','player') for k in ('ambient_accuse','ambient_calm')}},
    'social_polish': {k:SOCIAL_FIELDS for k in ('apologize','apologize_reply','truce','truce_reply','truce_declined',
        'praise','praise_reply','mock','mock_reply','question','question_reply','take_side','take_side_reply','mock_backfire','question_backfire')},
}
ROSTER_RESPONSE_KEYS = (*RESPONSE_CATEGORIES,*CONTEXT_ACTIONS,*(f'drama_{k}' for k in DRAMA),
                        *(f'challenge_{k}' for k in ('warning','calmed','rejected')))


def fields_in(line):
    """Only named substitutions, no indexing, attributes or format evaluation."""
    fields=set()
    for _,field,spec,conversion in Formatter().parse(line):
        if field is None:
            continue
        if not field.isidentifier() or spec or conversion:
            raise ValueError('Use plain named fields, e.g. {name}; double literal braces.')
        fields.add(field)
    return fields


def format_line(line, **values):
    # Do not discard authored text due to a typo. The checker reports the error.
    try:
        if fields_in(line) <= values.keys():
            return line.format(**values)
    except (ValueError,TypeError,KeyError,IndexError):
        pass
    return line


def is_placeholder(line):
    return isinstance(line,str) and 'PLACEHOLDER' in line and line.strip().startswith('[')


def valid_context_key(key):
    parts=key.split('|') if isinstance(key,str) else []
    if len(parts)!=5 or not parts[0]:
        return False
    return all(part=='*' or part in allowed for part,allowed in zip(parts[1:],
        (CONTEXT_ACTIONS,MOODS,RELATIONS,RELATIONS)))
