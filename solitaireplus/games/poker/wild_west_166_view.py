"""Production-sized multi-outlaw gunfight visuals using DMH sprite variants."""
from __future__ import annotations
import pygame
from solitaireplus.games.poker.wild_west_duel import choose_sprite_pair

W, H = 1366, 768


class SpriteCache:
    def __init__(self, shootout):
        self.pairs = {index: choose_sprite_pair() for index in shootout.target_indices}
        self.scaled = {}
        self.shade = pygame.Surface((W, H), pygame.SRCALPHA)
        self.shade.fill((3, 5, 9, 244))

    def image(self, index, dead, size):
        pair = self.pairs.get(index, (None, None))
        source = (pair[1] or pair[0]) if dead else pair[0]
        key = (index, str(source), size)
        if key not in self.scaled:
            img = None
            if source is not None:
                try:
                    img = pygame.image.load(str(source)).convert_alpha()
                    w, h = img.get_size()
                    ratio = min(size[0] / max(1, w), size[1] / max(1, h))
                    img = pygame.transform.scale(img, (max(1, round(w * ratio)),
                                                        max(1, round(h * ratio))))
                except (pygame.error, OSError, ValueError):
                    img = None
            self.scaled[key] = img
        return self.scaled[key]


def draw_shootout(surface, duel, now, font):
    if duel._view is None:
        duel._view = SpriteCache(duel)
    c = duel._view
    surface.blit(c.shade, (0, 0))
    pygame.draw.rect(surface, (50, 32, 24), (87, 66, 1192, 620), border_radius=14)
    pygame.draw.rect(surface, (191, 133, 71), (87, 66, 1192, 620), 3, border_radius=14)
    for x in (123, 406, 957, 1232):
        pygame.draw.rect(surface, (85, 53, 32), (x, 76, 17, 592))
    pygame.draw.rect(surface, (31, 22, 19), (108, 572, 1150, 74))
    remaining = len(duel.hostile_remaining)
    title = ('SALOON SHOOTOUT — DRAW!' if duel.unprovoked else 'DRAW!') if duel.phase == 'aim' else (
        'YOU SURVIVED THE GUNFIGHT' if duel.hit else 'YOU WERE GUNNED DOWN')
    color = (246, 209, 137) if duel.phase == 'aim' or duel.hit else (255, 118, 97)
    txt = font.render(title, True, color)
    surface.blit(txt, txt.get_rect(center=(W//2, 116)))
    for index, x in duel.target_positions().items():
        killed = index in duel.hit_indices
        size = (200, 345) if len(duel.target_indices) > 2 else (255, 345)
        img = c.image(index, killed, size)
        if img is not None:
            surface.blit(img, img.get_rect(midbottom=(x, 564)))
        else:
            pygame.draw.ellipse(surface, (23, 23, 24), (x-49, 320, 98, 104))
            pygame.draw.rect(surface, (23, 23, 24), (x-60, 420, 120, 136), border_radius=24)
            pygame.draw.ellipse(surface, (54, 39, 27), (x-83, 298, 166, 35))
        name = duel.names.get(index, 'Outlaw').split()[0].upper()
        label = ('DOWN — ' if killed else 'ARMED — ') + name
        tag = font.render(label, True, (151, 160, 150) if killed else (235, 211, 171))
        # Avoid overlap for 3/4 targets while retaining the production title font.
        if tag.get_width() > 220:
            tag = pygame.transform.scale(tag, (220, tag.get_height()))
        surface.blit(tag, tag.get_rect(center=(x, 589)))
    if duel.phase == 'aim':
        x = round(duel.crosshair_x(now))
        y = 399
        gold = (251, 206, 117)
        pygame.draw.circle(surface, gold, (x, y), 26, 3)
        for a,b in (((x-44,y),(x-13,y)), ((x+13,y),(x+44,y)),
                    ((x,y-44),(x,y-13)), ((x,y+13),(x,y+44))):
            pygame.draw.line(surface, gold, a, b, 3)
        pygame.draw.circle(surface, gold, (x,y), 3)
        remaining_seconds = max(0, duel.time_limit_ms() - (now-duel.started_ms))/1000
        info = f'{remaining_seconds:.1f}s   |   TARGETS {remaining}   |   {duel.ammo}/6 ROUNDS   |   SPACE / CLICK TO FIRE'
    else:
        info = ('No armed enemies remain.' if duel.hit else 'An armed outlaw returned fire. Your run is over.')
    text = font.render(info, True, (239, 217, 175))
    surface.blit(text, text.get_rect(center=(W//2, 637)))
