"""Native-resolution card art for singleplayer card games.

Crusty keeps the pre-scaled Solitaire sprites. Original uses the
same original PNGs as multiplayer and lets each table scale them directly
to its own card dimensions.
"""
from functools import lru_cache

import pygame

from solitaireplus.app import paths
from solitaireplus.ui.artwork import quality


@lru_cache(maxsize=72)
def _original_card(path):
    try:
        return pygame.image.load(str(path)).convert_alpha()
    except (pygame.error, OSError):
        return None


@lru_cache(maxsize=2)
def _original_fronts(directory):
    result = {}
    for suit in 'CDHS':
        for rank in ('A', '2', '3', '4', '5', '6', '7', '8', '9', '10', 'J', 'Q', 'K'):
            key = rank + suit
            source = _original_card(directory / f'{key}.png')
            if source is not None:
                result[key] = source
    return result


def poker_card_fronts(solitaire_game):
    """Prefer original faces unless the player selects the legacy artwork."""
    if quality() == "crusty":
        return solitaire_game.card_fronts
    originals = getattr(solitaire_game, '_native_card_fronts', None)
    if originals is None:
        originals = _original_fronts(paths.asset('cards', 'fronts'))
    return {**solitaire_game.card_fronts, **originals}


def poker_card_back(solitaire_game):
    """Keep the selected cosmetic in either artwork quality."""
    if quality() == "crusty":
        return solitaire_game.get_card_back_surface()
    back_id = getattr(solitaire_game, 'selected_card_back', None)
    if isinstance(back_id, str) and back_id in getattr(solitaire_game, 'card_backs', {}):
        originals = getattr(solitaire_game, '_native_card_backs', None)
        original = originals.get(back_id) if originals is not None else _original_card(paths.asset('cards', 'backs', f'{back_id}.png'))
        if original is not None:
            return original
    return solitaire_game.get_card_back_surface()


def card_face_source(game, key):
    """Native face for direct scaling, or the exact legacy face in Crusty."""
    fallback = game.card_fronts.get(key)
    if quality() == "crusty":
        return fallback
    originals = getattr(game, '_native_card_fronts', None)
    source = originals.get(key) if originals is not None else _original_card(paths.asset('cards', 'fronts', f'{key}.png'))
    return source if source is not None else fallback


@lru_cache(maxsize=256)
def _fixed_card(source, size):
    if source.get_size() == size:
        return source
    return pygame.transform.smoothscale(source, size)


def fixed_card_face(game, key):
    """Draw a face at the legacy layout dimensions without a double resize."""
    legacy = game.card_fronts[key]
    if quality() == "crusty":
        return legacy
    return _fixed_card(card_face_source(game, key), legacy.get_size())


def fixed_card_back(game):
    legacy = game.get_card_back_surface()
    if quality() == "crusty":
        return legacy
    return _fixed_card(poker_card_back(game), legacy.get_size())
