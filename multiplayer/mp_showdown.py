"""Readable complete payout explanations without a forced results overlay."""


def payout_lines(game):
    lines=[]
    for number,pot in enumerate(game.last_pot_awards):
        label='Main pot' if number==0 else f'Side pot {number}'
        winners=pot.get('winners',[])
        lines.append(f'{label}: ${pot.get("amount",0):,}'+(' — split' if len(winners)>1 else ''))
        lines.append(pot.get('hand') or 'Won uncontested: everyone else folded.')
        share=pot.get('share',pot.get('amount',0)//max(1,len(winners)));extra=pot.get('remainder',0)
        for j,seat in enumerate(winners):
            lines.append(f'{game.names[seat]} receives ${share+(1 if j<extra else 0):,}')
        if len(winners)>1:lines.append('Equal best five-card hands; hole cards may differ.')
        lines.append('')
    # Uncalled chips go back to whoever bet them (B86): not part of any pot above, but chips
    # the table showed in the pot during the hand, so the history lists them too.
    refunds=sorted((getattr(game,'last_refunds',None) or {}).items())
    if refunds:
        lines.append('Returned (uncalled):')
        for seat,amount in refunds:lines.append(f'Uncalled ${amount:,} returned to {game.names[seat]}')
        lines.append('')
    return lines or [game.result_text or 'Hand complete.']


def compact_result(game):
    awards=game.last_pot_awards
    if not awards:return ['Hand complete.']
    first=awards[0];winners=first.get('winners',[])
    title=f'Main pot split {len(winners)} ways' if len(winners)>1 else game.names[winners[0]]+' wins' if winners else 'Hand complete'
    description=(first.get('hand') or 'Uncontested').split(',')[0]
    if len(awards)>1:description+=f' • {len(awards)-1} side pot(s)'
    return [title,description]


def table_result(game):
    """Main-pot winner and authoritative hand description for the table banner."""
    awards=game.last_pot_awards
    if not awards:
        return (game.result_text or 'Hand complete', 'See Payout History for details')
    main=awards[0];winners=main.get('winners',[])
    names=', '.join(game.names[i] for i in winners)
    title=(names+' split the main pot') if len(winners)>1 else (names+' wins') if winners else 'Hand complete'
    description=main.get('hand') or 'Uncontested — everyone else folded'
    if len(awards)>1:description+=f' | {len(awards)-1} side pot(s) — see Payout History'
    return title,description



def winning_card_keys(game):
    """Highlight one unambiguous main-pot winning five, using only visible cards."""
    from solitaireplus.games.poker.core import evaluate_best_hand
    awards=game.last_pot_awards
    if not game.hand_complete or not awards or not awards[0].get('hand'):
        return set()
    winners=awards[0].get('winners',[])
    if len(winners)!=1:return set()  # different tied hands can use different cards
    seat=winners[0]
    hands=[game.player_hand,*game.npc_hands]
    folded=[game.player_folded,*game.npc_folded]
    if not 0<=seat<len(hands) or folded[seat] or len(hands[seat])!=2:return set()
    board=game.community_cards
    result=evaluate_best_hand(hands[seat]+board)
    if not result:return set()
    best=result[1]
    return {('seat',seat,j) for j,c in enumerate(hands[seat]) if c in best} | {('board',j) for j,c in enumerate(board) if c in best}


def winning_cards_text(game, keys=None):
    from solitaireplus.games.poker.core import format_poker_cards
    keys=winning_card_keys(game) if keys is None else keys
    hands=[game.player_hand,*game.npc_hands]
    cards=[c for i,c in enumerate(game.community_cards) if ('board',i) in keys]
    cards.extend(c for i,hand in enumerate(hands) for j,c in enumerate(hand) if ('seat',i,j) in keys)
    return format_poker_cards(cards)


def net_results(game):
    """Net chips after all awards and uncalled refunds, not gross payouts."""
    from solitaireplus.games.poker.core import hand_nets
    saved=getattr(game,'hand_net_results',None)
    if saved is not None:return saved
    if not getattr(game,'hand_complete',False):return {}
    if not hasattr(game,'player_hand_contribution'):return {}
    return hand_nets([game.player_hand_contribution,*game.npc_hand_contributions],game.last_pot_awards,getattr(game,'last_refunds',{}))
