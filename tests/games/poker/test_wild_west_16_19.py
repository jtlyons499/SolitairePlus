"""Progression, Career scheduling, real game rule integration and optional UI."""
import copy
import json
import random
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch, Mock

from solitaireplus.games.poker.wild_west_progression import (
    THRESHOLDS, COSMETICS, level_for, next_threshold, owned_cosmetics,
    ProgressionStore, RunProgression, Boosts, intoxication_dexterity)
from solitaireplus.games.poker.wild_west_166_shootout import Shootout
from solitaireplus.games.poker.wild_west_165_rules import register_blunder
from solitaireplus.games.poker.wild_west_dealing import DealerSocial
from solitaireplus.games.poker.wild_west_saloon import influence, repair_relationship
from solitaireplus.games.poker.wild_west_social import SaloonSocial
from solitaireplus.games.poker.wild_west_dynamics import SaloonDrama, DramaEvent
from solitaireplus.games.poker.wild_west_career import (
    create_token, mark_attempt, settle, WIN_CASH, LOSS_CASH)
from solitaireplus.career.dmh_schedule import schedule_action_events, ACTION_EVENTS
from solitaireplus.career import event_warp
from test_wild_west_16_16 import fixture


class ProgressionTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path=Path(self.temp.name)/"progression.json"
        self.store=ProgressionStore(self.path)

    def test_thresholds_and_ownership(self):
        for i, threshold in enumerate(THRESHOLDS,1):
            self.assertEqual(level_for(threshold),i)
            self.assertEqual(next_threshold(threshold),THRESHOLDS[i] if i<10 else None)
            self.assertEqual(owned_cosmetics(threshold),{k for k,v in COSMETICS.items() if v[0]<=i})
            if i>1:
                self.assertEqual(level_for(threshold-1),i-1)
        self.assertEqual(level_for(100_000),10)
        self.assertEqual(len(owned_cosmetics(1000)),7)

    def test_exact_awards_and_run_isolation(self):
        a=RunProgression(self.store)
        self.assertFalse(a.award('hand',1))
        self.assertFalse(self.path.exists())
        a.begin()
        self.assertTrue(a.award('hand',1))
        self.assertFalse(a.award('hand',1))
        self.assertTrue(a.award('kill','enemy_a'))
        self.assertFalse(a.award('kill','enemy_a'))
        self.assertTrue(a.award('victory'))
        self.assertFalse(ProgressionStore(self.path).award(f"{a.run_id}:victory:",'victory'))
        self.assertEqual(self.store.read()['xp'],160)
        b=RunProgression(ProgressionStore(self.path))
        self.assertEqual(b.begin().level,2)
        self.assertEqual(a.boosts.level,1)
        self.assertTrue(b.award('hand',1))
        self.assertEqual(self.store.read()['xp'],170)

    def test_toggle_unknown_fields_corruption_and_failure_retry(self):
        self.path.write_text(json.dumps({'xp':1100,'custom':{'owned':'preserve'}}))
        self.assertTrue(self.store.set_boosts(False))
        self.assertFalse(RunProgression(self.store).begin().has(2))
        self.assertEqual(self.store.read()['custom'],{'owned':'preserve'})
        self.assertEqual(owned_cosmetics(self.store.read()['xp']),set(COSMETICS))
        run=RunProgression(self.store); run.begin()
        with patch.object(self.store,'_write',side_effect=OSError('test')):
            self.assertFalse(run.award('hand',9))
        self.assertEqual(self.store.read()['xp'],1100)
        self.assertTrue(run.flush())
        self.assertEqual(self.store.read()['xp'],1110)
        self.path.write_bytes(b'{"xp":true,"bad":')
        self.assertEqual(self.store.read()['xp'],0)
        self.assertFalse(self.store.award('x','hand'))
        self.assertFalse(self.store.set_boosts(True))
        self.assertEqual(self.path.read_bytes(),b'{"xp":true,"bad":')

    def test_no_duplicate_atomic_ledger_across_threads(self):
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(max_workers=4) as pool:
            results=list(pool.map(lambda i: ProgressionStore(self.path).award(f'a{i%8}','hand'),range(32)))
        self.assertEqual(sum(results),8)
        self.assertEqual(self.store.read()['xp'],80)

    def test_hypnotize_scope_and_consumption(self):
        self.path.write_text('{"xp":700}')
        run=RunProgression(self.store); t,rep,_=fixture(); c=t.controller
        a,b,d,e=c.npc_ids
        c.social.participants[d].alive=False
        t.engine.npc_busted[3]=True
        for identity in c.npc_ids:
            c.social.participants[identity].distrust.update({c.player_id:65,'other':42})
            c.psychology.state(identity).grudge=22
        rep.notoriety=74
        tension=c.social.tension
        self.assertFalse(run.hypnotize(t))
        run.begin()
        self.assertTrue(run.hypnotize(t))
        self.assertEqual([c.social.participants[i].distrust[c.player_id] for i in c.npc_ids],[0,0,65,65])
        self.assertTrue(all(c.social.participants[i].distrust['other']==42 and c.psychology.state(i).grudge==22 for i in c.npc_ids))
        self.assertEqual(c.social.tension,tension)
        self.assertEqual(rep.notoriety,74)
        self.assertFalse(run.hypnotize(t))
        self.store.set_boosts(False)
        disabled=RunProgression(self.store); disabled.begin()
        self.assertFalse(disabled.hypnotize(t))


class BonusTests(unittest.TestCase):
    def test_every_boost_and_disabled(self):
        for i in range(1,11):
            b=Boosts(i,True)
            self.assertAlmostEqual(b.social('rumor'),1.05 if i>=2 else 1)
            for action in ('praise','reconcile','defend'):
                self.assertAlmostEqual(b.social(action),1.08 if i>=3 else 1)
            for action in ('truce','apologize'):
                self.assertAlmostEqual(b.social(action),1.15 if i>=7 else 1)
            for trick,unlock,bonus in [('peek',2,.05),('stack',4,.1),('expose',4,.1),('burn_swap',5,.1)]:
                self.assertAlmostEqual(b.stealth(trick,.5),.5-.5*bonus if i>=unlock else .5)
            self.assertAlmostEqual(b.reaction,1/1.05 if i>=3 else 1)
            self.assertAlmostEqual(b.window,(1.15 if i>=6 else 1)*(2.2 if i>=10 else 1))
            self.assertEqual(b.blunder(16),12 if i>=9 else 16)
            self.assertEqual(b.blunder(-1),-1)
        b=Boosts(10,False)
        self.assertEqual((b.social('rumor'),b.stealth('peek',.5),b.reaction,b.window,b.blunder(16)),(1,.5,1,1,16))

    def test_actual_blunder_and_dealer_detection(self):
        t,rep,_=fixture(); c=t.controller
        c.boosts=Boosts(9,True)
        p=c.social.participants[c.player_id]
        before=p.mistakes
        register_blunder(t,'check')
        self.assertEqual(p.mistakes-before,12)
        dealer=DealerSocial()
        before=p.mistakes
        dealer.penalize(t,rep,1,cheating=True)
        self.assertEqual(p.mistakes-before,18)
        # Construct a roll lying between original and improved detection odds.
        c.boosts=Boosts(1,False)
        npc=c.npc_ids[0]
        from solitaireplus.games.poker.wild_west_reactions import disposition_for
        prob=(.11+c.social.participants[npc].distrust[c.player_id]/250+rep.tension_with(npc)/300
              +dealer.grudges[npc]/160+dealer.caught[npc]*.07-p.trust/500)*disposition_for(t,npc).suspicion+.13
        prob=max(.04,min(.93,prob))
        improved=Boosts(4,True).stealth('stack',prob)
        self.assertLess(improved,prob)
        rng=Mock();rng.random.side_effect=[(prob+improved)/2,1.,1.,1.]
        self.assertEqual(dealer.notice(t,rep,rng,cheating=True,trick='stack'),1)
        c.boosts=Boosts(4,True)
        rng.random.side_effect=[(prob+improved)/2,1.,1.,1.]
        self.assertIsNone(dealer.notice(t,rep,rng,cheating=True,trick='stack'))

    def test_actual_social_and_repair(self):
        for action in ('rumor','defend','praise','reconcile'):
            deltas=[]
            for level in (1,10):
                t,_,_=fixture(); c=t.controller; a,b,*_=c.npc_ids
                c.boosts=Boosts(level,True)
                t.engine.npcs[0]['manipulability']=1.7
                world=SaloonSocial()
                _,_,delta=influence(t,world,action,a,b)
                deltas.append(abs(delta))
            self.assertGreaterEqual(deltas[1],deltas[0],action)
        for action in ('apologize','truce'):
            changes=[]
            for level in (1,10):
                t,_,_=fixture(); c=t.controller; a=c.npc_ids[0]
                c.boosts=Boosts(level,True)
                memory=c.psychology.state(a)
                memory.grudge=40; memory.fear=40; memory.frustration=40
                result=repair_relationship(t,action,a)
                self.assertTrue(result.accepted)
                changes.append(abs(result.distrust_delta))
            self.assertGreaterEqual(changes[1],changes[0],action)

    def test_intoxication_and_real_timing_stacking(self):
        self.assertEqual(intoxication_dexterity(0),(1,1))
        self.assertEqual(intoxication_dexterity(20),(1,1))
        self.assertEqual(intoxication_dexterity(100),(.55,1.45))
        self.assertAlmostEqual(intoxication_dexterity(75)[0],.70)
        self.assertAlmostEqual(intoxication_dexterity(75)[1],1.30)
        t,_,_=fixture(); c=t.controller; a=c.npc_ids[0]
        t.engine.npcs[0]['age']=80
        c.psychology.state(a).fear=60
        sober=c.effective_confrontation_profile(a)
        c.drinking.state(a).level=80
        c.boosts=Boosts(10,True)
        effective=c.effective_confrontation_profile(a)
        npc=c.effective_confrontation_profile(a,player_target=False)
        self.assertAlmostEqual(npc.reaction,sober.reaction*.65)
        self.assertAlmostEqual(effective.reaction,max(.25,npc.reaction/1.05))
        self.assertAlmostEqual(effective.aim_window,min(2.8,npc.aim_window*1.15*2.2))
        original=duel(profiles={0:sober}); rocket=duel(profiles={0:effective},expanded_window=True,rocket_launcher=True)
        self.assertGreater(rocket.target_time_limit_ms(0),original.target_time_limit_ms(0))
        self.assertGreater(rocket.hit_radius(0),original.hit_radius(0))
        self.assertLessEqual(rocket.hit_radius(0),160)
        # Spatial success genuinely changes while the shot still must be within the interval.
        x=rocket.target_positions()[0]+rocket.hit_radius(0)-1
        with patch.object(rocket,'crosshair_x',return_value=x):
            self.assertEqual(rocket.fire(100).outcome,'hit')
        with patch.object(original,'crosshair_x',return_value=x):
            self.assertEqual(original.fire(100).outcome,'miss')

    def test_npc_contest_weight_uses_alcohol_not_player_level(self):
        from solitaireplus.games.poker.wild_west_confrontations import ConfrontationProfile
        results=[]
        for level,alcohol in ((1,0),(10,0),(1,100),(10,100)):
            t,_,_=fixture();c=t.controller;a,b,*_=c.npc_ids
            c.boosts=Boosts(level,True)
            # Equal contenders so .45 chooses the first when sober, but not
            # when its existing contest weight is multiplied by .55.
            for i,identity in enumerate((a,b)):
                t.engine.npcs[i].update(disposition="Patient",aggression=1.,forgiveness=1.,impulsiveness=1.,courage=1.,suspicion=1.)
                c.confrontation_profiles[identity]=ConfrontationProfile()
            c.drinking.state(a).level=alcohol
            t.engine.hand_complete=True
            t.engine.current_actor=0
            drama=SaloonDrama()
            drama.pending=DramaEvent('standoff',a,b)
            with patch.object(drama.rng,'random',side_effect=[.999,.45]):
                result=drama.resolve(t,SaloonSocial())
            results.append(result.source==a)
        self.assertEqual(results,[True,True,False,False])

    def test_personal_miss_protection_not_timeout_or_unprovoked(self):
        d=duel(miss_protection=True)
        with patch.object(d,'crosshair_x',return_value=0):
            self.assertEqual(d.fire(100).outcome,'spared')
        self.assertTrue(d.spared)
        self.assertFalse(d.hit)
        self.assertEqual(d.ammo,5)
        self.assertEqual(d.fire(101).outcome,'ignored')
        for other in (duel(miss_protection=True,unprovoked=True),duel(miss_protection=False)):
            with patch.object(other,'crosshair_x',return_value=0):
                self.assertEqual(other.fire(100).outcome,'miss')
            self.assertFalse(other.spared)
        d=duel(miss_protection=True)
        self.assertEqual(d.fire(d.time_limit_ms()).outcome,'miss')
        self.assertFalse(d.spared)
        self.assertEqual(d.ammo,6)


def duel(**kwargs):
    args=dict(target_indices=[0],names={0:'Test'},aggressor='npc',started_ms=0,
              player_level=1,trust=50,tension=20,notoriety=0,ammo=6,unprovoked=False)
    args.update(kwargs)
    return Shootout(**args)


class CareerAndCosmeticTests(unittest.TestCase):
    def test_actual_calendar_across_years(self):
        from solitaireplus.career import calendar
        from solitaireplus.app import state
        from solitaireplus.career.alien_night import new_story,new_alien_story
        state_values=dict(career_bigfoot_story=new_story(),career_alien_story=new_alien_story())
        with patch.multiple(state,create=True,**state_values):
            for year in range(2025,2040):
                for month in range(1,13):
                    rows=calendar.build_default_career_schedule(year,month,1)
                    self.assertEqual(len(rows),30)
                    for key in ACTION_EVENTS:
                        self.assertEqual(sum(r.get('challenge_id')==key for r in rows),1)
                    self.assertLessEqual(sum(r.get('activity_type')=='challenge' and r.get('challenge_id') not in ACTION_EVENTS for r in rows),2)
                    self.assertEqual(sum(r['activity_type']=='work' for r in rows),6)
                    old=copy.deepcopy(rows)
                    schedule_action_events(rows,'challenge','round',1)
                    self.assertEqual(old,rows)
        self.assertTrue(event_warp.matches({'challenge_id':'wild_west_holdem'},'wild_west_holdem'))

    def test_existing_calendar_and_history(self):
        rows=[dict(day_number=i,activity_type='challenge',challenge_id='solitaire',completed=i<7) for i in range(1,31)]
        rows[2]['challenge_id']='dead_mans_hand'
        rows[18]['challenge_id']='dead_mans_hand'
        original=copy.deepcopy(rows[:12])
        schedule_action_events(rows,'challenge','round',13)
        self.assertEqual(rows[:12],original)
        self.assertEqual(sum(r.get('challenge_id')=='dead_mans_hand' for r in rows),1)
        self.assertEqual(sum(r.get('challenge_id')=='wild_west_holdem' for r in rows),1)
        self.assertFalse(any(r.get('challenge_id')=='solitaire' for r in rows[12:]))
        exhausted=[dict(day_number=1,activity_type='work',completed=True)]
        original=copy.deepcopy(exhausted)
        schedule_action_events(exhausted,'challenge','round',2)
        self.assertEqual(exhausted,original)

    def test_career_settlement_precancel_win_failure_and_identity(self):
        def make():
            return SimpleNamespace(current_profile_slot=1,career_year=2027,career_month=1,career_day_of_month=3,
                                   career_cash=5000,career_current_schedule=[{'day_number':3,'challenge_id':'wild_west_holdem'}])
        for won,change in ((True,WIN_CASH),(False,LOSS_CASH)):
            state=make(); token=create_token(state)
            advance=Mock(); reset=Mock(); obs=Mock()
            self.assertFalse(mark_attempt(state,token,lambda:False))
            self.assertNotIn('wild_west_attempt',state.career_current_schedule[0])
            self.assertTrue(mark_attempt(state,token,lambda:True))
            self.assertFalse(mark_attempt(state,token,lambda:True))
            self.assertTrue(settle(state,token,True,won,observe=obs,advance=advance,reset=reset))
            self.assertEqual(state.career_cash,5000+change)
            advance.assert_called_once_with(completed=won)
            self.assertFalse(settle(state,token,True,won,observe=obs,advance=advance,reset=reset))
            self.assertEqual(state.career_cash,5000+change)
        state=make(); token=create_token(state); advance=Mock(); reset=Mock(); obs=Mock()
        self.assertFalse(settle(state,token,False,False,observe=obs,advance=advance,reset=reset))
        advance.assert_not_called(); self.assertEqual(state.career_cash,5000)
        token=create_token(state); state.current_profile_slot=2
        self.assertFalse(settle(state,token,True,True,observe=obs,advance=advance,reset=reset))
        self.assertEqual(state.career_cash,5000)

    def test_interrupted_attempt_forfeit_once(self):
        from solitaireplus.games.poker.wild_west_career import forfeit_interrupted
        s=SimpleNamespace(current_profile_slot=1,career_year=2027,career_month=1,career_day_of_month=1,
                          career_cash=5000,career_current_schedule=[{'day_number':1,'challenge_id':'wild_west_holdem','wild_west_attempt':True}])
        self.assertTrue(forfeit_interrupted(s,Mock()))
        self.assertEqual(s.career_cash,5000+LOSS_CASH)
        self.assertFalse(forfeit_interrupted(s,Mock()))
        self.assertEqual(s.career_cash,5000+LOSS_CASH)

    def test_cosmetics_registration_reconstruction(self):
        from solitaireplus.profile import cosmetics
        from solitaireplus.app.settings import MENU_BACKGROUNDS,TITLES
        cosmetics.register_wild_west_cosmetics()
        for key,catalog in [('bg_cowboy',MENU_BACKGROUNDS),('bg_cowpoke',MENU_BACKGROUNDS),('title_the_good',TITLES)]:
            self.assertIn(key,catalog)
            self.assertIn('Wild West Level',catalog[key]['unlock_description'])
        self.assertIn('cursor_lasso',cosmetics.REWARD_CURSOR_IDS)
        bg={'bg_default'}; titles={'title_default'}; cursors={'cursor'}
        cosmetics.merge_wild_west_ownership(bg,titles,cursors,xp=600)
        self.assertEqual(bg,{'bg_default','bg_cowboy','bg_cowpoke'})
        self.assertEqual(titles,{'title_default','title_the_good'})
        self.assertEqual(cursors,{'cursor','cursor_lasso'})
        self.assertEqual(cosmetics.available_avatar_tops(['top_01','top_western_stars','top_gunslinger','top_tombstone'],600),['top_01','top_western_stars'])


try:
    import pygame
except ImportError:
    pygame=None


@unittest.skipIf(pygame is None,'pygame-ce not installed')
class NativeTests(unittest.TestCase):
    def test_progression_menu_reward_screen_and_hypnotize_hitbox(self):
        from solitaireplus.games.poker.wild_west_dealing_ui import (DealerPanel,BOOST_BUTTON,REWARDS_BUTTON,
            SETUP_PANEL,STYLE_RECTS,DESCRIPTION_RECT,SETUP_BACK)
        from solitaireplus.games.poker.wild_west_presentation import (CHAT_PANEL,TABLE_RECTS,HYPNOTIZE_RECT,get_chat_at,draw_dialogue_menu)
        with tempfile.TemporaryDirectory() as directory:
            store=ProgressionStore(Path(directory)/'test.json')
            pane=DealerPanel(); t,rep,_=fixture(); game=t.engine
            game.dealing_style='automatic'
            progress=RunProgression(store); game.wild_west_progression=progress
            pygame.font.init()
            surface=pygame.Surface((1366,768))
            for rect in (BOOST_BUTTON,REWARDS_BUTTON):
                self.assertTrue(SETUP_PANEL.contains(rect))
                self.assertFalse(any(rect.colliderect(other) for other in [*STYLE_RECTS.values(),DESCRIPTION_RECT,SETUP_BACK]))
            self.assertFalse(BOOST_BUTTON.colliderect(REWARDS_BUTTON))
            self.assertTrue(CHAT_PANEL.contains(HYPNOTIZE_RECT))
            self.assertFalse(any(HYPNOTIZE_RECT.colliderect(r) for r in TABLE_RECTS.values()))
            self.assertEqual(get_chat_at(HYPNOTIZE_RECT.center,mode='table'),('table_action','hypnotize'))
            pane.render_setup(surface,None,game)
            pane.render_rewards(surface,None,game)
            t.controller.progression=progress
            draw_dialogue_menu(surface,t,None,0,True,mode='table',reputation=rep)

    def test_production_settlement_elimination_and_miss(self):
        from solitaireplus.games.poker import wild_west_screen as screen
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'test.json'
            path.write_text('{"xp":400}')
            store=ProgressionStore(path)
            t,rep,_=fixture()
            progress=RunProgression(store)
            progress.begin()
            run=screen.SaloonRun(t,progression=progress,reputation=rep,started=True)
            with patch.object(screen._runtime,'run',run), patch.object(screen,'_sound'), patch.object(screen,'_announce'), patch.object(screen,'_log'), patch.object(screen,'_optional_west_sound'), patch.object(pygame.time,'get_ticks',return_value=100):
                t.engine.hand_complete=True
                t.engine.winner_indexes=[0]
                screen._report_settlement()
                screen._report_settlement()
                self.assertEqual(store.read()['xp'],410)
                t.engine.hand_complete=False
                run.duel=duel(miss_protection=True)
                with patch.object(run.duel,'crosshair_x',return_value=0):
                    screen._fire_duel()
                screen._resolve_duel()
                self.assertTrue(progress.miss_used)
                self.assertFalse(run.dead)
                self.assertFalse(t.engine.npc_busted[0])
                self.assertEqual(store.read()['xp'],410)
                t.engine.npc_busted[1:]=[True,True,True]
                for identity in t.controller.npc_ids[1:]:
                    t.controller.social.participants[identity].alive=False
                t.engine.current_actor=0
                run.duel=duel()
                with patch.object(run.duel,'crosshair_x',return_value=683):
                    screen._fire_duel()
                    screen._fire_duel()
                screen._resolve_duel()
                self.assertTrue(run.victory)
                self.assertTrue(t.engine.npc_busted[0])
                self.assertEqual(store.read()['xp'],560)
                self.assertFalse(run.dead)

    def test_screen_exit_routes_by_token(self):
        from solitaireplus.games.poker import wild_west_screen as screen
        from solitaireplus.app import state
        with tempfile.TemporaryDirectory() as directory:
            t,rep,_=fixture()
            run=screen.SaloonRun(t,progression=RunProgression(ProgressionStore(Path(directory)/'test.json')))
            with patch.object(screen._runtime,'run',run), patch.object(screen,'_reset_ui'), patch.object(screen,'free_play',SimpleNamespace(leave_free_play_game=Mock())), patch.object(state,'current_state','test',create=True), patch('solitaireplus.games.poker.wild_west_career.finish') as finish:
                screen._exit()
                finish.assert_not_called()
            token=object(); run.career_event=token
            with patch.object(screen._runtime,'run',run), patch.object(screen,'_reset_ui'), patch.object(screen,'free_play',SimpleNamespace(leave_free_play_game=Mock())), patch('solitaireplus.games.poker.wild_west_career.finish') as finish:
                screen._exit()
                finish.assert_called_once_with(token,False,False)
                screen.free_play.leave_free_play_game.assert_not_called()

    def test_named_avatar_assets_and_layering(self):
        from solitaireplus.profile.avatar import load_avatar_bank,avatar_options
        from solitaireplus.profile.cosmetics import available_avatar_tops
        from solitaireplus.profile import profile_editor
        from solitaireplus.app import state
        pygame.font.init()
        with tempfile.TemporaryDirectory() as directory:
            folder=Path(directory)/'tops';folder.mkdir()
            top=pygame.Surface((300,360),pygame.SRCALPHA);top.fill((0,0,0,0));top.set_at((5,5),(220,30,20,255))
            for name in ['top_01','top_western_stars','top_gunslinger','top_tombstone']:
                pygame.image.save(top,str(folder/(name+'.png')))
            bank=load_avatar_bank('tops',directory)
            self.assertEqual(avatar_options(bank),['top_01','top_western_stars','top_gunslinger','top_tombstone'])
            self.assertEqual(available_avatar_tops(avatar_options(bank),699),['top_01','top_western_stars'])
            base=pygame.Surface((300,360),pygame.SRCALPHA);base.fill((20,40,60,255))
            fake=SimpleNamespace(avatar_bases={'base_01':base},avatar_eyes={},avatar_hair={},avatar_glasses={},avatar_tops=bank)
            with patch.object(profile_editor,'assets',fake),patch.multiple(state,selected_avatar_base='base_01',
                    selected_avatar_eyes=None,selected_avatar_hair=None,selected_avatar_glasses=None,selected_avatar_top='top_western_stars'):
                layered=profile_editor.get_profile_avatar()
                self.assertEqual(layered.get_at((5,5)),pygame.Color(220,30,20,255))
                self.assertEqual(layered.get_at((6,6)),pygame.Color(20,40,60,255))
