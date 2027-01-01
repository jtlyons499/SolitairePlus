"""Dead Man's Hand screen (moved out of legacy.py)."""
from solitaireplus.career import correspondence
from solitaireplus.games.dead_mans_hand.game import DeadMansHandGame
from solitaireplus.games.dead_mans_hand.levels import LEVELS
import pygame
from solitaireplus.games.dead_mans_hand import difficulty, local_controls
from solitaireplus.app import state
from solitaireplus.app import state_names
from solitaireplus.app.lazy import lazy
window = lazy("solitaireplus.app.window")
sounds = lazy("solitaireplus.app.sounds")


dead_mans_hand_game = DeadMansHandGame()


def start_dead_mans_hand(return_state=None, difficulty_name=None):
    """Launch the isolated raycaster prototype without attaching it to a Night."""

    state.dead_mans_hand_return_state = return_state or state_names.STATE_DEBUG_MENU
    dead_mans_hand_game.mouse_sensitivity = local_controls.load()
    dead_mans_hand_game.singleplayer_paused = False
    dead_mans_hand_game.singleplayer_career = (state.current_game_mode == "career"
        and state.dead_mans_hand_return_state == state_names.STATE_CAREER_HUB)
    dead_mans_hand_game.head_bob_enabled = False
    dead_mans_hand_game.head_bob_offset = 0.0
    dead_mans_hand_game.singleplayer_selecting = True
    dead_mans_hand_game.singleplayer_debug_selecting = False
    dead_mans_hand_game.singleplayer_result = None
    dead_mans_hand_game.release_mouse()
    if difficulty_name is not None:
        _begin_difficulty(difficulty_name)
    state.current_state = state_names.STATE_DEAD_MANS_HAND


def exit_dead_mans_hand():
    dead_mans_hand_game.environment_audio.stop()
    dead_mans_hand_game.release_mouse()
    game = dead_mans_hand_game
    game.singleplayer_paused = False
    destination = state.dead_mans_hand_return_state or state_names.STATE_DEBUG_MENU
    if getattr(game, "singleplayer_career", False):
        change = _capture_result()
        game.singleplayer_career = False
        correspondence.observe_cash(state)
        state.career_cash += change
        correspondence.observe_cash(state, "Dead Man's Hand")
        from solitaireplus.career import calendar
        calendar.reset_career_hub_runtime()
        calendar.advance_career_day(completed=bool(game.prototype_complete))
    elif destination == state_names.STATE_FREE_PLAY_SELECT:
        from solitaireplus.menus import free_play_select
        free_play_select.finish_free_play_sandbox()
    state.current_state = destination






def start_dead_mans_hand_debug():
    """Open a local level picker, with no career event or rewards."""
    start_dead_mans_hand(return_state=state_names.STATE_DEBUG_MENU)
    game = dead_mans_hand_game
    game.singleplayer_debug_selecting = True
    game.singleplayer_debug_difficulty = "Easy"


def _debug_level_rects():
    return [(index, pygame.Rect(255 + (index % 2) * 440,
                                222 + (index // 2) * 70, 416, 58))
            for index in range(len(LEVELS))]


def _debug_difficulty_rect():
    return pygame.Rect(423, 143, 520, 56)


def _draw_debug_levels():
    game = dead_mans_hand_game
    surface = window.game_surface
    surface.fill((20, 24, 29))
    title = game._font(40, True).render("DEAD MAN'S HAND DEBUG", True, (245, 228, 191))
    surface.blit(title, title.get_rect(center=(683, 61)))
    font = game._font(25, True)
    small = game._font(19, False)

    def button(rect, label):
        hover = state.game_mouse_pos is not None and rect.collidepoint(state.game_mouse_pos)
        pygame.draw.rect(surface, (65, 85, 73) if hover else (38, 48, 51), rect, border_radius=8)
        pygame.draw.rect(surface, (173, 170, 150), rect, 2, border_radius=8)
        text = font.render(label, True, (240, 235, 218))
        surface.blit(text, text.get_rect(center=rect.center))

    hint = small.render("Choose any campaign level | All weapons | No career rewards", True, (220, 225, 220))
    surface.blit(hint, hint.get_rect(center=(683, 110)))
    button(_debug_difficulty_rect(), "Difficulty: " + game.singleplayer_debug_difficulty + " (click to change)")
    for index, rect in _debug_level_rects():
        button(rect, f"{index + 1}. {LEVELS[index]['name']}")
    hint = small.render("ESC: Back | F3 during gameplay: Performance diagnostics", True, (220, 225, 220))
    surface.blit(hint, hint.get_rect(center=(683, 650)))


def _begin_debug_level(index):
    game = dead_mans_hand_game
    if not getattr(game, "singleplayer_debug_selecting", False) or type(index) is not int or not 0 <= index < len(LEVELS):
        return False
    game.singleplayer_career = False
    return _begin_difficulty(game.singleplayer_debug_difficulty, debug_level=index)


def _handle_debug_levels(event):
    game = dead_mans_hand_game
    if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
        game.singleplayer_selecting = False
        game.singleplayer_debug_selecting = False
        game.singleplayer_career = False
        exit_dead_mans_hand()
        return
    if event.type != pygame.MOUSEBUTTONDOWN or event.button != 1 or state.game_mouse_pos is None:
        return
    if _debug_difficulty_rect().collidepoint(state.game_mouse_pos):
        names = list(difficulty.PRESETS)
        game.singleplayer_debug_difficulty = names[(names.index(game.singleplayer_debug_difficulty) + 1) % len(names)]
        sounds.audio.play_sound("button_click")
        return
    for index, rect in _debug_level_rects():
        if rect.collidepoint(state.game_mouse_pos):
            if _begin_debug_level(index):
                sounds.audio.play_sound("button_click")
            return


def _begin_difficulty(name, debug_level=None):
    game = dead_mans_hand_game
    if name not in difficulty.PRESETS:
        return False
    if game.singleplayer_career and state.career_cash < difficulty.PRESETS[name][4]:
        return False
    game.singleplayer_weather_enabled = True
    game.singleplayer_navigation_enabled = True
    game.singleplayer_abandon_confirm = False
    game.singleplayer_difficulty = name
    game.singleplayer_selecting = False
    game.singleplayer_debug_selecting = False
    game.singleplayer_result = None
    game.elapsed = 0.0
    if debug_level is None:
        game.start_run()
    else:
        game.start_run(level_index=debug_level, debug_loadout=True)
    game.capture_mouse()
    return True


def _difficulty_rects():
    return [(name, pygame.Rect(303, 175 + i * 110, 760, 96))
            for i, name in enumerate(difficulty.PRESETS)]


def _draw_difficulty():
    game = dead_mans_hand_game
    surface = window.game_surface
    surface.fill((20, 24, 29))
    font = game._font(28, True)
    small = game._font(20, False)
    title = game._font(42, True).render("DEAD MAN'S HAND", True, (245, 228, 191))
    surface.blit(title, title.get_rect(center=(683, 85)))
    description = ("No entry fee. Earn the reward on victory; defeat or abandonment costs the penalty."
                   if game.singleplayer_career else "Practice run: no career rewards or penalties.")
    hint = small.render(description, True, (220, 225, 220))
    surface.blit(hint, hint.get_rect(center=(683, 130)))
    money_font = game._font(22, True)
    for name, rect in _difficulty_rects():
        player, enemy, damage, ammo, penalty, reward = difficulty.PRESETS[name]
        enabled = not game.singleplayer_career or state.career_cash >= penalty
        hover = enabled and state.game_mouse_pos is not None and rect.collidepoint(state.game_mouse_pos)
        pygame.draw.rect(surface, (65, 85, 73) if hover else (38, 48, 51) if enabled else (48, 48, 48), rect, border_radius=9)
        pygame.draw.rect(surface, (173, 170, 150), rect, 2, border_radius=9)
        surface.blit(font.render(name, True, (240, 235, 218)), (rect.x+20, rect.y+8))
        detail = f"User Speed {player:.0%} | Enemy Speed {enemy:.0%} | Enemy Damage {damage:g}x | Magazine Capacity {ammo:.0%}"
        detail_surface = small.render(detail, True, (220, 225, 220))
        if detail_surface.get_width() > rect.width - 40:
            detail_surface = pygame.transform.smoothscale(detail_surface, (rect.width - 40, detail_surface.get_height()))
        surface.blit(detail_surface, (rect.x+20, rect.y+43))
        if game.singleplayer_career:
            win = money_font.render(f"Victory: {difficulty.cash_text(reward)}", True, (137, 222, 158))
            loss = money_font.render(f"Defeat: {difficulty.cash_text(-penalty)}", True, (248, 146, 139))
            surface.blit(win, win.get_rect(midleft=(rect.x+20, rect.y+79)))
            surface.blit(loss, loss.get_rect(midright=(rect.right-20, rect.y+79)))
            if not enabled:
                required = small.render(f"Requires ${penalty:,} career cash", True, (248, 190, 124))
                surface.blit(required, required.get_rect(topright=(rect.right-20, rect.y+12)))
    hint = small.render("Choose difficulty   |   ESC: Back", True, (220, 220, 220))
    surface.blit(hint, hint.get_rect(center=(683, 680)))


def _handle_difficulty(event):
    game = dead_mans_hand_game
    if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
        game.singleplayer_selecting = False
        # Cancel before a run: do not consume a career day or charge a loss.
        game.singleplayer_career = False
        exit_dead_mans_hand()
    elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1 and state.game_mouse_pos is not None:
        for name, rect in _difficulty_rects():
            if rect.collidepoint(state.game_mouse_pos):
                if _begin_difficulty(name):
                    sounds.audio.play_sound("button_click")
                return


def _capture_result():
    game = dead_mans_hand_game
    if getattr(game, "singleplayer_result", None) is None:
        game.singleplayer_result = difficulty.payout(game.singleplayer_difficulty, game.prototype_complete) if game.singleplayer_career else 0
    return game.singleplayer_result


def _pause_run():
    game = dead_mans_hand_game
    game.singleplayer_paused = True
    if game.game_over or game.prototype_complete:
        _capture_result()
    game.set_trigger_held(False)
    game.set_aiming(False)
    game.environment_audio.stop()
    game.release_mouse()


def _resume_run():
    game = dead_mans_hand_game
    local_controls.finish_slider(game)
    game.singleplayer_paused = False
    game._bob_key_was_down = bool(pygame.key.get_pressed()[pygame.K_b])
    game._jump_key_was_down = bool(pygame.key.get_pressed()[pygame.K_SPACE])
    game.capture_mouse()


def _pause_buttons():
    game = dead_mans_hand_game
    terminal = game.game_over or game.prototype_complete
    if terminal:
        return [("return", "Return", pygame.Rect(503, 395, 360, 54))]
    return [("resume", "Resume Game", pygame.Rect(503, 310, 360, 54)),
            ("bob", "Head Bobbing: " + ("ON" if game.head_bob_enabled else "OFF"),
             pygame.Rect(503, 380, 360, 54)),
            ("abandon", "Abandon Game", pygame.Rect(503, 438, 360, 42))]


def _draw_pause():
    game = dead_mans_hand_game
    surface = window.game_surface
    shade = pygame.Surface(surface.get_size(), pygame.SRCALPHA)
    shade.fill((0, 0, 0, 170))
    surface.blit(shade, (0, 0))
    if getattr(game, "singleplayer_abandon_confirm", False):
        _draw_abandon_confirmation()
        return
    panel = pygame.Rect(453, 210, 460, 365)
    pygame.draw.rect(surface, (24, 28, 32), panel, border_radius=12)
    pygame.draw.rect(surface, (205, 187, 147), panel, 2, border_radius=12)
    title = game._font(34 if game.prototype_complete else 40, True).render(
        "CHALLENGE COMPLETED" if game.prototype_complete else
        "GAME OVER" if game.game_over else "PAUSED", True,
        (255, 226, 104) if game.prototype_complete else
        (245, 125, 125) if game.game_over else (245, 235, 214))
    surface.blit(title, title.get_rect(center=(683, 263)))
    font = game._font(26, True)
    if game.game_over or game.prototype_complete:
        detail = f"{game.singleplayer_difficulty} | Kills {game.total_kills} | Time {int(game.elapsed)}s"
        text = game._font(22, True).render(detail, True, (235, 235, 225))
        surface.blit(text, text.get_rect(center=(683, 315)))
        change = _capture_result()
        money = f"Career cash: {difficulty.cash_text(change)}" if game.singleplayer_career else "Practice run - no career rewards"
        text = game._font(22, True).render(money, True, (235, 210, 145))
        surface.blit(text, text.get_rect(center=(683, 352)))
    for action, label, rect in _pause_buttons():
        hover = state.game_mouse_pos is not None and rect.collidepoint(state.game_mouse_pos)
        color = (100, 50, 44) if action == "abandon" else (48, 65, 59)
        if hover:
            color = tuple(min(255, c + 22) for c in color)
        pygame.draw.rect(surface, color, rect, border_radius=8)
        pygame.draw.rect(surface, (190, 190, 180), rect, 1, border_radius=8)
        text = font.render(label, True, (245, 245, 240))
        surface.blit(text, text.get_rect(center=rect.center))

    if not (game.game_over or game.prototype_complete):
        local_controls.draw_slider(surface, game._font(20, True), getattr(game,"mouse_sensitivity",local_controls.DEFAULT))


def _handle_pause(event):
    game = dead_mans_hand_game
    if getattr(game, "singleplayer_abandon_confirm", False):
        _handle_abandon_confirmation(event)
        return
    terminal = game.game_over or game.prototype_complete
    if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
        if terminal:
            exit_dead_mans_hand()
        else:
            _resume_run()
        return
    if terminal:
        local_controls.finish_slider(game)
    elif local_controls.handle_slider(game,state.game_mouse_pos,event):
        return
    if event.type != pygame.MOUSEBUTTONDOWN or event.button != 1 or state.game_mouse_pos is None:
        return
    for action, label, rect in _pause_buttons():
        if not rect.collidepoint(state.game_mouse_pos):
            continue
        sounds.audio.play_sound("button_click")
        if action == "resume":
            _resume_run()
        elif action == "bob":
            game.head_bob_enabled = not game.head_bob_enabled
            game.head_bob_offset = 0.0
        elif action == "abandon":
            game.singleplayer_abandon_confirm = True
        else:
            exit_dead_mans_hand()
        break




def _draw_abandon_confirmation():
    game = dead_mans_hand_game
    surface = window.game_surface
    panel = pygame.Rect(403, 205, 560, 355)
    pygame.draw.rect(surface, (24, 28, 32), panel, border_radius=12)
    pygame.draw.rect(surface, (205, 187, 147), panel, 2, border_radius=12)
    def centered(message, y, size, color):
        text = game._font(size, True).render(message, True, color)
        surface.blit(text, text.get_rect(center=(683, y)))
    centered("ABANDON GAME?", 260, 36, (245, 235, 214))
    centered("This run will count as a defeat.", 320, 24, (235, 235, 225))
    if game.singleplayer_career:
        penalty = difficulty.PRESETS[game.singleplayer_difficulty][4]
        centered(f"Career cash penalty: -${penalty:,}", 365, 26, (255, 125, 125))
    else:
        centered("No career cash penalty.", 365, 24, (235, 235, 225))
    for action, label, rect in _abandon_buttons():
        color = (100, 50, 44) if action == "confirm" else (48, 65, 59)
        if state.game_mouse_pos is not None and rect.collidepoint(state.game_mouse_pos):
            color = tuple(min(255, c + 22) for c in color)
        pygame.draw.rect(surface, color, rect, border_radius=8)
        pygame.draw.rect(surface, (190, 190, 180), rect, 1, border_radius=8)
        text = game._font(22, True).render(label, True, (245, 245, 240))
        surface.blit(text, text.get_rect(center=rect.center))


def _abandon_buttons():
    return [("cancel", "Keep Playing", pygame.Rect(430, 450, 245, 54)),
            ("confirm", "Abandon", pygame.Rect(691, 450, 245, 54))]


def _handle_abandon_confirmation(event):
    game = dead_mans_hand_game
    if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
        game.singleplayer_abandon_confirm = False
        return
    if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1 and state.game_mouse_pos is not None:
        for action, label, rect in _abandon_buttons():
            if rect.collidepoint(state.game_mouse_pos):
                sounds.audio.play_sound("button_click")
                game.singleplayer_abandon_confirm = False
                if action == "confirm":
                    exit_dead_mans_hand()
                return


def handle_event(event):
    """Old main-loop event branch for STATE_DEAD_MANS_HAND."""

    if getattr(dead_mans_hand_game, "singleplayer_selecting", False):
        if getattr(dead_mans_hand_game, "singleplayer_debug_selecting", False):
            _handle_debug_levels(event)
        else:
            _handle_difficulty(event)
        return
    if getattr(dead_mans_hand_game, "singleplayer_paused", False):
        _handle_pause(event)
        return
    if event.type == pygame.KEYDOWN:
        if event.key == pygame.K_ESCAPE:
            _pause_run()
        elif event.key in (pygame.K_1, pygame.K_2, pygame.K_3, pygame.K_4):
            dead_mans_hand_game.switch_weapon_by_slot(event.key - pygame.K_0)
        elif event.key == pygame.K_r:
            if dead_mans_hand_game.game_over or dead_mans_hand_game.prototype_complete:
                if getattr(dead_mans_hand_game, "singleplayer_career", False):
                    _pause_run()
                else:
                    dead_mans_hand_game.start_run()
                    dead_mans_hand_game.capture_mouse()
            else:
                dead_mans_hand_game.start_reload()
    elif event.type == pygame.MOUSEMOTION:
        dead_mans_hand_game.handle_mouse_motion(*event.rel)
    elif event.type == pygame.MOUSEWHEEL:
        # SDL also emits legacy button 4/5 events; only consume modern wheel input.
        if event.y:
            dead_mans_hand_game.cycle_weapon(1 if event.y < 0 else -1)
    elif event.type == pygame.MOUSEBUTTONDOWN:
        if event.button == 1:
            dead_mans_hand_game.set_trigger_held(True)
            dead_mans_hand_game.fire()
        elif event.button == 3:
            dead_mans_hand_game.set_aiming(True)
    elif event.type == pygame.MOUSEBUTTONUP:
        if event.button == 1:
            dead_mans_hand_game.set_trigger_held(False)
        elif event.button == 3:
            dead_mans_hand_game.set_aiming(False)


def draw():
    """Old draw-chain branch for STATE_DEAD_MANS_HAND."""

    if getattr(dead_mans_hand_game, "singleplayer_selecting", False):
        if getattr(dead_mans_hand_game, "singleplayer_debug_selecting", False):
            _draw_debug_levels()
        else:
            _draw_difficulty()
        return
    if getattr(dead_mans_hand_game, "singleplayer_paused", False):
        if dead_mans_hand_game._mouse_captured:
            dead_mans_hand_game.release_mouse()
        dead_mans_hand_game.draw(window.game_surface)
        _draw_pause()
        return
    dead_mans_hand_dt = min(0.05, max(0.0, window.clock.get_time() / 1000.0))
    dead_mans_hand_game.update(dead_mans_hand_dt, pygame.key.get_pressed())
    dead_mans_hand_game.environment_audio.update(dead_mans_hand_game, dead_mans_hand_dt, sounds.audio.sfx_volume,
                              not dead_mans_hand_game.prototype_complete and not dead_mans_hand_game.game_over)
    for dmh_sound_event in dead_mans_hand_game.pop_sound_events():
        sound_name = {
            "pistol_shot": "dead_mans_hand_pistol_shot",
            "pistol_reload": "dead_mans_hand_pistol_reload",
            "kar98k_shot": "dead_mans_hand_kar98k_shot",
            "kar98k_bolt": "dead_mans_hand_kar98k_bolt",
            "kar98k_reload": "dead_mans_hand_kar98k_reload",
            "thompson_shot": "dead_mans_hand_thompson_shot",
            "thompson_reload": "dead_mans_hand_thompson_reload",
            "scar20_shot": "dead_mans_hand_scar20_shot",
            "scar20_reload": "dead_mans_hand_scar20_reload",
            "weapon_pickup": "dead_mans_hand_weapon_pickup",
            "enemy_hit": "dead_mans_hand_enemy_hit",
            "enemy_down": "dead_mans_hand_enemy_down",
            "player_hit": "dead_mans_hand_player_hit",
            "player_down": "dead_mans_hand_player_down",
        }.get(dmh_sound_event)
        if sound_name:
            sounds.audio.play_sound(sound_name)
    dead_mans_hand_game.draw(window.game_surface)
    if dead_mans_hand_game.game_over or dead_mans_hand_game.prototype_complete:
        _pause_run()
        _draw_pause()
