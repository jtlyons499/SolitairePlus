"""Layout-conscious alternatives for the shared menu and career UI fonts."""
import pygame
from collections import OrderedDict

STYLES = ("classic", "clean", "retro")
STYLE_LABELS = {"classic": "Classic", "clean": "Clean", "retro": "Retro"}
# Prefer Windows-native families, with common cross-platform fallbacks.
FAMILIES = {
    "clean": ("Arial", "Liberation Sans", "DejaVu Sans", "Segoe UI"),
    "retro": ("Tahoma", "Verdana", "DejaVu Sans", "Liberation Sans"),
}
PROBES = ("Global Rating", "Foundation + Tableau", "$1,234,567", "0123456789",
          "ABCDEFGHIJKLMNOPQRSTUVWXYZ", "abcdefghijklmnopqrstuvwxyz")


def normalize_style(value):
    return value if value in STYLES else "classic"


def _family(style):
    names = set(pygame.font.get_fonts())
    for family in FAMILIES.get(style, ()):
        key = family.lower().replace(" ", "")
        if key in names and pygame.font.match_font(family):
            return family
    return None


def make_ui_font(style, nominal_size, bold=False):
    """Return a native pygame Font, calibrated to the legacy layout's text budget.

    Point sizes are not comparable across families. Use physical font metrics to
    avoid inflating rows and labels when a different system typeface is chosen.
    """
    # Small UI labels need stronger strokes at the logical canvas resolution.
    bold = bool(bold or (normalize_style(style) != "classic" and nominal_size <= 24))
    legacy = pygame.font.SysFont(None, nominal_size, bold=bold)
    family = _family(normalize_style(style))
    if not family:
        return legacy
    height_limit = legacy.get_height() + max(3, round(legacy.get_height()*0.15))
    line_limit = legacy.get_linesize() + max(3, round(legacy.get_linesize()*0.15))
    width_limits = [round(legacy.size(sample)[0]*1.08)+2 for sample in PROBES]
    seed = pygame.font.SysFont(family, nominal_size, bold=bold)
    ratios = [height_limit/max(1, seed.get_height()),
              line_limit/max(1, seed.get_linesize())]
    ratios.extend(limit/max(1, seed.size(sample)[0]) for sample, limit in zip(PROBES, width_limits))
    size = max(8, min(nominal_size, int(nominal_size*min(1.0, min(ratios)))))
    while size >= 8:
        candidate = pygame.font.SysFont(family, size, bold=bold)
        if (candidate.get_height() <= height_limit
                and candidate.get_linesize() <= line_limit
                and all(candidate.size(sample)[0] <= limit for sample, limit in zip(PROBES, width_limits))):
            return candidate
        size -= 1
    return legacy


# Store only resized labels, in a bounded cache. Ordinary labels retain the
# original render path. Keep the font itself in the key to avoid reused IDs.
_resized_labels = OrderedDict()


def button_label(font, text, size, color=(255, 255, 255)):
    """Fit a complete button label without chopping off numbers or distorting it."""
    text = str(text)
    # Font flags can be changed by an individual screen; distinguish those styles.
    flags = tuple(getattr(font, attr, False) for attr in ("bold", "italic", "underline", "strikethrough"))
    key = (font, text, tuple(size), tuple(color), flags)
    if key in _resized_labels:
        _resized_labels.move_to_end(key)
        return _resized_labels[key]
    image = font.render(text, True, color)
    width, height = image.get_size()
    if width and height:
        scale = min(1.0, max(1, size[0]-12)/width, max(1, size[1]-6)/height)
        if scale < 1:
            image = pygame.transform.smoothscale(image, (max(1, int(width*scale)), max(1, int(height*scale))))
            _resized_labels[key] = image
            if len(_resized_labels) > 256:
                _resized_labels.popitem(last=False)
    return image
