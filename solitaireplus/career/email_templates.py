"""Editable email copy, isolated from delivery and settlement logic."""
import json
from copy import deepcopy
from hashlib import sha256
from string import Formatter
from solitaireplus.app import paths

DEFAULTS = {'templates': {'welcome': [{'sender': 'S+Mail', 'subject': 'Welcome to your inbox', 'body': 'Career messages and unlock notices will appear here. New messages are marked unread until opened.'}], 'prestige': [{'sender': 'S+Mail', 'subject': 'Prestige 1 unlocks', 'body': "Congratulations on entering Prestige!\n\nCosmetics: Fresh Start background, Next Life felt, The Prestige title.\n\nNew job listings: Influencer, Fashion Model, Socialite, Dictator, Shadow Elite.\n\nNew residence listings: City Highrise, Dutton Ranch, Palais de Versailles, Domus Aurea, Moonbase.\n\nOpen Prestige listings in Jimbo's Job Finder or RealEstate.apt. Prices and rating requirements still apply."}], 'match_rival': [{'sender': '{npc}', 'subject': "This isn't over", 'body': "Enjoy that {game} result while you can. I haven't forgotten our matches. Next time will be different.\n\nOur record (your results): {wins} wins, {losses} losses, {draws} draws."}], 'match_win': [{'sender': '{npc}', 'subject': 'Well played', 'body': "You got the better of me in {game}. Good game. I'll be looking for a rematch.\n\nOur record (your results): {wins} wins, {losses} losses, {draws} draws."}], 'match_loss_hostile': [{'sender': '{npc}', 'subject': 'Until next time', 'body': 'That {game} match went my way. Still think you are better than me?\n\nOur record (your results): {wins} wins, {losses} losses, {draws} draws.'}], 'match_loss': [{'sender': '{npc}', 'subject': 'Until next time', 'body': 'That {game} match went my way. I hope you are ready for the next one.\n\nOur record (your results): {wins} wins, {losses} losses, {draws} draws.'}], 'match_draw': [{'sender': '{npc}', 'subject': 'Close contest', 'body': "We finished level in {game}. We'll have to settle this another time.\n\nOur record (your results): {wins} wins, {losses} losses, {draws} draws."}], 'match_forfeit': [{'sender': '{npc}', 'subject': 'Another time', 'body': "We didn't finish our {game} match. Maybe we can play a full game next time.\n\nOur record (your results): {wins} wins, {losses} losses, {draws} draws."}], 'notice_playoff': [{'sender': 'Card Courrier', 'subject': 'Playoff update', 'body': '{news_body}'}], 'notice_ratings': [{'sender': 'Card Courrier', 'subject': 'Rating milestone', 'body': '{news_body}'}], 'notice_fans': [{'sender': 'S+Mail', 'subject': 'Your fanbase is growing', 'body': '{news_body}'}], 'notice_job': [{'sender': "Jimbo's Job Finder", 'subject': 'Congratulations on your new job', 'body': '{news_body}'}], 'notice_residence': [{'sender': 'RealEstate.apt', 'subject': 'Congratulations on your new home', 'body': '{news_body}'}], 'notice_competition': [{'sender': 'Card Courrier', 'subject': 'Competition update', 'body': '{news_body}'}], 'leaderboard': [{'sender': 'Card Courrier', 'subject': 'Monthly Top 10 | {date}', 'body': 'Global standings entering {month} {year}.\nRank movement and rating change since the previous recorded standings.\n\n{standings}{partial}'}], 'finance': [{'sender': 'Ace Bank', 'subject': 'Monthly statement | {period}', 'body': 'Statement for {month}\nOpening balance: ${opening:,}\nClosing balance: ${closing:,}\nNet change: {net:+,}\n\nNet cash movement by origin:\n{movements}{partial}\n\nAmounts are net balance movements, including stakes and cash-outs; not gross income.'}], 'monthly_friendly': [{'sender': '{npc}', 'subject': 'Checking in', 'body': "I've been watching the rankings. Looking forward to meeting you at the table again."}], 'monthly_hostile': [{'sender': '{npc}', 'subject': 'Checking in', 'body': "I saw your rating. Don't get too comfortable up there."}], 'spam_1': [{'sender': 'Ace Dental', 'subject': 'Your annual checkup', 'body': 'Our dentists recommend ignoring this whole toothbrush fad. This is a friendly reminder, not a bill.'}], 'spam_2': [{'sender': 'Two Pair Packages', 'subject': 'Package delivery attempted', 'body': 'We tried to deliver a package of Cryptid Cards but you clearly had somewhere else better to be. A fee is on its way.'}], 'spam_3': [{'sender': 'Einstein Electric Co.', 'subject': 'Monthly service notice', 'body': 'Your residence remains connected to the grid, be thankful.'}], 'spam_4': [{'sender': 'Deck of Life', 'subject': 'Exclusive PROFIT opportunity', 'body': 'Please contact us for your first free starter pack of cards to sell. Grow that downline!.'}], 'duel_invite': [{'sender': '{npc}', 'subject': 'A private {game} challenge', 'body': "Let's settle this at the table. {game}, unrated. Stake: ${wager:,} each. Win and receive ${payout:,} including your stake; lose or abandon and forfeit your stake. The match starts immediately on acceptance. Invitation expires at the start of the second following career month."}], 'duel_invite_poker': [{'sender': '{npc}', 'subject': 'A private {game} challenge', 'body': "Let's settle this at the table. {game}, unrated. Stake: ${wager:,} each. Win and receive ${payout:,} including your stake; lose or abandon and forfeit your stake. The match starts immediately on acceptance. Invitation expires at the start of the second following career month. Heads-up poker: equal private chip stacks, play until one player busts. Leaving early forfeits the stake; table chips cannot be cashed out."}], 'duel_result_won': [{'sender': 'S+Mail', 'subject': 'Duel result', 'body': 'You won the unrated {game} match against {npc}. Net cash: {net:+,} dollars.'}], 'duel_result_lost': [{'sender': 'S+Mail', 'subject': 'Duel result', 'body': 'You lost the unrated {game} match against {npc}. Net cash: {net:+,} dollars.'}], 'duel_result_forfeit': [{'sender': 'S+Mail', 'subject': 'Duel result', 'body': 'You forfeited the unrated {game} match against {npc}. Net cash: {net:+,} dollars.'}]}, 'replies': {'friendly': 'Nice game!', 'neutral': 'See you around', 'taunt': 'Bring it on!'}}

# Fallbacks for the additional editable correspondence.
DEFAULTS["templates"].update({'reply_followup_friendly': [{'sender': '{npc}', 'subject': 'Re: Good to hear from you', 'body': 'I appreciate that. See you around the tables!'}, {'sender': '{npc}', 'subject': 'Re: Checking in', 'body': 'Thanks for the reply. Good luck with the rest of your month.'}], 'reply_followup_neutral': [{'sender': '{npc}', 'subject': 'Re: Checking in', 'body': "Fair enough. I'll see you around."}, {'sender': '{npc}', 'subject': 'Re: Your message', 'body': 'Understood. Until next time.'}], 'reply_followup_taunt': [{'sender': '{npc}', 'subject': 'Re: Your message', 'body': "I'll remember that the next time we meet at the table."}, {'sender': '{npc}', 'subject': 'Re: Checking in', 'body': "Very funny. We'll see who gets the last laugh."}], 'spam_5': [{'sender': 'AceRank Consultants', 'subject': 'Get rated overnight', 'body': 'For just three easy payments, we promise to explain why your rating is not higher. Rating increases not included.'}], 'spam_6': [{'sender': 'The Cardboard Times', 'subject': 'Urgent felt recall', 'body': 'An alarming number of tables have been found with four corners. Please remain calm.'}], 'spam_7': [{'sender': 'International Deck Registry', 'subject': 'Your cards need a passport', 'body': 'Our records indicate that your deck may have crossed a border without authorization. Kindly ignore this notice.'}]})

DEFAULTS["templates"].update({'reputation_camera_shy': [{'sender': '[PLACEHOLDER: reputation_camera_shy sender]', 'subject': '[PLACEHOLDER: reputation_camera_shy subject]', 'body': '[PLACEHOLDER: reputation_camera_shy body] {appeal}'}], 'reputation_reserved': [{'sender': '[PLACEHOLDER: reputation_reserved sender]', 'subject': '[PLACEHOLDER: reputation_reserved subject]', 'body': '[PLACEHOLDER: reputation_reserved body] {appeal}'}], 'reputation_steady': [{'sender': '[PLACEHOLDER: reputation_steady sender]', 'subject': '[PLACEHOLDER: reputation_steady subject]', 'body': '[PLACEHOLDER: reputation_steady body] {appeal}'}], 'reputation_charming': [{'sender': '[PLACEHOLDER: reputation_charming sender]', 'subject': '[PLACEHOLDER: reputation_charming subject]', 'body': '[PLACEHOLDER: reputation_charming body] {appeal}'}], 'reputation_magnetic': [{'sender': '[PLACEHOLDER: reputation_magnetic sender]', 'subject': '[PLACEHOLDER: reputation_magnetic subject]', 'body': '[PLACEHOLDER: reputation_magnetic body] {appeal}'}], 'reputation_sponsor': [{'sender': '[PLACEHOLDER: reputation_sponsor sender]', 'subject': '[PLACEHOLDER: reputation_sponsor subject]', 'body': '[PLACEHOLDER: reputation_sponsor body] {appeal} ${bonus:,}'}]})

from types import SimpleNamespace as _StateHolder
_ui_state = _StateHolder()
_ui_state._catalog_cache = None


def _catalog():
    try:
        path = paths.data('email_templates.json')
        stat = path.stat()
        key = (path, stat.st_mtime_ns, stat.st_ctime_ns, stat.st_size, stat.st_ino)
        if _ui_state._catalog_cache is not None and _ui_state._catalog_cache[0] == key:
            return _ui_state._catalog_cache[1]
        value = json.loads(path.read_text(encoding='utf-8-sig'))
        value = value if isinstance(value, dict) else {}
        _ui_state._catalog_cache = (key, value)
        return value
    except (OSError, ValueError):
        _ui_state._catalog_cache = None
        return {}


def load():
    # Public callers retain an independent mutable copy.
    return deepcopy(_catalog())

def fields(text):
    return {name for _,name,_,_ in Formatter().parse(text) if name is not None}

REPLY_KEYS = ('friendly', 'neutral', 'taunt')
MONTHLY_REPLIES = {
    'monthly_friendly': {'friendly': 'Great to hear from you!', 'neutral': 'Thanks for checking in.', 'taunt': 'Not interested.'},
    'monthly_hostile': {'friendly': 'Good luck out there!', 'neutral': "We'll see.", 'taunt': 'Keep dreaming.'},
}

def artwork_name(value):
    # Only a local PNG basename; never permit arbitrary paths.
    import re
    return value if isinstance(value, str) and re.fullmatch(r'[A-Za-z0-9_-]+\.png', value) else None

def valid_labels(value):
    return {k: value[k] for k in REPLY_KEYS if isinstance(value, dict) and isinstance(value.get(k), str) and value[k].strip() and len(value[k]) <= 120}

def _template_text(row, field):
    value = row[field]
    if field == 'body' and isinstance(value, list):
        if not value or any(not isinstance(part, str) or not part.strip() for part in value):
            raise ValueError('Invalid body paragraphs')
        return '\n\n'.join(value)
    return value


def validate_variant(key, row):
    if not isinstance(row,dict): raise ValueError('Expected object')
    defaults=DEFAULTS['templates'].get(key)
    if defaults is None and not key.startswith('spam_'): raise ValueError('Unknown template')
    allowed=set().union(*(fields(_template_text(defaults[0], f)) for f in ('sender', 'subject', 'body'))) if defaults else set()
    for field in ('sender','subject','body'):
        value=_template_text(row,field)
        if not isinstance(value,str) or not value.strip(): raise ValueError('Empty or invalid '+field)
        for _,name,spec,conversion in Formatter().parse(value):
            if name is not None and (name not in allowed or '{' in spec or '}' in spec or conversion):
                raise ValueError('Invalid placeholder: '+str(name))
    if 'replies' in row and (not isinstance(row['replies'],dict) or set(row['replies'])-set(REPLY_KEYS) or len(valid_labels(row['replies']))!=len(row['replies'])): raise ValueError('Invalid reply labels')
    if 'artwork' in row and not artwork_name(row['artwork']): raise ValueError('Invalid artwork filename')
    return row

def render_message(key, seed, **values):
    catalog=_catalog(); options=catalog.get('templates',{})
    rows=options.get(key,[]) if isinstance(options,dict) else []
    valid=[]
    for row in rows if isinstance(rows,list) else []:
        try:
            validate_variant(key,row)
            valid.append((row,tuple(_template_text(row,f).format(**values) for f in ('sender','subject','body'))))
        except (ValueError,KeyError,TypeError,IndexError,AttributeError): continue
    if not valid:
        row=DEFAULTS['templates'].get(key,DEFAULTS['templates']['spam_1'])[0]
        valid=[(row,tuple(_template_text(row,f).format(**values) for f in ('sender','subject','body')))]
    row, text=valid[int.from_bytes(sha256(str(seed).encode()).digest()[:8],'big')%len(valid)]
    labels=dict(DEFAULTS['replies']); labels.update(valid_labels(catalog.get('replies')))
    labels.update(MONTHLY_REPLIES.get(key,{}))
    groups=catalog.get('reply_defaults',{})
    if isinstance(groups,dict): labels.update(valid_labels(groups.get(key)))
    labels.update(valid_labels(row.get('replies')))
    sender,subject,body=text
    if key=='finance' or key.startswith('duel_result_'):
        net=values.get('net')
        if type(net) is int:
            signed=f'{"+" if net>=0 else "-"}${abs(net):,}'
            if key=='finance':
                body=body.replace(f'Net change: {net:+,}\n',f'Net change: {signed}\n')
            else:
                body=body.replace(f'Net cash: {net:+,} dollars.',f'Net cash: {signed}.')
    return dict(sender=sender,subject=subject,body=body, reply_labels=labels, artwork=artwork_name(row.get('artwork')))

def render(key, seed, **values):
    m=render_message(key,seed,**values)
    return tuple(m[f] for f in ('sender','subject','body'))

def spam_keys():
    options=_catalog().get('templates',{})
    keys=[]
    if isinstance(options,dict):
        for key,rows in options.items():
            if not key.startswith('spam_') or not isinstance(rows,list): continue
            for row in rows:
                try: validate_variant(key,row)
                except (ValueError,KeyError,TypeError,IndexError,AttributeError): continue
                keys.append(key); break
    return sorted(keys) or ['spam_1','spam_2','spam_3','spam_4']

def reply_label(key, message=None):
    if message:
        label=valid_labels(message.get('reply_labels')).get(key)
        if label: return label
        group='monthly_friendly' if message.get('id','').startswith('npc_month:') else None
        if group: return MONTHLY_REPLIES[group][key]
    return valid_labels(_catalog().get('replies')).get(key,DEFAULTS['replies'][key])
