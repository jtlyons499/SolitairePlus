"""Solitaire+ multiplayer launcher and room client."""
import os
import pygame

from multiplayer_paths import ROOT
from solitaireplus.app import paths, state, window
from solitaireplus.app.runtime_support import bootstrap
bootstrap()

from mp_widgets import TextInput, wooden_button
from room_session import RoomTable
from room_view import RoomView
from club_view import ClubView
from party_view import PartyView
from mp_hub import MultiplayerHub
import connection_settings
from mp_profile import MultiplayerProfile
from mp_appearance import Appearance
from mp_profile_ui import ProfileScreen
from mp_options import Options
from mp_assets import TableView
from mp_toast import LeaveToast
from net_client import open_peer
from solitaireplus.games.dead_mans_hand import pvp
from solitaireplus.games.dead_mans_hand.local_controls import weapon_gain
from solitaireplus.games.poker.holdem_ui import draw_holdem_glossy_button


def _sound_key(path):
    # Namespace medal clips so their stems cannot collide with other games.
    if tuple(part.lower() for part in path.parts[-3:-1]) == ("dead_mans_hand", "medals"):
        return "dmh_medal_" + path.stem.lower()
    return path.stem


def _resolve_sound_key(key, sounds):
    aliases = {"chip_move": "chips_1", "win": "hand_win"}
    if key in sounds:
        return key
    if key.startswith("dmh_medal_"):
        return "dmh_medal" if "dmh_medal" in sounds else "dmh_medal_generic"
    return aliases.get(key, key)


def make_duel(name, relay_address, sound):
    """A Dead Man's Hand PvP lobby plus its leave toast.

    The PvP mode lives in solitaireplus/ and has no network code of its own:
    it gets net_client.open_peer from here, and main() draws the toast over it."""
    return pvp.DeadMansHandRoomMode(name, relay_address, sound=sound, open_peer=open_peer), LeaveToast()


def main():
    os.chdir(ROOT)
    # The single-player window code (W1): real screen pixels, a size that fits the screen,
    # centred, letterboxed desktop fullscreen. Everything draws on the 1366x768 game surface.
    window.enable_dpi_awareness()          # before pygame opens the display
    pygame.init()
    options = Options()
    options.open_window()
    canvas = window.game_surface
    clock = pygame.time.Clock()
    # Fonts for the top buttons, made once instead of every frame (B84).
    button_font = pygame.font.Font(None, 24)
    profile_font = pygame.font.Font(None, 22)
    status_font = pygame.font.Font(None, 38)

    profile = MultiplayerProfile()
    # Multiplayer now uses the same layered avatar builder as single-player.
    # Rebuild the small network portrait from those saved parts at launch.
    try: profile.rebuild_avatar()
    except Exception: pass
    appearance = Appearance(profile)
    profile_screen = ProfileScreen(profile, appearance)
    assets = TableView(canvas)
    room_view = RoomView(canvas, assets, appearance, options)
    party_view = PartyView(canvas, assets, appearance)
    hub = MultiplayerHub(appearance, profile)
    club_view = ClubView()

    saved = connection_settings.load()
    # None = the default server, chosen by SolitaireNet.exe (see connection_settings.py).
    relay_address = saved.get("relay_address") or None
    room_code = ""
    code_active = False
    text_input = TextInput()
    table = None
    holdem_view_owner = None
    party_view_owner = None
    return_confirmation = None
    pvp_mode = None
    duel_toast = None
    running = True

    # Sounds are keyed by file name. rglob also finds the dead_mans_hand/ subfolder.
    # This deliberately uses neither solitaireplus.app.sounds nor solitaireplus.app.audio.
    sounds = {}
    if pygame.mixer.get_init():
        for path in paths.asset("sounds").rglob("*"):
            if path.suffix.lower() not in (".wav", ".ogg", ".mp3"):
                continue
            try: sounds[_sound_key(path)] = pygame.mixer.Sound(path)
            except (pygame.error, OSError): continue

    def sound(key, gain=1.):
        gain *= weapon_gain(key)
        key = _resolve_sound_key(key, sounds)
        if key in sounds and options.values["sound"] and gain > .005:
            sounds[key].set_volume(options.values["volume"] / 100)
            channel = sounds[key].play()
            if channel is not None:
                channel.set_volume(max(0.,min(1.,gain)))

    sound.spatial = sound

    room_view.presentation.sound = sound
    party_view.sound = sound

    leave_rect = pygame.Rect(1130, 15, 210, 40)
    options_rect = pygame.Rect(1000, 15, 120, 40)
    profile_rect = pygame.Rect(760, 15, 225, 40)
    quit_rect = pygame.Rect(1180, 15, 160, 40)

    pygame.key.start_text_input()

    def close_table():
        nonlocal table, code_active, holdem_view_owner, party_view_owner, return_confirmation
        if table is not None:
            table.close()
        table = None
        holdem_view_owner = None
        party_view_owner = None
        return_confirmation = None
        club_view.buttons.clear()
        code_active = False
        pygame.key.start_text_input()

    def host_can_return():
        return (table is not None and table.hosting and table.club is not None
                and table.mode != 'club' and not table.failed)

    def return_or_leave():
        nonlocal return_confirmation
        if not host_can_return():
            close_table()
            return
        token = (table, table.club_generation)
        now = pygame.time.get_ticks()
        if return_confirmation is not None and return_confirmation[:2] == token and now <= return_confirmation[2]:
            table.return_to_club(table.club_generation, confirmed=True)
            return_confirmation = None
        else:
            return_confirmation = (*token, now + 5000)

    while running:
        mouse = window.window_to_game_coords(pygame.mouse.get_pos())

        for event in window.get_events():   # mouse positions in game coordinates
            if event.type == pygame.QUIT:
                if pvp_mode is not None: pvp_mode.close()
                running = False
                continue

            if pvp_mode is not None:
                if event.type == pygame.KEYDOWN and event.key == pygame.K_F11:
                    options.set_fullscreen(not state.fullscreen_enabled); continue
                pvp_mode.handle_event(event, mouse)
                if pvp_mode.closed:
                    pvp_mode = None
                    duel_toast = None
                    pygame.key.start_text_input()
                continue

            if event.type == pygame.KEYDOWN and event.key == pygame.K_F11:
                options.set_fullscreen(not state.fullscreen_enabled); continue

            if options.open:
                options.event(event, mouse, table)
                if not options.open: pygame.key.start_text_input()
                continue

            if profile_screen.open:
                profile_screen.event(event, mouse, table)
                if not profile_screen.open: pygame.key.start_text_input()
                continue

            if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
                text_entry = bool(
                    table is not None and not table.failed and (
                        (table.mode == "holdem" and room_view.is_text_entry_active())
                        or (table.mode in ("blind_mans_bluff", "roulette") and party_view.is_text_entry_active())
                    )
                )
                if not text_entry:
                    if table is not None:
                        return_or_leave()
                    else:
                        options.open = True; pygame.key.stop_text_input()
                    continue

            # ----------------------------------------------------------
            # Main multiplayer hub
            # ----------------------------------------------------------
            if table is None:
                if code_active and event.type in (pygame.TEXTINPUT, pygame.KEYDOWN):
                    # Room codes are 6 letters/digits (or 5 digits from an older relay server).
                    room_code = text_input.event(event, room_code, 6, uppercase=True)
                    room_code = "".join(c for c in room_code if c.isascii() and c.isalnum())[:6]
                    if event.type == pygame.KEYDOWN and event.key in (pygame.K_RETURN, pygame.K_KP_ENTER) and len(room_code) in (5, 6):
                        table = RoomTable(profile.data["name"], False, relay_address, code=room_code, profile=profile, mode=None)
                        code_active = False; pygame.key.stop_text_input()
                        connection_settings.save(profile.data["name"], relay_address)
                        continue

                if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                    clicked = next((action for rect, action in hub.buttons if rect.collidepoint(mouse)), None)
                    if clicked is not None: sound("button_click")
                    if isinstance(clicked, tuple) and clicked[0] == "mode":
                        hub.selected_mode = clicked[1]; code_active = False
                    elif clicked == "profile":
                        profile_screen.open = True; pygame.key.stop_text_input()
                    elif clicked == "code":
                        code_active = True; text_input.selected = False; pygame.key.start_text_input()
                    elif clicked == "create":
                        profile.save(); connection_settings.save(profile.data["name"], relay_address)
                        table = RoomTable(profile.data["name"], True, relay_address, profile=profile, mode=hub.selected_mode)
                        code_active = False; pygame.key.stop_text_input()
                    elif clicked == "join" and len(room_code) in (5, 6):
                        profile.save(); connection_settings.save(profile.data["name"], relay_address)
                        table = RoomTable(profile.data["name"], False, relay_address, code=room_code, profile=profile, mode=None)
                        code_active = False; pygame.key.stop_text_input()
                    elif clicked == "_options":
                        options.open = True; pygame.key.stop_text_input()
                    elif clicked == "_quit":
                        running = False
                    elif clicked == "dmh":
                        profile.save(); connection_settings.save(profile.data["name"], relay_address)
                        pvp_mode, duel_toast = make_duel(profile.data["name"], relay_address, sound)
                        pygame.key.stop_text_input()
                continue

            # ----------------------------------------------------------
            # Shared room chrome
            # ----------------------------------------------------------
            if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                if leave_rect.collidepoint(mouse):
                    sound("button_click"); return_or_leave(); continue
                if options_rect.collidepoint(mouse):
                    sound("button_click"); options.open = True; pygame.key.stop_text_input(); continue
                if profile_rect.collidepoint(mouse):
                    sound("button_click"); profile_screen.open = True; pygame.key.stop_text_input(); continue

            # We do not know the mode until the host sends the first lobby/state.
            if table.failed or table.mode is None:
                continue

            if table.mode == "club":
                if not table.failed and event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                    intent = club_view.click(mouse)
                    if intent:
                        sound("button_click")
                        if intent["type"] == "club_select":
                            table.select_club_game(intent["mode"], intent["generation"])
                            club_view.buttons.clear()
                        elif intent["type"] == "copy_code":
                            try: pygame.scrap.put_text(intent["code"])
                            except pygame.error: table.status = "Clipboard unavailable"
                        elif intent["type"] == "leave_room": close_table()
                continue

            if table.mode != "holdem":
                if party_view_owner != (table, table.club_generation):
                    continue
                if party_view.event(event, mouse, table):
                    if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                        sound("button_click")
                continue

            # ----------------------------------------------------------
            # Existing Hold'em room controls
            # ----------------------------------------------------------
            if holdem_view_owner != (table, table.club_generation):
                continue
            if room_view.event(event, mouse, table):
                if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                    sound("button_click")
            continue

        # --------------------------------------------------------------
        # Update and render
        # --------------------------------------------------------------
        if pvp_mode is not None:
            dmh_dt=min(0.05, max(0.0, clock.get_time() / 1000.0))
            pvp_mode.update(dmh_dt)
            pvp_mode.update_environment_audio(dmh_dt, options.values["volume"]/100 if options.values["sound"] else 0.)
            pvp_mode.draw(canvas, mouse)
            # Same font the duel used for its own toast before the toast moved here.
            duel_toast.sync(pvp_mode)
            duel_toast.draw(canvas, pvp_mode.small)
        elif table is None:
            hub.draw(canvas, mouse, room_code, code_active)
            wooden_button(canvas, appearance, options_rect, "Options", button_font, hover=options_rect.collidepoint(mouse))
            wooden_button(canvas, appearance, quit_rect, "Quit Game", button_font, hover=quit_rect.collidepoint(mouse))
            if pygame.mouse.get_pressed()[0] and quit_rect.collidepoint(mouse):
                # Actual close remains event-driven below; this branch only preserves hover feedback.
                pass
        else:
            key = table.update(pygame.time.get_ticks())
            if key: sound(key)
            if table.failed:
                # Keep the toolbar (including Leave Room) usable, but never draw stale game controls.
                appearance.background(canvas)
                label = status_font.render("ROOM DISCONNECTED", True, (245,233,201))
                canvas.blit(label,label.get_rect(center=(683,290)))
                detail = button_font.render(table.status, True, (245,233,201))
                canvas.blit(detail,detail.get_rect(center=(683,345)))
                hint = button_font.render("Use Leave Room to return to the multiplayer menu.", True, (196,209,201))
                canvas.blit(hint,hint.get_rect(center=(683,390)))
            elif table.mode == "club" and table.message.get("club_room"):
                snapshot = dict(table.message, type="club_lobby")
                club_view.sync(snapshot, table.identity, table.code)
                club_view.draw(canvas, mouse)
            elif table.mode == "holdem":
                owner = (table, table.club_generation)
                if holdem_view_owner != owner:
                    room_view = RoomView(canvas, assets, appearance, options, sound)
                    holdem_view_owner = owner
                room_view.draw(table, mouse)
            elif table.mode in ("score_four", "blind_mans_bluff", "roulette"):
                owner = (table, table.club_generation)
                if party_view_owner != owner:
                    party_view = PartyView(canvas, assets, appearance)
                    party_view.sound = sound
                    party_view_owner = owner
                party_view.sync_sfx(table)
                party_view.draw(table, mouse)
            else:
                appearance.background(canvas)
                label = status_font.render(table.status, True, (245,233,201)); canvas.blit(label,label.get_rect(center=(683,330)))
            leave_label = "Leave Room"
            if host_can_return():
                leave_label = "Return to Lobby"
                if (return_confirmation is not None and return_confirmation[:2] == (table, table.club_generation)
                        and pygame.time.get_ticks() <= return_confirmation[2]):
                    leave_label = "Confirm Return"
            draw_holdem_glossy_button(canvas, leave_rect, leave_label, mouse, button_font)
            draw_holdem_glossy_button(canvas, profile_rect, f"Edit Profile • Lv {profile.level}", mouse, profile_font)
            draw_holdem_glossy_button(canvas, options_rect, "Options", mouse, button_font)

        # Hub-only top buttons need event handling after the hub has drawn them.
        if table is None and pvp_mode is None and not options.open and not profile_screen.open:
            # pygame's event queue has already been consumed; use edge-safe mouse click
            # handling through the next frame's MOUSEBUTTONDOWN.  Add these persistent
            # rects to hub.buttons so the same handler sees them.
            hub.buttons.append((options_rect, "_options")); hub.buttons.append((quit_rect, "_quit"))

        if profile_screen.open: profile_screen.draw(canvas, table)
        if options.open: options.draw(canvas, table)

        # Handle hub utility clicks using current mouse button transition.
        # (The main hub's own action list is rebuilt every draw.)
        # F11 remains available everywhere.
        # SDL scales the 1366x768 canvas into the window (letterboxed in fullscreen).
        window.present(); clock.tick(window.FPS)

        # Direct utility click handling is intentionally after display so it does
        # not compete with profile/code fields.  Detect only the edge event state.
        # QUIT/OPTIONS are also reachable via Escape / window close.
        if table is None and pvp_mode is None:
            # Use event.peek only as a no-op safeguard; actual buttons are processed
            # in the next MOUSEBUTTONDOWN through this small latch.
            pass

    if table is not None: table.close()
    pygame.key.stop_text_input(); pygame.quit()


if __name__ == "__main__":
    main()
