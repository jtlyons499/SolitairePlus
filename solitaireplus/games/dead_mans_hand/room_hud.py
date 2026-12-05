"""Native-canvas room HUD widgets; presentation only."""
PANEL=(20,24,27)
EDGE=(79,82,80)
IVORY=(248,240,222)
MUTED=(182,186,183)
GOLD=(228,187,112)
RED=(220,83,73)
BLUE=(91,157,238)


def fraction(value, maximum):
    return max(0., min(1., float(value)/max(1.,float(maximum))))


def layout(width,height):
    margin=20
    side=min(270,max(100,(width-400)//2-margin-12))
    top=min(600,width-2*margin)
    return {"health":(margin,height-116,side,96),
            "ammo":(width-margin-side,height-116,side,96),
            "match":((width-top)//2,10,top,112)}


def text(surface,font_factory,value,rect,color=IVORY,size=24,bold=False,align="left"):
    import pygame
    rect=pygame.Rect(rect)
    if rect.w<=0 or rect.h<=0: return
    value=str(value)
    # Render at a smaller actual font size instead of resampling glyph pixels.
    for n in range(size,11,-1):
        font=font_factory(n,bold)
        tw,th=font.size(value)
        if tw<=rect.w and th<=rect.h: break
    else:
        font=font_factory(12,bold)
        if font.size(value)[0]>rect.w:
            while value and font.size(value+"…")[0]>rect.w:
                value=value[:-1]
            value=value+"…" if value else ""
    image=font.render(value,True,color)
    pos=image.get_rect(midleft=rect.midleft) if align=="left" else image.get_rect(midright=rect.midright) if align=="right" else image.get_rect(center=rect.center)
    clip=surface.get_clip()
    try:
        surface.set_clip(clip.clip(rect)); surface.blit(image,pos)
    finally:
        surface.set_clip(clip)


def draw_core(surface,font,*,health,shield,shield_max,weapon,ammo,mag,reloading,reload_progress,mode,timer,subtitle,left,right):
    import pygame
    def panel(rect):
        pygame.draw.rect(surface,PANEL,rect,border_radius=7)
        pygame.draw.rect(surface,EDGE,rect,1,border_radius=7)
    def label(value,rect,color=IVORY,size=24,bold=False,align="left"):
        text(surface,font,value,rect,color,size,bold,align)
    def meter(rect,value,color):
        pygame.draw.rect(surface,(52,56,59),rect,border_radius=3)
        fill=round(rect[2]*fraction(value,1))
        if fill: pygame.draw.rect(surface,color,(rect[0],rect[1],fill,rect[3]),border_radius=3)
    areas=layout(*surface.get_size())
    x,y,w,h=areas["health"]; panel((x,y,w,h))
    label("HEALTH",(x+12,y+6,w-24,18),MUTED,22,True)
    label(str(health),(x+12,y+24,w//2-12,37),IVORY,44,True)
    label("HP",(x+w//2,y+30,w//2-12,26),MUTED,22,False,"right")
    meter((x+12,y+64,w-24,8),fraction(health,100),RED)
    if shield is not None:
        label(f"SHIELD {shield}",(x+12,y+75,w//2-12,16),BLUE,19,True)
        meter((x+w//2,y+79,w//2-12,6),fraction(shield,shield_max),BLUE)
    x,y,w,h=areas["ammo"]; panel((x,y,w,h))
    label(str(weapon).upper(),(x+12,y+6,w-24,20),GOLD,24,True)
    label(str(ammo),(x+12,y+25,w//2-12,37),IVORY,44,True)
    label(f"/ {mag}",(x+w//2,y+30,w//2-12,26),MUTED,28,True,"right")
    meter((x+12,y+64,w-24,8),reload_progress if reloading else fraction(ammo,mag),BLUE if reloading else GOLD)
    label("RELOADING" if reloading else "MAGAZINE",(x+12,y+75,w-24,16),BLUE if reloading else MUTED,19,True)
    x,y,w,h=areas["match"]; panel((x,y,w,h))
    third=w//3; mid=x+w//2
    label(mode,(x+10,y+4,w-20,24),GOLD,26,True,"center")
    for (name,score,color),sx in ((left,x),(right,x+w-third)):
        label(name,(sx+8,y+30,third-16,18),color,21,True,"center")
        label(score,(sx+8,y+48,third-16,36),color,42,True,"center")
        pygame.draw.rect(surface,color,(sx+12,y+85,third-24,3),border_radius=1)
    label(timer,(mid-third//2,y+34,third,49),IVORY,38,True,"center")
    label(subtitle,(x+12,y+90,w-24,19),MUTED,22,True,"center")
