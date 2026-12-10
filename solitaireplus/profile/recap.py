"""Solitaire round recap screen (moved out of legacy.py)."""
from solitaireplus.games.solitaire.rules import BASE_WIDTH
import pygame
from solitaireplus.games.solitaire import variant_screen
from solitaireplus.app import state
from solitaireplus.app import state_names
from solitaireplus.app.lazy import lazy
free_play_select = lazy("solitaireplus.menus.free_play_select")
level_up = lazy("solitaireplus.profile.level_up")
table = lazy("solitaireplus.games.solitaire.table")
window = lazy("solitaireplus.app.window")
sounds = lazy("solitaireplus.app.sounds")
fonts = lazy("solitaireplus.app.fonts")
buttons = lazy("solitaireplus.ui.buttons")


# ----------------------------
# Round recap buttons
# ----------------------------

recap_yes_rect = pygame.Rect(
    515,
    655,
    150,
    55
)

recap_no_rect = pygame.Rect(
    700,
    655,
    150,
    55
)

# ==================================================
# TIME HELPERS
# ==================================================

def format_round_time(
    seconds
):
    minutes = (
        seconds // 60
    )

    remaining_seconds = (
        seconds % 60
    )

    return (
        f"{minutes}:"
        f"{remaining_seconds:02d}"
    )

# ==================================================
# ROUND RECAP
# ==================================================

def draw_round_recap():
    window.game_surface.fill(
        (
            20,
            70,
            45
        )
    )

    if state.round_recap_data is None:
        return

    # ----------------------------
    # Heading
    # ----------------------------

    if (
            state.round_recap_data.get(
                "challenge_id"
            )
            is not None
    ):
        recap_title_text = (
            "CHALLENGE COMPLETE"
        )

    else:
        recap_title_text = (
            {"yukon": "YUKON COMPLETE", "stalactites": "STALACTITES COMPLETE"}.get(state.round_recap_data.get("variant"), "ROUND COMPLETE")
        )

    title = fonts.menu_title_font.render(
        recap_title_text,
        True,
        (
            255,
            255,
            255
        )
    )

    challenge_id = state.round_recap_data.get(
        "challenge_id"
    )

    if challenge_id is not None:
        challenge_names = {
            "draw_3": "3 Draw",
            "no_undo": "No Undo",
            "no_hints": "No Hints",
            "all_or_nothing": "All or Nothing",
        }

        challenge_surface = (
            fonts.option_label_font.render(
                challenge_names.get(
                    challenge_id,
                    challenge_id
                ),
                True,
                (
                    255,
                    215,
                    0
                )
            )
        )

        challenge_rect = (
            challenge_surface.get_rect(
                center=(
                    BASE_WIDTH // 2,
                    150
                )
            )
        )

        window.game_surface.blit(
            challenge_surface,
            challenge_rect
        )

    window.game_surface.blit(title, title.get_rect(center=(BASE_WIDTH // 2, 90)))
    data = state.round_recap_data
    surface = window.game_surface
    def panel(rect, heading, rows):
        pygame.draw.rect(surface, (27, 83, 55), rect, border_radius=8)
        pygame.draw.rect(surface, (166, 198, 178), rect, 2, border_radius=8)
        label = fonts.options_title_font.render(heading, True, (255, 255, 255))
        surface.blit(label, label.get_rect(center=(rect.centerx, rect.y + 36)))
        for index, (name, value) in enumerate(rows):
            y = rect.y + 80 + index * 51
            label = fonts.option_label_font.render(name, True, (210, 225, 215))
            number = fonts.option_label_font.render(value, True, (255, 255, 255))
            surface.blit(label, (rect.x + 24, y))
            surface.blit(number, number.get_rect(right=rect.right - 24, y=y))

    performance = [
        ("Time", format_round_time(data["elapsed_seconds"])),
        ("Time Bonus", f"+{data['time_bonus']:,}"),
        ("Moves", f"{data['moves']:,}"),
        ("Move Bonus", f"+{data['move_bonus']:,}"),
        ("Total Score", f"{data['score']:,}"),
    ]
    rewards = [("XP Earned", f"+{data['xp_earned']:,}")]
    if state.current_game_mode == "career":
        rewards.extend([
            ("Cash Earned", f"+${data.get('cash_earned', 0):,}"),
            ("Strategy Rating Change", f"{data.get('rating_change', 0):+,}"),
            ("Fans Change", f"{data.get('fans_earned', 0):+,}"),
        ])
    panel(pygame.Rect(110, 185, 550, 355), "Performance", performance)
    panel(pygame.Rect(706, 185, 550, 355), "Rewards", rewards)

    # ----------------------------
    # Remark
    # ----------------------------

    remark = fonts.option_label_font.render(
        state.round_recap_data[
            "remark"
        ],
        True,
        (
            255,
            255,
            255
        )
    )

    remark_rect = remark.get_rect(
        center=(
            BASE_WIDTH // 2,
            585
        )
    )

    window.game_surface.blit(
        remark,
        remark_rect
    )

    # ----------------------------
    # Return to menu prompt
    # ----------------------------

    prompt = fonts.option_label_font.render(
        "Leave Table?",
        True,
        (
            255,
            255,
            255
        )
    )

    prompt_rect = prompt.get_rect(
        center=(
            BASE_WIDTH // 2,
            620
        )
    )

    window.game_surface.blit(
        prompt,
        prompt_rect
    )

    buttons.draw_button(
        recap_yes_rect,
        "Yes"
    )

    buttons.draw_button(
        recap_no_rect,
        "No"
    )


def handle_event(event):
    """Old main-loop event branch for STATE_RECAP."""

    if (
            event.type
            == pygame.MOUSEBUTTONDOWN
            and event.button == 1
    ):
        if recap_yes_rect.collidepoint(
                state.game_mouse_pos
        ):
            sounds.audio.play_sound(
                "button_click"
            )

            # If this win earned levels,
            # show them before returning
            # to the main menu.
            if (
                    state.last_progression_result
                    and state.last_progression_result[
                "level_up_screens"
            ]
            ):
                # Extend, not replace: level-ups queued before this
                # recap (other games, battles) must still show (B7).
                state.level_up_queue.extend(
                    state.last_progression_result[
                        "level_up_screens"
                    ]
                )

                level_up.advance_level_up_screen()


            else:

                state.current_state = state.post_round_return_state

        elif recap_no_rect.collidepoint(
                state.game_mouse_pos
        ):
            sounds.audio.play_sound(
                "button_click"
            )

            if state.current_game_mode == "career":
                # B5: the career round already used its calendar day and
                # cleared the pending activity, so a new deal here would pay
                # full career rewards for free. Return to the Career hub
                # instead, without dealing (designer decision 2026-11-15).
                state.post_round_return_state = state_names.STATE_CAREER_HUB
            else:
                # Stay at the table and deal another hand. If the completed
                # round earned one or more levels, show those screens first
                # and then return directly to the fresh deal.
                if variant_screen.active(table.game):
                    board = table.game.variant_board
                    if state.current_game_mode == "free":
                        free_play_select.begin_free_play_sandbox()
                    variant_screen.start(board.variant, board.step)
                    state.current_state = state_names.STATE_RECAP
                else:
                    table.game.new_game()
                state.post_round_return_state = state_names.STATE_PLAYING

            if (
                    state.last_progression_result
                    and state.last_progression_result.get("level_up_screens")
            ):
                # Extend, not replace (B7): keep level-ups queued earlier.
                state.level_up_queue.extend(
                    state.last_progression_result["level_up_screens"]
                )
                level_up.advance_level_up_screen()
            else:
                state.current_state = state.post_round_return_state


def draw():
    """Old draw-chain branch for STATE_RECAP."""

    draw_round_recap()
