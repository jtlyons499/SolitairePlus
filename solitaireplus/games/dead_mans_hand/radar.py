"""Local radar presentation for authoritative multiplayer room snapshots."""
import math

DURATION = 3.0
RANGE = 16.0


def snapshot_shot(row, now):
    shot = row.get("radar_shot")
    if shot is None or row["health"] <= 0:
        return None
    x, y, at, generation, seq = shot
    age = max(0., now-at)
    if generation != row["generation"] or age >= DURATION:
        return None
    return [x, y, age, seq]


def clean_shot(raw, size):
    if not isinstance(raw, list) or len(raw) != 4:
        return None
    x, y, age, seq = raw
    if any(type(v) not in (int, float) for v in (x,y,age)):
        return None
    if not (0 <= x <= size[0] and 0 <= y <= size[1] and 0 <= age < DURATION):
        return None
    if type(seq) is not int or not 1 <= seq <= 10**9:
        return None
    return (float(x), float(y), float(age), seq)


class RadarState:
    def __init__(self):
        self.shots = {}

    def update(self, players, identity, now):
        for who in list(self.shots):
            row = players.get(who)
            if row is None or row["dead"] or row["generation"] != self.shots[who][0]:
                del self.shots[who]
        for who, row in players.items():
            shot = row.get("radar_shot")
            if who == identity or row["dead"] or shot is None:
                continue
            x, y, age, seq = shot
            old = self.shots.get(who)
            end = now + DURATION - age
            if old is None or seq > old[1]:
                self.shots[who] = (row["generation"], seq, x, y, end)
            elif seq == old[1]:
                # Repeated snapshots may shorten, never restart, a marker.
                self.shots[who] = (*old[:4], min(old[4], end))

    def markers(self, remotes, team, now):
        for who, record in remotes.items():
            row = record["target"]
            if row["dead"]:
                continue
            if team in ("red", "blue") and row["team"] == team:
                yield row["x"], row["y"], "ally", 1.
            else:
                shot = self.shots.get(who)
                if shot and shot[0] == row["generation"] and shot[4] > now:
                    yield shot[2], shot[3], "enemy", min(1., (shot[4]-now)/DURATION)


def project(dx, dy, angle, radius, distance=RANGE):
    right = -math.sin(angle)*dx + math.cos(angle)*dy
    forward = math.cos(angle)*dx + math.sin(angle)*dy
    scale = radius/max(distance, math.hypot(dx,dy))
    return round(right*scale), round(-forward*scale)


def draw(target, font, state, remotes, team, x, y, angle, hill, now):
    import pygame
    size = 180
    center = (90,90)
    radius = 77
    panel = pygame.Surface((size,size+22), pygame.SRCALPHA)
    pygame.draw.circle(panel,(15,23,20,218),center,84)
    pygame.draw.circle(panel,(146,160,140,235),center,84,2)
    for r in (26,52,77):
        pygame.draw.circle(panel,(83,102,88,145),center,r,1)
    pygame.draw.line(panel,(83,102,88,145),(13,90),(167,90))
    pygame.draw.line(panel,(83,102,88,145),(90,13),(90,167))
    def point(px,py):
        dx,dy = project(px-x,py-y,angle,radius)
        return center[0]+dx,center[1]+dy
    if hill is not None:
        hx,hy = point(*hill)
        pygame.draw.polygon(panel,(103,218,230),[(hx,hy-6),(hx+6,hy),(hx,hy+6),(hx-6,hy)])
    for px,py,kind,alpha in state.markers(remotes,team,now):
        color = (246,218,82,255) if kind == "ally" else (244,65,65,round(255*alpha))
        pygame.draw.circle(panel,color,point(px,py),5)
    pygame.draw.polygon(panel,(250,250,245),[(90,79),(83,99),(90,94),(97,99)])
    label=font(18,False).render("M: Hide radar",True,(236,236,219))
    panel.blit(label,label.get_rect(midtop=(90,179)))
    target.blit(panel,(20,16))
