"""Presentation-only room helpers; no changes to authoritative match state."""
FRIENDLY_COLOR=(130,238,165)


def friendly_player(local_team, other_team, dead=False):
    return not dead and local_team in ("red","blue") and local_team == other_team


def corpse_visible(one_life, bot, age, respawn_in, respawn_seconds=2.):
    if one_life:
        return age < .35
    if bot:
        # Use authoritative remaining respawn time, not snapshot arrival rate.
        return respawn_in > .4 * respawn_seconds
    return True


def alive_counts(rows):
    counts={key:[0,0] for key in ("all","red","blue")}
    for row in rows:
        team=row.get("team")
        for key in (("all",team) if team in ("red","blue") else ("all",)):
            counts[key][1]+=1
            counts[key][0]+=int(not row.get("dead",row.get("health",0)<=0))
    return {key:tuple(value) for key,value in counts.items()}


def friendly_outline(source):
    import pygame
    # A cached alpha silhouette with a thin green rim. Keep original art intact.
    rim=pygame.mask.from_surface(source).to_surface(setcolor=(*FRIENDLY_COLOR,255),unsetcolor=(0,0,0,0))
    out=pygame.Surface(source.get_size(),pygame.SRCALPHA)
    step=max(2,min(6,round(min(source.get_size())/32)))
    for dx,dy in ((-step,0),(step,0),(0,-step),(0,step),(-step,-step),(step,step),(-step,step),(step,-step)):
        out.blit(rim,(dx,dy))
    out.blit(source,(0,0))
    return out
