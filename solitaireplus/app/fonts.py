"""Fonts created at start-up and shared by many screens (moved out of main.py)."""
import pygame
from solitaireplus.app import state
from solitaireplus.app.app_settings import AppSettings
from solitaireplus.ui.typefaces import make_ui_font, normalize_style

# Choose at startup so cached labels and direct font references remain consistent.
ui_font_style = normalize_style(AppSettings().get("ui_font_style"))

def _ui_font(size, bold=False):
    return make_ui_font(ui_font_style, size, bold)

# The Options buttons preview each face even before a restart.
ui_font_previews = {style: make_ui_font(style, 27) for style in ("classic", "clean", "retro")}

# ==================================================
# FONTS
# ==================================================

menu_title_font = _ui_font(72)

old_english_names = [
    "Old English Text MT",
    "OldEnglishTextMT",
    "Old English Text",
    "oldenglishtextmt",
]

for font_name in old_english_names:

    state.courrier_font_path = (
        pygame.font.match_font(
            font_name
        )
    )

    if state.courrier_font_path:
        break


if state.courrier_font_path:

    print(
        "Loaded Courrier font:",
        state.courrier_font_path
    )

    state.courrier_title_font = (
        pygame.font.Font(
            state.courrier_font_path,
            58
        )
    )

else:

    print(
        "Old English Text MT not found. "
        "Using serif masthead fallback."
    )

    state.courrier_title_font = (
        pygame.font.SysFont(("Georgia", "Times New Roman", "Liberation Serif", "DejaVu Serif"), 48, bold=True)
    )

menu_font = _ui_font(42)

options_title_font = _ui_font(60)

option_label_font = _ui_font(34)

option_value_font = _ui_font(27)

difficulty_detail_font = _ui_font(24)

arcade_button_badge_font = _ui_font(20, bold=True)

tooltip_font = _ui_font(22)

# Blackjack deliberately uses its own typography rather than the default UI
# font so the table has a more distinct casino identity.
blackjack_heading_font = pygame.font.SysFont(
    "cambria",
    27,
    bold=True
)
blackjack_body_font = pygame.font.SysFont(
    "cambria",
    21
)
blackjack_small_font = pygame.font.SysFont(
    "cambria",
    17
)


ui_small_font = _ui_font(24)

leaderboard_tiny_font = _ui_font(16)

score_four_score_font = pygame.font.Font(
    None,
    36
)

score_four_round_font = pygame.font.Font(
    None,
    26
)
