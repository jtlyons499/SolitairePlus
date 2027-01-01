"""Singleplayer artwork quality; never filter the completed UI or rendered text."""
from collections import OrderedDict

import pygame

from solitaireplus.app import state


def quality():
    # Keep the Batch 4.1 preference key for existing settings files.
    return "crusty" if getattr(state, "poker_artwork_quality", "original") == "crusty" else "original"


def scale_artwork(image, size):
    """Scale directly from the source in Original; emulate lower-res art in Crusty."""
    size = tuple(max(1, int(n)) for n in size)
    if quality() == "crusty":
        low = tuple(max(1, n // 2) for n in size)
        # The old card-art pipeline used nearest-neighbour reduction followed
        # by a smooth resize. Use the same aesthetic for non-card PNG artwork.
        image = pygame.transform.scale(image, low)
    return pygame.transform.smoothscale(image, size)


# Shared static derivatives. Bound memory as well as entry count, since a
# full-screen PNG is much larger than an icon. Never mutate cached surfaces.
_CACHE = OrderedDict()
MAX_ENTRIES = 128
MAX_BYTES = 32 * 1024 * 1024


def cached_artwork(image, size=None):
    if image is None:
        return None
    target = tuple(size) if size is not None else image.get_size()
    if quality() == "original" and target == image.get_size():
        return image
    key = (id(image), target, quality())
    entry = _CACHE.get(key)
    if entry is not None and entry[0] is image:
        _CACHE.move_to_end(key)
        return entry[1]
    result = scale_artwork(image, target)
    weight = result.get_pitch() * result.get_height()
    if weight <= MAX_BYTES:
        _CACHE[key] = (image, result, weight)
        while len(_CACHE) > MAX_ENTRIES or sum(entry[2] for entry in _CACHE.values()) > MAX_BYTES:
            _CACHE.popitem(last=False)
    return result


PORTRAIT_CRUSTY_MAX = 128

def portrait_source_size(source, cap=PORTRAIT_CRUSTY_MAX):
    """Preserve existing low-res source; cap larger sources proportionally."""
    w,h=source
    ratio=min(1.0,cap/max(w,h))
    return max(1,round(w*ratio)),max(1,round(h*ratio))

def scale_portrait(image, size):
    """Do not halve the destination resolution (especially tiny seat icons)."""
    if quality()=="crusty":
        low=portrait_source_size(image.get_size())
        if low!=image.get_size():
            image=pygame.transform.scale(image,low)
    size=tuple(max(1,int(n)) for n in size)
    return image if image.get_size()==size else pygame.transform.smoothscale(image,size)
