"""Player progression: XP and levels, round rewards, unlocks by level, achievement events and popups (moved out of legacy.py)."""
from solitaireplus.career import correspondence
import pygame
from solitaireplus.app.settings import FELTS
from solitaireplus.app.settings import GAME_UNLOCK_LEVELS
from solitaireplus.app.settings import LEVEL_UNLOCKS
from solitaireplus.app.settings import LEVEL_XP_THRESHOLDS
from solitaireplus.app.settings import MENU_BACKGROUNDS
from solitaireplus.app.settings import TITLES
from solitaireplus.career.fans import fan_bonus_for_achievement
from solitaireplus.profile.achievements import iter_rewards as iter_achievement_rewards
from solitaireplus.profile.achievements import record_event as record_achievement_event
from solitaireplus.career.rating_events import record_result
from solitaireplus.app import state
from solitaireplus.app.lazy import lazy
career_saving = lazy("solitaireplus.career.career_saving")
career_rewards = lazy("solitaireplus.career.career_rewards")
cursors = lazy("solitaireplus.ui.cursors")
game_globals = lazy("solitaireplus.app.game_globals")


# XP values intentionally stay modest because many of these games can be
# played repeatedly inside one Career event.  Solitaire keeps its score-based
# XP system; everything else now contributes to profile progression too.
GAME_XP_VALUES = {
    "crazy_eights": (45, 90),
    "bango": (30, 65),
    "score_four_solo": (55, 85),
    "score_four_competitive": (55, 105),
    "blackjack": (18, 38),
    "roulette": (15, 32),
    "horse_races": (20, 42),
    "faro": (55, 95),
    "five_o_poker": (60, 110),
    "blind_mans_bluff": (60, 110),
    "texas_holdem": (70, 125),
    "five_card_draw": (65, 115),
    "seven_card_stud": (70, 125),
    "head_to_head": (65, 135),
}


def award_game_xp(game_id, won=False, bonus=0):
    values = GAME_XP_VALUES.get(game_id, (25, 50))
    amount = values[1] if won else values[0]
    amount = max(1, int(amount) + int(bonus or 0))
    result = add_player_xp(amount)
    if result.get("level_up_screens"):
        state.level_up_queue.extend(result["level_up_screens"])
    return result["xp_added"]


def award_achievement_fans(difficulty="normal", achievement_name="Achievement"):
    return career_rewards.award_career_fans(
        fan_bonus_for_achievement(difficulty),
        f"Achievement: {achievement_name}"
    )


def process_achievement_event(event_name, **data):

    state.achievement_state, newly_unlocked = record_achievement_event(
        state.achievement_state,
        event_name,
        **data
    )

    for definition in newly_unlocked:
        if state.current_game_mode == "free":
            fan_reward = fan_bonus_for_achievement(
                definition.get("difficulty", "normal")
            )
            state.free_play_achievement_fans_earned += fan_reward
        else:
            fan_reward = award_achievement_fans(
                definition.get("difficulty", "normal"),
                definition.get("title", "Achievement"),
            )

        cosmetic_labels = []
        for reward in iter_achievement_rewards(definition):
            label = unlock_achievement_cosmetic(reward)
            if label:
                cosmetic_labels.append(label)

        queue_achievement_popup(
            definition,
            fan_reward,
            ", ".join(cosmetic_labels),
        )

    if newly_unlocked and state.current_game_mode != "free":
        career_saving.auto_save_career()

    return newly_unlocked

def get_solitaire_rating_reward(current_rating):
    return 60

# ==================================================
# LEVEL / XP HELPERS
# ==================================================

def get_level_from_xp(xp):
    level = 1

    for candidate_level in sorted(
        LEVEL_XP_THRESHOLDS.keys()
    ):
        required_xp = (
            LEVEL_XP_THRESHOLDS[
                candidate_level
            ]
        )

        if xp >= required_xp:
            level = candidate_level
        else:
            break

    return level


def get_next_level_xp(level):
    next_level = level + 1

    if next_level in LEVEL_XP_THRESHOLDS:
        return LEVEL_XP_THRESHOLDS[
            next_level
        ]

    return None

def sync_unlocks_for_current_level():
    for level in sorted(
            LEVEL_UNLOCKS.keys()
    ):
        if level > state.player_level:
            break

        rewards = LEVEL_UNLOCKS.get(
            level,
            {}
        )

        for asset_id in rewards.get(
                "backgrounds",
                []
        ):
            state.unlocked_menu_backgrounds.add(
                asset_id
            )

        for asset_id in rewards.get(
                "felts",
                []
        ):
            state.unlocked_felts.add(
                asset_id
            )

        for asset_id in rewards.get(
                "titles",
                []
        ):
            state.unlocked_titles.add(
                asset_id
            )

        if rewards.get("cursors"):
            cursors.unlocked_cursors.update(rewards["cursors"])

def unlock_rewards_for_level(level):
    rewards = LEVEL_UNLOCKS.get(
        level,
        {}
    )

    newly_unlocked = []

    # ----------------------------
    # Backgrounds
    # ----------------------------

    for asset_id in rewards.get(
        "backgrounds",
        []
    ):
        if (
            asset_id
            not in state.unlocked_menu_backgrounds
        ):
            state.unlocked_menu_backgrounds.add(
                asset_id
            )

            newly_unlocked.append(
                (
                    "background",
                    asset_id
                )
            )

    # ----------------------------
    # Felts
    # ----------------------------

    for asset_id in rewards.get(
        "felts",
        []
    ):
        if asset_id not in state.unlocked_felts:
            state.unlocked_felts.add(
                asset_id
            )

            newly_unlocked.append(
                (
                    "felt",
                    asset_id
                )
            )

    # ----------------------------
    # Titles
    # ----------------------------

    for asset_id in rewards.get(
        "titles",
        []
    ):
        if asset_id not in state.unlocked_titles:
            state.unlocked_titles.add(
                asset_id
            )

            newly_unlocked.append(
                (
                    "title",
                    asset_id
                )
            )

    # ----------------------------
    # Games
    # ----------------------------

    for game_id in rewards.get(
            "games",
            []
    ):
        newly_unlocked.append(
            (
                "game",
                game_id
            )
        )

    for asset_id in rewards.get("cursors", []):
        if asset_id not in cursors.unlocked_cursors:
            cursors.unlocked_cursors.add(asset_id)
            newly_unlocked.append(("cursor", asset_id))

    return newly_unlocked

def add_player_xp(amount, *, boost=True):
    """Award XP using the level at the start of the reward.

    Keep the cumulative XP thresholds and existing saves unchanged.
    Exact/debug XP grants can opt out of the earning multiplier.
    """
    old_level = state.player_level
    amount = max(0, amount)
    if boost and old_level > 12:
        if old_level <= 20:
            multiplier = 1.25
        elif old_level <= 30:
            multiplier = 1.5
        elif old_level <= 40:
            multiplier = 1.75
        else:
            multiplier = 2.0
        amount = int(amount * multiplier + 0.5)

    state.player_xp += amount

    new_level = get_level_from_xp(
        state.player_xp
    )

    level_ups = []
    unlocked_items = []

    level_up_screens = []

    if new_level > old_level:
        for level in range(
            old_level + 1,
            new_level + 1
        ):
            level_ups.append(
                level
            )

            level_unlocks = (
                unlock_rewards_for_level(
                    level
                )
            )

            if game_globals.game_namespace().get('cryptid_collection_state') is not None:
                from solitaireplus.games.cryptid.collection import award_level_packs
                packs=award_level_packs(state.cryptid_collection_state,level)
                if packs:level_unlocks.append(('cryptid_pack',str(packs)))
            unlocked_items.extend(
                level_unlocks
            )

            level_up_screens.append(
                {
                    "level": level,
                    "unlocks": level_unlocks,
                }
            )

    state.player_level = new_level

    next_threshold = get_next_level_xp(
        state.player_level
    )

    if next_threshold is None:
        state.player_xp_to_next = None

    else:
        state.player_xp_to_next = (
            next_threshold
        )

    return {
        "old_level": old_level,
        "new_level": new_level,
        "level_ups": level_ups,
        "unlocked_items": unlocked_items,
        "level_up_screens": level_up_screens,
        "xp_added": amount,
        "total_xp": state.player_xp,
    }

def apply_round_rewards(
        round_data
):


    # ==================================================
    # XP
    # ==================================================

    xp_earned = round_data.get(
        "xp_earned",
        0
    )

    progression_result = (
        add_player_xp(
            xp_earned
        )
    )

    print(
        "XP DEBUG:",
        "earned =",
        progression_result["xp_added"],
        "| total XP =",
        progression_result[
            "total_xp"
        ],
        "| old level =",
        progression_result[
            "old_level"
        ],
        "| new level =",
        progression_result[
            "new_level"
        ],
        "| screens =",
        progression_result[
            "level_up_screens"
        ]
    )

    # ==================================================
    # Solitaire Points
    #
    # XP already includes the difficulty multiplier,
    # so SP inherits that benefit naturally.
    # ==================================================

    sp_earned = max(
        1,
        xp_earned // 2
    )

    state.player_solitaire_points += (
        sp_earned
    )

    round_data[
        "sp_earned"
    ] = sp_earned
    # Show the actual XP earned without inflating Solitaire Points.
    round_data["xp_earned"] = progression_result["xp_added"]

    # Defaults for Free Play
    round_data[
        "cash_earned"
    ] = 0

    round_data[
        "rating_change"
    ] = 0

    # ==================================================
    # Career rewards
    # ==================================================

    if state.current_game_mode == "career":
        reward_multiplier = (
            round_data.get(
                "reward_multiplier",
                1.0
            )
        )

        base_cash = (
                100
                + round_data.get(
            "score",
            0
        ) // 100
        )

        cash_earned = max(
            1,
            int(
                round(
                    base_cash
                    * reward_multiplier
                )
            )
        )

        base_rating_change = (
            get_solitaire_rating_reward(
                state.career_ratings["solitaire"]
            )
        )

        rating_change = max(
            1,
            int(
                round(
                    base_rating_change
                    * reward_multiplier
                )
            )
        )

        correspondence.observe_cash(state)
        state.career_cash += (
            cash_earned
        )
        correspondence.observe_cash(state, 'Solitaire rewards')

        rating_change = career_rewards.award_career_rating("solitaire", rating_change)
        record_result(state.career_rating_results, "solitaire", 1.0, rating_change)

        fans_earned = career_rewards.award_fans_for_rating_win(
            rating_change,
            "Solitaire win"
        )

        round_data[
            "cash_earned"
        ] = cash_earned

        round_data[
            "rating_change"
        ] = rating_change

        round_data[
            "fans_earned"
        ] = fans_earned

    return progression_result


def is_game_unlocked(
        game_id
):
    required_level = (
        GAME_UNLOCK_LEVELS.get(
            game_id,
            1
        )
    )

    return (
        state.player_level
        >= required_level
    )


def unlock_achievement_cosmetic(reward):
    reward_type = reward.get("type")
    asset_id = reward.get("id")
    if not asset_id:
        return ""

    if reward_type == "background":
        if asset_id in MENU_BACKGROUNDS:
            state.unlocked_menu_backgrounds.add(asset_id)
            return MENU_BACKGROUNDS[asset_id].get("name", asset_id)
        return ""

    if reward_type == "felt":
        if asset_id in FELTS:
            state.unlocked_felts.add(asset_id)
            return FELTS[asset_id].get("name", asset_id)
        return ""

    if reward_type == "title":
        if asset_id in TITLES:
            state.unlocked_titles.add(asset_id)
            return TITLES[asset_id].get("name", asset_id)
        return ""

    return ""


def queue_achievement_popup(definition, fan_reward, cosmetic_label=""):
    state.achievement_popup_queue.append({
        "definition": definition,
        "fans": int(fan_reward or 0),
        "cosmetic": str(cosmetic_label or ""),
    })


def update_achievement_popup():

    now = pygame.time.get_ticks()

    if state.achievement_popup_current is not None:
        if now - state.achievement_popup_started >= 4400:
            state.achievement_popup_current = None

    if state.achievement_popup_current is None and state.achievement_popup_queue:
        item = state.achievement_popup_queue.pop(0)
        state.achievement_popup_current = item["definition"]
        state.achievement_popup_fans = item["fans"]
        state.achievement_popup_cosmetic = item["cosmetic"]
        state.achievement_popup_started = now
