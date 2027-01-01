"""Global artwork quality regressions: real surfaces, no game assets required."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import pygame

from solitaireplus.app import state
from solitaireplus.games.poker import card_art
from solitaireplus.games.solitaire.card import Card, CARD_WIDTH, CARD_HEIGHT
from solitaireplus.games.solitaire.drawing import DrawingMixin
from solitaireplus.games.arcade.ace_invaders_game import AceInvadersGame
from solitaireplus.ui import artwork, images, buttons
from solitaireplus.ui.image_cache import ImageCache


def pattern(size=(173, 231)):
    image = pygame.Surface(size, pygame.SRCALPHA)
    for x in range(size[0]):
        for y in range(size[1]):
            image.set_at((x, y), ((x*17+y*3)%256, (y*13+x*5)%256, (x*31+y*11)%256, 255))
    return image


def pixels(surface):
    return pygame.image.tobytes(surface, "RGBA")


class Table(DrawingMixin):
    def __init__(self, source):
        self.screen = pygame.Surface((400, 400), pygame.SRCALPHA)
        self.flip_animation = None
        self.selected_card_back = 'back_red'
        self._native_card_fronts = {'AS': source}
        self._native_card_backs = {'back_red': source}
        legacy = pygame.transform.scale(source, (CARD_WIDTH, CARD_HEIGHT))
        self.card_fronts = {'AS': legacy}
        self.card_backs = {'back_red': legacy}


class GlobalArtTests(unittest.TestCase):
    def setUp(self):
        pygame.display.init()
        pygame.display.set_mode((1, 1))
        previous = state.poker_artwork_quality
        self.addCleanup(setattr, state, 'poker_artwork_quality', previous)
        self.addCleanup(artwork._CACHE.clear)
        self.addCleanup(card_art._fixed_card.cache_clear)
        self.addCleanup(images._event_ui_asset_cache.clear)
        self.addCleanup(buttons.clear_scaled_images)
        state.poker_artwork_quality = 'original'
        self.source = pattern()

    def test_original_is_direct_and_crusty_is_different_same_size(self):
        size = (100, 135)
        original = artwork.scale_artwork(self.source, size)
        self.assertEqual(pixels(original), pixels(pygame.transform.smoothscale(self.source, size)))
        state.poker_artwork_quality = 'crusty'
        crusty = artwork.scale_artwork(self.source, size)
        self.assertEqual(crusty.get_size(), original.get_size())
        self.assertNotEqual(pixels(crusty), pixels(original))
        self.assertEqual(pixels(self.source), pixels(pattern()))

    def test_actual_solitaire_card_draw_uses_native_or_exact_old_surface(self):
        game = Table(self.source)
        card = Card('Spades', 'A')
        card.face_up = True
        rect = pygame.Rect(10, 10, CARD_WIDTH, CARD_HEIGHT)
        game.draw_card_sprite(card, 10, 10)
        expected = pygame.transform.smoothscale(self.source, rect.size)
        reference = pygame.Surface(rect.size, pygame.SRCALPHA)
        reference.blit(expected, (0, 0))
        reference.blit(expected, (0, 0))
        self.assertEqual(pixels(game.screen.subsurface(rect)), pixels(reference))
        state.poker_artwork_quality = 'crusty'
        game.draw_card_sprite(card, 10, 10)
        self.assertEqual(pixels(game.screen.subsurface(rect)), pixels(game.card_fronts['AS']))
        card.face_up = False
        game.draw_card_sprite(card, 10, 10)
        self.assertEqual(pixels(game.screen.subsurface(rect)), pixels(game.card_backs['back_red']))

    def test_card_sources_and_layout_sizes(self):
        game = Table(self.source)
        self.assertIs(card_art.poker_card_fronts(game)['AS'], self.source)
        self.assertIs(card_art.poker_card_back(game), self.source)
        self.assertEqual(card_art.fixed_card_face(game, 'AS').get_size(), (CARD_WIDTH, CARD_HEIGHT))
        state.poker_artwork_quality = 'crusty'
        self.assertIs(card_art.poker_card_fronts(game), game.card_fronts)
        self.assertIs(card_art.fixed_card_face(game, 'AS'), game.card_fronts['AS'])
        self.assertIs(card_art.fixed_card_back(game), game.card_backs['back_red'])

    def test_already_selected_felt_changes_without_reloading(self):
        game = Table(self.source)
        game.set_felt_surface(self.source)
        self.assertIs(game.felt_surface, self.source)
        state.poker_artwork_quality = 'crusty'
        first = game.felt_surface
        self.assertNotEqual(pixels(first), pixels(self.source))
        self.assertIs(game.felt_surface, first)
        state.poker_artwork_quality = 'original'
        self.assertIs(game.felt_surface, self.source)

    def test_shared_caches_switch_and_reuse(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'art.png'
            pygame.image.save(self.source, path)
            cache = ImageCache(folder)
            size = (73, 89)
            a = cache.load('art.png', size)
            b = images.get_event_ui_asset(str(path), size)
            c = buttons.scaled_image(self.source, size)
            state.poker_artwork_quality = 'crusty'
            for original, load in (
                (a, lambda: cache.load('art.png', size)),
                (b, lambda: images.get_event_ui_asset(str(path), size)),
                (c, lambda: buttons.scaled_image(self.source, size)),
            ):
                changed = load()
                self.assertNotEqual(pixels(original), pixels(changed))
                self.assertIs(changed, load())
            state.poker_artwork_quality = 'original'
            self.assertIs(cache.load('art.png', size), a)
            self.assertIs(images.get_event_ui_asset(str(path), size), b)
            self.assertIs(buttons.scaled_image(self.source, size), c)

    def test_arcade_background_and_sprite_cache_are_quality_aware(self):
        game = AceInvadersGame()
        with patch.object(game, '_load_image', return_value=self.source):
            size = (156, 94)
            original = game._scaled_background(size)
            self.assertIs(game._scaled_background(size), original)
            sprite = game._fit_image('sprite.png', size)
            state.poker_artwork_quality = 'crusty'
            crusty = game._scaled_background(size)
            self.assertNotEqual(pixels(crusty), pixels(original))
            self.assertIs(game._scaled_background(size), crusty)
            self.assertNotEqual(pixels(game._fit_image('sprite.png', size)), pixels(sprite))
            state.poker_artwork_quality = 'original'
            self.assertIs(game._scaled_background(size), original)

    def test_static_cache_stays_bounded(self):
        state.poker_artwork_quality = 'crusty'
        with patch.object(artwork, 'MAX_ENTRIES', 2), patch.object(artwork, 'MAX_BYTES', 10000):
            for size in ((20, 20), (21, 21), (22, 22), (23, 23)):
                artwork.cached_artwork(self.source, size)
            self.assertLessEqual(len(artwork._CACHE), 2)
            self.assertLessEqual(sum(entry[2] for entry in artwork._CACHE.values()), 10000)


if __name__ == '__main__':
    unittest.main()
