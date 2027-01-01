"""A separate Hold'em engine for the Wild West production screen only."""
from solitaireplus.games.poker.holdem import TexasHoldemGame, format_poker_cards
from solitaireplus.games.poker.wild_west_dealing import DealStage, destinations, BOARD, BURN, STYLES
import random


class WildWestDealingGame(TexasHoldemGame):
    def __init__(self):
        super().__init__()
        self.dealing_style = 'realistic'
        self.hand_dealing_style = 'realistic'
        self.deal = None
        self.burn_cards = []
        self.npc_deal_error = False
        self.npc_error_this_hand = False
        self.deal_rng = random.Random()

    def start_hand(self):
        if self.deal is not None:
            return False
        self.hand_dealing_style = self.dealing_style if self.dealing_style in STYLES else 'realistic'
        self.burn_cards = []
        self.npc_error_this_hand = False
        self.npc_deal_error = False
        return super().start_hand()

    def deal_initial_hole_cards(self):
        self.begin_deal('preflop')

    def begin_deal(self, stage):
        if self.deal is not None:
            return False
        self.current_actor = -1
        self.deal = DealStage(stage, self.deck, destinations(stage, self.hand_seat_indexes, self.dealer_index), self.dealer_index)
        if self.dealer_index == 0 and self.hand_dealing_style != 'automatic':
            return True
        # Rare, one event per NPC dealer hand, not a per-frame random chance.
        from solitaireplus.games.poker.wild_west_drinking import dealer_error_probability
        drinking=getattr(self,'wild_west_drinking',None)
        identity=self.npcs[self.dealer_index-1].get('id') if self.dealer_index>0 else None
        level=drinking.state(identity).level if drinking and identity in drinking.states else 0
        if (self.dealer_index != 0 and self.hand_dealing_style != 'automatic'
                and not self.npc_error_this_hand and self.deal_rng.random() < dealer_error_probability(level)):
            self.npc_error_this_hand = self.npc_deal_error = True
            if stage == 'preflop':
                self.deal.place(self.deal.plan[1])
            else:
                self.deal.place(BOARD)
            return True
        self.deal.fill()
        return self.commit_deal()

    def advance_after_betting_round(self):
        if self.deal is not None:
            return False
        return super().advance_after_betting_round()

    def deal_flop(self):
        return (self.current_stage == 'preflop' and self.deal is None and not self.hand_complete
                and self.is_betting_round_complete() and self.begin_deal('flop'))

    def deal_turn(self):
        return (self.current_stage == 'flop' and self.deal is None and not self.hand_complete
                and self.is_betting_round_complete() and self.begin_deal('turn'))

    def deal_river(self):
        return (self.current_stage == 'turn' and self.deal is None and not self.hand_complete
                and self.is_betting_round_complete() and self.begin_deal('river'))

    def commit_deal(self):
        deal = self.deal
        if deal is None or not deal.valid:
            return False
        cards = deal.grouped()
        self.deal = None
        self.npc_deal_error = False
        if deal.stage == 'preflop':
            self.player_hand.extend(cards.get(0, []))
            for i, hand in enumerate(self.npc_hands, 1):
                hand.extend(cards.get(i, []))
            if self.player_hand:
                self.log_hand_event('hole_cards', f'You are dealt {format_poker_cards(self.player_hand)}.',
                                    actor_index=0, cards=[dict(card) for card in self.player_hand])
            self.set_first_actor_from(self.get_preflop_first_actor_index())
        else:
            self.burn_cards.extend(cards[BURN])
            self.community_cards.extend(cards[BOARD])
            self.current_stage = deal.stage
            self.log_hand_event(deal.stage, f'{deal.stage.title()}: {format_poker_cards(cards[BOARD])}.',
                                cards=[dict(card) for card in cards[BOARD]])
            self.reset_betting_round(first_actor=self.get_postflop_first_actor_index())
        return True

    def player_fold(self):
        return False if self.deal is not None else super().player_fold()

    def player_check(self):
        return False if self.deal is not None else super().player_check()

    def player_call(self):
        return False if self.deal is not None else super().player_call()

    def player_bet(self, *args, **kwargs):
        return False if self.deal is not None else super().player_bet(*args, **kwargs)

    def player_raise(self, *args, **kwargs):
        return False if self.deal is not None else super().player_raise(*args, **kwargs)

    def run_next_npc_action(self):
        return False if self.deal is not None else super().run_next_npc_action()

    def can_player_act_now(self):
        return self.deal is None and super().can_player_act_now()

    def npc_check(self, *args, **kwargs):
        return False if self.deal is not None else super().npc_check(*args, **kwargs)

    def npc_call(self, *args, **kwargs):
        return False if self.deal is not None else super().npc_call(*args, **kwargs)

    def npc_fold(self, *args, **kwargs):
        return False if self.deal is not None else super().npc_fold(*args, **kwargs)

    def npc_bet(self, *args, **kwargs):
        return False if self.deal is not None else super().npc_bet(*args, **kwargs)

    def npc_raise(self, *args, **kwargs):
        return False if self.deal is not None else super().npc_raise(*args, **kwargs)
