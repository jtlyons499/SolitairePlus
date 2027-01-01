"""Bounded text rendering for fixed-width UI columns."""
import pygame


def render_fitted(font, text, color, max_width, max_height):
    """Fit without clipping digits or distorting the typeface."""
    rendered = font.render(str(text), True, color)
    width, height = rendered.get_size()
    if not width or not height:
        return rendered
    scale = min(1.0, max(1, max_width) / width, max(1, max_height) / height)
    if scale < 1.0:
        rendered = pygame.transform.smoothscale(
            rendered, (max(1, int(width * scale)), max(1, int(height * scale)))
        )
    return rendered


def wrapped_lines(font, text, width, max_lines):
    """Word-wrap to a fixed number of lines, visibly mark any truncation."""
    if max_lines <= 0:
        return []
    lines = []
    line = ""
    for word in str(text).split():
        candidate = f"{line} {word}".strip()
        if line and font.size(candidate)[0] > width:
            lines.append(line)
            line = word
        else:
            line = candidate
    if line:
        lines.append(line)
    if len(lines) > max_lines:
        lines = lines[:max_lines]
        last = lines[-1]
        while last and font.size(last.rstrip() + "...")[0] > width:
            last = last[:-1]
        lines[-1] = last.rstrip() + "..."
    return lines


def draw_pair(surface, font, label, value, rect, label_width, color=(0, 0, 0),
              value_color=None, gap=8, shadow_color=None):
    """Draw one left label and one right value in non-overlapping columns."""
    value_color = color if value_color is None else value_color
    label_width = max(1, min(label_width, rect.width - gap - 1))
    value_width = max(1, rect.width - label_width - gap)
    label_image = render_fitted(font, label, color, label_width, rect.height)
    value_image = render_fitted(font, value, value_color, value_width, rect.height)
    label_rect = label_image.get_rect(midleft=(rect.left, rect.centery))
    value_rect = value_image.get_rect(midright=(rect.right, rect.centery))
    if shadow_color is not None:
        for text, width, anchor in ((label, label_width, label_rect), (value, value_width, value_rect)):
            shadow = render_fitted(font, text, shadow_color, width, rect.height)
            for dx, dy in ((-2, 0), (2, 0), (0, -2), (0, 2), (-1, -1), (1, 1)):
                surface.blit(shadow, anchor.move(dx, dy))
    surface.blit(label_image, label_rect)
    surface.blit(value_image, value_rect)
    return label_rect, value_rect
