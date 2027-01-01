"""Wild West Hold'em conversation actions and evolving personal reputation.

Pure social rules, independent of pygame, Career, profile data and persistence.
Designed for calls from an in-game table with a fixed per-hand dialogue budget.
"""
from __future__ import annotations
from dataclasses import dataclass

from solitaireplus.games.poker.wild_west_reactions import disposition_for, npc_record
from solitaireplus.games.poker.wild_west_dialogue import load_action_data, load_response_data, player_line
from solitaireplus.games.poker.wild_west_dialogue_contract import format_line
from solitaireplus.games.poker.wild_west_drinking import drink_line


@dataclass(frozen=True)
class SaloonAction:
    key: str
    label: str
    words: str | list[str]
    category: str


ACTIONS = (
    SaloonAction('tip_hat', 'Tip Your Hat', 'Evening, partner.', 'polite'),
    SaloonAction('joke', 'Crack a Joke', 'This table couldn\'t tell the difference between Bizet and Bach.', 'friendly'),
    SaloonAction('nice_hand', 'Nice Hand', 'You done got an eye for the game.', 'polite'),
    SaloonAction('whiskey', 'Offer Whiskey', 'Base burner for ya, on me.', 'friendly'),
    SaloonAction('stare', 'Stare Down', 'You think yer made of hardtack like me?', 'threat'),
    SaloonAction('revolver', 'Inspect Revolver', 'Just checkin\' my iron ally for dust.', 'threat'),
    SaloonAction('bored', "I'm Bored", "Can we get a black-leg with some gumption here?", 'pressure'),
    SaloonAction('big_hand', 'Claim a Big Hand', 'My cards\'ll send y\'all to the boot yard.', 'bluff'),
    SaloonAction('draw_revolver', 'DRAW REVOLVER', 'Smoke wagon!', 'gunfight'),
)
# Initial data is copied verbatim from the author's edited 16.5 source.
_FALLBACK_ACTIONS = ACTIONS
ACTIONS = tuple(SaloonAction(**row) for row in load_action_data([
    {'key': action.key, 'label': action.label, 'words': action.words,
     'category': action.category} for action in _FALLBACK_ACTIONS
]))
ACTION_BY_KEY = {action.key: action for action in ACTIONS}

RESPONSES = {
    'polite': ('Damn pleasant to see .',
               'You as kind as my gang\'s dough boxer.',
               'Just enjoy the game, ducky.'),
    'friendly': ('Y\'all trying to jump the broom wit\' me?',
                 'You\'s good folk, feller.',
                 'You charm like bricks, don\'t ya?'),
    'threat': ('A limsy feller acting against their nature.',
               'You ain\'t startling a lubber like me.',
               'I don\'t pay mind to hooligans in a lush crib.'),
    'pressure': ('Deviltry can be dealt back, partner.',
                 'I can go it strong if you so desire.',
                 'Oh go boil your shirt.'),
    'bluff': ('Y\'all as clever as a granger.',
              'Best mizzle if we find you\'re monkeying.',
              'Lyin\' like a mudsill, ain\'t ya?'),
}

RESPONSES = {key: tuple(value) for key, value in load_response_data(RESPONSES).items()}


@dataclass(frozen=True)
class Conversation:
    player_line: str
    reply_line: str
    status: str
    target_id: str
    distrust_delta: int
    accepted: bool = True


def can_speak(hand_number: int, dialogue_hand: int, used: int, limit: int = 3) -> bool:
    """Allow a few decisions per hand; no clock-dependent or random gating."""
    return hand_number > 0 and (hand_number != dialogue_hand or used < limit)


def dialogue_fields(table, listener, subject=None):
    name=npc_record(table,listener).get('name',listener)
    other=npc_record(table,subject).get('name',subject) if subject else ''
    return dict(name=name,target=name,listener=name,subject=other,
                player=getattr(table.controller,'player_display_name',table.controller.player_id))


def speak(table, action_key: str, npc_id: str, *, emit_player=True) -> Conversation:
    """Apply one player saloon interaction to the session and target NPC.

    Caller must enforce per-hand action limit. Only living opponents may be targeted.
    Amounts are deterministic by disposition so NPC reactions are meaningful.
    """
    if action_key not in ACTION_BY_KEY and action_key not in DIRECT_ADDITIONS:
        raise ValueError('Unknown saloon action')
    controller = table.controller
    if npc_id not in controller.npc_ids:
        raise ValueError('Unknown saloon target')
    person = controller.social.participants[npc_id]
    if not person.alive or table.engine.npc_busted[controller.npc_ids.index(npc_id)]:
        raise ValueError('That outlaw has left the table')
    player = controller.social.participants[controller.player_id]
    temperament = disposition_for(table,npc_id)
    if action_key in DIRECT_ADDITIONS:
        return repair_relationship(table, action_key, npc_id)
    action = ACTION_BY_KEY[action_key]
    if action.category == 'gunfight':
        raise ValueError('Use the confrontation controls')
    record = next((npc for npc in table.engine.npcs if npc.get('id') == npc_id), {})
    psychology = controller.psychology
    fields=dialogue_fields(table,npc_id)
    refusal = psychology.refused(table, npc_id, action_key)
    if refusal:
        if action_key=='whiskey': controller.drinking.state(npc_id).declined+=1
        status = f'{record.get("name",npc_id)}: {refusal.replace("_"," ")}'
        controller.journal.record(table.engine.hand_number, 'reputation', status)
        custom=controller.dialogue_rotation.select(npc_id,refusal,record.get('responses',{}).get(refusal,[]))
        return Conversation(player_line(controller,action,**fields) if emit_player else '', psychology.reply(table, npc_id, refusal,
                            format_line(custom or '['+refusal.upper()+' - PLACEHOLDER]',**fields),**fields), status, npc_id, 0, False)
    if action_key == 'whiskey':
        drinking=controller.drinking
        drink=drinking.state(npc_id)
        distrust=person.distrust.get(controller.player_id,50)
        # Validate affordability without consuming a probabilistic offer.
        if drink.chance(distrust)>0 and table.engine.player_stack<=WHISKEY_PRICE:
            raise ValueError(f'Need more than ${WHISKEY_PRICE} in uncommitted chips')
        if not drinking.willing(npc_id,distrust):
            drink.declined+=1
            status=f'{record.get("name",npc_id)}: whiskey declined'
            controller.journal.record(table.engine.hand_number,'social',status)
            return Conversation(player_line(controller,action,**fields) if emit_player else '',
                                drink_line(table,npc_id,'declined'),status,npc_id,0,False)
        charge_whiskey(table, 1)
        drink.accept()
    # A high-suspicion outlaw interprets pressure and stories differently.
    if action.category == 'polite':
        distrust = -max(2, round(5 * temperament.forgiveness))
        trust, tension, mistakes = 2, -2, 0
    elif action.category == 'friendly':
        distrust = -max(2, round(7 * temperament.forgiveness * record.get('sociability',1)))
        trust, tension, mistakes = 3, -3, 0
    elif action.category == 'threat':
        distrust = max(5, round(10 * temperament.suspicion))
        trust, tension, mistakes = -4, round(8 * temperament.aggression), 6 if action_key == 'revolver' else 2
    elif action.category == 'pressure':
        distrust = max(2, round(5 * temperament.suspicion))
        trust, tension, mistakes = -1, 7, 0
    else:
        distrust = max(2, round(6 * temperament.suspicion))
        trust, tension, mistakes = 0, 4, 0
    journal=controller.journal
    if action_key=='whiskey':
        # Every successive drink for this character gives less goodwill.
        repeat=journal.count(npc_id,'whiskey')
        scale=1/(1+repeat)
        distrust=round(distrust*scale)
        trust=round(trust*scale)
        tension=round(tension*scale)
    before=person.distrust.get(controller.player_id,50)
    person.adjust_distrust(controller.player_id, distrust)
    distrust=person.distrust.get(controller.player_id,50)-before
    journal.remember(npc_id,action_key)
    if action.category=='threat': journal.remember(npc_id,'threats')
    journal.record(table.engine.hand_number,'social',f'{record.get("name",npc_id)}: {action.label}; distrust {distrust:+d}')
    player.adjust_trust(trust)
    player.adjust_mistakes(mistakes)
    controller.social.adjust_tension(tension)
    # The targeted outlaw becomes more hostile or sympathetic to the player.
    # Direction is stored separately from their distrust of other outlaws.
    response_index = 0 if temperament.forgiveness > 1.2 else (2 if temperament.suspicion > 1.4 else 1)
    custom = record.get('responses', {})
    variants = custom.get(action_key) or custom.get(action.category) or RESPONSES[action.category]
    key=action_key if action_key in custom else action.category
    response=controller.dialogue_rotation.select(npc_id,key,variants,response_index)
    response = psychology.reply(table, npc_id, action_key, format_line(response,**fields),**fields)
    psychology.direct(table, npc_id, action_key)
    target_name = next((npc.get('name', npc_id) for npc in table.engine.npcs
                        if npc.get('id') == npc_id), npc_id)
    return Conversation(player_line(controller,action,**fields) if emit_player else '', response,
                        f'{target_name}: distrust {distrust:+d} | trust {trust:+d} | tension {tension:+d}',
                        npc_id, distrust)


WHISKEY_PRICE = 5

def charge_whiskey(table, count):
    amount = WHISKEY_PRICE * count
    if count < 1 or table.engine.player_stack <= amount:
        raise ValueError(f'Need more than ${amount} in uncommitted chips')
    table.engine.player_stack -= amount
    table.engine.saloon_expenses = getattr(table.engine, 'saloon_expenses', 0) + amount
    return amount


def possible_whiskey_count(table, ids):
    """Conservative maximum bill, no willingness rolls from draw/hover."""
    c=table.controller
    return sum(not c.psychology.refused(table,identity,'whiskey') and
               c.drinking.state(identity).chance(c.social.participants[identity].distrust.get(c.player_id,50))>0
               for identity in ids)


def buy_round(table, *, emit_player=True):
    ids = [identity for i, identity in enumerate(table.controller.npc_ids)
           if not table.engine.npc_busted[i] and table.controller.social.participants[identity].alive]
    count = possible_whiskey_count(table,ids)
    if not ids or (count and table.engine.player_stack <= WHISKEY_PRICE * count):
        raise ValueError(f'Need more than ${WHISKEY_PRICE * count} in uncommitted chips')
    # Maximum bill was reserved in the check above. Each actual offer rolls once,
    # only acceptance debits chips. No partial round due to insufficient money.
    return [speak(table, 'whiskey', identity,emit_player=emit_player) for identity in ids]


def influence(table, world, action, listener, subject):
    """Directional opinion shift; no extra wagers, no forced gunfight."""
    ids = table.controller.npc_ids
    if listener == subject or listener not in ids or subject not in ids:
        raise ValueError('Choose two different outlaws.')
    for identity in (listener,subject):
        if table.engine.npc_busted[ids.index(identity)] or not table.controller.social.participants[identity].alive:
            raise ValueError('Choose two surviving outlaws.')
    if action not in DISCUSS_ACTIONS:
        raise ValueError('Unknown social action')
    psychology = table.controller.psychology
    fields=dialogue_fields(table,listener,subject)
    refusal = psychology.refused(table, listener, action)
    if refusal:
        table.controller.journal.record(table.engine.hand_number, 'reputation',
            f'{npc_record(table,listener).get("name",listener)}: conversation refused')
        from solitaireplus.games.poker.wild_west_dialogue import dialogue_message
        category='social_expansion' if action in ('rumor','defend','reconcile') else 'social_polish'
        custom=table.controller.dialogue_rotation.select(listener,refusal,npc_record(table,listener).get('responses',{}).get(refusal,[]))
        score=world.relationship(listener,subject)
        relation='friendly' if score>=65 else 'hostile' if score<=35 else 'neutral'
        return (dialogue_message(category,action,'['+action.upper()+' - PLACEHOLDER]',rotation=table.controller.dialogue_rotation,**fields), psychology.reply(table,listener,refusal,
                format_line(custom or '['+refusal.upper()+' - PLACEHOLDER]',**fields),relation,**fields), 0)
    person = table.controller.social.participants[listener]
    record = table.engine.npcs[ids.index(listener)]
    distrust = person.distrust.get(table.controller.player_id,50)
    receptiveness = max(.15, (100-distrust)/50) * record.get('manipulability',1)
    baseline=world.relationship(listener,subject)
    from solitaireplus.games.poker.wild_west_progression import boosts_for
    delta = round({'rumor':-14,'defend':10,'reconcile':8,'praise':7,'mock':-9,'question':-11,'take_side':-8}[action] * receptiveness * boosts_for(table).social(action))
    backfire=action in ('mock','question') and (baseline>=65 or distrust>=75)
    if backfire:
        delta=0
        person.adjust_distrust(table.controller.player_id,6)
    elif action=='take_side':
        person.adjust_distrust(table.controller.player_id,-3)
    world._change(listener, subject, delta)
    delta=world.relationship(listener,subject)-baseline
    if action == 'reconcile':
        world._change(subject, listener, max(0,delta//2))
    table.controller.social.adjust_tension(4 if action in ('rumor','mock','question','take_side') else -3)
    journal=table.controller.journal
    journal.remember(listener,action)
    if action in ('defend','praise','reconcile'):
        journal.remember(subject,'supported')
    elif action in ('rumor','mock','question','take_side'):
        journal.remember(subject,'criticized')
    journal.record(table.engine.hand_number,'relationship',
        f'{record.get("name",listener)} → {npc_record(table,subject).get("name",subject)}: {DISCUSS_ACTIONS[action]} {delta:+d}'+(' (backfired)' if backfire else ''))
    from solitaireplus.games.poker.wild_west_dialogue import dialogue_message
    category='social_expansion' if action in ('rumor','defend','reconcile') else 'social_polish'
    line=dialogue_message(category, action, '['+action.upper()+' - PLACEHOLDER]',rotation=table.controller.dialogue_rotation,**fields)
    response_key=action+'_backfire' if backfire else action+'_reply'
    variants=record.get('responses',{}).get(response_key)
    custom_reply=table.controller.dialogue_rotation.select(listener,response_key,variants or [])
    reply=format_line(custom_reply,**fields) if custom_reply else dialogue_message(category,response_key,'['+response_key.upper()+' - PLACEHOLDER]',rotation=table.controller.dialogue_rotation,**fields)
    relation = 'friendly' if baseline >= 65 else 'hostile' if baseline <= 35 else 'neutral'
    if backfire:
        reply = psychology.reply(table,listener,response_key,reply,relation,**fields)
        custom=table.controller.dialogue_rotation.select(listener,'challenge_accusation',record.get('responses',{}).get('challenge_accusation',[]))
        reply = psychology.reply(table,listener,'challenge_accusation',format_line(custom,**fields) if custom else reply,relation,**fields)
    else:
        reply = psychology.reply(table,listener,response_key,reply,relation,**fields)
    if not backfire and delta > 0:
        psychology.support(table,listener,subject)
        psychology.support(table,subject)
    elif not backfire and delta < 0:
        psychology.criticize(table,listener,subject)
        if action == 'take_side':
            psychology.support(table,listener)
    return line, reply, delta


DIRECT_ADDITIONS={'apologize':'Apologize','truce':'Offer Truce'}
DISCUSS_ACTIONS={'rumor':'Spread Rumor','defend':'Defend','reconcile':'Reconcile',
                 'praise':'Praise','mock':'Mock','question':'Question Honesty','take_side':'Take Listener’s Side'}


def repair_relationship(table, action, npc_id):
    from solitaireplus.games.poker.wild_west_dialogue import dialogue_message
    controller=table.controller
    person=controller.social.participants[npc_id]
    record=npc_record(table,npc_id)
    temperament=disposition_for(table,npc_id)
    prior=person.distrust.get(controller.player_id,50)
    count=controller.journal.count(npc_id,action)
    accepted=action=='apologize' or prior < 75
    from solitaireplus.games.poker.wild_west_progression import boosts_for
    improvement=round((8 if action=='apologize' else 12)*temperament.forgiveness/(1+count)*boosts_for(table).social(action)) if accepted else 0
    person.adjust_distrust(controller.player_id,-improvement)
    delta=person.distrust.get(controller.player_id,50)-prior
    if accepted:
        controller.social.adjust_tension(-min(5,improvement))
    controller.journal.remember(npc_id,action)
    name=record.get('name',npc_id)
    status=f'{name}: distrust {delta:+d}' if accepted else f'{name}: truce declined'
    controller.journal.record(table.engine.hand_number,'social',status)
    key=action+'_reply' if accepted else action+'_declined'
    variants=record.get('responses',{}).get(key)
    fields=dialogue_fields(table,npc_id)
    custom_reply=controller.dialogue_rotation.select(npc_id,key,variants or [])
    reply=format_line(custom_reply,**fields) if custom_reply else dialogue_message('social_polish',key,'['+key.upper()+' - PLACEHOLDER]',rotation=controller.dialogue_rotation,**fields)
    reply = controller.psychology.reply(table,npc_id,key,reply,**fields)
    controller.psychology.direct(table,npc_id,action,accepted)
    return Conversation(dialogue_message('social_polish',action,'['+action.upper()+' - PLACEHOLDER]',rotation=controller.dialogue_rotation,**fields),
                        reply,
                        status,npc_id,delta,accepted)


def action_available(table,action,listener,subject,available,reputation=None):
    game=table.engine
    alive=[not b and table.controller.social.participants[i].alive
           for i,b in zip(table.controller.npc_ids,game.npc_busted)]
    target=0<=listener<len(alive) and alive[listener]
    other=0<=subject<len(alive) and alive[subject] and listener!=subject
    if action=='buy_round':
        count=possible_whiskey_count(table,[identity for identity,live in zip(table.controller.npc_ids,alive) if live])
        return available and any(alive) and (not count or game.player_stack>WHISKEY_PRICE*count)
    if action=='reload':
        return available and (reputation is None or reputation.rounds<6)
    if action=='draw_revolver':
        return available and target and (reputation is None or
                    (reputation.rounds>0 and reputation.can_confront(game.hand_number)))
    if action=='whiskey':
        return available and target and game.player_stack>WHISKEY_PRICE
    if action in DISCUSS_ACTIONS:
        return available and target and other
    return available and target and (action in ACTION_BY_KEY or action in DIRECT_ADDITIONS)
