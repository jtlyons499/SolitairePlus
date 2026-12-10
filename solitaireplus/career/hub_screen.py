"""Career hub screen: calendar, toolbar, day actions (moved out of legacy.py)."""
from solitaireplus.career.alien_night import STORY as ALIEN_STORY
from solitaireplus.games.solitaire.rules import BASE_HEIGHT
from solitaireplus.games.solitaire.rules import BASE_WIDTH
from solitaireplus.career.case_opening import ITEMS as CASE_ITEMS
from solitaireplus.npc.manager import NPCS
from solitaireplus.career.time_warp import advance_months
from solitaireplus.career.ratings import apply_rating_change
from solitaireplus.career.case_opening import award_earned_trophies
from solitaireplus.career.hub_controls import CareerHubControls
from solitaireplus.career.fans import clamp_player_fans
import copy
from solitaireplus.career.asset_images import get_career_hub_image
from solitaireplus.games.solitaire import head_to_head_screen
from solitaireplus.career.case_opening import purchase as purchase_loot_case
import pygame
from solitaireplus.career.event_progress import restore_event_progress
from solitaireplus.games.cryptid.collection import reward_battle
from solitaireplus.profile import save_data
from solitaireplus.career.events.press_interview import select_interview
from solitaireplus.career.activities import night_is_valid, start_night
from solitaireplus.app import state
from solitaireplus.career import prestige, inbox, correspondence, inbox_view
from solitaireplus.app import state_names
from solitaireplus.app.lazy import lazy
collection_screen = lazy("solitaireplus.games.cryptid.collection_screen")
news_screen = lazy("solitaireplus.career.news_screen")
leaderboard_engine = lazy("solitaireplus.career.leaderboard_engine")
night = lazy("solitaireplus.career.events.night")
event_screen = lazy("solitaireplus.career.events.event_screen")
case_opening_screen = lazy("solitaireplus.career.case_opening_screen")
career_saving = lazy("solitaireplus.career.career_saving")
career_names = lazy("solitaireplus.career.career_names")
calendar = lazy("solitaireplus.career.calendar")
customize = lazy("solitaireplus.menus.customize")
game_globals = lazy("solitaireplus.app.game_globals")
profile_editor = lazy("solitaireplus.profile.profile_editor")
table = lazy("solitaireplus.games.solitaire.table")
window = lazy("solitaireplus.app.window")
ui_text = lazy("solitaireplus.ui.text")
sounds = lazy("solitaireplus.app.sounds")
leveling = lazy("solitaireplus.profile.leveling")
fonts = lazy("solitaireplus.app.fonts")
cursors = lazy("solitaireplus.ui.cursors")
buttons = lazy("solitaireplus.ui.buttons")

career_hub_controls = CareerHubControls()
PRESTIGE_RECT = pygame.Rect(12, 718, 144, 41)
PRESTIGE_YES = pygame.Rect(355, 475, 300, 55)
PRESTIGE_NO = pygame.Rect(710, 475, 300, 55)


# Inbox overlay: persistent messages, transient selection and pagination.
MAIL_RECT = pygame.Rect(164, 718, 144, 41)
def _open_inbox(selected=None):
    inbox_view.open_inbox(selected)


def _draw_inbox():
    inbox_view.draw()


def _handle_inbox(event):
    inbox_view.handle_event(event)

def _draw_prestige():
    if not state.career_prestige_prompt:
        return
    surface = window.game_surface
    shade = pygame.Surface(surface.get_size(), pygame.SRCALPHA)
    shade.fill((0, 0, 0, 180)); surface.blit(shade, (0, 0))
    panel = pygame.Rect(260, 100, 846, 535)
    pygame.draw.rect(surface, (28, 65, 48), panel)
    pygame.draw.rect(surface, (220, 200, 140), panel, 3)
    completed = bool(state.career_prestige)
    eligible = prestige.refresh(state)
    title = fonts.option_label_font.render(f"PRESTIGE STATUS: {state.career_prestige}", True, (255, 226, 120))
    surface.blit(title, title.get_rect(center=(683, 135)))
    requirements = [("Level", state.player_level, prestige.LEVEL_REQUIRED),
                    ("Global Rating", state.career_rating, prestige.RATING_REQUIRED),
                    ("Fans", state.career_fans, prestige.FANS_REQUIRED)]
    for index, (label, value, target) in enumerate(requirements):
        met = completed or eligible or value >= target
        status = "Previously achieved" if (completed or eligible) else "Met" if met else "Not met"
        line = fonts.option_value_font.render(f"{label}: {value:,} / {target:,}  ({status})", True, (166, 234, 160) if met else (255, 255, 255))
        surface.blit(line, line.get_rect(center=(683, 185 + index * 38)))
    lines = ["Prestige 1 completed." if completed else "Meet all three requirements simultaneously to unlock Prestige.",
             "Reset level, ratings, cash, and fans back to starting amounts.",
             "Retain current residence and job. Others are locked again.",
             "Retain achievements, statistics, cosmetics, and lifetime collections.",
             "Unlock new cosmetics, residences, and jobs."]
    for i, line in enumerate(lines):
        image = fonts.difficulty_detail_font.render(line, True, (255, 255, 255))
        surface.blit(image, image.get_rect(center=(683, 300 + i * 27)))
    buttons.draw_button(PRESTIGE_NO, "Close")
    if not completed:
        buttons.draw_button(PRESTIGE_YES, "Confirm Prestige" if eligible and not state.guest_mode and state.current_profile_slot is not None else "Unavailable")

def _handle_prestige(event):
    if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
        state.career_prestige_prompt = False
    if event.type != pygame.MOUSEBUTTONDOWN or event.button != 1 or state.game_mouse_pos is None:
        return
    if PRESTIGE_NO.collidepoint(state.game_mouse_pos):
        state.career_prestige_prompt = False
    elif (PRESTIGE_YES.collidepoint(state.game_mouse_pos) and prestige.refresh(state)
          and not state.guest_mode and state.current_profile_slot is not None):
        try:
            if not career_saving.auto_save_career(accept_recovery=True):
                return
        except OSError:
            career_hub_controls.show_message("Prestige cancelled: could not save.", pygame.time.get_ticks())
            state.career_prestige_prompt = False
            return
        old_inbox = copy.deepcopy(state.career_inbox)
        old_mail_state = copy.deepcopy(state.career_mail_state)
        snapshot = prestige.transition(state)
        correspondence.observe_cash(state, "Prestige reset")
        inbox.prestige_unlocks(state)
        try:
            news_screen.add_career_news(f"{state.player_name.upper()} ENTERS PRESTIGE", "A new career chapter begins.", "general")
            saved = career_saving.auto_save_career(accept_recovery=True)
            if not saved:
                raise OSError("Prestige save failed")
        except OSError:
            prestige.rollback(state, snapshot)
            state.career_inbox = old_inbox
            state.career_mail_state = old_mail_state
            career_hub_controls.show_message("Prestige cancelled: could not save.", pygame.time.get_ticks())
        else:
            if saved:
                career_hub_controls.show_message("Prestige 1 unlocked! New cosmetics, jobs and residences.", pygame.time.get_ticks(), duration=8000)
                _open_inbox(inbox.PRESTIGE_ID)
        state.career_prestige_prompt = False



def get_career_month_name():
    if (
        1
        <= state.career_month
        <= 12
    ):
        return (
            career_names.CAREER_MONTH_NAMES[
                state.career_month
            ]
        )

    return "Unknown"

def get_career_news_preview(
        count=2
):

    news_screen.ensure_career_news()

    return (
        state.career_news_items[
            :count
        ]
    )

def get_current_career_activity():

    for entry in state.career_current_schedule:

        if (
            isinstance(entry, dict)  # skip a bad (non-dict) day from save data
            and entry.get(
                "day_number"
            )
            == state.career_day_of_month
        ):
            return entry

    return None

def current_career_schedule_entry():
    """Today's calendar entry, career_current_schedule[career_day_of_month - 1].

    None when bad save data leaves no such entry (B20): an empty or short schedule, a day of 0 or
    less (which must not wrap round to the end of the list), or an entry that is not a dict.
    """
    days = state.career_current_schedule
    day = state.career_day_of_month
    if not isinstance(days, list) or not isinstance(day, int) or not 1 <= day <= len(days):
        return None
    entry = days[day - 1]
    return entry if isinstance(entry, dict) else None

def start_career_activity(work=False):
    entry = current_career_schedule_entry()
    if entry is None:
        return  # no calendar entry for today (bad save data): stay on the hub, nothing to start
    alien = entry.get("event_id") == "alien_night"
    kind = "alien" if alien else "bigfoot"
    story = state.career_alien_story if alien else state.career_bigfoot_story
    activity = entry.get("career_activity")
    played = False
    if isinstance(activity, dict):
        # A night already played paid its reward: it is never replaced by a fresh night, so this
        # calendar day can't pay twice. "Played" also counts a result left by choose_option()
        # when the claimed flag itself is damaged, and a played night of the other story.
        played = (bool(activity.get("claimed")) or activity.get("stage") in ("result", "complete")
                  or "result_text" in activity or "cash_change" in activity)
        if not night_is_valid(activity, data=ALIEN_STORY if activity.get("kind") == "alien" else None):
            # A malformed night (B20) the activity screen can't show: a played one stays (and
            # the player stays on the hub); an unplayed one holds nothing, so a fresh night
            # replaces it.
            if played:
                return
            activity = None
    # A missing, malformed or out-of-date unplayed activity is replaced by a fresh night.
    if not isinstance(activity, dict) or (not played and (activity.get("kind") != kind or activity.get("version") != 2)):
        entry["career_activity"] = start_night(story, data=ALIEN_STORY if alien else None)
    state.current_state = state_names.STATE_CAREER_ACTIVITY
    career_saving.auto_save_career()


def complete_career_work_day():

    job_data = career_names.CAREER_JOBS.get(
        state.career_job,
        career_names.CAREER_JOBS[
            "custodian"
        ]
    )

    pay = job_data.get(
        "pay",
        0
    )

    # A pre-removal shift may already have paid out on this calendar entry. A missing day entry or
    # a non-dict activity (bad save data) holds no paid shift, so the work day pays normally.
    entry = current_career_schedule_entry()
    legacy_shift = entry.get("career_activity") if entry is not None else None
    if isinstance(legacy_shift, dict) and legacy_shift.get("kind") == "work" and legacy_shift.get("claimed"):
        pay = 0

    correspondence.observe_cash(state)
    state.career_cash += pay
    correspondence.observe_cash(state, 'Side jobs')

    calendar.advance_career_day(
        completed=True
    )

    return pay

def skip_career_day():
    calendar.reset_career_hub_runtime()
    calendar.advance_career_day(completed=False)


def skip_to_selected_career_day():
    calendar.ensure_career_schedule()
    skipped = career_hub_controls.days_to_skip(
        state.career_current_schedule, state.career_day_of_month
    )
    if not skipped:
        return
    calendar.reset_career_hub_runtime()
    # Use the existing calendar bookkeeping, with one save after the whole jump.
    # The selected day stays unplayed. Skipped activities grant no rewards.
    for _ in range(skipped):
        calendar.advance_career_day(completed=False, save_after=False)
    career_saving.auto_save_career()
    career_hub_controls.show_message(
        f"Skipped {skipped} day{'s' if skipped != 1 else ''}. "
        f"Day {state.career_day_of_month} is ready to play.", pygame.time.get_ticks()
    )


def time_warp_career(months):
    calendar.ensure_career_schedule()
    calendar.reset_career_hub_runtime()
    skipped=advance_months(months,lambda:(state.career_year,state.career_month,state.career_day_of_month),calendar.advance_career_day)
    career_saving.auto_save_career()
    career_hub_controls.show_message(f"Time Warp: skipped {months} month(s), {skipped} days.",pygame.time.get_ticks(),duration=4000)


def get_ordinal_day(number):
    try:
        number = int(number)
    except (TypeError, ValueError):
        return str(number)

    if 10 <= number % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(number % 10, "th")
    return f"{number}{suffix}"


def get_career_day_entry(day_number):
    for entry in state.career_current_schedule:
        if entry.get("day_number") == day_number:
            return entry
    return None


def start_career_cases():
    state.current_game_mode = "career"
    award_earned_trophies(state.case_collection_state, state.achievement_state)
    case_opening_screen.case_screen.enter(state.case_collection_state, state.career_cash, buy_case_for_screen, state.career_residence)
    state.current_state = state_names.STATE_CASE_OPENING


def buy_case_for_screen(case_id):
    if state.current_game_mode == "free":
        return purchase_loot_case(case_opening_screen.case_screen.state, case_id, case_opening_screen.case_screen.wallet)
    previous_mail_state = copy.deepcopy(state.career_mail_state)
    previous = (
        copy.deepcopy(state.case_collection_state),
        state.career_cash,
        copy.deepcopy(state.career_ratings),
        state.career_rating,
        state.career_fans,
        set(state.unlocked_menu_backgrounds),
        set(state.unlocked_felts),
        set(state.unlocked_titles),
        set(cursors.unlocked_cursors),
    )
    try:
        correspondence.observe_cash(state)
        receipt, state.career_cash = purchase_loot_case(
            state.case_collection_state,
            case_id,
            state.career_cash,
            fans=state.career_fans,
        )
        correspondence.observe_cash(state, 'Case opening')
        if receipt["kind"] == "rating":
            receipt["amount"] = apply_rating_change(state.career_ratings, receipt["game"], receipt["amount"])
            state.career_rating = state.career_ratings["overall"]
        elif receipt["kind"] == "fans":
            actual = clamp_player_fans(state.career_fans + receipt["amount"])
            receipt["amount"] = actual - state.career_fans
            state.career_fans = actual
        elif receipt["kind"] == "cosmetic":
            from solitaireplus.profile.cosmetics import unlock_reward
            item = CASE_ITEMS[receipt["item_id"]]
            unlock_reward(
                item.get("cosmetic_type"),
                item.get("asset_id"),
                state.unlocked_menu_backgrounds,
                state.unlocked_felts,
                state.unlocked_titles,
                cursors.unlocked_cursors,
            )
        career_saving.auto_save_career()
        return receipt, state.career_cash
    except Exception:
        correspondence.observe_cash(state)
        (
            old_state,
            state.career_cash,
            old_ratings,
            state.career_rating,
            state.career_fans,
            old_backgrounds,
            old_felts,
            old_titles,
            old_cursors,
        ) = previous
        correspondence.observe_cash(state, 'Case opening')
        state.career_mail_state = previous_mail_state
        state.case_collection_state.clear(); state.case_collection_state.update(old_state)
        state.career_ratings.clear(); state.career_ratings.update(old_ratings)
        state.unlocked_menu_backgrounds.clear(); state.unlocked_menu_backgrounds.update(old_backgrounds)
        state.unlocked_felts.clear(); state.unlocked_felts.update(old_felts)
        state.unlocked_titles.clear(); state.unlocked_titles.update(old_titles)
        cursors.unlocked_cursors.clear(); cursors.unlocked_cursors.update(old_cursors)
        raise


def start_career_cryptid():
    state.current_game_mode='career'
    collection_screen.cryptid_screen.enter_career(NPCS,state.cryptid_collection_state,career_saving.auto_save_career,settle_career_cryptid,
                                temporary=game_globals.game_namespace().get("guest_mode",False) or game_globals.game_namespace().get("current_profile_slot",1) is None)
    state.current_state=state_names.STATE_CRYPTID_CREATURES


def settle_career_cryptid(serial,winner):
    previous=copy.deepcopy(state.cryptid_collection_state)
    previous_progress=(state.player_xp,state.player_level,state.player_xp_to_next,list(state.level_up_queue))
    previous_cosmetics={name:set(game_globals.game_namespace()[name]) for name in ('unlocked_menu_backgrounds','unlocked_felts','unlocked_titles') if name in game_globals.game_namespace()}
    try:
        result=reward_battle(state.cryptid_collection_state,serial,winner)
        if result:
            progression=leveling.add_player_xp(result['xp'])
            state.level_up_queue.extend(progression['level_up_screens'])
            career_saving.auto_save_career()
        return result
    except OSError:
        state.cryptid_collection_state.clear();state.cryptid_collection_state.update(previous)
        state.player_xp,state.player_level,state.player_xp_to_next,queued=previous_progress
        state.level_up_queue[:]=queued
        for name,values in previous_cosmetics.items():
            game_globals.game_namespace()[name].clear();game_globals.game_namespace()[name].update(values)
        raise


def begin_career_profile_switch():
    if not career_saving.save_career_from_hub():
        return
    # A snapshot lets Back restore even a guest or an abandoned empty slot.
    state.profile_switch_snapshot = (
        state.current_profile_slot, state.guest_mode, copy.deepcopy(save_data.build_profile_save_data())
    )
    state.profile_select_return_state = state_names.STATE_CAREER_HUB
    state.profile_name_active = False
    state.profile_country_active = False
    state.profile_age_active = False
    state.profile_hometown_active = False
    state.profile_bio_active = False
    state.gender_dropdown_open = False
    state.favorite_suit_dropdown_open = False
    state.profile_message = ""
    state.pending_profile_slot = None
    state.profile_creation_mode = False
    state.confirm_delete_profile = False
    state.profile_delete_slot = None
    state.current_state = state_names.STATE_PROFILE_SELECT

career_fast_skip_yes_rect = pygame.Rect(
    505,
    438,
    160,
    48
)

career_fast_skip_no_rect = pygame.Rect(
    700,
    438,
    160,
    48
)



def draw_playoffs_intro():
    from solitaireplus.career import poker_playoffs as p
    details = p.intro_details(state.career_poker_playoffs, state.career_year, state.career_month)
    surface = window.game_surface
    surface.fill((16, 29, 26))
    panel = pygame.Rect(253, 65, 860, 638)
    pygame.draw.rect(surface, (25, 45, 39), panel, border_radius=14)
    pygame.draw.rect(surface, (194, 159, 80), panel, 2, border_radius=14)
    def line(text, y, size=28, color=(227, 231, 222)):
        font = ui_text.get_font(None, size)
        image = font.render(text, True, color)
        surface.blit(image, image.get_rect(center=(683, y)))
    gold = (225, 191, 112)
    line("POKER PLAYOFFS", 118, 64, gold)
    line(f"SEASON {details['season']}  |  ROUND {details['round']} OF {p.ROUND_COUNT}  |  TITLES {details['championships']}", 183, 30)
    for i in range(p.ROUND_COUNT):
        rect = pygame.Rect(443 + i * 61, 215, 53, 34)
        completed = details["champion"] or i + 1 < details["round"]
        current = not details["champion"] and i + 1 == details["round"]
        pygame.draw.rect(surface, (154, 119, 53) if current else (48, 95, 68) if completed else (48, 57, 53), rect, border_radius=5)
        image = ui_text.get_font(None, 25).render(str(i+1), True, (255,255,255))
        surface.blit(image, image.get_rect(center=rect.center))
    from solitaireplus.npc import manager as npc_manager
    from solitaireplus.npc import game_portraits
    roster = p.round_opponents(details["round"], npc_manager.NPCS, npc_manager.BASE_NPCS, state.career_poker_playoffs)
    chips, small, big = p.round_stakes(details["round"])
    line(f"FREE ENTRY   |   ${chips:,} in chips   |   ${small:,}/${big:,} blinds", 280, 28, gold)
    cutoff = p.qualifying_places(details["round"])
    line("Finish first to advance." if cutoff == 1 else f"Finish in the top {cutoff} to advance.", 313, 29)
    for i, npc in enumerate(roster):
        x = 373 + i * 207
        portrait = game_portraits.get_npc_portrait_surface(npc, 84)
        surface.blit(portrait, portrait.get_rect(center=(x, 378)))
        name = ui_text.get_font(None, 23).render(npc["name"], True, (227,231,222))
        surface.blit(name, name.get_rect(center=(x, 435)))
        rating = npc.get("career_ratings", {}).get("texas_holdem")
        saved = state.career_leaderboard_state.get(npc["id"], {}).get("ratings", {})
        rating = saved.get("texas_holdem", rating)
        label = f"Hold'em {rating:,}" if isinstance(rating, int) else npc.get("skill_tier", "").title()
        image = ui_text.get_font(None, 22).render(label, True, gold)
        surface.blit(image, image.get_rect(center=(x, 459)))
    minimum, maximum = p.hand_limits(details["round"])
    line(f"Cash out after {minimum} hands or finish at {maximum}; early exits are DNF.", 496, 26)
    line("Natural elimination in a qualifying place also advances you.", 526, 26)
    cash, fans, gain, loss = p.round_rewards(details["round"])
    line(f"Qualify: +${cash:,} and {fans:,} fans, plus table profit.", 556, 25, gold)
    line(f"Poker rating: {gain:+,} if qualified / {loss:+,} if unsuccessful.", 582, 24)
    if not details["available"] or len(roster) != 4:
        line("Championship complete." if details["champion"] else "Entry unavailable for this event.", 607, 23, gold)
    for rect, label, enabled in ((career_hub_controls.playoffs_back_rect, "Back to Hub", True),
                                  (career_hub_controls.playoffs_start_rect, "Start Tournament", details["available"] and len(roster) == 4)):
        hover = (
                enabled
                and state.game_mouse_pos is not None
                and rect.collidepoint(state.game_mouse_pos)
        )
        pygame.draw.rect(surface, (173, 140, 65) if hover else (105, 88, 49) if enabled else (62, 65, 62), rect, border_radius=7)
        image = ui_text.get_font(None, 30).render(label, True, (255,255,255) if enabled else (160,160,160))
        surface.blit(image, image.get_rect(center=rect.center))


def handle_playoffs_intro(event):
    """Consume modal input without passing clicks through to the hub."""
    if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
        career_hub_controls.playoffs_intro_open = False
        state.career_event_entry = None
    elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
        if state.game_mouse_pos is None:
            return
        if career_hub_controls.playoffs_back_rect.collidepoint(state.game_mouse_pos):
            sounds.audio.play_sound("button_click")
            career_hub_controls.playoffs_intro_open = False
            state.career_event_entry = None
        elif career_hub_controls.playoffs_start_rect.collidepoint(state.game_mouse_pos):
            from solitaireplus.career import poker_playoffs as p
            details = p.intro_details(state.career_poker_playoffs, state.career_year, state.career_month)
            entry = current_career_schedule_entry()
            if not details["available"] or not entry or entry.get("event_id") != "poker_playoffs" or entry.get("completed"):
                return
            from solitaireplus.games.poker import holdem_screen
            sounds.audio.play_sound("button_click")
            state.career_event_entry = entry
            if holdem_screen.start_poker_playoffs():
                career_hub_controls.playoffs_intro_open = False
            else:
                career_hub_controls.playoffs_intro_open = False
                state.career_event_entry = None
                career_hub_controls.show_message("Playoffs entry unavailable.", pygame.time.get_ticks())


def _event_warp_date():
    return state.career_year, state.career_month, state.career_day_of_month


def _event_warp_status(key):
    from solitaireplus.career import poker_playoffs
    if key == "bigfoot_night" and state.career_bigfoot_story.get("finished"):
        return "Completed"
    if key == "alien_night":
        if state.career_alien_story.get("finished"):
            return "Completed"
        if not state.career_bigfoot_story.get("finished"):
            return "Locked: finish Bigfoot Night"
    return None


def _event_warp_available(key, year, month, entry):
    from solitaireplus.career import poker_playoffs
    if _event_warp_status(key):
        return False
    activity = entry.get("career_activity")
    if isinstance(activity, dict) and activity.get("claimed"):
        return False
    if key == "poker_playoffs":
        return month % 2 == 1 and poker_playoffs.can_enter(
            state.career_poker_playoffs, poker_playoffs.event_period(year, month))
    return True


def _event_warp_rows():
    from solitaireplus.career import event_warp
    calendar.ensure_career_schedule()
    date = _event_warp_date()
    # One shared preview per month, not one calendar generation per event.
    previews = {}
    def build(year, month):
        if (year, month) not in previews:
            previews[year, month] = calendar.build_default_career_schedule(year, month, 1)
        return previews[year, month]
    rows = []
    for key, label in event_warp.EVENTS:
        status = _event_warp_status(key)
        target = None if status else event_warp.find_next(key, date,
            state.career_current_schedule, build, _event_warp_available)
        rows.append((key, label, status, target))
    return rows


def _open_event_warp():
    controls = career_hub_controls
    controls.warp_open = False
    controls.event_warp_open = True
    controls.event_warp_target = None
    controls.event_warp_rows = _event_warp_rows()


def _draw_event_warp():
    from solitaireplus.ui import text as text_ui
    controls = career_hub_controls
    surface = window.game_surface
    overlay = pygame.Surface((BASE_WIDTH, BASE_HEIGHT), pygame.SRCALPHA)
    overlay.fill((0, 0, 0, 140))
    surface.blit(overlay, (0, 0))
    panel = pygame.Rect(350, 72, 666, 624)
    pygame.draw.rect(surface, (248, 250, 247), panel, border_radius=10)
    pygame.draw.rect(surface, (38, 93, 64), panel, 2, border_radius=10)
    title = text_ui.get_font("Arial", 26, bold=True, sysfont=True)
    font = text_ui.get_font("Arial", 18, sysfont=True)
    small = text_ui.get_font("Arial", 15, sysfont=True)
    def label(value, x, y, color=(25, 34, 29), f=font):
        surface.blit(f.render(value, True, color), (x, y))
    def button(rect, value):
        pygame.draw.rect(surface, (45, 103, 72), rect, border_radius=4)
        img = font.render(value, True, (255, 255, 255))
        surface.blit(img, img.get_rect(center=rect.center))
    label("Event Warp", 373, 86, f=title)
    controls.event_warp_close = pygame.Rect(906, 84, 90, 32)
    button(controls.event_warp_close, "Close")
    controls.event_warp_buttons = {}
    if controls.event_warp_target is not None:
        key, name, _, target = controls.event_warp_target
        y, m, d, skip = target
        label(f"Warp to {name}?", 373, 180, f=title)
        label(f"{y:04d}-{m:02d} / Day {d}   |   Skip {skip} career days", 373, 230)
        label("Earlier activities will be skipped without rewards.", 373, 270)
        controls.event_warp_yes = pygame.Rect(730, 340, 245, 44)
        controls.event_warp_no = pygame.Rect(390, 340, 245, 44)
        button(controls.event_warp_yes, "Confirm Warp")
        button(controls.event_warp_no, "Cancel")
        return
    label("Choose the next available event. No rewards for skipped days.", 373, 125, f=small)
    for index, row in enumerate(controls.event_warp_rows):
        key, name, status, target = row
        top = 150 + index * 44
        label(name, 373, top, f=font)
        if target is None:
            label(status or "Not scheduled in next 3 months", 373, top + 21, (100, 105, 100), small)
        else:
            y, m, d, skip = target
            label(f"{y:04d}-{m:02d} / Day {d}  |  {'Today' if not skip else str(skip) + ' days ahead'}", 373, top + 21, (65, 85, 72), small)
            rect = pygame.Rect(878, top + 2, 116, 32)
            controls.event_warp_buttons[key] = (rect, row)
            button(rect, "Today" if not skip else "Warp")


def _handle_event_warp(event):
    from solitaireplus.career import event_warp
    controls = career_hub_controls
    if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
        controls.event_warp_open = False
        controls.event_warp_target = None
        return
    if event.type != pygame.MOUSEBUTTONDOWN or event.button != 1 or state.game_mouse_pos is None:
        return
    mouse = state.game_mouse_pos
    if controls.event_warp_close.collidepoint(mouse):
        sounds.audio.play_sound("button_click")
        controls.event_warp_open = False
        controls.event_warp_target = None
        return
    if controls.event_warp_target is not None:
        if controls.event_warp_no.collidepoint(mouse):
            sounds.audio.play_sound("button_click")
            controls.event_warp_target = None
        elif controls.event_warp_yes.collidepoint(mouse):
            sounds.audio.play_sound("button_click")
            key, name, _, expected = controls.event_warp_target
            row = next((r for r in _event_warp_rows() if r[0] == key), None)
            if not row or row[3] != expected:
                _open_event_warp()
                return
            calendar.reset_career_hub_runtime()
            skipped = event_warp.advance_to(expected[:3], _event_warp_date, calendar.advance_career_day)
            entry = current_career_schedule_entry()
            found = event_warp.matches(entry, key) and _event_warp_available(key, *expected[:2], entry)
            career_saving.auto_save_career()
            controls.show_message(f"{name}: skipped {skipped} days." if found else "Event changed; check calendar.", pygame.time.get_ticks(), duration=5000)
        return
    for rect, row in controls.event_warp_buttons.values():
        if rect.collidepoint(mouse):
            sounds.audio.play_sound("button_click")
            if row[3][3] == 0:
                controls.event_warp_open = False
                controls.show_message("Today's event is ready to play.", pygame.time.get_ticks())
            else:
                controls.event_warp_target = row
            return


def draw_playoffs_result():
    result = career_hub_controls.playoffs_result
    if not result:
        return
    surface = window.game_surface
    surface.fill((16, 29, 26))
    panel = pygame.Rect(253, 38, 860, 692)
    advanced = result['outcome'] == 'advanced'
    accent = (231, 194, 109) if result['champion'] else (126, 218, 158) if advanced else (242, 143, 132)
    pygame.draw.rect(surface, (25, 45, 39), panel, border_radius=14)
    pygame.draw.rect(surface, accent, panel, 2, border_radius=14)
    def line(text, y, size=25, color=(232, 237, 232), x=683, align='center', max_width=800):
        font = ui_text.get_font(['arial', 'dejavusans'], size, sysfont=True)
        image = font.render(str(text), True, color)
        while image.get_width() > max_width and size > 13:
            size -= 1
            image = ui_text.get_font(['arial', 'dejavusans'], size, sysfont=True).render(str(text), True, color)
        rect = image.get_rect()
        if align == 'left':
            rect.midleft = (x, y)
        elif align == 'right':
            rect.midright = (x, y)
        else:
            rect.center = (x, y)
        surface.blit(image, rect)
    line('POKER PLAYOFFS  |  S+TV', 66, 23)
    line('POKER PLAYOFFS CHAMPION' if result['champion'] else f"ROUND {result['round']} COMPLETE", 108, 40, accent)
    subtitle = f"SEASON {result['season']} WON - NEXT SEASON AT NEXT EVENT" if result['champion'] else f"QUALIFIED FOR ROUND {result['round']+1}" if advanced else 'DID NOT QUALIFY - RETRY NEXT EVENT'
    line(subtitle, 153, 29, accent)
    line(f"{result['hands']} completed hands  |  {'Qualified' if advanced else result['outcome'].upper()}", 187, 22)
    line('FINAL STANDINGS', 224, 25, accent)
    for i, row in enumerate(result['standings']):
        y = 262 + 42*i
        color = (141, 226, 167) if row['status'] == 'ADV' else (194, 200, 196)
        if row['player']:
            pygame.draw.rect(surface, (42, 74, 63), pygame.Rect(290, y-20, 786, 40), border_radius=5)
        line(str(row['rank'])+'.', y, 23, color, 315, 'left', 45)
        line(row['name'] + (' (You)' if row['player'] else ''), y, 23, color, 365, 'left', 410)
        line(f"${row['chips']:,}", y, 23, color, 952, 'right', 155)
        line(row['status'], y, 21, color, 1030, 'right', 75)
    pygame.draw.line(surface, accent, (295, 461), (1071, 461), 1)
    line('ROUND REWARDS', 485, 25, accent)
    line(f"Table profit +${result['profit']:,}   |   Round bonus +${result['bonus_cash']:,}", 520, 24)
    line(f"Total cash +${result['profit']+result['bonus_cash']:,}", 555, 29, accent)
    line(f"Fans +{result['actual_fans']:,}   |   Poker rating {result['actual_rating']:+,}", 594, 26, accent)
    rect = career_hub_controls.playoffs_result_continue
    buttons.draw_button(rect, 'Continue', font=career_hub_controls.font)


def handle_playoffs_result(event):
    if (event.type == pygame.KEYDOWN and event.key in (pygame.K_RETURN, pygame.K_ESCAPE)
            or event.type == pygame.MOUSEBUTTONDOWN and event.button == 1
            and state.game_mouse_pos is not None
            and career_hub_controls.playoffs_result_continue.collidepoint(state.game_mouse_pos)):
        sounds.audio.play_sound('button_click')
        career_hub_controls.playoffs_result = None


def draw_career_hub():
    if career_hub_controls.playoffs_result is not None:
        draw_playoffs_result()
        return
    if career_hub_controls.playoffs_intro_open:
        draw_playoffs_intro()
        return

    # ==================================================
    # SHARED PAGE GEOMETRY
    # ==================================================

    center_x = 320
    center_width = 846

    calendar_rect = pygame.Rect(
        center_x,
        144,
        center_width,
        555
    )
    # ==================================================
    # PAGE BACKGROUND
    # ==================================================

    window.game_surface.fill(
        (
            245,
            245,
            245
        )
    )

    # ==================================================
    # Career Website Banner
    # ==================================================

    career_header = (
        get_career_hub_image(
            "career_header.png",
            (
                848,
                56
            )
        )
    )

    if career_header is not None:
        window.game_surface.blit(
            career_header,
            (
                320,
                0
            )
        )

    career_url_surface = (
        fonts.option_value_font.render(
            "https://www.mysolitairecareer.weebly.biz",
            True,
            (
                0,
                0,
                0
            )
        )
    )

    window.game_surface.blit(
        career_url_surface,
        (
            625,
            20
        )
    )


    # ==================================================
    # LEFT COLUMN
    # ==================================================

    left_column_rect = pygame.Rect(
        0,
        0,
        320,
        768
    )

    pygame.draw.rect(
        window.game_surface,
        (
            250,
            250,
            250
        ),
        left_column_rect
    )

    pygame.draw.rect(
        window.game_surface,
        (
            0,
            0,
            0
        ),
        left_column_rect,
        3
    )

    counter_image = get_career_hub_image(
        "visitor_counter.png",
        (
            140,
            32
        )
    )

    if counter_image is not None:
        window.game_surface.blit(
            counter_image,
            (
                18,
                742
            )
        )

    best_viewed_image = get_career_hub_image(
        "best_viewed_1080p.png",
        (
            120,
            31
        )
    )

    award_image = get_career_hub_image(
        "web_award.png",
        (
            88,
            31
        )
    )

    if best_viewed_image is not None:
        window.game_surface.blit(
            best_viewed_image,
            (
                center_x + 15,
                105
            )
        )

    if award_image is not None:
        window.game_surface.blit(
            award_image,
            (
                center_x + 145,
                105
            )
        )

    # Avatar panel

    avatar_panel_rect = pygame.Rect(
        18,
        18,
        285,
        235
    )

    pygame.draw.rect(
        window.game_surface,
        (
            210,
            210,
            210
        ),
        avatar_panel_rect
    )

    pygame.draw.rect(
        window.game_surface,
        (
            0,
            0,
            0
        ),
        avatar_panel_rect,
        2
    )

    avatar = profile_editor.get_profile_avatar()

    avatar_preview = pygame.transform.smoothscale(
        avatar,
        (
            190,
            228
        )
    )

    avatar_preview_rect = avatar_preview.get_rect(
        center=avatar_panel_rect.center
    )

    window.game_surface.blit(
        avatar_preview,
        avatar_preview_rect
    )

    # Name

    name_surface = fonts.option_label_font.render(
        state.player_name,
        True,
        (
            0,
            0,
            0
        )
    )

    name_rect = name_surface.get_rect(
        center=(
            160,
            272
        )
    )

    window.game_surface.blit(
        name_surface,
        name_rect
    )

    # Prestige / Level / XP
    prestige_label = f"Prestige: {state.career_prestige}"
    if state.career_prestige:
        shadow = fonts.option_value_font.render(prestige_label, True, (140, 100, 0))
        for dx, dy in ((-2, 0), (2, 0), (0, -2), (0, 2), (-1, -1), (1, 1)):
            window.game_surface.blit(shadow, (18 + dx, 292 + dy))
        prestige_color = (255, 222, 55)
    else:
        prestige_color = (0, 0, 0)
    window.game_surface.blit(fonts.option_value_font.render(prestige_label, True, prestige_color), (18, 292))

    level_surface = fonts.option_value_font.render(
        f"Level: {state.player_level}",
        True,
        (
            0,
            0,
            0
        )
    )

    window.game_surface.blit(
        level_surface,
        (
            18,
            316
        )
    )

    if state.player_xp_to_next is not None:
        xp_text = (
            f"XP: {state.player_xp:,} / "
            f"{state.player_xp_to_next:,}"
        )
    else:
        xp_text = (
            f"XP: {state.player_xp:,} / MAX"
        )

    xp_surface = fonts.option_value_font.render(
        xp_text,
        True,
        (
            0,
            0,
            0
        )
    )

    window.game_surface.blit(
        xp_surface,
        (
            18,
            340
        )
    )

    # Career progress panel

    career_panel_rect = pygame.Rect(
        0,
        365,
        320,
        250
    )

    pygame.draw.rect(
        window.game_surface,
        (
            255,
            255,
            255
        ),
        career_panel_rect
    )

    pygame.draw.rect(
        window.game_surface,
        (
            220,
            0,
            0
        ),
        career_panel_rect,
        5
    )

    career_heading = fonts.option_label_font.render(
        "CAREER PROGRESS",
        True,
        (
            0,
            0,
            0
        )
    )

    career_heading_rect = career_heading.get_rect(
        center=(
            career_panel_rect.centerx,
            career_panel_rect.y + 28
        )
    )

    window.game_surface.blit(
        career_heading,
        career_heading_rect
    )

    career_lines = [
        f"Global Rating: {state.career_rating:,}",
        f"Global Rank: #{leaderboard_engine.get_player_leaderboard_rank()}",
        f"Cash: ${state.career_cash:,}",
        f"Career Day: {state.career_day:,}",
        f"Residence: {career_names.get_career_residence_name()}",
        f"Fans: {state.career_fans:,}",
        f"Side Job: {career_names.get_career_job_name()}",
    ]

    career_stat_icons = {
        0: "icon_rating.png",
        1: "icon_leaderboard.png",
        2: "icon_cash.png",
        3: "icon_day.png",
        4: "icon_residence.png",
        5: "icon_fans.png",
        6: "icon_job.png",
    }

    for index, line_text in enumerate(
            career_lines
    ):

        line_y = (
                career_panel_rect.y
                + 58
                + index * 25
        )

        icon_filename = (
            career_stat_icons.get(
                index
            )
        )

        text_x = (
                career_panel_rect.x + 18
        )

        if icon_filename:

            icon = (
                get_career_hub_image(
                    icon_filename,
                    (
                        24,
                        24
                    )
                )
            )

            if icon is not None:
                window.game_surface.blit(
                    icon,
                    (
                        career_panel_rect.x + 10,
                        line_y - 2
                    )
                )

                text_x = (
                        career_panel_rect.x + 40
                )

        line_surface = (
            fonts.difficulty_detail_font.render(
                line_text,
                True,
                (
                    0,
                    0,
                    0
                )
            )
        )

        window.game_surface.blit(
            line_surface,
            (
                text_x,
                line_y
            )
        )

    prestige.refresh(state)

    # Compact statistics and separate Games panel.
    stats_panel_rect = career_hub_controls.stats_panel_rect
    pygame.draw.rect(window.game_surface, (255, 255, 255), stats_panel_rect)
    pygame.draw.rect(window.game_surface, (20, 60, 220), stats_panel_rect, 5)
    heading = fonts.option_value_font.render("STATISTICS", True, (0, 0, 0))
    window.game_surface.blit(heading, heading.get_rect(center=(stats_panel_rect.centerx, stats_panel_rect.y + 16)))
    stats_lines = [
        f"Rounds Won: {state.career_rounds_won:,}",
        f"Challenges Won: {state.career_challenges_won:,}",
        f"Total Moves: {state.career_total_moves:,}",
    ]
    for index, text in enumerate(stats_lines):
        line = fonts.difficulty_detail_font.render(text, True, (0, 0, 0))
        # Large career totals must stay inside the sidebar.
        if line.get_width() > 290:
            line = pygame.transform.smoothscale(line, (290, line.get_height()))
        window.game_surface.blit(line, (15, stats_panel_rect.y + 29 + index * 19))

    games_rect = career_hub_controls.games_panel_rect
    pygame.draw.rect(window.game_surface, (255, 255, 255), games_rect)
    pygame.draw.rect(window.game_surface, (50, 110, 75), games_rect, 5)
    buttons.draw_button(PRESTIGE_RECT, "PRESTIGE STATUS", font=career_hub_controls.font)
    count = inbox.unread(state)
    buttons.draw_button(MAIL_RECT, f"EMAIL ({count})" if count else "EMAIL", font=career_hub_controls.font)


    # ==================================================
    # CENTER CALENDAR AREA
    # ==================================================

    date_header_rect = pygame.Rect(
        center_x,
        64,
        center_width,
        80
    )

    pygame.draw.rect(
        window.game_surface,
        (
            250,
            250,
            250
        ),
        date_header_rect
    )

    date_title = ui_text.get_font(
        None,
        58,
        sysfont=True
    ).render(
        f"{get_career_month_name()} {state.career_year}",
        True,
        (
            0,
            0,
            0
        )
    )

    date_title_rect = date_title.get_rect(
        center=(date_header_rect.centerx, 91)
    )

    window.game_surface.blit(
        date_title,
        date_title_rect
    )

    calendar_half_text = (
        "Days 1-15"
        if state.career_day_of_month <= 15
        else "Days 16-30"
    )
    calendar_status_surface = fonts.difficulty_detail_font.render(
        f"{calendar_half_text}   |   Last updated: Career Day {state.career_day}",
        True,
        (80, 80, 80)
    )
    window.game_surface.blit(
        calendar_status_surface,
        calendar_status_surface.get_rect(
            center=(date_header_rect.centerx, 129)
        )
    )


    pygame.draw.rect(
        window.game_surface,
        (
            252,
            252,
            252
        ),
        calendar_rect
    )

    pygame.draw.rect(
        window.game_surface,
        (
            0,
            0,
            0
        ),
        calendar_rect,
        2
    )

    badge_image = get_career_hub_image(
        "career_central_badge.png",
        (
            140,
            36
        )
    )

    if badge_image is not None:
        window.game_surface.blit(
            badge_image,
            (
                center_x + 8,
                101
            )
        )

    calendar.ensure_career_schedule()
    leaderboard_engine.ensure_career_leaderboard()
    news_screen.ensure_career_news()

    columns = 5
    rows = 3

    cell_width = (
            calendar_rect.width
            // columns
    )

    cell_height = (
            calendar_rect.height
            // rows
    )

    calendar_page_start = 0 if state.career_day_of_month <= 15 else 15
    calendar_page_entries = state.career_current_schedule[
        calendar_page_start:calendar_page_start + 15
    ]

    career_hub_controls.begin_calendar(
        state.career_current_schedule,
        state.career_day_of_month
    )

    # Reset these every frame.
    state.career_calendar_action_rect = pygame.Rect(
        0,
        0,
        0,
        0
    )

    state.career_calendar_skip_rect = pygame.Rect(
        0,
        0,
        0,
        0
    )

    # One history scan per frame, rather than one per visible past day.
    history_by_day = (
        calendar.completed_days_for_month(
            state.career_completed_days, state.career_year, state.career_month
        )
        if any(entry["day_number"] < state.career_day_of_month
               for entry in calendar_page_entries)
        else {}
    )

    for schedule_index, entry in enumerate(
            calendar_page_entries
    ):

        row = (
                schedule_index
                // columns
        )

        column = (
                schedule_index
                % columns
        )

        cell_rect = pygame.Rect(
            calendar_rect.x
            + column * cell_width,

            calendar_rect.y
            + row * cell_height,

            cell_width,
            cell_height
        )

        # ==================================================
        # Determine state of day
        # ==================================================

        is_current_day = (
                entry[
                    "day_number"
                ]
                == state.career_day_of_month
        )

        is_past_day = (
                entry[
                    "day_number"
                ]
                < state.career_day_of_month
        )

        # ==================================================
        # Cell background
        # ==================================================

        if is_current_day:
            cell_fill = (
                255,
                248,
                220
            )

        elif is_past_day:
            cell_fill = (
                225,
                225,
                225
            )

        else:
            cell_fill = (
                250,
                250,
                250
            )

        pygame.draw.rect(
            window.game_surface,
            cell_fill,
            cell_rect
        )

        career_hub_controls.register_day(entry["day_number"], cell_rect)
        if career_hub_controls.selected_day == entry["day_number"]:
            cell_fill = (220, 238, 255)
            pygame.draw.rect(window.game_surface, cell_fill, cell_rect)

        # Current day gets a red outline like
        # your Photoshop mock-up.
        border_color = (
            (220, 0, 0)
            if is_current_day
            else (35, 110, 190)
            if career_hub_controls.selected_day == entry["day_number"]
            else (0, 0, 0)
        )

        border_width = (
            4
            if is_current_day
            else 2
        )

        pygame.draw.rect(
            window.game_surface,
            border_color,
            cell_rect,
            border_width
        )

        # ==================================================
        # Header
        # ==================================================

        weekday_name = (
            calendar.CAREER_WEEKDAY_NAMES[
                entry[
                    "weekday_index"
                ]
            ]
        )

        weekday_surface = (
            fonts.difficulty_detail_font.render(
                weekday_name,
                True,
                (
                    0,
                    0,
                    0
                )
            )
        )

        window.game_surface.blit(
            weekday_surface,
            (
                cell_rect.x + 8,
                cell_rect.y + 6
            )
        )

        day_surface = (
            fonts.option_label_font.render(
                str(
                    entry[
                        "day_number"
                    ]
                ),
                True,
                (
                    220,
                    0,
                    40
                )
            )
        )

        day_rect = (
            day_surface.get_rect(
                top=cell_rect.y + 2,
                right=cell_rect.right - 8
            )
        )

        window.game_surface.blit(
            day_surface,
            day_rect
        )

        # Header divider
        pygame.draw.line(
            window.game_surface,
            (
                0,
                0,
                0
            ),
            (
                cell_rect.x,
                cell_rect.y + 34
            ),
            (
                cell_rect.right,
                cell_rect.y + 34
            ),
            2
        )

        # Future days get a one-click fast-forward shortcut. The whole square
        # still supports the existing select + toolbar flow.
        if not is_current_day and not is_past_day:
            fast_skip_rect = pygame.Rect(
                cell_rect.right - 34,
                cell_rect.bottom - 30,
                24,
                20
            )
            career_hub_controls.register_fast_skip(
                entry["day_number"],
                fast_skip_rect
            )

            hovered_fast = (
                state.game_mouse_pos is not None
                and fast_skip_rect.collidepoint(state.game_mouse_pos)
            )
            pygame.draw.rect(
                window.game_surface,
                (210, 228, 246) if hovered_fast else (232, 239, 246),
                fast_skip_rect,
                border_radius=4
            )
            pygame.draw.rect(
                window.game_surface,
                (35, 90, 150),
                fast_skip_rect,
                1,
                border_radius=4
            )

            triangle_y = fast_skip_rect.centery
            for triangle_x in (fast_skip_rect.x + 6, fast_skip_rect.x + 12):
                pygame.draw.polygon(
                    window.game_surface,
                    (35, 90, 150),
                    [
                        (triangle_x, triangle_y - 5),
                        (triangle_x, triangle_y + 5),
                        (triangle_x + 6, triangle_y),
                    ]
                )

        # ==================================================
        # Past days
        # ==================================================

        if is_past_day:

            history_entry = history_by_day.get(entry["day_number"])

            if (
                    history_entry is not None
                    and not history_entry.get(
                "completed",
                True
            )
            ):
                status_text = "Skipped"

            else:
                status_text = "Completed"

            completed_surface = (
                fonts.difficulty_detail_font.render(
                    status_text,
                    True,
                    (
                        100,
                        100,
                        100
                    )
                )
            )

            completed_rect = (
                completed_surface.get_rect(
                    center=(
                        cell_rect.centerx,
                        cell_rect.centery
                    )
                )
            )

            window.game_surface.blit(
                completed_surface,
                completed_rect
            )

            continue

        # ==================================================
        # Activity title
        # ==================================================

        activity_type = entry[
            "activity_type"
        ]

        activity_title = entry.get(
            "title",
            ""
        )

        activity_icon_map = {
            night.CAREER_ACTIVITY_ROUND:
                "icon_round.png",

            night.CAREER_ACTIVITY_WORK:
                "icon_work.png",

            night.CAREER_ACTIVITY_CHALLENGE:
                "icon_challenge.png",

            night.CAREER_ACTIVITY_EVENT:
                "icon_event.png",

        }

        activity_icon_name = (
            activity_icon_map.get(
                activity_type
            )
        )

        if activity_icon_name:

            activity_icon = (
                get_career_hub_image(
                    activity_icon_name,
                    (
                        26,
                        26
                    )
                )
            )

            if activity_icon is not None:
                window.game_surface.blit(
                    activity_icon,
                    (
                        cell_rect.x + 10,
                        cell_rect.y + 38
                    )
                )


        # ----------------------------------------------
        # Challenge
        # ----------------------------------------------

        if (
                activity_type
                == night.CAREER_ACTIVITY_CHALLENGE
        ):
            line_1 = "Action Challenge:" if entry.get("challenge_id") == "dead_mans_hand" else "Challenge Round:"

            line_2 = entry.get(
                "challenge_name",
                ""
            )

            title_surface = (
                fonts.difficulty_detail_font.render(
                    line_1,
                    True,
                    (
                        0,
                        0,
                        0
                    )
                )
            )

            title_rect = (
                title_surface.get_rect(
                    center=(
                        cell_rect.centerx,
                        cell_rect.y + 52
                    )
                )
            )

            window.game_surface.blit(
                title_surface,
                title_rect
            )

            font = fonts.option_label_font
            words = line_2.split()
            lines = []
            line = ""
            available = cell_rect.width - 18
            for word in words:
                candidate = (line + " " + word).strip()
                if line and font.size(candidate)[0] > available:
                    lines.append(line)
                    line = word
                else:
                    line = candidate
            if line:
                lines.append(line)
            old_clip = window.game_surface.get_clip()
            window.game_surface.set_clip(cell_rect.inflate(-8, -4))
            for i, line in enumerate(lines):
                if cell_rect.y + 78 + i * 23 > cell_rect.bottom - 38:
                    break
                surf = font.render(line, True, (0, 0, 0))
                if surf.get_width() > available:
                    surf = pygame.transform.smoothscale(surf, (available, surf.get_height()))
                window.game_surface.blit(surf, surf.get_rect(center=(cell_rect.centerx, cell_rect.y + 78 + i * 23)))
            window.game_surface.set_clip(old_clip)

        # ----------------------------------------------
        # Everything else
        # ----------------------------------------------

        else:
            words = activity_title.split()
            if activity_title == "Head-to-Head":
                words = ["Head-to-", "Head"]
            title_lines = ["Head-to-", "Head"] if activity_title == "Head-to-Head" else [activity_title]

            if fonts.option_label_font.size(activity_title)[0] > cell_rect.width - 18 and len(words) > 1:
                best_split = 1
                best_width = 10 ** 9
                for split_index in range(1, len(words)):
                    line_a = " ".join(words[:split_index])
                    line_b = " ".join(words[split_index:])
                    candidate_width = max(
                        fonts.option_label_font.size(line_a)[0],
                        fonts.option_label_font.size(line_b)[0]
                    )
                    if candidate_width < best_width:
                        best_width = candidate_width
                        best_split = split_index
                title_lines = [
                    " ".join(words[:best_split]),
                    " ".join(words[best_split:]),
                ]

            base_y = cell_rect.y + (70 if len(title_lines) == 2 else 82)
            for line_index, title_line in enumerate(title_lines):
                activity_surface = ui_text.render_text_fit(
                    title_line,
                    fonts.option_label_font,
                    cell_rect.width - 18,
                    (0, 0, 0),
                    minimum_size=18
                )
                activity_rect = activity_surface.get_rect(
                    center=(
                        cell_rect.centerx,
                        base_y + line_index * 24
                    )
                )
                window.game_surface.blit(activity_surface, activity_rect)

        # ==================================================
        # Only current day has buttons
        # ==================================================

        if is_current_day:

            state.career_calendar_action_rect = (
                pygame.Rect(
                    cell_rect.x + 12,
                    cell_rect.bottom - 78,
                    cell_rect.width - 24,
                    34
                )
            )

            state.career_calendar_skip_rect = (
                pygame.Rect(
                    cell_rect.x + 12,
                    cell_rect.bottom - 38,
                    cell_rect.width - 24,
                    28
                )
            )

            # ----------------------------------------------
            # Action button label
            # ----------------------------------------------

            if (
                    activity_type
                    == night.CAREER_ACTIVITY_ROUND
            ):
                action_text = "Play Solitaire"

            elif (
                    activity_type
                    == night.CAREER_ACTIVITY_WORK
            ):
                action_text = "Go to Work"

            elif (
                    activity_type
                    == night.CAREER_ACTIVITY_CHALLENGE
            ):
                action_text = "Play DMH" if entry.get("challenge_id") == "dead_mans_hand" else "Play Challenge"


            elif (
                    activity_type
                    == night.CAREER_ACTIVITY_EVENT

            ):
                action_text = "View Event"


            elif activity_type in (

                    night.CAREER_ACTIVITY_CASUAL_CARDS,
                    night.CAREER_ACTIVITY_POKER_NIGHT,
                    night.CAREER_ACTIVITY_CASINO_NIGHT,
                    night.CAREER_ACTIVITY_NICHE_NIGHT,
                    night.CAREER_ACTIVITY_ARCADE_NIGHT

            ):

                action_text = "Play"


            else:
                action_text = "Continue"

            buttons.draw_button(
                state.career_calendar_action_rect,
                action_text,
                font=fonts.difficulty_detail_font
            )

            buttons.draw_button(
                state.career_calendar_skip_rect,
                "Skip Day",
                font=fonts.difficulty_detail_font
            )

    # ==================================================
    # RIGHT COLUMN
    # ==================================================

    right_x = 1166
    right_width = 200

    leaderboard_rect = pygame.Rect(
        right_x,
        0,
        right_width,
        410
    )

    pygame.draw.rect(
        window.game_surface,
        (
            250,
            250,
            250
        ),
        leaderboard_rect
    )

    pygame.draw.rect(
        window.game_surface,
        (
            0,
            0,
            0
        ),
        leaderboard_rect,
        3
    )

    top10_header = (
        get_career_hub_image(
            "top10_header.png",
            (
                180,
                38
            )
        )
    )

    if top10_header is not None:

        top10_header_rect = (
            top10_header.get_rect(
                center=(
                    leaderboard_rect.centerx,
                    leaderboard_rect.y + 24
                )
            )
        )

        window.game_surface.blit(
            top10_header,
            top10_header_rect
        )

    else:

        fallback_surface = (
            fonts.option_label_font.render(
                "TOP 10",
                True,
                (
                    0,
                    0,
                    0
                )
            )
        )

        fallback_rect = (
            fallback_surface.get_rect(
                center=(
                    leaderboard_rect.centerx,
                    leaderboard_rect.y + 24
                )
            )
        )

        window.game_surface.blit(
            fallback_surface,
            fallback_rect
        )

    leaderboard_preview = (
        leaderboard_engine.get_career_leaderboard()[
            :10
        ]
    )

    for index, entry in enumerate(
            leaderboard_preview
    ):
        text = (
            f"{index + 1}. "
            f"{entry['name']}"
        )

        line = (
            fonts.difficulty_detail_font.render(
                text,
                True,
                (
                    0,
                    0,
                    0
                )
            )
        )

        window.game_surface.blit(
            line,
            (
                right_x + 10,
                52 + index * 23
            )
        )

    buttons.draw_button(
        state.career_leaderboards_rect,
        "View Leaderboards"
    )

    news_rect = pygame.Rect(
        right_x,
        350,
        right_width,
        350
    )

    pygame.draw.rect(
        window.game_surface,
        (
            245,
            241,
            222
        ),
        news_rect
    )

    pygame.draw.rect(
        window.game_surface,
        (
            0,
            0,
            0
        ),
        news_rect,
        3
    )

    courrier_preview = (
        get_career_hub_image(
            "courrier_preview.png",
            (
                185,
                40
            )
        )
    )

    if courrier_preview is not None:

        courrier_preview_rect = (
            courrier_preview.get_rect(
                center=(
                    news_rect.centerx,
                    news_rect.y + 28
                )
            )
        )

        window.game_surface.blit(
            courrier_preview,
            courrier_preview_rect
        )

    else:

        fallback_title = (
            fonts.option_label_font.render(
                "THE CARDED COURRIER",
                True,
                (
                    0,
                    0,
                    0
                )
            )
        )

        fallback_rect = (
            fallback_title.get_rect(
                center=(
                    news_rect.centerx,
                    news_rect.y + 28
                )
            )
        )

        window.game_surface.blit(
            fallback_title,
            fallback_rect
        )

    pygame.draw.line(
        window.game_surface,
        (
            0,
            0,
            0
        ),
        (
            news_rect.x + 12,
            news_rect.y + 52
        ),
        (
            news_rect.right - 12,
            news_rect.y + 52
        ),
        2
    )

    # ==================================================
    # Newspaper Preview
    # ==================================================

    news_preview = (
        get_career_news_preview(
            1
        )
    )

    preview_y = (
            news_rect.y + 68
    )

    for item in news_preview:
        # ----------------------------------------------
        # Headline
        # ----------------------------------------------

        headline = (
            item.get(
                "headline",
                "UNTITLED STORY"
            )
        )

        headline_rect = pygame.Rect(
            news_rect.x + 12,
            preview_y,
            news_rect.width - 24,
            70
        )

        ui_text.draw_wrapped_text(
            headline,
            fonts.difficulty_detail_font,
            (
                0,
                0,
                0
            ),
            headline_rect,
            line_spacing=3
        )

        preview_y += 72

        # ----------------------------------------------
        # Date
        # ----------------------------------------------

        date_surface = (
            fonts.difficulty_detail_font.render(
                news_screen.get_career_news_date(
                    item
                ),
                True,
                (
                    100,
                    100,
                    100
                )
            )
        )

        window.game_surface.blit(
            date_surface,
            (
                news_rect.x + 12,
                preview_y
            )
        )

        preview_y += 34

        # ----------------------------------------------
        # Body preview
        # ----------------------------------------------

        body_preview = (
            item.get(
                "body",
                ""
            )
        )

        ui_text.draw_wrapped_text_limited(
            body_preview,
            fonts.ui_small_font,
            (
                40,
                40,
                40
            ),
            pygame.Rect(
                news_rect.x + 12,
                preview_y,
                news_rect.width - 24,
                100
            ),
            max_lines=4,
            line_spacing=2
        )

    buttons.draw_button(
        state.career_news_rect,
        "View Newspaper"
    )

    ui_text.draw_wrapped_text_limited(
        body_preview,
        fonts.ui_small_font,
        (
            40,
            40,
            40
        ),
        pygame.Rect(
            news_rect.x + 12,
            preview_y,
            news_rect.width - 24,
            100
        ),
        max_lines=4,
        line_spacing=2
    )

    # ==================================================
    # BOTTOM WEBSITE LINKS
    # ==================================================

    bottom_bar_rect = pygame.Rect(
        center_x,
        699,
        center_width,
        69
    )

    pygame.draw.rect(
        window.game_surface,
        (
            220,
            230,
            240
        ),
        bottom_bar_rect
    )

    pygame.draw.rect(
        window.game_surface,
        (
            0,
            0,
            0
        ),
        bottom_bar_rect,
        2
    )

    buttons.draw_button(
        state.career_real_estate_rect,
        "Visit RealEstate.apt",
        font=fonts.difficulty_detail_font
    )

    buttons.draw_button(
        state.career_jobs_rect,
        "Visit JimbosJobFinder.sk",
        font=fonts.difficulty_detail_font
    )

    career_hub_controls.draw_time_warp(window.game_surface,date_header_rect,buttons.draw_button,career_hub_controls.font)

    career_hub_controls.draw_toolbar(
        window.game_surface, buttons.draw_button, career_hub_controls.font, pygame.time.get_ticks()
    )

    buttons.draw_button(
        state.career_back_rect,
        "Exit Career"
    )

    # ==================================================
    # FAST-SKIP CONFIRMATION
    # ==================================================

    if career_hub_controls.confirm_skip_day is not None:
        confirm_day = career_hub_controls.confirm_skip_day
        confirm_entry = get_career_day_entry(confirm_day)
        if confirm_entry is not None:
            weekday = calendar.CAREER_WEEKDAY_NAMES[
                confirm_entry.get("weekday_index", 0)
            ]
            day_label = get_ordinal_day(confirm_day)
        else:
            weekday = "that day"
            day_label = str(confirm_day)

        overlay = pygame.Surface(
            (BASE_WIDTH, BASE_HEIGHT),
            pygame.SRCALPHA
        )
        overlay.fill((0, 0, 0, 118))
        window.game_surface.blit(overlay, (0, 0))

        confirm_rect = pygame.Rect(390, 300, 586, 230)
        pygame.draw.rect(
            window.game_surface,
            (248, 248, 244),
            confirm_rect,
            border_radius=12
        )
        pygame.draw.rect(
            window.game_surface,
            (35, 90, 150),
            confirm_rect,
            3,
            border_radius=12
        )

        confirm_title = fonts.option_label_font.render(
            f"Skip ahead to {weekday} the {day_label}?",
            True,
            (20, 30, 38)
        )
        window.game_surface.blit(
            confirm_title,
            confirm_title.get_rect(center=(confirm_rect.centerx, 345))
        )

        confirm_detail = fonts.difficulty_detail_font.render(
            "All earlier days will be marked skipped and grant no rewards.",
            True,
            (70, 78, 84)
        )
        window.game_surface.blit(
            confirm_detail,
            confirm_detail.get_rect(center=(confirm_rect.centerx, 390))
        )

        buttons.draw_button(
            career_fast_skip_yes_rect,
            "Yes, Skip Ahead",
            font=fonts.difficulty_detail_font
        )
        buttons.draw_button(
            career_fast_skip_no_rect,
            "Cancel",
            font=fonts.difficulty_detail_font
        )



def start_press_interview_event():
    state.career_interview_questions = select_interview(state.career_interview_recent_ids)
    state.career_interview_recent_ids = (state.career_interview_recent_ids + [q['id'] for q in state.career_interview_questions])[-12:]
    state.career_interview_index = 0
    state.career_interview_media_heat = 0
    state.career_interview_fan_change = 0
    state.career_interview_feedback = "The cameras are rolling."



def start_sign_autographs_event():

    event_screen.career_autograph_event.start()
    state.career_autograph_fan_change = 0
    state.career_autograph_last_change = 0
    state.career_event_has_activity = False


def handle_event(event):
    """Old main-loop event branch for STATE_CAREER_HUB."""
    if state.career_inbox_open:
        _handle_inbox(event)
        return
    if state.career_prestige_prompt:
        _handle_prestige(event)
        return
    if career_hub_controls.playoffs_result is not None:
        handle_playoffs_result(event)
        return
    if career_hub_controls.event_warp_open:
        _handle_event_warp(event)
        return
    if (not career_hub_controls.playoffs_intro_open
            and event.type == pygame.MOUSEBUTTONDOWN and event.button == 1
            and state.game_mouse_pos is not None
            and career_hub_controls.event_warp_rect.collidepoint(state.game_mouse_pos)):
        sounds.audio.play_sound("button_click")
        _open_event_warp()
        return
    if career_hub_controls.playoffs_intro_open:
        handle_playoffs_intro(event)
        return

    if (
            event.type
            == pygame.MOUSEBUTTONDOWN
            and event.button == 1
    ):

        if career_hub_controls.confirm_skip_day is not None:
            if career_fast_skip_yes_rect.collidepoint(state.game_mouse_pos):
                sounds.audio.play_sound("button_click")
                target_day = career_hub_controls.confirm_skip_day
                career_hub_controls.selected_day = target_day
                career_hub_controls.clear_skip_confirmation()
                skip_to_selected_career_day()
            elif career_fast_skip_no_rect.collidepoint(state.game_mouse_pos):
                sounds.audio.play_sound("button_click")
                career_hub_controls.clear_skip_confirmation()
            return

        if state.game_mouse_pos is not None and MAIL_RECT.collidepoint(state.game_mouse_pos):
            sounds.audio.play_sound("button_click")
            _open_inbox()
            return
        if state.game_mouse_pos is not None and PRESTIGE_RECT.collidepoint(state.game_mouse_pos):
            sounds.audio.play_sound("button_click")
            state.career_prestige_prompt = True
            return

        fast_skip_day = (None if career_hub_controls.warp_open else career_hub_controls.request_fast_skip_at(
            state.game_mouse_pos
        ))
        if fast_skip_day is not None:
            sounds.audio.play_sound("button_click")
            return

        hub_action = career_hub_controls.get_action(state.game_mouse_pos)
        if hub_action is not None:
            sounds.audio.play_sound("button_click")
            if hub_action.startswith("warp:"):
                time_warp_career(int(hub_action.split(":")[1]))
            elif hub_action == "skip_to_day":
                skip_to_selected_career_day()
            elif hub_action == "save":
                career_saving.save_career_from_hub()
            elif hub_action == "switch":
                begin_career_profile_switch()
            elif hub_action == "cases":
                start_career_cases()
            elif hub_action == "cryptid":
                start_career_cryptid()
            elif hub_action == "profile":
                state.profile_return_state = state_names.STATE_CAREER_HUB
                state.profile_name_text = state.player_name
                state.profile_name_active = False
                state.profile_country_active = False
                state.profile_age_active = False
                state.profile_hometown_active = False
                state.profile_bio_active = False
                state.gender_dropdown_open = False
                state.favorite_suit_dropdown_open = False
                state.profile_message = ""
                state.current_state = state_names.STATE_PROFILE
            elif hub_action == "options":
                state.options_return_state = state_names.STATE_CAREER_HUB
                state.current_state = state_names.STATE_OPTIONS
            elif hub_action == "customize":
                state.customize_return_state = state_names.STATE_CAREER_HUB
                state.customize_category = customize.CUSTOMIZE_BACKGROUNDS
                state.customize_page = 0
                state.current_state = state_names.STATE_CUSTOMIZE
            return
        if career_hub_controls.select_day_at(state.game_mouse_pos):
            sounds.audio.play_sound("button_click")
            return

        if state.career_calendar_action_rect.collidepoint(
                state.game_mouse_pos
        ):
            sounds.audio.play_sound(
                "button_click"
            )

            current_activity = (
                get_current_career_activity()
            )

            if current_activity is not None:

                activity_type = (
                    current_activity.get(  # a day without one (bad save data) matches no branch
                        "activity_type"
                    )
                )

                if (
                        activity_type
                        == night.CAREER_ACTIVITY_ROUND
                ):
                    state.pending_career_activity_index = (
                        calendar.get_current_career_activity_index()
                    )

                    state.pending_career_activity_type = night.CAREER_ACTIVITY_ROUND

                    state.pending_career_challenge_id = None

                    state.current_game_mode = (
                        "career"
                    )

                    table.game.clear_challenge()

                    state.current_state = state_names.STATE_DIFFICULTY

                # ----------------------------
                # Challenge
                # ----------------------------

                elif (
                        activity_type
                        == night.CAREER_ACTIVITY_CHALLENGE
                ):
                    state.pending_career_activity_index = (
                        calendar.get_current_career_activity_index()
                    )

                    state.pending_career_activity_type = night.CAREER_ACTIVITY_CHALLENGE

                    state.pending_career_challenge_id = (
                        current_activity.get(
                            "challenge_id"
                        )
                    )

                    if state.pending_career_challenge_id == "dead_mans_hand":
                        from solitaireplus.games.dead_mans_hand import game_screen
                        state.current_game_mode = "career"
                        game_screen.start_dead_mans_hand(return_state=state_names.STATE_CAREER_HUB)
                        return

                    state.current_game_mode = (
                        "career"
                    )

                    table.game.set_challenge(
                        state.pending_career_challenge_id
                    )

                    table.game.new_game()

                    state.current_state = state_names.STATE_PLAYING

                # ----------------------------
                # Training
                # ----------------------------

                elif activity_type in (
                        night.CAREER_ACTIVITY_CASUAL_CARDS,
                        night.CAREER_ACTIVITY_POKER_NIGHT,
                        night.CAREER_ACTIVITY_CASINO_NIGHT,
                        night.CAREER_ACTIVITY_NICHE_NIGHT,
                        night.CAREER_ACTIVITY_ARCADE_NIGHT
                ):

                    entry = current_career_schedule_entry()

                    # No calendar entry for today (bad save data): stay on the hub.
                    if entry is not None:
                        state.career_event_entry = entry

                        if not restore_event_progress(state.career_event_entry, game_globals.game_namespace()):
                            state.career_event_has_activity = False
                            night.reset_career_event_result_log()
                            night.reset_career_event_session_totals(activity_type)

                        state.current_state = state_names.STATE_CAREER_EVENT_SELECT

                # ----------------------------
                # Work
                # ----------------------------

                elif (
                        activity_type
                        == night.CAREER_ACTIVITY_WORK

                ):

                    complete_career_work_day()

                # ----------------------------
                # Random event
                # ----------------------------

                elif (
                        activity_type
                        == night.CAREER_ACTIVITY_EVENT
                ):
                    entry = current_career_schedule_entry()

                    # No calendar entry for today (bad save data): stay on the hub.
                    if entry is not None:
                        state.career_event_entry = entry
                        state.career_event_has_activity = False

                        event_id = state.career_event_entry.get("event_id")

                        if event_id == "poker_playoffs":
                            career_hub_controls.playoffs_intro_open = True
                            return

                        if event_id == "press_interview_01":
                            start_press_interview_event()
                        elif event_id == "sign_autographs_01":
                            start_sign_autographs_event()
                        elif event_id == "head_to_head_01":
                            head_to_head_screen.start_head_to_head_event()

                        if event_id in ("career_encounter", "bigfoot_night", "alien_night"):
                            start_career_activity(work=False)
                        else:
                            state.current_state = state_names.STATE_CAREER_EVENT

        elif state.career_jobs_rect.collidepoint(
                state.game_mouse_pos
        ):
            sounds.audio.play_sound(
                "button_click"
            )

            state.current_state = state_names.STATE_CAREER_JOBS

        elif state.career_real_estate_rect.collidepoint(
                state.game_mouse_pos
        ):
            sounds.audio.play_sound(
                "button_click"
            )

            state.current_state = state_names.STATE_CAREER_REAL_ESTATE

        elif state.career_leaderboards_rect.collidepoint(
                state.game_mouse_pos
        ):
            sounds.audio.play_sound(
                "button_click"
            )

            state.current_state = state_names.STATE_CAREER_LEADERBOARDS

        elif state.career_news_rect.collidepoint(
                state.game_mouse_pos
        ):
            sounds.audio.play_sound(
                "button_click"
            )

            state.current_state = state_names.STATE_CAREER_NEWS

        elif state.career_back_rect.collidepoint(
                state.game_mouse_pos
        ):
            sounds.audio.play_sound(
                "button_click"
            )

            state.current_state = state_names.STATE_MODE_SELECT


        elif state.career_calendar_skip_rect.collidepoint(
                state.game_mouse_pos
        ):

            sounds.audio.play_sound(
                "button_click"
            )

            skip_career_day()


def draw():
    """Old draw-chain branch for STATE_CAREER_HUB."""

    draw_career_hub()
    if state.career_inbox_open:
        _draw_inbox()
        return
    if state.career_prestige_prompt:
        _draw_prestige()
        return
    if career_hub_controls.event_warp_open:
        _draw_event_warp()
