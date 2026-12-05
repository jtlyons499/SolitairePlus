"""Remote room presentation helpers. No network or combat state changes."""

WEAPONS = ("pistol", "kar98k", "thompson", "scar20")


def needs_overlay(filename, weapon):
    return weapon in WEAPONS and not any(
        filename.startswith(team + "_" + weapon + "_")
        for team in ("red", "blue", "neutral")
    ) and "_death" not in filename


def shield_width(width, shield, maximum=100):
    return round(max(0, width) * max(0., min(1., shield / max(1, maximum))))


def weapon_overlay(source, weapon):
    """Composite a compact, stylized weapon on a copy of generic character art."""
    import pygame
    if weapon not in WEAPONS:
        return source
    bounds = source.get_bounding_rect(min_alpha=32)
    if bounds.width < 12 or bounds.height < 12:
        return source
    result = source.copy()
    # Normalized coordinates relative to opaque character bounds, not PNG padding.
    # Generic artwork varies; keep the silhouette inside the body footprint.
    w, h = bounds.size
    def point(x, y):
        return (bounds.x + round(x*w), bounds.y + round(y*h))
    def rect(x, y, rw, rh, color):
        pygame.draw.rect(result, color, (*point(x,y), max(1,round(rw*w)), max(1,round(rh*h))))
    dark=(28,30,34,255); metal=(83,89,96,255); wood=(117,75,43,255)
    start, end = {"pistol":(.43,.78), "kar98k":(.19,.88),
                  "thompson":(.19,.85), "scar20":(.15,.90)}[weapon]
    y=.52
    rect(start,y,end-start,.043,dark)
    rect(start+.035,y+.008,end-start-.07,.014,metal)
    if weapon == "pistol":
        rect(.46,y+.035,.10,.10,dark)
    else:
        rect(start,y+.023,.25,.047,wood if weapon in ("kar98k","thompson") else dark)
        rect(end-.15,y-.009,.15,.024,dark)
        if weapon in ("thompson","scar20"):
            rect(.48,y+.035,.075,.105,dark)
        if weapon == "scar20":
            rect(.42,y-.049,.25,.033,dark)
            rect(.46,y-.016,.025,.017,metal)
    return result
