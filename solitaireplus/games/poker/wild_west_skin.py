"""Wild West UI skin; never rasterize text into texture or adjust input rects."""
from functools import lru_cache
from pathlib import Path
import pygame
from solitaireplus.app import paths
from types import SimpleNamespace as _RuntimeNamespace

_runtime_state = _RuntimeNamespace()
_runtime_state._FONTS=None
def _clear_fonts():
    _runtime_state._FONTS=None

def saloon_fonts():
    """Use sturdy UI sans for small type; serif only for section headings."""
    if not pygame.font.get_init(): pygame.font.init()
    if _runtime_state._FONTS is None:
        pygame.register_quit(_clear_fonts)
        _runtime_state._FONTS={
            "title": pygame.font.SysFont("georgia",34,bold=True),
            "setup_title": pygame.font.SysFont("georgia",30,bold=True),
            "name": pygame.font.SysFont("segoeui",20,bold=True),
            "small": pygame.font.SysFont("segoeui",17),
            "tiny": pygame.font.SysFont("segoeui",15),
        }
    return _runtime_state._FONTS
from solitaireplus.games.poker.holdem_ui_widgets import draw_modern_button

@lru_cache(maxsize=1)
def texture_paths():
    assets=paths.asset()
    variants={}
    for state in ("normal", "hover", "selected"):
        path=assets / "ui" / "menu_ui" / f"button_{state}.png"
        if path.is_file(): variants[state]=path
    for path in sorted((x for x in assets.rglob("*") if x.name.lower().startswith("wooden_button") or x.parent.name.lower()=="wooden_button"),key=lambda p:(len(p.parts),str(p).lower())):
        if not path.is_file() or path.suffix.lower() not in (".png",".jpg",".jpeg",".webp",".bmp"):
            continue
        stem=path.stem.lower()
        if path.parent.name.lower()=="wooden_button" and stem in ("normal","hover","selected","pressed","disabled"): stem="wooden_button_"+stem
        for state,names in {
            "normal":("wooden_button","wooden_button_normal"),
            "hover":("wooden_button_hover","wooden_button_highlight"),
            "selected":("wooden_button_selected","wooden_button_pressed"),
            "disabled":("wooden_button_disabled",),
        }.items():
            if stem in names: variants.setdefault(state,path)
    return variants

@lru_cache(maxsize=64)
def _scaled(path,size,mtime):
    return pygame.transform.smoothscale(pygame.image.load(str(path)).convert_alpha(),size)

def texture_status():
    variants=texture_paths()
    return ", ".join(f"{k}: {v.name}" for k,v in variants.items()) or "wooden_button not found; standard buttons active"

def button(surface,rect,label,mouse,enabled=True,selected=False,accent_color=(155,105,56),font=None):
    font=font or saloon_fonts()["small"]
    hover=enabled and mouse is not None and rect.collidepoint(mouse)
    mode="disabled" if not enabled else "selected" if selected else "hover" if hover else "normal"
    variants=texture_paths()
    path=variants.get(mode) or variants.get("normal")
    if path:
        try:
            image=_scaled(path,rect.size,path.stat().st_mtime_ns)
            surface.blit(image,rect)
            if mode not in variants and (hover or selected or not enabled):
                overlay=pygame.Surface(rect.size,pygame.SRCALPHA)
                overlay.fill((255,217,150,27) if enabled else (0,0,0,125))
                surface.blit(overlay,rect)
            pygame.draw.rect(surface,(245,208,131) if selected or hover else accent_color,rect,2,border_radius=5)
            if label:
                # Never downsample already rendered glyphs. Shorten only when necessary.
                value=str(label)
                if font.size(value)[0]>rect.w-10:
                    while value and font.size(value+"…")[0]>rect.w-10: value=value[:-1]
                    value+="…"
                foreground=font.render(value,True,(255,247,225) if enabled else (182,176,164))
                shadow=font.render(value,True,(22,15,11))
                pos=foreground.get_rect(center=rect.center)
                surface.blit(shadow,pos.move(1,1)); surface.blit(foreground,pos)
            return
        except (OSError,pygame.error,ValueError):
            pass
    draw_modern_button(surface,rect,label,mouse,font,enabled=enabled,accent_color=accent_color)
    if selected:
        pygame.draw.rect(surface,(245,208,131),rect,2,border_radius=5)

def text_fit(surface,value,rect,font,color=(237,224,192)):
    value=str(value)
    if font.size(value)[0]>rect.w:
        while value and font.size(value+"…")[0]>rect.w: value=value[:-1]
        value+="…"
    glyph=font.render(value,True,color)
    surface.blit(glyph,glyph.get_rect(midleft=rect.midleft))
