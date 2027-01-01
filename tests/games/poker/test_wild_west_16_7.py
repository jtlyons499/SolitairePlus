"""Transactional real-deck tests for The Dealer's Gambit."""
import random
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from solitaireplus.games.poker.holdem import TexasHoldemGame, RANKS, SUITS
from solitaireplus.games.poker.wild_west_dealing import (
    DealStage, destinations, DealerSocial, DealerDispute, BURN, BOARD)
from solitaireplus.games.poker.wild_west_dealing_engine import WildWestDealingGame
from solitaireplus.games.poker.wild_west_engine import create_wild_west_table
from solitaireplus.games.poker.wild_west_166_rules import GunfightReputation
from solitaireplus.games.poker.wild_west_dealing_preferences import load_style, save_style


def deck():
    return [{'rank':r,'suit':s} for s in SUITS for r in RANKS]


def key(card):
    return card['rank'],card['suit']


NPCS = [
    {'name':'Buck', 'id':'ww_buck', 'game_personality':'aggressive'},
    {'name':'Clara', 'id':'ww_clara', 'game_personality':'timid'},
    {'name':'Silas', 'id':'ww_silas', 'game_personality':'aggressive'},
    {'name':'Elias', 'id':'ww_elias', 'game_personality':'opportunist'},
]


def table(style='realistic'):
    t=create_wild_west_table([dict(n) for n in NPCS], starting_stack=1000,
                             npc_ids=[n['id'] for n in NPCS], engine_factory=WildWestDealingGame)
    t.engine.dealing_style=style
    t.engine.deal_rng.seed(72)
    return t


def finish_deal(g):
    if g.deal:
        g.deal.correct()
        g.deal.fill()
        assert g.commit_deal()


def settle_calls(g):
    # Controlled betting via actual engine; use AI when not the player.
    for _ in range(150):
        if g.hand_complete or g.is_betting_round_complete():
            return
        if g.current_actor==0:
            if g.get_player_amount_to_call():
                assert g.player_call()
            else:
                assert g.player_check()
        elif g.current_actor>0:
            assert g.run_next_npc_action()
        else:
            g.set_first_actor_from(g.get_preflop_first_actor_index() if g.current_stage=='preflop' else g.get_postflop_first_actor_index())
    raise AssertionError('Betting failed to advance')


def force_checks_calls(g):
    for _ in range(20):
        if g.is_betting_round_complete():
            return
        seat=g.current_actor
        assert seat>=0
        if seat==0:
            assert (g.player_call() if g.get_player_amount_to_call() else g.player_check())
        else:
            index=seat-1
            assert (g.npc_call(index) if g.get_npc_amount_to_call(index) else g.npc_check(index))
            g.advance_to_next_actor()
    raise AssertionError('Action did not close')


class RuleTests(unittest.TestCase):
    def test_clockwise_skips_eliminated_and_repeats(self):
        self.assertEqual(destinations('preflop',[0,2,4],2),(4,0,2,4,0,2))
        self.assertEqual(destinations('flop'),(BURN,BOARD,BOARD,BOARD))
        self.assertEqual(destinations('river'),(BURN,BOARD))

    def test_real_cards_removed_and_wrong_counts_block_commit(self):
        d=deck()
        stage=DealStage('flop',d,destinations('flop'))
        top=d[-1]
        self.assertIs(stage.place(BOARD),top)
        stage.fill()
        self.assertFalse(stage.valid)
        self.assertEqual(stage.violations,['skipped_burn'])
        with self.assertRaises(ValueError):
            stage.grouped()
        stage.correct()
        self.assertTrue(stage.valid)
        self.assertIs(stage.grouped()[BURN][0],top)
        self.assertEqual(len(d),48)
        self.assertEqual(len({key(c) for c in d+[c for _,c in stage.placements]}),52)

    def test_redeal_restores_order_and_preserves_history(self):
        d=deck()
        before=list(d)
        stage=DealStage('flop',d,destinations('flop'))
        self.assertTrue(stage.cheat('burn_swap'))
        stage.place(BOARD)
        stage.redeal()
        self.assertEqual(d,before)
        self.assertFalse(stage.cheat('burn_swap'))
        self.assertEqual(stage.violations,['skipped_burn'])
        self.assertEqual(stage.placements,[])

    def test_peek_and_stack_target_real_card(self):
        d=deck()
        stage=DealStage('preflop',d,destinations('preflop',[0,1,2],0))
        first=d[-1]
        self.assertTrue(stage.cheat('peek'))
        self.assertIs(stage.peeked,first)
        self.assertTrue(stage.cheat('stack',target=0))
        stage.fill()
        self.assertIs(stage.grouped()[0][0],first)
        self.assertEqual(len({key(c) for c in d+[c for _,c in stage.placements]}),52)

    def test_wrong_order_valid_counts_keeps_actual_distributed_cards(self):
        d=deck()
        stage=DealStage('preflop',d,destinations('preflop',[0,1],0))
        first=d[-1]
        for dest in (0,1,1,0):
            stage.place(dest)
        self.assertTrue(stage.valid)
        self.assertTrue(stage.violations)
        self.assertIs(stage.grouped()[0][0],first)

    def test_exposure_recorded_once_and_out_of_bounds_safe(self):
        d=deck()
        stage=DealStage('preflop',d,(1,0,1,0))
        self.assertIsNone(stage.place(17))
        self.assertEqual(len(d),52)
        stage.place(1)
        self.assertTrue(stage.expose())
        self.assertFalse(stage.expose())
        self.assertIn('exposed_card',stage.violations)
        stage.fill()
        self.assertIsNone(stage.place(0))


class EngineTests(unittest.TestCase):
    def test_actual_hole_cards_and_betting_lock(self):
        g=table().engine
        self.assertTrue(g.start_hand())
        self.assertEqual(g.dealer_index,0)
        self.assertEqual(g.deal.plan,(1,2,3,4,0)*2)
        self.assertEqual(g.current_actor,-1)
        self.assertFalse(g.player_fold())
        self.assertFalse(g.player_check())
        self.assertFalse(g.player_call())
        self.assertFalse(g.player_bet(20))
        self.assertFalse(g.player_raise(60))
        self.assertFalse(g.run_next_npc_action())
        self.assertFalse(g.advance_after_betting_round())
        self.assertFalse(g.start_hand())
        initial=g.pot
        finish_deal(g)
        self.assertEqual(g.pot,initial)
        self.assertEqual(len(g.player_hand),2)
        self.assertTrue(all(len(h)==2 for h in g.npc_hands))
        self.assertEqual(sum(g.seat_stacks())+g.pot,5000)

    def test_actual_full_board_and_chip_conservation(self):
        for seed in range(12):
            random.seed(seed)
            g=table().engine
            g.start_hand()
            finish_deal(g)
            for _ in range(8):
                settle_calls(g)
                if g.hand_complete:
                    break
                g.advance_after_betting_round()
                finish_deal(g)
                if g.hand_complete:
                    break
            self.assertTrue(g.hand_complete,seed)
            self.assertEqual(sum(g.seat_stacks()),5000,seed)
            all_cards=g.deck+g.burn_cards+g.community_cards+g.player_hand+[c for h in g.npc_hands for c in h]
            self.assertEqual(len(all_cards),52,seed)
            self.assertEqual(len({key(c) for c in all_cards}),52,seed)
            self.assertEqual(len(g.burn_cards),{0:0,3:1,4:2,5:3}[len(g.community_cards)])

    def test_all_in_runout_stays_manual_and_conserves_chips(self):
        g=WildWestDealingGame()
        g.start_session([dict(NPCS[0]),dict(NPCS[1])],20,10)
        g.start_hand()
        finish_deal(g)
        force_checks_calls(g)
        for stage in ('flop','turn','river'):
            self.assertTrue(g.is_betting_round_complete())
            self.assertTrue(g.advance_after_betting_round())
            self.assertEqual(g.deal.stage,stage)
            finish_deal(g)
            self.assertEqual(g.current_stage,stage)
        self.assertTrue(g.advance_after_betting_round())
        self.assertTrue(g.hand_complete)
        self.assertEqual(sum(g.seat_stacks()),60)
        self.assertEqual(len(g.community_cards),5)
        self.assertEqual(len(g.burn_cards),3)

    def test_real_flop_wrong_counts_cannot_resume(self):
        g=table().engine
        g.start_hand();finish_deal(g)
        # Finish betting by marking checked/called states through the actual engine.
        self.assertFalse(g.deal_flop())
        force_checks_calls(g)
        self.assertTrue(g.deal_flop())
        self.assertEqual(g.current_stage,'preflop')
        for _ in range(4):
            g.deal.place(BOARD)
        self.assertFalse(g.commit_deal())
        self.assertEqual(g.community_cards,[])
        self.assertEqual(g.current_actor,-1)
        g.deal.correct()
        self.assertTrue(g.commit_deal())
        self.assertEqual(len(g.community_cards),3)
        self.assertEqual(len(g.burn_cards),1)

    def test_automatic_and_hybrid_preferences(self):
        g=table('automatic').engine
        g.start_hand()
        self.assertIsNone(g.deal)
        self.assertEqual(len(g.player_hand),2)
        self.assertEqual(g.hand_dealing_style,'automatic')
        g.dealing_style='hybrid'
        self.assertEqual(g.hand_dealing_style,'automatic')
        h=table('hybrid').engine
        h.start_hand()
        self.assertIsNotNone(h.deal)

    def test_npc_mistake_event_once_per_hand(self):
        class Always:
            def random(self):return 0
        g=table().engine
        g.dealer_index=0  # Rotation means next hand belongs to NPC 1.
        g.deal_rng=Always()
        self.assertTrue(g.start_hand())
        self.assertEqual(g.dealer_index,1)
        self.assertTrue(g.npc_deal_error)
        self.assertEqual(g.current_actor,-1)
        finish_deal(g)
        self.assertFalse(g.npc_deal_error)
        force_checks_calls(g)
        self.assertTrue(g.deal_flop())
        self.assertIsNone(g.deal)
        self.assertEqual(len(g.community_cards),3)

    def test_busted_seat_excluded(self):
        g=table().engine
        g.npc_stacks[1]=0
        g.npc_busted[1]=True
        g.start_hand()
        self.assertNotIn(2,g.deal.plan)
        finish_deal(g)
        self.assertEqual(g.npc_hands[1],[])
        self.assertEqual(len(g.player_hand),2)

    def test_standard_holdem_does_not_stage(self):
        g=TexasHoldemGame()
        g.start_session([dict(n) for n in NPCS],1000,10)
        self.assertTrue(g.start_hand())
        self.assertFalse(hasattr(g,'deal'))
        self.assertEqual(len(g.player_hand),2)
        self.assertEqual(len(g.deck),42)


class SocialPreferenceTests(unittest.TestCase):
    def test_cheating_penalty_and_grudge_do_not_touch_other_tables(self):
        a,b=table(),table()
        rep=GunfightReputation()
        rep.initialize(a)
        social=DealerSocial()
        social.penalize(a,rep,1,cheating=True)
        self.assertGreater(a.controller.social.participants['player'].mistakes,0)
        self.assertEqual(b.controller.social.participants['player'].mistakes,0)
        self.assertGreater(social.grudges['ww_buck'],0)
        prior=social.grudges['ww_buck']
        social.resolve(a,rep,DealerDispute(1,'caught_peek',True),'threaten')
        self.assertGreater(social.grudges['ww_buck'],prior)
        self.assertEqual(a.engine.learning_store,None)

    def test_preference_roundtrip_and_malformed_fallback(self):
        with TemporaryDirectory() as folder:
            p=Path(folder)/'prefs.json'
            self.assertEqual(load_style(p),'realistic')
            save_style('hybrid',p)
            self.assertEqual(load_style(p),'hybrid')
            p.write_text('broken')
            self.assertEqual(load_style(p),'realistic')

    def test_dialogue_placeholders_only_and_package_spec(self):
        import json
        root=Path(__file__).resolve().parents[3]
        from solitaireplus.games.poker.wild_west_text_books import read_section
        folder=root/'solitaireplus/games/poker/wild_west_dialogue'
        # Users can edit dialogue without invalidating tests: only schema matters.
        data=read_section(folder,'dealing.json')
        self.assertTrue(all(isinstance(v,str) or (isinstance(v,list) and v and all(isinstance(s,str) for s in v)) for v in data.values()))
        self.assertTrue({'caught_peek','npc_error','correct','defended'} <= set(data))
        spec=root/'SolitairePlus.spec'
        if spec.exists():
            self.assertIn('wild_west_dialogue',spec.read_text())


if __name__=='__main__':
    unittest.main()
