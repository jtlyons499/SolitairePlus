"""Local DMH mouse preferences and multiplayer shot audio."""
import json
import math
import os
from pathlib import Path

MINIMUM=.25
MAXIMUM=3.
DEFAULT=.75


def clean(value):
    if isinstance(value,bool) or not isinstance(value,(int,float)) or not math.isfinite(value):
        return DEFAULT
    return max(MINIMUM,min(MAXIMUM,float(value)))


def settings_path():
    return Path(os.environ.get("LOCALAPPDATA") or Path.home()/".local/share")/"SimpleSolitaire"/"dmh_controls.json"


def load(path=None):
    try:
        data=json.loads((path or settings_path()).read_text(encoding="utf-8"))
        return clean(data.get("mouse_sensitivity")) if isinstance(data,dict) else DEFAULT
    except (OSError,ValueError):
        return DEFAULT


def save(value,path=None):
    path=path or settings_path()
    try:
        path.parent.mkdir(parents=True,exist_ok=True)
        temp=path.with_suffix(".tmp")
        temp.write_text(json.dumps({"mouse_sensitivity":clean(value)},indent=2),encoding="utf-8")
        os.replace(temp,path)
    except OSError:
        pass


def slider_value(x,left,width):
    return clean(round((MINIMUM+(MAXIMUM-MINIMUM)*max(0.,min(1.,(x-left)/max(1,width))))*20)/20)


def slider_rect():
    import pygame
    return pygame.Rect(503, 516, 272, 28)


def reset_rect():
    import pygame
    return pygame.Rect(795, 516, 68, 28)


def draw_slider(surface,font,value):
    import pygame
    r=slider_rect(); value=clean(value)
    text=font.render(f"Mouse sensitivity: {value:.2f}x",True,(245,235,214))
    surface.blit(text,text.get_rect(midbottom=(683,r.top-4)))
    pygame.draw.rect(surface,(70,75,77),(r.x,r.centery-3,r.w,6),border_radius=3)
    x=round(r.x+r.w*(value-MINIMUM)/(MAXIMUM-MINIMUM))
    pygame.draw.circle(surface,(228,187,112),(x,r.centery),9)
    reset=reset_rect()
    pygame.draw.rect(surface,(48,65,59),reset,border_radius=5)
    pygame.draw.rect(surface,(190,190,180),reset,1,border_radius=5)
    label=font.render("Reset",True,(245,235,214))
    surface.blit(label,label.get_rect(center=reset.center))


def finish_slider(game):
    if getattr(game,"_sensitivity_drag",False):
        game._sensitivity_drag=False
        save(game.mouse_sensitivity)


def handle_slider(game,mouse,event):
    import pygame
    r=slider_rect()
    dragging=getattr(game,"_sensitivity_drag",False)
    if event.type==pygame.MOUSEBUTTONDOWN and event.button==1:
        if dragging:
            finish_slider(game)
        if mouse is None: return False
        if reset_rect().collidepoint(mouse):
            game.mouse_sensitivity=DEFAULT
            save(DEFAULT)
            return True
        if not r.inflate(18,8).collidepoint(mouse): return False
        game._sensitivity_drag=True
        game.mouse_sensitivity=slider_value(mouse[0],r.x,r.w)
        return True
    if not dragging: return False
    if event.type==pygame.MOUSEMOTION:
        if not event.buttons[0]:
            finish_slider(game)
        elif mouse is not None:
            game.mouse_sensitivity=slider_value(mouse[0],r.x,r.w)
        return True
    if event.type==pygame.MOUSEBUTTONUP and event.button==1:
        if mouse is not None:
            game.mouse_sensitivity=slider_value(mouse[0],r.x,r.w)
        finish_slider(game)
        return True
    if event.type==getattr(pygame,"WINDOWFOCUSLOST",-1):
        finish_slider(game)
    return False


def shot_gain(distance):
    return max(0.,1.-max(0.,float(distance))/30.)**2.5


def weapon_gain(key):
    return .6 if key in ("scar20_shot","dead_mans_hand_scar20_shot") else 1.
