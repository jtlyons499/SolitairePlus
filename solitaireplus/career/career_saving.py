"""Saving career progress (moved out of legacy.py)."""
import pygame
from solitaireplus.app import performance
from solitaireplus.profile import save_data
from solitaireplus.profile.saves import save_profile
from solitaireplus.app import state
from solitaireplus.app.lazy import lazy
hub_screen = lazy("solitaireplus.career.hub_screen")
profile_editor = lazy("solitaireplus.profile.profile_editor")


def auto_save_career(*, accept_recovery=False):
    """Save the career to the current profile slot.

    Returns True when the save reached the slot file. Returns False when nothing was saved
    (guest, no slot) or when the file was locked and the progress went to a recovery file.
    With accept_recovery=True, a durable recovery copy also counts as committed.
    OSError from save_profile() still propagates.
    """

    if state.guest_mode:
        return False

    if state.current_profile_slot is None:
        return False

    with performance.measure("save_build"):
        profile_data = save_data.build_profile_save_data()
    with performance.measure("save_total"):
        saved = save_profile(profile_data, state.current_profile_slot)
    if saved is False:
        hub_screen.career_hub_controls.show_message(
            "Save file locked: progress kept in a recovery save. Close any other game instance.",
            pygame.time.get_ticks(), duration=8000
        )
        return accept_recovery
    return True


def save_duel_progress(save=None):
    """Keep a settled match playable even if the disk is temporarily unavailable."""
    try:
        return (save or auto_save_career)(accept_recovery=True)
    except OSError:
        hub_screen.career_hub_controls.show_message(
            "Duel settled in memory. Save again from the career hub before quitting.",
            pygame.time.get_ticks(), duration=8000)
        return False


def save_career_from_hub():
    if state.guest_mode or state.current_profile_slot is None:
        hub_screen.career_hub_controls.show_message(
            "Guest progress is temporary. Choose a profile to save.",
            pygame.time.get_ticks()
        )
        return True
    try:
        saved = auto_save_career()
    except OSError:
        hub_screen.career_hub_controls.show_message(
            "Could not save. Check the saves folder and try again.",
            pygame.time.get_ticks()
        )
        return False
    if not saved:
        # The progress is kept in a recovery file, so a profile switch may still go ahead.
        hub_screen.career_hub_controls.show_message(
            profile_editor.SAVE_IN_USE_MESSAGE,
            pygame.time.get_ticks(),
            duration=8000
        )
        return True
    hub_screen.career_hub_controls.show_message(
        f"Profile saved to slot {state.current_profile_slot}.",
        pygame.time.get_ticks(),
        duration=1500,
        fade_ms=550
    )
    return True
