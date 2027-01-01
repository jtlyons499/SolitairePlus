"""The F10 debug menu screen (moved out of legacy.py)."""
from types import SimpleNamespace
from solitaireplus.career import correspondence
from solitaireplus.debug.menu import ACTION_ACE_INVADERS
from solitaireplus.debug.menu import ACTION_ACHIEVEMENT_TEST
from solitaireplus.debug.menu import ACTION_ADD_CASH
from solitaireplus.debug.menu import ACTION_ADD_PRODIGY
from solitaireplus.debug.menu import ACTION_ADD_PROSPECT
from solitaireplus.debug.menu import ACTION_ADD_RATING
from solitaireplus.debug.menu import ACTION_ADD_XP
from solitaireplus.debug.menu import ACTION_ADVANCE_CAREER_DAY
from solitaireplus.debug.menu import ACTION_ARCADE_NIGHT
from solitaireplus.debug.menu import ACTION_BANGO
from solitaireplus.debug.menu import ACTION_BATTLE_BOSSES
from solitaireplus.debug.menu import ACTION_BLACKJACK
from solitaireplus.debug.menu import ACTION_BLIND_MANS_BLUFF
from solitaireplus.debug.menu import ACTION_CAREER_HUB
from solitaireplus.debug.menu import ACTION_CAREER_YEAR
from solitaireplus.debug.menu import ACTION_CASINO_NIGHT
from solitaireplus.debug.menu import ACTION_CASUAL_CARDS
from solitaireplus.debug.menu import ACTION_CHALLENGE_ALL_OR_NOTHING
from solitaireplus.debug.menu import ACTION_STANDARD, ACTION_YUKON, ACTION_STALACTITES
from solitaireplus.debug.menu import ACTION_CHALLENGE_DRAW_3
from solitaireplus.debug.menu import ACTION_CHALLENGE_NO_HINTS
from solitaireplus.debug.menu import ACTION_CHALLENGE_NO_UNDO
from solitaireplus.debug.menu import ACTION_CLOSE
from solitaireplus.debug.menu import ACTION_CRAZY_EIGHTS
from solitaireplus.debug.menu import ACTION_DEAD_MANS_HAND, ACTION_DEAD_MANS_HAND_DEBUG
from solitaireplus.debug.menu import ACTION_FARO
from solitaireplus.debug.menu import ACTION_FIVE_CARD_DRAW
from solitaireplus.debug.menu import ACTION_FIVE_O_POKER
from solitaireplus.debug.menu import ACTION_HEAD_TO_HEAD
from solitaireplus.debug.menu import ACTION_HORSE_RACES
from solitaireplus.debug.menu import ACTION_KING_PONG
from solitaireplus.debug.menu import ACTION_ADD_FANS
from solitaireplus.debug.menu import ACTION_ADD_LEVEL
from solitaireplus.debug.menu import ACTION_ADD_TEN_LEVELS
from solitaireplus.debug.menu import ACTION_LEVEL_MAX
from solitaireplus.debug.menu import ACTION_NEW_CAREER_MONTH
from solitaireplus.debug.menu import ACTION_POKER_NIGHT
from solitaireplus.debug.menu import ACTION_ROULETTE
from solitaireplus.debug.menu import ACTION_SCORE_FOUR_COMPETITIVE
from solitaireplus.debug.menu import ACTION_SCORE_FOUR_SOLO
from solitaireplus.debug.menu import ACTION_SEVEN_CARD_STUD
from solitaireplus.debug.menu import ACTION_SUB_RATING
from solitaireplus.debug.menu import ACTION_SUIT_SNAKE
from solitaireplus.debug.menu import ACTION_TEXAS_HOLDEM
from solitaireplus.debug.menu import ACTION_WIN_SOLITAIRE_ROUND
from solitaireplus.debug.menu import ACTION_ZERO_CASH
from solitaireplus.debug.menu import CAREER_HUB_JUMP_ACTIONS as DEBUG_CAREER_HUB_JUMP_ACTIONS
from solitaireplus.debug.menu import LAUNCH_ACTIONS as DEBUG_LAUNCH_ACTIONS
from solitaireplus.app.settings import LEVEL_XP_THRESHOLDS
from solitaireplus.debug.menu import draw_debug_menu
from solitaireplus.debug.game_mode import end_debug_game_mode
from solitaireplus.debug.menu import get_debug_action
from solitaireplus.debug.menu import is_minigame_category_action
import pygame
from solitaireplus.debug.menu import show_debug_message
from solitaireplus.app import state
from solitaireplus.app import state_names
from solitaireplus.debug.menu import toggle_minigame_category
from solitaireplus.app.lazy import lazy
game_screen = lazy("solitaireplus.games.dead_mans_hand.game_screen")
actions = lazy("solitaireplus.debug.actions")
game_globals = lazy("solitaireplus.app.game_globals")
window = lazy("solitaireplus.app.window")
sounds = lazy("solitaireplus.app.sounds")
panels = lazy("solitaireplus.ui.panels")
leveling = lazy("solitaireplus.profile.leveling")
horse_races_screen = lazy("solitaireplus.games.casino.horse_races_screen")
fonts = lazy("solitaireplus.app.fonts")
five_o_screen = lazy("solitaireplus.games.poker.five_o_screen")
faro_screen = lazy("solitaireplus.games.casino.faro_screen")
calendar = lazy("solitaireplus.career.calendar")
buttons = lazy("solitaireplus.ui.buttons")
blind_mans_bluff_screen = lazy("solitaireplus.games.poker.blind_mans_bluff_screen")
solitaire_screen = lazy("solitaireplus.games.solitaire.screen")


def _debug_cash_minimum(action):
    # Shared poker minimum is $100; Faro and Horse Races require $10.
    # Both F10 DMH launchers are practice runs; no career stake or penalty.
    if action in (ACTION_POKER_NIGHT, ACTION_CASUAL_CARDS, ACTION_CASINO_NIGHT,
                  ACTION_TEXAS_HOLDEM, ACTION_FIVE_CARD_DRAW, ACTION_SEVEN_CARD_STUD,
                  ACTION_FIVE_O_POKER, ACTION_BLIND_MANS_BLUFF):
        return 100
    if action in (ACTION_FARO, ACTION_HORSE_RACES, ACTION_BLACKJACK, ACTION_ROULETTE):
        return 10
    return 0



_modal = SimpleNamespace(amount=None)

def _open_amount(title, prompt, initial, minimum, maximum, callback):
    if getattr(state, "free_play_snapshot", None) is not None:
        show_debug_message("Exit Free Play before changing profile progression.")
        return
    _modal.amount = dict(title=title, prompt=prompt, text=str(int(initial)),
                         minimum=minimum, maximum=maximum, callback=callback,
                         selected=True, error="")

def _amount_rects():
    panel = pygame.Rect(0, 0, 560, 290)
    panel.center = window.game_surface.get_rect().center
    return panel, pygame.Rect(panel.x+45,panel.y+112,470,48), pygame.Rect(panel.x+45,panel.bottom-65,220,42), pygame.Rect(panel.right-265,panel.bottom-65,220,42)

def _amount_event(event):
    m = _modal.amount
    _, field, cancel, confirm = _amount_rects()
    submit = False
    if event.type == pygame.KEYDOWN:
        if event.key in (pygame.K_ESCAPE, pygame.K_F10):
            _modal.amount = None
            return
        if event.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
            submit = True
        elif event.key == pygame.K_a and event.mod & pygame.KMOD_CTRL:
            m['selected'] = True
        elif event.key == pygame.K_BACKSPACE:
            m['text'] = '' if m['selected'] else m['text'][:-1]
            m['selected'] = False
        elif event.unicode and event.unicode in '0123456789':
            m['text'] = ('' if m['selected'] else m['text']) + event.unicode
            m['text'] = m['text'][:12]
            m['selected'] = False
    elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
        pos = state.game_mouse_pos
        if pos is not None:
            if cancel.collidepoint(pos):
                _modal.amount = None
                return
            if field.collidepoint(pos): m['selected'] = True
            submit = confirm.collidepoint(pos)
    if submit:
        try: value = int(m['text'])
        except ValueError: value = -1
        if not m['minimum'] <= value <= m['maximum']:
            m['error'] = f"Enter {m['minimum']:,} to {m['maximum']:,}."
            return
        _modal.amount = None
        m['callback'](value)

def _draw_amount():
    m = _modal.amount
    if m is None: return
    surface = window.game_surface
    shade = pygame.Surface(surface.get_size(), pygame.SRCALPHA)
    shade.fill((0,0,0,165))
    surface.blit(shade,(0,0))
    panel, field, cancel, confirm = _amount_rects()
    pygame.draw.rect(surface,(240,239,229),panel,border_radius=10)
    pygame.draw.rect(surface,(130,94,57),panel,3,border_radius=10)
    def label(text, font, color, center):
        img=font.render(text,True,color)
        surface.blit(img,img.get_rect(center=center))
    label(m['title'].upper(),fonts.option_label_font,(30,30,30),(panel.centerx,panel.y+32))
    label(m['prompt'],fonts.difficulty_detail_font,(30,30,30),(panel.centerx,panel.y+82))
    pygame.draw.rect(surface,(255,255,255),field,border_radius=5)
    pygame.draw.rect(surface,(90,130,180) if m['selected'] else (90,90,90),field,2,border_radius=5)
    label(m['text'] or '|',fonts.option_label_font,(20,20,20),field.center)
    label(m['error'],fonts.difficulty_detail_font,(170,30,30),(panel.centerx,panel.y+183))
    buttons.draw_menu_button(cancel,'Cancel',state.game_mouse_pos,font=fonts.difficulty_detail_font)
    buttons.draw_menu_button(confirm,'Confirm',state.game_mouse_pos,font=fonts.difficulty_detail_font)

def solitaire_win_available():
    """The 'Win this Solitaire round' button works only when the menu was opened from the
    Solitaire table (D1), and not while its 'Restart this hand?' prompt is open (that prompt
    swallowed the old F8 key too)."""
    return (state.debug_previous_state == state_names.STATE_PLAYING
            and not solitaire_screen.solitaire_restart_prompt.open)


def handle_event(event):
    """Old main-loop event branch for STATE_DEBUG_MENU."""
    from solitaireplus.debug import scribe_tools
    if scribe_tools.is_open():
        scribe_tools.handle_event(event)
        return
    if _modal.amount is not None:
        _amount_event(event)
        return

    if (
            event.type == pygame.MOUSEBUTTONDOWN
            and event.button == 1
            and state.game_mouse_pos is not None
    ):

        debug_action = (
            get_debug_action(
                state.game_mouse_pos
            )
        )

        # Every button that launches a game, night or career screen ends a running Free Play
        # sandbox first, so no later Career save (hub actions, the event select's Return...)
        # writes the sandbox cash (B21). The menu's own controls and Close keep the sandbox.
        from solitaireplus.games.poker import holdem_screen
        practice_active = getattr(holdem_screen.texas_holdem_game, "playoff_debug_context", None) is not None
        if practice_active and debug_action != ACTION_CLOSE and not is_minigame_category_action(debug_action):
            show_debug_message("Close F10 and finish the practice round first.")
            return
        if isinstance(debug_action, str) and debug_action.startswith("playoff_practice_"):
            if state.debug_previous_state not in (state_names.STATE_MENU, state_names.STATE_CAREER_HUB):
                show_debug_message("Open Playoffs practice from Main Menu or Career Hub.")
                return
        if debug_action == "generate_duel_invitation" and (
                state.debug_previous_state != state_names.STATE_CAREER_HUB
                or state.guest_mode or state.current_profile_slot is None):
            show_debug_message("Open F10 from a saved career hub.")
            return
        if debug_action in DEBUG_LAUNCH_ACTIONS:
            left_free_play = actions.debug_end_free_play_sandbox()
            # Only fund explicit game/night launches from outside Free Play.
            # Restoring a sandbox must never silently grant profile cash.
            minimum = _debug_cash_minimum(debug_action)
            if not left_free_play and minimum and state.career_cash < minimum:
                state.career_cash = minimum

        # A jump to the Career Hub also leaves the "debug" mode of a debug night the player
        # did not end, so the real hub never runs in "debug" mode (B22).
        if debug_action in DEBUG_CAREER_HUB_JUMP_ACTIONS:
            end_debug_game_mode()
            # The hub only runs Career nights: a mode left over from the main menu (None) would
            # record no results, like "debug".
            if state.current_game_mode != "career":
                state.current_game_mode = "career"

        # ==========================================
        # Expandable Minigames navigation
        # ==========================================

        if is_minigame_category_action(debug_action):
            sounds.audio.play_sound("button_click")
            toggle_minigame_category(debug_action)

        # ==========================================
        # Career / event navigation
        # ==========================================

        elif debug_action == "scribe_tools":
            from solitaireplus.debug import scribe_tools
            scribe_tools.open_tools()

        elif debug_action == "generate_duel_invitation":
            from solitaireplus.career import duels
            import solitaireplus.career.career_saving as career_saving
            from solitaireplus.npc.manager import NPCS
            if (state.debug_previous_state != state_names.STATE_CAREER_HUB
                    or state.guest_mode or state.current_profile_slot is None):
                show_debug_message("Open F10 from a saved career hub.")
            elif duels.debug_invite(state,NPCS,game=duels.debug_game(pygame.key.get_mods(), pygame.KMOD_SHIFT, pygame.KMOD_CTRL, pygame.KMOD_ALT)):
                career_saving.auto_save_career()
                show_debug_message("Duel invitation delivered to your email.")
            else:
                show_debug_message("No eligible opponent or insufficient cash.")

        elif debug_action == ACTION_CAREER_HUB:
            sounds.audio.play_sound("button_click")
            state.current_state = state_names.STATE_CAREER_HUB

        elif debug_action == ACTION_CASUAL_CARDS:
            sounds.audio.play_sound("button_click")
            actions.debug_open_casual_cards()

        elif debug_action == ACTION_POKER_NIGHT:
            sounds.audio.play_sound("button_click")
            actions.debug_open_poker_night()

        elif debug_action == ACTION_CASINO_NIGHT:
            sounds.audio.play_sound("button_click")
            actions.debug_open_casino_night()

        elif debug_action == ACTION_HEAD_TO_HEAD:
            sounds.audio.play_sound("button_click")
            actions.debug_open_head_to_head()

        elif debug_action == ACTION_ADVANCE_CAREER_DAY:
            sounds.audio.play_sound("button_click")
            calendar.advance_career_day(
                completed=False
            )
            state.current_state = state_names.STATE_CAREER_HUB

        elif debug_action == ACTION_NEW_CAREER_MONTH:
            sounds.audio.play_sound("button_click")
            actions.debug_start_next_career_month()
            state.current_state = state_names.STATE_CAREER_HUB

        elif debug_action in (ACTION_ADD_PROSPECT, ACTION_ADD_PRODIGY):
            sounds.audio.play_sound("button_click")
            actions.debug_add_career_prospect(prodigy=debug_action == ACTION_ADD_PRODIGY)

        elif debug_action == ACTION_CAREER_YEAR:
            sounds.audio.play_sound("button_click")
            actions.debug_advance_career_year()
            state.current_state = state_names.STATE_CAREER_HUB

        # ==========================================
        # Solitaire challenges
        # ==========================================

        elif debug_action == ACTION_STANDARD:
            sounds.audio.play_sound("button_click")
            actions.debug_open_solitaire_challenge(None)

        elif debug_action in (ACTION_YUKON, ACTION_STALACTITES):
            sounds.audio.play_sound("button_click")
            actions.debug_open_solitaire_variant("yukon" if debug_action == ACTION_YUKON else "stalactites")

        elif debug_action == ACTION_CHALLENGE_DRAW_3:
            sounds.audio.play_sound("button_click")
            actions.debug_open_solitaire_challenge(
                "draw_3"
            )

        elif debug_action == ACTION_CHALLENGE_NO_UNDO:
            sounds.audio.play_sound("button_click")
            actions.debug_open_solitaire_challenge(
                "no_undo"
            )

        elif debug_action == ACTION_CHALLENGE_NO_HINTS:
            sounds.audio.play_sound("button_click")
            actions.debug_open_solitaire_challenge(
                "no_hints"
            )

        elif debug_action == ACTION_CHALLENGE_ALL_OR_NOTHING:
            sounds.audio.play_sound("button_click")
            actions.debug_open_solitaire_challenge(
                "all_or_nothing"
            )

        elif debug_action == ACTION_WIN_SOLITAIRE_ROUND:
            # The designer's instant win (was the Solitaire F8 key, D1): back to the table, then
            # win the round. Opened from anywhere else, the button is disabled.
            if solitaire_win_available():
                sounds.audio.play_sound("button_click")
                actions.close_debug_menu()
                solitaire_screen.instant_win_round()

        # ==========================================
        # Minigames
        # ==========================================

        elif debug_action == ACTION_ARCADE_NIGHT:
            sounds.audio.play_sound("button_click")
            actions.debug_open_arcade_night()

        elif debug_action == ACTION_KING_PONG:
            sounds.audio.play_sound("button_click")
            actions.debug_open_king_pong()

        elif debug_action == ACTION_BATTLE_BOSSES:
            sounds.audio.play_sound("button_click")
            actions.debug_open_battle_bosses()

        elif debug_action == ACTION_ACE_INVADERS:
            sounds.audio.play_sound("button_click")
            actions.debug_open_ace_invaders()

        elif debug_action == ACTION_SUIT_SNAKE:
            sounds.audio.play_sound("button_click")
            actions.debug_open_suit_snake()

        elif debug_action == ACTION_DEAD_MANS_HAND_DEBUG:
            sounds.audio.play_sound("button_click")
            game_screen.start_dead_mans_hand_debug()

        elif debug_action == ACTION_DEAD_MANS_HAND:
            sounds.audio.play_sound("button_click")
            game_screen.start_dead_mans_hand(return_state=state_names.STATE_DEBUG_MENU)

        elif debug_action == ACTION_SCORE_FOUR_SOLO:
            sounds.audio.play_sound("button_click")
            actions.debug_open_score_four_solo()

        elif debug_action == ACTION_SCORE_FOUR_COMPETITIVE:
            sounds.audio.play_sound("button_click")
            actions.debug_open_score_four_competitive()

        elif debug_action == ACTION_CRAZY_EIGHTS:
            sounds.audio.play_sound("button_click")
            actions.debug_open_crazy_eights()

        elif debug_action == ACTION_BANGO:
            sounds.audio.play_sound("button_click")
            actions.debug_open_bango()

        elif debug_action == ACTION_FARO:
            sounds.audio.play_sound("button_click")
            if state.career_cash < 10:
                show_debug_message("Add cash to play")
            else:
                actions.debug_open_faro()

        elif debug_action == ACTION_FIVE_O_POKER:
            sounds.audio.play_sound("button_click")
            if not actions.debug_open_five_o_poker():
                show_debug_message("Add cash to play")

        elif debug_action == ACTION_BLIND_MANS_BLUFF:
            sounds.audio.play_sound("button_click")
            if not actions.debug_open_blind_mans_bluff():
                show_debug_message("Add cash to play")

        elif debug_action == ACTION_BLACKJACK:
            sounds.audio.play_sound("button_click")
            actions.debug_open_blackjack()

        elif debug_action == ACTION_ROULETTE:
            sounds.audio.play_sound("button_click")
            actions.debug_open_roulette()

        elif debug_action == ACTION_HORSE_RACES:
            sounds.audio.play_sound("button_click")
            if state.career_cash < 10:
                show_debug_message("Add cash to play")
            else:
                actions.debug_open_horse_races()

        elif isinstance(debug_action, str) and debug_action.startswith("playoff_practice_"):
            sounds.audio.play_sound("button_click")
            if not holdem_screen.start_debug_poker_playoffs(int(debug_action.rsplit("_", 1)[1])):
                show_debug_message("Playoffs practice unavailable.")

        elif debug_action == ACTION_TEXAS_HOLDEM:
            sounds.audio.play_sound("button_click")
            actions.open_debug_poker_npc_select("texas_holdem")

        elif debug_action == ACTION_FIVE_CARD_DRAW:
            sounds.audio.play_sound("button_click")
            actions.open_debug_poker_npc_select("five_card_draw")

        elif debug_action == ACTION_SEVEN_CARD_STUD:
            sounds.audio.play_sound("button_click")
            actions.open_debug_poker_npc_select("seven_card_stud")

        # ==========================================
        # Progression controls
        # ==========================================

        elif debug_action in (ACTION_ADD_CASH, ACTION_ADD_LEVEL, ACTION_ADD_RATING, ACTION_SUB_RATING, ACTION_ADD_XP, ACTION_ADD_FANS):
            sounds.audio.play_sound("button_click")
            def apply(amount):
                if debug_action == ACTION_ADD_CASH:
                    correspondence.observe_cash(state)
                    state.career_cash = amount
                    correspondence.observe_cash(state, 'Debug adjustments')
                    show_debug_message(f"Profile cash set to ${amount:,}")
                elif debug_action == ACTION_ADD_LEVEL:
                    actions.debug_set_player_level(amount)
                    show_debug_message(f"Profile level: {state.player_level}")
                elif debug_action in (ACTION_ADD_RATING, ACTION_SUB_RATING):
                    actions.adjust_debug_ratings(-amount if debug_action == ACTION_SUB_RATING else amount)
                    show_debug_message(f"Rating: {state.career_rating:,.0f}")
                elif debug_action == ACTION_ADD_XP:
                    leveling.add_player_xp(amount, boost=False)
                    show_debug_message(f"XP: {state.player_xp:,} / Level: {state.player_level}")
                elif debug_action == ACTION_ADD_FANS:
                    from solitaireplus.career import career_rewards
                    career_rewards.award_career_fans(amount, "Debug fan grant")
                    show_debug_message(f"Fans: {state.career_fans:,}")
            if debug_action == ACTION_ADD_FANS and state.current_game_mode not in ("career", "head_to_head"):
                show_debug_message("Open Career to add fans.")
                return
            config = {
                ACTION_ADD_CASH: ("Set Profile Cash", "Desired total cash balance:", state.career_cash, 0, 999999999999),
                ACTION_ADD_LEVEL: ("Set Profile Level", "Desired level:", state.player_level, 1, max(LEVEL_XP_THRESHOLDS)),
                ACTION_ADD_RATING: ("Add Rating", "Amount to increase each category:", 100, 1, 999999999),
                ACTION_SUB_RATING: ("Lower Rating", "Amount to decrease each category:", 100, 1, 999999999),
                ACTION_ADD_XP: ("Add XP", "XP to add:", 1000, 1, 999999999),
                ACTION_ADD_FANS: ("Add Fans", "Fans to add:", 100000, 1, 999999999),
            }
            _open_amount(*config[debug_action], apply)

        elif debug_action == ACTION_LEVEL_MAX:
            sounds.audio.play_sound("button_click")
            if getattr(state, "free_play_snapshot", None) is not None:
                show_debug_message("Exit Free Play before unlocking everything.")
                return
            actions.debug_set_player_level(max(LEVEL_XP_THRESHOLDS))
            from solitaireplus.debug.unlocks import debug_unlock_everything
            from solitaireplus.profile.achievements import ACHIEVEMENT_DEFINITIONS
            unlock_summary = debug_unlock_everything(game_globals.game_namespace())
            unlocked = state.achievement_state.setdefault("unlocked", [])
            for definition in ACHIEVEMENT_DEFINITIONS:
                if definition["id"] not in unlocked:
                    unlocked.append(definition["id"])
            from solitaireplus.career import career_saving
            career_saving.auto_save_career()
            show_debug_message("Max level + all current unlocks enabled")
            print("Level:", state.player_level, "Unlocks:", unlock_summary)

        # ==========================================
        # Close
        # ==========================================

        elif debug_action == ACTION_CLOSE:
            sounds.audio.play_sound("button_click")
            actions.close_debug_menu()   # like F10: back, recapturing the mouse in Dead Man's Hand (B59)

    return


def draw():
    """Old draw-chain branch for STATE_DEBUG_MENU."""

    draw_debug_menu(

        window.game_surface,

        state.game_mouse_pos,

        panels.draw_submenu_background,

        panels.draw_submenu_title,

        buttons.draw_menu_button,

        fonts.option_label_font,

        fonts.difficulty_detail_font,

        solitaire_win_available=solitaire_win_available(),

    )


    _draw_amount()
    from solitaireplus.debug import scribe_tools
    scribe_tools.draw()


# The old loop drew this screen in its second draw chain (see app/loop.py).
DRAWS_LATE = True

# Batch 12.0.2

# Batch 12.0.3

# Batch 12.0.4
