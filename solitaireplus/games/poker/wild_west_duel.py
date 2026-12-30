"""Reusable cinematic Wild West revolver challenge (both player and NPC initiated).

Uses the author's local Dead Man's Hand idle/death PNG sprites. Missing variants
fall back to existing base sprites, and finally to a simple silhouette.
All game-state consequences are applied by the calling Wild West screen.
"""
from __future__ import annotations
from dataclasses import dataclass, field
from pathlib import Path
import math
import random
import pygame

from solitaireplus.app import paths

GAME_WIDTH, GAME_HEIGHT = 1366, 768
AIM_LINE_Y = 406
TARGET_X = 683


def sprite_folder() -> Path:
    return paths.asset('dead_mans_hand', 'sprites')


def choose_sprite_pair(rng=None, folder=None):
    """Return (idle image path or None, matching death path or None)."""
    rng = rng or random
    folder = Path(folder) if folder is not None else sprite_folder()
    choices = []
    for team in ('blue', 'red'):
        idle = sorted(folder.glob(f'{team}_idle*.png'))
        for image in idle:
            suffix = image.stem.removeprefix(f'{team}_idle')
            possible = [folder / f'{team}_death{suffix}.png', folder / f'{team}_death.png']
            matching = next((f for f in possible if f.is_file()), None)
            if matching is None:
                variants = sorted(folder.glob(f'{team}_death_variant_*.png'))
                matching = rng.choice(variants) if variants else None
            choices.append((image, matching))
    return rng.choice(choices) if choices else (None, None)


@dataclass
class Duel:
    target_index: int
    aggressor: str  # 'player' or 'npc'
    started_ms: int
    player_level: int
    trust: int
    tension: int
    npc_name: str
    idle_path: Path | None = None
    death_path: Path | None = None
    phase: str = 'aim'
    hit: bool = False
    fired_ms: int = 0
    _sprites: dict = field(default_factory=dict, repr=False)

    def __post_init__(self):
        if self.idle_path is None:
            self.idle_path, self.death_path = choose_sprite_pair()

    def speed(self) -> float:
        # Faster sweeps with high tension, slower with trusted / experienced hands.
        return max(250.0, min(950.0, 620 + self.tension * 2.1
                             - self.trust * 1.45 - (self.player_level - 1) * 36))

    def hit_radius(self) -> int:
        return max(34, min(85, round(48 + self.player_level * 4 + self.trust / 8)))

    def crosshair_x(self, now_ms: int) -> float:
        # Continuous back-and-forth triangle wave; no frame-to-frame RNG jitter.
        travel = 390.0
        offset = (max(0, now_ms - self.started_ms) / 1000.0) * self.speed()
        phase = offset % (4 * travel)
        pos = phase if phase <= 2 * travel else 4 * travel - phase
        return TARGET_X - travel + pos

    def fire(self, now_ms: int) -> bool | None:
        if self.phase != 'aim':
            return None
        self.hit = abs(self.crosshair_x(now_ms) - TARGET_X) <= self.hit_radius()
        self.phase = 'result'
        self.fired_ms = now_ms
        return self.hit

    def timed_out(self, now_ms: int) -> bool:
        return self.phase == 'aim' and now_ms - self.started_ms >= 5700

    def result_ready(self, now_ms: int) -> bool:
        return self.phase == 'result' and now_ms - self.fired_ms >= 1400

    def _load(self, path, size):
        if path is None:
            return None
        key = (str(path), size)
        if key not in self._sprites:
            try:
                image = pygame.image.load(str(path)).convert_alpha()
                w, h = image.get_size()
                # Preserve DMH sprite aspect ratio; never stretch or blur pixel art.
                scale = min(size[0] / max(1, w), size[1] / max(1, h))
                dims = (max(1, round(w * scale)), max(1, round(h * scale)))
                self._sprites[key] = pygame.transform.scale(image, dims)
            except (pygame.error, OSError, ValueError):
                self._sprites[key] = None
        return self._sprites[key]

    def draw(self, surface, now_ms, font):
        shade = pygame.Surface((GAME_WIDTH, GAME_HEIGHT), pygame.SRCALPHA)
        shade.fill((4, 6, 10, 242))
        surface.blit(shade, (0, 0))
        pygame.draw.rect(surface, (50, 33, 23), (155, 80, 1056, 585), border_radius=16)
        pygame.draw.rect(surface, (177, 125, 68), (155, 80, 1056, 585), 3, border_radius=16)
        for x in (190, 400, 970, 1170):
            pygame.draw.rect(surface, (74, 48, 30), (x, 90, 18, 565))
        pygame.draw.rect(surface, (36, 25, 20), (170, 565, 1026, 74))
        title = 'DRAW!  FIRE WITH SPACE OR LEFT CLICK' if self.phase == 'aim' else (
            'YOU HIT YOUR MARK' if self.hit else 'YOU MISSED — THE OUTLAW FIRES BACK')
        color = (247, 210, 145) if self.phase == 'aim' or self.hit else (255, 122, 108)
        title_surface = font.render(title, True, color)
        surface.blit(title_surface, title_surface.get_rect(center=(GAME_WIDTH // 2, 125)))
        role = 'YOU CHALLENGED' if self.aggressor == 'player' else 'AMBUSH! DEFEND YOURSELF FROM'
        detail = font.render(f'{role} {self.npc_name.upper()}', True, (236, 215, 185))
        surface.blit(detail, detail.get_rect(center=(GAME_WIDTH // 2, 170)))
        sprite = self._load(self.death_path if self.phase == 'result' and self.hit else self.idle_path, (245, 340))
        if sprite:
            surface.blit(sprite, sprite.get_rect(midbottom=(TARGET_X, 565)))
        else:
            pygame.draw.ellipse(surface, (20, 20, 23), (620, 270, 128, 145))
            pygame.draw.rect(surface, (20, 20, 23), (607, 390, 150, 170), border_radius=32)
            pygame.draw.ellipse(surface, (35, 30, 27), (588, 250, 195, 35))
        if self.phase == 'aim':
            x = round(self.crosshair_x(now_ms))
            y = AIM_LINE_Y
            pygame.draw.circle(surface, (244, 202, 120), (x, y), 26, 3)
            pygame.draw.line(surface, (244, 202, 120), (x-42, y), (x-13, y), 3)
            pygame.draw.line(surface, (244, 202, 120), (x+13, y), (x+42, y), 3)
            pygame.draw.line(surface, (244, 202, 120), (x, y-42), (x, y-13), 3)
            pygame.draw.line(surface, (244, 202, 120), (x, y+13), (x, y+42), 3)
            pygame.draw.circle(surface, (244, 202, 120), (x, y), 3)
            remaining = max(0, 5700 - (now_ms - self.started_ms)) / 1000
            hint = f'{remaining:.1f}s  |  Level {self.player_level}  |  One shot. No second chances.'
        else:
            hint = ('Your opponent falls.' if self.hit else 'The shot goes wide. Your run is over.')
        txt = font.render(hint, True, (227, 211, 188))
        surface.blit(txt, txt.get_rect(center=(GAME_WIDTH // 2, 617)))
