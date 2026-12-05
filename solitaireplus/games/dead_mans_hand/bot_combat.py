"""Host-only baseline combat decisions; damage stays in room authority."""
from dataclasses import dataclass
from solitaireplus.games.dead_mans_hand.bot_profiles import BotProfile, PROFILES
import math
from solitaireplus.games.dead_mans_hand import levels
from solitaireplus.games.dead_mans_hand.multiplayer_balance import WEAPON_DEFINITIONS

@dataclass
class BotCombat:
    weapon: str = ""
    ammo: int = 0
    ready_at: float = 0.
    reload_at: float = 0.
    target: int | None = None
    acquired_at: float = 0.
    last_seen: tuple | None = None
    seen_at: float = -math.inf
    visible: bool = False
    profile: BotProfile = PROFILES["medium"]

    def finish_reload(self, now):
        if self.reload_at and now >= self.reload_at:
            self.ammo = WEAPON_DEFINITIONS[self.weapon]["mag_size"]
            self.reload_at = 0.


    def equip(self, allowed, rng):
        if not self.weapon:
            self.weapon = rng.choice(tuple(WEAPON_DEFINITIONS)) if allowed == "all" else allowed
            self.ammo = WEAPON_DEFINITIONS[self.weapon]["mag_size"]
        return self.weapon

    def aim(self, level, identity, row, players, pose, now, dt, hits):
        """Choose a visible enemy and turn toward it; no damage or teleportation."""
        candidates = []
        for other, target in players.items():
            if other == identity or target["health"] <= 0 or now < target["protected_until"]:
                continue
            if row["team"] != "none" and row["team"] == target["team"]:
                continue
            p = target["pose"]
            dx, dy = p["x"]-pose["x"], p["y"]-pose["y"]
            distance = math.hypot(dx,dy)
            if not .05 < distance <= self.profile.detection_range:
                continue
            angle = math.atan2(dy,dx)
            # Limit acquisition to the forward hemisphere, not omniscient tracking.
            if other != self.target and abs(levels.normalize_angle(angle-row["pose"]["angle"])) > self.profile.view_half_angle:
                continue
            pitch = levels.clamp_pitch(math.atan2(p["z"]+.34-pose["z"]-levels.EYE_HEIGHT,distance))
            exact = dict(pose,angle=angle,pitch=pitch)
            if hits(level,exact,dict(p,pitch=p.get("pitch",0.))):
                candidates.append((other != self.target,distance,other,angle,pitch))
        self.visible = bool(candidates)
        if not candidates:
            self.target = None
            return dict(pose,pitch=0.,ads=0.), False
        _,_,other,angle,pitch = min(candidates)
        self.last_seen = tuple(players[other]["pose"][k] for k in ("x", "y", "z"))
        self.seen_at = now
        if self.target != other:
            self.target, self.acquired_at = other, now
        old = row["pose"]
        def approach(a,b,step):
            return a+max(-step,min(step,b-a))
        yaw = levels.normalize_angle(approach(old["angle"],old["angle"]+levels.normalize_angle(angle-old["angle"]),self.profile.yaw_speed*dt))
        pitch_now = approach(old.get("pitch",0.),pitch,self.profile.pitch_speed*dt)
        aimed = dict(pose,angle=yaw,pitch=pitch_now,ads=1.)
        ready = now-self.acquired_at >= self.profile.reaction and abs(levels.normalize_angle(angle-yaw)) < .045 and abs(pitch-pitch_now) < .06
        return aimed, ready

    def shot(self, pose, now, rng):
        if self.reload_at:
            if now < self.reload_at: return None
            self.ammo = WEAPON_DEFINITIONS[self.weapon]["mag_size"]
            self.reload_at = 0.
        if now < self.ready_at or not self.weapon:
            return None
        cfg = WEAPON_DEFINITIONS[self.weapon]
        if self.ammo <= 0:
            self.reload_at = now+cfg["reload_seconds"]
            return None
        return dict(pose, angle=levels.normalize_angle(pose["angle"]+rng.uniform(-self.profile.aim_error,self.profile.aim_error)),
                    pitch=levels.clamp_pitch(pose.get("pitch",0.)+rng.uniform(-self.profile.pitch_error,self.profile.pitch_error)))

    def fired(self, now):
        cfg = WEAPON_DEFINITIONS[self.weapon]
        self.ammo -= 1
        self.ready_at = now+max(self.profile.shot_interval,cfg["fire_interval"],cfg.get("bolt_seconds",0.))
        if self.ammo == 0:
            self.reload_at = self.ready_at+cfg["reload_seconds"]
