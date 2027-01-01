"""Dead Man's Hand 1v1 PvP prototype using the existing Solitaire+ relay.

The host is authoritative for health, scoring, hit confirmation and respawns.
Movement remains client-side for responsiveness and poses are synchronized at
20 Hz.  The protocol deliberately rides the legacy two-player relay so the
currently deployed relay server needs no update.

This module opens no connection itself: multiplayer/main.py passes in the
function that does (open_peer), so it imports only the standard library,
pygame and solitaireplus modules.

Network data is never trusted: the host checks every guest pose and shot
(_clean_pose, _clean_shot) and the guest checks the host's state messages;
anything malformed or impossible is ignored.  A disconnect after hello ends
the duel on a result screen (finished).
"""
from __future__ import annotations
from solitaireplus.games.dead_mans_hand import performance, local_controls, radar

import math
from collections import OrderedDict
import queue
import collections
import time
from pathlib import Path

import pygame

from solitaireplus.games.dead_mans_hand.levels import (
    FOV,
    LEVELS,
    _reachable_floor,
    RENDER_HEIGHT,
    RENDER_WIDTH,
    map_size,
    normalize_angle,
    wall_at,
    COVER_HEIGHTS, shot_line_clear, floor_height, traversal_clear,
    clamp_pitch, pitch_offset, aimed_shot_clear,
    bridge_body_clear, bridge_segment_clear, arena_extra_height,
)
from solitaireplus.games.dead_mans_hand.game import (
    ADS_TRANSITION_SPEED,
    JUMP_GRAVITY,
    JUMP_IMPULSE,
    MAX_SHIELD,
    WEATHER_MODES,
    DeadMansHandGame,
    vertical_projection_offset,
)
from solitaireplus.games.dead_mans_hand import game as dmh_game_module
from solitaireplus.games.dead_mans_hand.multiplayer_balance import (WEAPON_DEFINITIONS, PVP_DAMAGE, shield_capacity, valid_shields, MOVE_SCALE)
from solitaireplus.ui import text as ui_text

ARENA_LEVEL_INDEX = 0  # Map 01/10 is the default for newly created lobbies.
SYNC_INTERVAL = 0.05   # 20 Hz
FIRST_TO_KILLS = 5
RESPAWN_SECONDS = 2.0
SPAWN_PROTECTION_SECONDS = 1.0
REMOTE_SMOOTH_RATE = 13.0
PLAYER_RADIUS = 0.24

# Limits the host applies to guest data (B82).
PVP_JUMP_GRAVITY = JUMP_GRAVITY * 0.80  # 25% more jump height, gentler falling
PVP_JUMP_IMPULSE = JUMP_IMPULSE
DEFAULT_POSE_Z = PVP_JUMP_IMPULSE ** 2 / (2 * PVP_JUMP_GRAVITY) + 0.05
# Network pose parser accepts the maximum configurable legal jump apex.
MAX_POSE_Z = DEFAULT_POSE_Z * (200 / 125) / 0.5
MOVE_SLACK_FACTOR = 1.5   # a pose may move up to 1.5x walking speed since the last accepted one...
MOVE_SLACK_TILES = 0.5    # ...plus half a tile for jitter
SHOT_ORIGIN_TILES = 0.75  # a shot must start this close to the guest's last accepted pose
SHOT_BURST = 2            # shots that may arrive at once (network jitter)
# The relay's text when the other side leaves (it goes on about a poker table).
OPPONENT_LEFT_TEXT = "Other player disconnected"
RESULT_HINT = "ESC to return to Multiplayer"
FINISHED_HINT = "ENTER or click for the duel lobby  •  ESC to return to Multiplayer"
# A click this soon after the result screen appears is still a shot, not "back to the lobby".
RESULT_CLICK_DELAY = 1.0


def _peer_text(value, default, limit=24):
    """Text from the other side, safe to draw: only printable characters are kept.

    pygame cannot render a NUL or a lone surrogate (both survive JSON), so a name
    holding one would crash every frame that draws it. Empty text gives default.
    """
    text = "".join(c for c in str(value) if c.isprintable())[:limit].strip()
    return text or default


def _num(value, lo, hi):
    """value as a float in [lo, hi], or None. Only real numbers count (not bools or text)."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    try:
        number = float(value)
    except (OverflowError, TypeError, ValueError):
        return None
    if not math.isfinite(number) or number < lo or number > hi:
        return None
    return number


def _pose_fields(raw, level):
    """The checked x, y, z, angle, weapon, ads and dead of a network pose or shot, or None.

    x and y must be an open floor tile of the arena and the weapon a PvP weapon;
    z and ads are clamped and the angle is normalised. Every other key is dropped.
    """
    if not isinstance(raw, dict):
        return None
    width, height = map_size(level)
    x = _num(raw.get("x"), 0.0, float(width))
    y = _num(raw.get("y"), 0.0, float(height))
    angle = _num(raw.get("angle"), -math.inf, math.inf)
    z = _num(raw.get("z", 0.0), -math.inf, math.inf)
    ads = _num(raw.get("ads", 0.0), -math.inf, math.inf)
    weapon = raw.get("weapon")
    if None in (x, y, angle, z, ads) or not isinstance(weapon, str) or weapon not in PVP_DAMAGE:
        return None
    pitch = _num(raw.get("pitch",0.0),-math.inf,math.inf)
    if pitch is None:
        return None
    ground=floor_height(level,x,y,z)
    if not math.isfinite(ground) or z < ground-.001 or not bridge_body_clear(level,x,y,z):
        return None
    return {
        "x": x, "y": y, "z": min(MAX_POSE_Z + arena_extra_height(level), max(ground, z)), "angle": normalize_angle(angle),
        "weapon": weapon, "ads": min(1.0, max(0.0, ads)), "dead": bool(raw.get("dead", False)),
        **({"pitch":clamp_pitch(pitch)} if "pitch" in raw else {}),
    }


def _state_number(raw, key, default, lo, hi):
    """A number from a host state message; raises ValueError when it is malformed."""
    number = _num(raw.get(key, default), lo, hi)
    if number is None:
        raise ValueError(key)
    return number


def _shot_cooldown(weapon):
    """Seconds before the game lets the next shot go after one from this weapon."""
    cfg = WEAPON_DEFINITIONS[weapon]
    return max(float(cfg["fire_interval"]), float(cfg.get("bolt_seconds", 0.0)))


def _open_cells(level):
    rows = level["map"]
    return [(x + .5, y + .5) for y, row in enumerate(rows) for x, c in enumerate(row) if c == "."]


def _spawn_pair(level):
    """Choose two distant, reachable floor positions from the authored arena."""
    reachable = _reachable_floor(level["map"], level["player"])
    cells = [p for p in _open_cells(level) if (int(p[0]), int(p[1])) in reachable]
    if not cells:
        return ((2.5, 2.5, 0.0), (3.5, 3.5, math.pi))
    a = min(cells, key=lambda p: p[0] + p[1])
    b = max(cells, key=lambda p: (p[0] - a[0]) ** 2 + (p[1] - a[1]) ** 2)
    angle_a = math.atan2(b[1] - a[1], b[0] - a[0])
    angle_b = normalize_angle(angle_a + math.pi)
    return ((a[0], a[1], angle_a), (b[0], b[1], angle_b))


SPAWNS = _spawn_pair(LEVELS[ARENA_LEVEL_INDEX])


def _arena_index(value):
    if type(value) is int and 0 <= value < len(LEVELS):
        return value
    return None


def _spawn_state(spawns, side):
    x, y, angle = spawns[side]
    return {"x": x, "y": y, "angle": angle, "z": 0.0,
            "weapon": "pistol", "dead": False}


from solitaireplus.games.dead_mans_hand.sprite_variants import (
    assign_variants, valid_variant, variant_candidates,
)


def dmh_sprite_candidates(team, frame, weapon):
    """Prefer weapon-specific artwork, then general artwork for the same team."""
    team = team if team in ("red", "blue") else "neutral"
    frame = frame if frame in ("idle", "walk1", "walk2", "fire", "hurt", "death") else "idle"
    frames = (frame,) if frame in ("idle", "death") else (frame, "idle")
    names = []
    for pose in frames:
        if weapon in WEAPON_DEFINITIONS:
            names.append(f"{team}_{weapon}_{pose}.png")
        names.append(f"{team}_{pose}.png")
    return tuple(names)


def dmh_animation_frame(dead, hurt, muzzle, moving, phase):
    if dead:
        return "death"
    if hurt > 0:
        return "hurt"
    if muzzle > 0:
        return "fire"
    if moving:
        return "walk1" if int(phase * 7) % 2 == 0 else "walk2"
    return "idle"


def remote_projection(distance, delta, current_fov, player_z=0.0, remote_z=0.0, bob=0.0, pitch=0.0):
    """Use the wall renderer's depth and ADS scale, with bounded allocation size."""
    if distance <= .04 or abs(delta) >= math.pi / 2:
        return None
    depth = max(.055, distance * math.cos(delta))
    zoom = FOV / max(.001, current_fov)
    height = max(1, min(RENDER_HEIGHT * 3, round(RENDER_HEIGHT * .62 / depth * zoom)))
    width = max(1, round(height * .60))
    cx = round((.5 + delta / current_fov) * (RENDER_WIDTH - 1))
    horizon = RENDER_HEIGHT // 2 + round(bob) + pitch_offset(pitch,current_fov)
    floor_drop = min(RENDER_HEIGHT * 3 // 2, round(RENDER_HEIGHT * .46 / depth * zoom))
    bottom = horizon + floor_drop + vertical_projection_offset(player_z - remote_z, depth, zoom)
    return depth, cx, width, height, bottom


def draw_arena_preview(surface, rect, level, spawns=None):
    """Draw a fitted overhead map using authored material colors and duel spawns."""
    rows = level["map"]
    width, height = map_size(level)
    cell = max(1, min((rect.width - 8) // width, (rect.height - 8) // height))
    left = rect.centerx - width * cell // 2
    top = rect.centery - height * cell // 2
    pygame.draw.rect(surface, (12, 17, 19), rect, border_radius=5)
    colors = level.get("theme", {}).get("walls", {})
    for y, row in enumerate(rows):
        for x, material in enumerate(row):
            color = (46, 59, 54) if material == "." else (185,145,87) if material in COVER_HEIGHTS else colors.get(material, (105, 105, 105))
            pygame.draw.rect(surface, color, (left + x*cell, top + y*cell, cell, cell))
    colors = ((95, 169, 250), (245, 105, 85), (248, 215, 109),
              (130, 215, 151), (203, 151, 244), (240, 159, 99))
    for (x, y, _), color in zip(spawns or _spawn_pair(level), colors):
        pygame.draw.circle(surface, color, (left + int(x*cell), top + int(y*cell)), max(2, cell//2))
    pygame.draw.rect(surface, (154, 144, 111), rect, 1, border_radius=5)


def _los(level, x0, y0, x1, y1):
    dx, dy = x1 - x0, y1 - y0
    distance = math.hypot(dx, dy)
    steps = max(1, int(distance / .075))
    for step in range(1, steps):
        t = step / steps
        if wall_at(level, x0 + dx * t, y0 + dy * t):
            return False
    return True


def _shot_hits(level, shooter, target):
    if not shooter or not target or target.get("dead"):
        return False
    try:
        sx, sy = float(shooter.get("x", 0)), float(shooter.get("y", 0))
        tx, ty = float(target.get("x", 0)), float(target.get("y", 0))
        aim = float(shooter.get("angle", 0))
        target_z = float(target.get("z", 0))
        shooter_z = float(shooter.get("z", 0))
        pitch = float(shooter.get("pitch",0))
    except (OverflowError, TypeError, ValueError):
        return False
    if not all(math.isfinite(value) for value in (sx, sy, tx, ty, aim, target_z, shooter_z, pitch)):
        return False
    distance = math.hypot(tx - sx, ty - sy)
    if distance <= .05 or distance > 24:
        return False
    delta = normalize_angle(math.atan2(ty - sy, tx - sx) - aim)
    # Slightly forgiving hit cone, roughly matching campaign card targeting.
    angular_radius = min(.16, .30 / max(.7, distance))
    if abs(delta) > angular_radius:
        return False
    # Explicit pitch: intersect the actual aim ray with the target's circular
    # horizontal footprint. The center can be behind cover while an edge is
    # exposed. Legacy no-pitch poses retain their existing targeting rule.
    if "pitch" in shooter and "pitch" in target:
        ux, uy = math.cos(aim), math.sin(aim)
        forward = (tx-sx)*ux + (ty-sy)*uy
        lateral = abs((tx-sx)*uy - (ty-sy)*ux)
        if forward <= .04 or lateral > PLAYER_RADIUS:
            return False
        entry = forward - math.sqrt(max(0.0, PLAYER_RADIUS**2-lateral**2))
        if entry <= .04:
            return False
        ex, ey = sx+ux*entry, sy+uy*entry
        return aimed_shot_clear(level,sx,sy,shooter_z,aim,pitch,
                                ex,ey,target_z,target_z+.62/.92)
    # Preserve existing horizontal aim rules while testing cover height.
    if not shot_line_clear(level, sx, sy, tx, ty, .5+shooter_z, .5+target_z):
        return False
    # A high jump can move the target above a chest-level hitscan.
    if target_z-floor_height(level,tx,ty,target_z) > .72 and distance < 3.0:
        return False
    return True



def _room_status_outline(sprite, health, health_max, shield, shield_max):
    """Return an outlined copy of an opponent sprite; never modify cached art.

    Blue shows active shields, red grows stronger as health decreases. The
    alpha-mask outline follows the actual sprite, not its rectangular canvas.
    """
    if shield > 0 and shield_max > 0:
        fraction = max(0.0, min(1.0, shield / shield_max))
        color = (50, 140 + round(85*fraction), 255, 230)
    elif health < health_max:
        fraction = max(0.0, min(1.0, health / max(1, health_max)))
        color = (245, round(65*fraction), round(55*fraction), 210)
    else:
        return sprite
    result = sprite.copy()
    outline = pygame.mask.from_surface(sprite).outline()
    if len(outline) >= 2:
        pygame.draw.lines(result, color, True, outline, 1)
    return result

class PvPGame(DeadMansHandGame):
    """DMH renderer/input stripped of campaign enemies and room progression."""
    MOVE_SPEED = DeadMansHandGame.MOVE_SPEED * MOVE_SCALE
    STRAFE_SPEED = DeadMansHandGame.STRAFE_SPEED * MOVE_SCALE

    def _step_elevation(self, dt):
        """PvP-only gravity, preserving campaign movement physics."""
        ground = self.ground_elevation()
        ceiling = dmh_game_module.bridge_ceiling(
            self.level, self.player_x, self.player_y, self.player_z, self.PLAYER_RADIUS
        )
        gravity = PVP_JUMP_GRAVITY * getattr(self, "_room_gravity_scale", 1.0)
        self.player_z, self.jump_velocity = dmh_game_module.advance_elevation(
            self.player_z, self.jump_velocity, ground, dt, gravity
        )
        if self.player_z > ceiling:
            self.player_z = ceiling
            self.jump_velocity = min(0.0, self.jump_velocity)

    def current_weapon_config(self):
        return WEAPON_DEFINITIONS[self.current_weapon_id]

    def __init__(self, side: int, level_index=ARENA_LEVEL_INDEX):
        self.side = int(side)
        super().__init__()
        self.level_index = _arena_index(level_index)
        if self.level_index is None:
            raise ValueError("Invalid duel arena")
        self.level = LEVELS[self.level_index]
        self.spawns = _spawn_pair(self.level)
        self._remote_art = {}
        self._remote_scaled = OrderedDict()
        self.enemies = []
        self.pickups = []
        self.score = 0
        self.total_kills = 0
        self.game_over = False
        self.prototype_complete = False
        self.owned_weapons = set(WEAPON_DEFINITIONS)
        self.weapon_ammo = {wid: int(cfg["mag_size"]) for wid, cfg in WEAPON_DEFINITIONS.items()}
        self.current_weapon_id = "pistol"
        self.remote = None
        self.remote_target = None
        self.remote_name = "Opponent"
        self.local_name = "YOU"
        self.remote_health = 100
        self.remote_score = 0
        self.local_score = 0
        self.match_over = False
        self.winner_text = ""
        self.winner_detail = ""  # second result line, e.g. a win by forfeit
        self.result_hint = RESULT_HINT
        self.respawn_text = ""
        self.spawn_protection_timer = 0.0
        self.remote_muzzle_timer = 0.0
        self.remote_weapon = "pistol"
        self.hit_marker_timer = 0.0
        self.kill_marker_timer = 0.0
        self.kill_feed = []
        self._shot_events = []
        self.respawn(side)

    def capture_mouse(self, force=False):
        """Capture relative mouse input, including after this window regains focus."""
        try:
            # SDL/Windows can drop the *effective* grab when another game window
            # takes focus even though our old bookkeeping flag remains True.
            # Re-applying the grab is harmless and prevents the cursor from
            # reaching a desktop/window edge and capping 360-degree look.
            already_grabbed = bool(pygame.event.get_grab())
            pygame.event.set_grab(True)
            pygame.mouse.set_visible(False)
            if force or not self._mouse_captured or not already_grabbed:
                pygame.mouse.get_rel()  # discard stale delta accumulated while unfocused
            self._mouse_captured = True
        except pygame.error:
            self._mouse_captured = False

    def maintain_mouse_capture(self):
        """Repair a dropped OS/SDL mouse grab after alt-tab or window switching."""
        try:
            focused = bool(pygame.key.get_focused())
        except pygame.error:
            focused = False
        if not focused:
            return
        try:
            if not pygame.event.get_grab() or not self._mouse_captured:
                self.capture_mouse(force=True)
            elif pygame.mouse.get_visible():
                pygame.mouse.set_visible(False)
        except pygame.error:
            pass

    def respawn(self, side=None):
        if side is not None:
            self.side = int(side)
        x, y, angle = self.spawns[self.side]
        self.player_x, self.player_y, self.player_angle = float(x), float(y), float(angle)
        self.player_z = 0.0
        self.player_pitch = 0.0
        self._recoil_remaining = 0.0
        self.jump_velocity = 0.0
        self.health = 100
        self.shield = 0
        self.game_over = False
        self.damage_flash_timer = 0.0
        self.reloading = False
        self.reload_timer = 0.0
        self.bolt_timer = 0.0
        self.shot_timer = 0.0
        self.aiming_down_sights = False
        self.ads_blend = 0.0
        self.trigger_held = False
        self.weapon_ammo = {wid: int(cfg["mag_size"]) for wid, cfg in WEAPON_DEFINITIONS.items()}
        self.spawn_protection_timer = SPAWN_PROTECTION_SECONDS

    def select_arena(self, level_index):
        """Switch to a validated host arena before accepting the first state."""
        if _arena_index(level_index) is None:
            raise ValueError("Invalid duel arena")
        self.level_index = level_index
        self.level = LEVELS[level_index]
        self.spawns = _spawn_pair(self.level)
        self.remote = self.remote_target = None
        self.respawn()
        self._shot_events.clear()

    def local_pose(self):
        return {
            "x": round(self.player_x, 4), "y": round(self.player_y, 4),
            "angle": round(self.player_angle, 5), "z": round(self.player_z, 4),
            "pitch": round(getattr(self,"player_pitch",0.0),5),
            "weapon": self.current_weapon_id, "ads": round(self.ads_blend, 3),
            "dead": bool(self.game_over),
        }

    def set_remote(self, state, name=None):
        if isinstance(state, dict):
            self.remote_target = dict(state)
            self.remote_health = int(state.get("health", self.remote_health))
            self.remote_weapon = str(state.get("weapon", self.remote_weapon))
            if self.remote is None or state.get("respawn"):
                self.remote = dict(state)
        if name:
            self.remote_name = _peer_text(name, self.remote_name)

    def notify_remote_shot(self, weapon):
        self.remote_weapon = str(weapon or self.remote_weapon)
        self.remote_muzzle_timer = 0.095

    def show_hit_marker(self, killed=False):
        self.hit_marker_timer = 0.14
        if killed:
            self.kill_marker_timer = 0.30

    def add_kill_feed(self, text):
        text = str(text).strip()
        if not text:
            return
        self.kill_feed.insert(0, [text[:72], 4.0])
        del self.kill_feed[4:]

    def _smooth_remote(self, dt):
        target = self.remote_target
        if not target:
            return
        if self.remote is None:
            self.remote = dict(target)
            return
        blend = min(1.0, REMOTE_SMOOTH_RATE * max(0.0, float(dt)))
        for key in ("x", "y", "z"):
            current = float(self.remote.get(key, target.get(key, 0.0)))
            wanted = float(target.get(key, current))
            self.remote[key] = current + (wanted - current) * blend
        current_angle = float(self.remote.get("angle", target.get("angle", 0.0)))
        wanted_angle = float(target.get("angle", current_angle))
        self.remote["angle"] = normalize_angle(current_angle + normalize_angle(wanted_angle - current_angle) * blend)
        for key in ("weapon", "ads", "dead", "health", "protected", "respawn", "pitch"):
            if key in target:
                self.remote[key] = target[key]

    def fire(self):
        cfg = self.current_weapon_config()
        if self.game_over or self.match_over or self.shot_timer > 0 or self.reloading or self.bolt_timer > 0:
            return False
        if self.current_ammo() <= 0:
            self.start_reload(); return False
        self.weapon_ammo[self.current_weapon_id] = self.current_ammo() - 1
        self.shot_timer = float(cfg["fire_interval"])
        self.muzzle_flash_timer = .070 if cfg.get("automatic") else .095
        self._pending_sound_events.append(f"{self.current_weapon_id}_shot")
        bolt = float(cfg.get("bolt_seconds", 0))
        if bolt > 0:
            self.bolt_timer = bolt
            self._pending_sound_events.append(f"{self.current_weapon_id}_bolt")
        self._shot_events.append({
            "weapon": self.current_weapon_id,
            "x": self.player_x, "y": self.player_y, "z": self.player_z,
            "angle": self.player_angle,
            "pitch": getattr(self,"player_pitch",0.0),
        })
        # Kick the actual view/aim after recording this shot. The NEXT shot
        # therefore uses the elevated aim, including in host hit validation.
        # A held automatic weapon accumulates kick until the player controls it.
        kicks = {"pistol": .018, "kar98k": .038, "thompson": .012, "scar20": .046}
        kick = (kicks.get(self.current_weapon_id, .020)
                * (0.58 if self.ads_blend > .5 else 1.0)
                * getattr(self, "_room_recoil_strength_scale", 1.0))
        before = self.player_pitch
        self.player_pitch = clamp_pitch(before + kick)
        self._recoil_remaining += max(0.0, self.player_pitch - before)
        return True

    def pop_shots(self):
        out = self._shot_events[:]
        self._shot_events.clear()
        return out

    @performance.measure_update
    def update(self, dt, keys):
        dt = max(0.0, min(.05, float(dt)))
        self.elapsed += dt
        self.shot_timer = max(0.0, self.shot_timer - dt)
        self.muzzle_flash_timer = max(0.0, self.muzzle_flash_timer - dt)
        # Gradually return the view by only the unrecovered recoil amount.
        # Player mouse movement remains independent of this offset.
        recovery = min(getattr(self, "_recoil_remaining", 0.0),
                       .105 * getattr(self, "_room_recoil_recovery_scale", 1.0) * dt)
        if recovery > 0:
            self.player_pitch = clamp_pitch(self.player_pitch - recovery)
            self._recoil_remaining -= recovery
        self.damage_flash_timer = max(0.0, self.damage_flash_timer - dt)
        self.bolt_timer = max(0.0, self.bolt_timer - dt)
        self.spawn_protection_timer = max(0.0, self.spawn_protection_timer - dt)
        self.remote_muzzle_timer = max(0.0, self.remote_muzzle_timer - dt)
        self.hit_marker_timer = max(0.0, self.hit_marker_timer - dt)
        self.kill_marker_timer = max(0.0, self.kill_marker_timer - dt)
        for item in self.kill_feed:
            item[1] = max(0.0, item[1] - dt)
        self.kill_feed[:] = [item for item in self.kill_feed if item[1] > 0.0]
        self._smooth_remote(dt)

        ads_target = 1.0 if (self.aiming_down_sights and not self.reloading) else 0.0
        step = ADS_TRANSITION_SPEED * dt
        self.ads_blend += max(-step, min(step, ads_target - self.ads_blend))

        if self.reloading:
            self.reload_timer = max(0.0, self.reload_timer - dt)
            if self.reload_timer <= 0:
                self.reloading = False
                self.weapon_ammo[self.current_weapon_id] = int(self.current_weapon_config()["mag_size"])

        if self.game_over or self.match_over:
            self.is_moving = False
            return

        jump_down = bool(keys[pygame.K_SPACE])
        if jump_down and not self._jump_key_was_down and self.player_z <= self.ground_elevation()+.001 and self.jump_velocity <= 0:
            self.jump_velocity = PVP_JUMP_IMPULSE * getattr(self, "_room_jump_impulse_scale", 1.0)
        self._jump_key_was_down = jump_down
        self._step_elevation(dt)

        turn = (1 if keys[pygame.K_RIGHT] else 0) - (1 if keys[pygame.K_LEFT] else 0)
        self.player_angle = normalize_angle(self.player_angle + turn * self.TURN_SPEED * dt)
        forward = (1 if keys[pygame.K_w] else 0) - (1 if keys[pygame.K_s] else 0)
        strafe = (1 if keys[pygame.K_d] else 0) - (1 if keys[pygame.K_a] else 0)
        forward += (1 if keys[pygame.K_UP] else 0) - (1 if keys[pygame.K_DOWN] else 0)
        self.is_moving = bool(forward or strafe)
        self.is_sprinting = False
        before = (self.player_x, self.player_y)
        if self.is_moving:
            length = max(1.0, math.hypot(forward, strafe)); forward /= length; strafe /= length
            ca, sa = math.cos(self.player_angle), math.sin(self.player_angle)
            move_scale = self._movement_scale(keys, forward) if getattr(self, "settings", None) else (.82 if self.ads_blend > .5 else 1.0)
            dx = (ca * forward * self.MOVE_SPEED * dt - sa * strafe * self.STRAFE_SPEED * dt) * move_scale
            dy = (sa * forward * self.MOVE_SPEED * dt + ca * strafe * self.STRAFE_SPEED * dt) * move_scale
            self._try_move(dx, dy)
            self.walk_phase = (self.walk_phase + dt * (14.0 if self.is_sprinting else 10.5)) % math.tau
        self._update_camera_bob(dt, keys, before != (self.player_x, self.player_y))
        if self.trigger_held and self.current_weapon_config().get("automatic"):
            self.fire()

    def _custom_remote_sprite(self, team, frame, weapon, sector=None):
        from solitaireplus.games.dead_mans_hand.directional_sprites import directional_candidates
        # Cache missing/invalid files as well as valid art; no repeated disk I/O.
        if not hasattr(self, "_custom_sprite_cache"):
            self._custom_sprite_cache = {}
        variant = self.remote.get("sprite_variant", 0) if self.remote else 0
        candidates = variant_candidates(team, frame, weapon, variant)
        directional = directional_candidates(team, frame, weapon, variant, sector)
        fallback = tuple((name, False) for name in candidates + dmh_sprite_candidates(team, frame, weapon))
        for filename, mirror in directional + fallback:
            if filename not in self._custom_sprite_cache:
                path = self.asset_root / "dead_mans_hand" / "sprites" / filename
                image = None
                if path.is_file():
                    try:
                        loaded = pygame.image.load(str(path))
                        if loaded.get_width() > 0 and loaded.get_height() > 0:
                            image = loaded.convert_alpha()
                            if max(image.get_size()) > 512:
                                scale = 512 / max(image.get_size())
                                image = pygame.transform.smoothscale(image, tuple(max(1, round(v*scale)) for v in image.get_size()))
                    except (OSError, pygame.error):
                        pass
                self._custom_sprite_cache[filename] = image
            image = self._custom_sprite_cache[filename]
            if image is not None:
                if mirror:
                    mirror_key = (filename, 'mirror')
                    if mirror_key not in self._custom_sprite_cache:
                        self._custom_sprite_cache[mirror_key] = pygame.transform.flip(image, True, False)
                    image = self._custom_sprite_cache[mirror_key]
                return filename, image
        return None

    def _remote_sprite(self, weapon_id=None, protected=False):
        """Procedural western opponent billboard, used when custom art is absent."""
        surf = pygame.Surface((84, 140), pygame.SRCALPHA)
        team = self.remote.get("team", "none") if self.remote else "none"
        outline = (245, 211, 105, 255) if protected else (85, 155, 250, 255) if team=="blue" else (196, 47, 47, 255)
        coat = (61, 36, 30, 250)
        shirt = (28, 30, 31, 250)
        skin = (198, 154, 112, 255)
        hat = (42, 29, 22, 255)

        # Hat + head.
        pygame.draw.ellipse(surf, outline, (17, 7, 50, 12))
        pygame.draw.ellipse(surf, hat, (20, 9, 44, 8))
        pygame.draw.rect(surf, outline, (29, 0, 27, 14), border_radius=5)
        pygame.draw.rect(surf, hat, (32, 2, 21, 11), border_radius=4)
        pygame.draw.circle(surf, outline, (42, 28), 16)
        pygame.draw.circle(surf, skin, (42, 28), 12)
        pygame.draw.rect(surf, (45, 24, 20), (31, 31, 22, 4), border_radius=2)

        # Shoulders, coat and legs.
        pygame.draw.polygon(surf, outline, ((17, 49), (67, 49), (75, 108), (9, 108)))
        pygame.draw.polygon(surf, coat, ((21, 53), (63, 53), (69, 104), (15, 104)))
        pygame.draw.polygon(surf, shirt, ((36, 54), (48, 54), (53, 89), (31, 89)))
        pygame.draw.rect(surf, outline, (12, 105, 26, 31), border_radius=6)
        pygame.draw.rect(surf, outline, (46, 105, 26, 31), border_radius=6)
        pygame.draw.rect(surf, (25, 26, 27), (16, 108, 18, 27), border_radius=5)
        pygame.draw.rect(surf, (25, 26, 27), (50, 108, 18, 27), border_radius=5)

        # Readable remote weapon silhouette across the torso.
        weapon_id = str(weapon_id or self.remote_weapon)
        lengths = {"pistol": 23, "kar98k": 49, "thompson": 39, "scar20": 51}
        gun_len = lengths.get(weapon_id, 34)
        gun_y = 70
        gun_x = 42 - gun_len // 2
        pygame.draw.rect(surf, outline, (gun_x - 2, gun_y - 3, gun_len + 4, 10), border_radius=3)
        pygame.draw.rect(surf, (14, 16, 17), (gun_x, gun_y - 1, gun_len, 6), border_radius=2)
        if weapon_id == "thompson":
            pygame.draw.rect(surf, (14, 16, 17), (41, gun_y + 4, 7, 16), border_radius=2)
        return surf

    def _render_remote(self):
        r = self.remote
        if not r:
            return
        dead = bool(r.get("dead"))
        frame = r.get("sprite_frame", "death" if dead else "idle")
        from solitaireplus.games.dead_mans_hand.directional_sprites import viewing_sector, DIRECTIONS, is_directional
        sector = None
        if not dead and "angle" in r:
            if not hasattr(self, "_direction_sectors"):
                self._direction_sectors = {}
            identity = r.get("id", "remote")
            sector = viewing_sector(float(r.get("x", 0)), float(r.get("y", 0)), float(r["angle"]),
                                    self.player_x, self.player_y, self._direction_sectors.get(identity))
            if len(self._direction_sectors) >= 64 and identity not in self._direction_sectors:
                self._direction_sectors.clear()
            self._direction_sectors[identity] = sector
        custom = self._custom_remote_sprite(r.get("team", "none"), frame, r.get("weapon", "pistol"), sector)
        if dead and custom is None:
            return
        dx, dy = float(r.get("x", 0)) - self.player_x, float(r.get("y", 0)) - self.player_y
        distance = math.hypot(dx, dy)
        if distance <= .04:
            return
        delta = normalize_angle(math.atan2(dy, dx) - self.player_angle)
        current_fov = FOV + (float(self.current_weapon_config()["ads_fov"]) - FOV) * self.ads_blend
        projection = remote_projection(distance, delta, current_fov, self.player_z, float(r.get("z", 0)), self.head_bob_offset, getattr(self,"player_pitch",0.0))
        if projection is None:
            return
        corrected, cx, width, height, bottom = projection
        rect = pygame.Rect(0, 0, width, height)
        rect.midbottom = (cx, bottom)
        visible = [x for x in range(max(0, rect.left), min(RENDER_WIDTH, rect.right))
                   if self.visible_column_spans(x, corrected, rect.top, rect.bottom)]
        if not visible or rect.bottom <= 0 or rect.top >= RENDER_HEIGHT:
            return
        protected = bool(r.get("protected"))
        from solitaireplus.games.dead_mans_hand.room_presentation import friendly_player
        friendly = friendly_player(getattr(self,"local_team","none"),r.get("team","none"),dead)
        directional = bool(custom and is_directional(custom[0]))
        mirrored = bool(directional and sector is not None and DIRECTIONS[sector][1])
        art_key = (r.get("weapon", "pistol"), protected, r.get("team", "none"), custom[0] if custom else None, friendly, mirrored)
        if art_key not in self._remote_art:
            source = custom[1] if custom else self._remote_sprite(*art_key[:2])
            if custom and not dead and getattr(self, "_room_nameplates", None) is not None:
                from solitaireplus.games.dead_mans_hand import remote_presentation
                if not directional and remote_presentation.needs_overlay(custom[0], art_key[0]):
                    source = remote_presentation.weapon_overlay(source, art_key[0])
            if friendly:
                from solitaireplus.games.dead_mans_hand.room_presentation import friendly_outline
                source = friendly_outline(source)
            self._remote_art[art_key] = source
        room_status = getattr(self, "_room_nameplates", None) is not None
        health_max = max(1, int(self.settings.get("starting_health", 100))) if room_status else 100
        shield_max = shield_capacity(self.settings["shields"]) if room_status else 0
        # Bucket status values to keep the per-frame sprite cache bounded.
        status_key = ((min(10, round(10 * max(0, r.get("health", 100)) / health_max)),
                       min(10, round(10 * max(0, r.get("shield", 0)) / max(1, shield_max))))
                      if room_status and not dead else None)
        key = (art_key, width, height, status_key)
        sprite = self._remote_scaled.get(key)
        if sprite is None:
            source = self._remote_art[art_key]
            if custom:
                # Preserve authored proportions and anchor the entire canvas at the feet.
                fit = min(width / source.get_width(), height / source.get_height())
                fitted = pygame.transform.smoothscale(source, (max(1, round(source.get_width()*fit)), max(1, round(source.get_height()*fit))))
                sprite = pygame.Surface((width, height), pygame.SRCALPHA)
                sprite.blit(fitted, fitted.get_rect(midbottom=(width//2, height)))
            else:
                sprite = pygame.transform.smoothscale(source, (width, height))
            if room_status and not dead and width >= 18:
                sprite = _room_status_outline(sprite, r.get("health", 100), health_max,
                                              r.get("shield", 0), shield_max)
            self._remote_scaled[key] = sprite
        self._remote_scaled.move_to_end(key)
        while len(self._remote_scaled) > 12:
            self._remote_scaled.popitem(last=False)
        for screen_x in visible:
            for lo, hi in self.visible_column_spans(screen_x, corrected, rect.top, rect.bottom):
                self.render_surface.blit(sprite, (screen_x, lo),
                    area=pygame.Rect(screen_x-rect.left, lo-rect.top, 1, hi-lo))
        # A partially visible opponent can be drawn around a corner, but its
        # nameplate and muzzle flash must not reveal it through a wall.
        if dead or cx not in visible or not self.visible_column_spans(cx, corrected, rect.top, rect.top+max(1,rect.height//4)):
            return

        # Remote muzzle flash makes enemy fire readable without needing new art.
        if self.remote_muzzle_timer > 0.0 and not (custom and custom[0].endswith("_fire.png")):
            flash_x = min(RENDER_WIDTH - 3, rect.right - max(2, rect.width // 8))
            flash_y = rect.top + int(rect.height * .52)
            radius = max(2, rect.width // 9)
            if self.visible_column_spans(flash_x, corrected, flash_y-radius, flash_y+radius+1) == [(flash_y-radius,flash_y+radius+1)]:
                pygame.draw.circle(self.render_surface, (255, 226, 93), (flash_x, flash_y), radius)
                pygame.draw.circle(self.render_surface, (255, 108, 39), (flash_x, flash_y), max(1, rect.width // 15))

        # World-space name/health/weapon plate.
        ratio = max(0, min(1, self.remote_health / 100))
        bw = max(24, min(58, rect.width + 8))
        bx = cx - bw // 2
        by = max(3, rect.top - 10)
        if not room_status:
            # Preserve legacy duel bars; room matches use sprite outlines.
            pygame.draw.rect(self.render_surface, (30, 8, 8), (bx, by, bw, 4))
            pygame.draw.rect(self.render_surface, (220, 48, 48), (bx, by, int(bw * ratio), 4))
            if protected:
                pygame.draw.rect(self.render_surface, (246, 210, 96), (bx - 1, by - 1, bw + 2, 6), 1)
        # Room nameplates are composited at UI resolution after world scaling.
        # Legacy duel keeps its original rendering path.
        if getattr(self,"_room_nameplates",None) is not None:
            # Only teammates receive floating labels. Never reveal enemy names.
            # Existing center-column visibility check above prevents wall leaks.
            if friendly and getattr(self, "local_team", "none") in ("red", "blue"):
                self._room_nameplates.append((cx,by,r.get("name",self.remote_name),
                    r.get("team","none"),""))
            return
        # Shared cached fonts: this runs every frame (N73).
        label_font = ui_text.get_font(None, 10)
        name = label_font.render(self.remote_name[:16], True, (246, 236, 210))
        self.render_surface.blit(name, name.get_rect(midbottom=(cx, by - 1)))
        weapon_name = WEAPON_DEFINITIONS.get(str(r.get("weapon", "pistol")), {}).get("name", "")
        if weapon_name:
            weapon = ui_text.get_font(None, 8).render(str(weapon_name), True, (224, 200, 139))
            self.render_surface.blit(weapon, weapon.get_rect(midtop=(cx, by + 5)))

    def draw(self, target):
        perf = performance.for_game(self)
        perf.begin_draw((self.level_index, self.weather))
        self._render_world()
        perf.mark("world")
        self._render_remote()
        perf.mark("sprites")
        self._render_weapon()
        self._render_crosshair()
        perf.mark("viewmodel")
        target.blit(pygame.transform.scale(self.render_surface, target.get_size()), (0, 0))
        self._draw_pvp_hud(target)
        perf.mark("hud")
        perf.finish_draw()
        perf.overlay(target, self)

    def _draw_pvp_hud(self, target):
        w, h = target.get_size()
        panel_h = 108
        panel = pygame.Surface((w, panel_h), pygame.SRCALPHA)
        panel.fill((8, 9, 12, 176))
        target.blit(panel, (0, 0))

        small = self._font(18, False)
        tiny = self._font(15, False)
        score_font = self._dmh_font("numbers", 38, True)
        title_font = self._dmh_font("ui", 20, True)

        # Same authored health/ammo assets as campaign DMH.
        self._draw_meter_widget(
            target, 16, 18,
            Path("dead_mans_hand") / "ui" / "health_bar_bg.png",
            Path("dead_mans_hand") / "ui" / "health_bar_fill.png",
            Path("dead_mans_hand") / "ui" / "health_label.png",
            self.health / 100.0, "HEALTH", (188, 44, 44),
            widget_size=(332, 56), fill_insets=(20, 22, 20, 22),
        )
        if self.spawn_protection_timer > 0.0 and not self.game_over:
            protection = tiny.render(
                f"SPAWN PROTECTED {self.spawn_protection_timer:0.1f}s", True, (246, 210, 96)
            )
            target.blit(protection, (20, 78))

        ammo_ratio = self.current_ammo() / max(1, int(self.current_weapon_config()["mag_size"]))
        self._draw_meter_widget(
            target, w - 392, 48,
            Path("dead_mans_hand") / "ui" / "ammo_bar_bg.png",
            Path("dead_mans_hand") / "ui" / "ammo_bar_fill.png",
            Path("dead_mans_hand") / "ui" / "ammo_label.png",
            ammo_ratio, "AMMO", (215, 177, 55),
            widget_size=(376, 46), fill_insets=(20, 22, 20, 22),
        )

        # Scoreboard and player names.
        score = score_font.render(f"{self.local_score}  -  {self.remote_score}", True, (246, 236, 210))
        target.blit(score, score.get_rect(center=(w // 2, 32)))
        left_name = title_font.render(self.local_name[:18], True, (238, 211, 132))
        right_name = title_font.render(self.remote_name[:18], True, (220, 93, 84))
        target.blit(left_name, left_name.get_rect(topright=(w // 2 - 76, 56)))
        target.blit(right_name, right_name.get_rect(topleft=(w // 2 + 76, 56)))
        mode = tiny.render(f"FIRST TO {FIRST_TO_KILLS}  •  {self.level['name'].upper()}", True, (201, 191, 171))
        target.blit(mode, mode.get_rect(center=(w // 2, 88)))

        self._draw_weapon_sidebar(target)

        # Kill feed uses authoritative kill events, not local guesses.
        feed_y = 116
        for text, life in self.kill_feed:
            alpha = 255 if life > .5 else int(255 * max(0.0, life / .5))
            image = tiny.render(text, True, (244, 229, 197))
            bg = pygame.Surface((image.get_width() + 16, image.get_height() + 8), pygame.SRCALPHA)
            bg.fill((5, 6, 9, min(185, alpha)))
            rect = bg.get_rect(topright=(w - 16, feed_y))
            target.blit(bg, rect)
            target.blit(image, image.get_rect(center=rect.center))
            feed_y += rect.height + 4

        controls = small.render(
            "WASD move   SPACE jump   Mouse aim   LMB fire   RMB aim   1-4 weapons   R reload   ESC leave",
            True, (225, 225, 225),
        )
        controls_bg = pygame.Surface((controls.get_width() + 26, 34), pygame.SRCALPHA)
        controls_bg.fill((8, 9, 12, 165))
        controls_rect = controls_bg.get_rect(midbottom=(w // 2, h - 12))
        target.blit(controls_bg, controls_rect)
        target.blit(controls, controls.get_rect(center=controls_rect.center))

        # Hit confirmation: white X for a hit, red/larger X for a kill.
        if self.hit_marker_timer > 0.0 or self.kill_marker_timer > 0.0:
            cx, cy = w // 2, h // 2
            killed = self.kill_marker_timer > 0.0
            color = (235, 64, 55) if killed else (245, 239, 220)
            radius = 14 if killed else 10
            thickness = 3 if killed else 2
            pygame.draw.line(target, color, (cx - radius, cy - radius), (cx - 4, cy - 4), thickness)
            pygame.draw.line(target, color, (cx + 4, cy + 4), (cx + radius, cy + radius), thickness)
            pygame.draw.line(target, color, (cx + radius, cy - radius), (cx + 4, cy - 4), thickness)
            pygame.draw.line(target, color, (cx - 4, cy + 4), (cx - radius, cy + radius), thickness)

        if self.damage_flash_timer > 0:
            alpha = int(115 * min(1.0, self.damage_flash_timer / 0.22))
            flash = pygame.Surface(target.get_size(), pygame.SRCALPHA)
            flash.fill((190, 20, 20, alpha))
            target.blit(flash, (0, 0))

        # The result covers the middle of the screen, so no respawn countdown under it.
        if self.respawn_text and not self.match_over:
            msg = self._dmh_font("ui", 42, True).render(self.respawn_text, True, (245, 210, 110))
            target.blit(msg, msg.get_rect(center=(w // 2, h // 2)))
        if self.match_over:
            veil = pygame.Surface((w, h), pygame.SRCALPHA)
            veil.fill((0, 0, 0, 155))
            target.blit(veil, (0, 0))
            msg = self._dmh_font("ui", 50, True).render(self.winner_text, True, (245, 220, 130))
            target.blit(msg, msg.get_rect(center=(w // 2, h // 2)))
            hint_y = h // 2 + 56
            if self.winner_detail:
                detail = self._font(26, False).render(self.winner_detail[:80], True, (238, 211, 132))
                target.blit(detail, detail.get_rect(center=(w // 2, h // 2 + 50)))
                hint_y = h // 2 + 90
            sub = self._font(24, False).render(self.result_hint, True, (245, 235, 215))
            target.blit(sub, sub.get_rect(center=(w // 2, hint_y)))


class DeadMansHandPvPMode:
    """Lobby + 1v1 network coordinator created by multiplayer/main.py."""
    def __init__(self, name, relay_address, sound=None, open_peer=None):
        self.name = (name or "Player")[:24]
        # open_peer(hosting, address, name, code, version) returns the connection
        # (an object with inbox, send(), close() and code). None means no online play.
        self._open_peer = open_peer
        # Empty means "use the default server" (decided by SolitaireNet.exe, not the game).
        self.relay_address = relay_address or ""
        self.code = ""
        self.focus = "code"
        self.peer = None
        self.hosting = False
        self.connected = False
        self.status = "Host a duel or enter your friend's room code."
        self.game = None
        self.remote_name = "Opponent"
        self.remote_pose = None
        self.authority = {
            0: {"health": 100, "score": 0, "dead_until": 0.0, "protected_until": 0.0},
            1: {"health": 100, "score": 0, "dead_until": 0.0, "protected_until": 0.0},
        }
        self.event_seq = 0
        self.event_log = []
        self.last_guest_event_seq = 0
        self.last_sync = 0.0
        self.closed = False
        # True while the result screen of a duel that ended by a disconnect is shown.
        self.finished = False
        self._finished_at = 0.0  # when it appeared (time.monotonic)
        self._reset_guest_checks()
        # Read by multiplayer/main.py's LeaveToast.sync(); bump the seq to show a notice.
        self.leave_notice = ""
        self.leave_notice_seq = 0
        self.sound = sound or (lambda _key: None)
        # Shared cached fonts: multiplayer/main.py makes a new mode each time the lobby opens.
        self.font = ui_text.get_font(None, 34)
        self.small = ui_text.get_font(None, 25)
        self.title = ui_text.get_font(None, 60)
        self.relay_rect = pygame.Rect(325, 330, 716, 52)
        self.code_rect = pygame.Rect(483, 420, 400, 52)
        self.host_rect = pygame.Rect(350, 510, 300, 58)
        self.join_rect = pygame.Rect(716, 510, 300, 58)
        self.back_rect = pygame.Rect(24, 22, 180, 46)
        self.arena_index = ARENA_LEVEL_INDEX
        self._arena_locked = False
        self.arena_prev_rect = pygame.Rect(440, 234, 54, 44)
        self.arena_next_rect = pygame.Rect(872, 234, 54, 44)
        self.arena_preview_rect = pygame.Rect(1070, 220, 270, 215)

    def update_environment_audio(self,dt,volume):
        if not hasattr(self,"_environment_audio"):
            self._environment_audio=dmh_game_module.DMHEnvironmentAudio()
        self._environment_audio.update(self.game,dt,volume,
            bool(self.game and self.peer and self.connected and not self.finished and not self.closed))

    def close(self):
        if hasattr(self,"_environment_audio"): self._environment_audio.stop()
        if self.peer: self.peer.close()
        self.peer = None
        if self.game: self.game.release_mouse()
        self.closed = True

    def _start(self, hosting):
        if self._open_peer is None:
            self.status = "Online play is not available."
            return
        if self.peer:
            self.peer.close()
        self.hosting = bool(hosting)
        self.connected = False
        self.remote_pose = None
        self.remote_name = "Opponent"
        self.leave_notice = ""
        self.authority = {
            0: {"health": 100, "score": 0, "dead_until": 0.0, "protected_until": 0.0},
            1: {"health": 100, "score": 0, "dead_until": 0.0, "protected_until": 0.0},
        }
        self.event_seq = 0
        self.event_log = []
        self.last_guest_event_seq = 0
        self.finished = False
        self._reset_guest_checks()
        self._arena_locked = self.hosting
        self.game = PvPGame(0 if self.hosting else 1,
                            self.arena_index if self.hosting else ARENA_LEVEL_INDEX)
        self.game.local_name = self.name
        self.peer = self._open_peer(self.hosting, self.relay_address or None, self.name, self.code, version=1)
        self.status = "Creating duel room…" if self.hosting else "Joining duel room…"
        self.last_sync = 0.0
        pygame.key.stop_text_input()

    def _play_sound_events(self):
        if not self.game:
            return
        for event in self.game.pop_sound_events():
            self.sound(event)

    # ------------------------------------------------------------ checks on guest data (host)
    def _reset_guest_checks(self):
        # When the last guest pose was accepted (or the host placed the guest).
        self._guest_pose_at = time.monotonic()
        # Shot token bucket for the guest: tokens, time of the last check, weapon of the last accepted shot.
        self._guest_shot_tokens = float(SHOT_BURST)
        self._guest_shot_at = None
        self._guest_shot_weapon = None

    def _clean_pose(self, raw, prev, elapsed):
        """Validate guest movement and elevation."""
        pose = _pose_fields(raw, self.game.level)
        if pose is None:
            return None

        ground = floor_height(self.game.level, pose["x"], pose["y"], pose["z"])
        ceiling = ground + DEFAULT_POSE_Z

        if prev is not None:
            previous_ground = floor_height(self.game.level, prev["x"], prev["y"], prev["z"])
            ceiling = max(
                ceiling,
                previous_ground + DEFAULT_POSE_Z,
                prev["z"]
            )

            limit = (
                    PvPGame.MOVE_SPEED
                    * max(0.0, elapsed)
                    * MOVE_SLACK_FACTOR
                    + MOVE_SLACK_TILES
            )

            if math.hypot(
                    pose["x"] - float(prev["x"]),
                    pose["y"] - float(prev["y"])
            ) > limit:
                return None

        pose["z"] = min(pose["z"], ceiling)
        if prev is not None and not bridge_segment_clear(self.game.level,
                prev["x"],prev["y"],prev["z"],pose["x"],pose["y"],pose["z"]):
            return None
        return pose

    def _clean_shot(self, raw):
        """The checked guest shot, or None to ignore it.

        The shot must be well formed, start near the guest's last accepted pose
        and fit the fire rate: SHOT_BURST shots at once, then one per cooldown of
        the gun fired last (all guns share the game's shot timer).
        """
        shot = _pose_fields(raw, self.game.level)
        anchor = self.remote_pose
        if shot is None or anchor is None:
            return None
        if abs(shot["z"]-anchor["z"]) > .30:
            return None
        if not bridge_segment_clear(self.game.level,anchor["x"],anchor["y"],anchor["z"],
                                    shot["x"],shot["y"],shot["z"]):
            return None
        if math.hypot(shot["x"] - float(anchor["x"]), shot["y"] - float(anchor["y"])) > SHOT_ORIGIN_TILES:
            return None
        now = time.monotonic()
        if self._guest_shot_at is not None and self._guest_shot_weapon is not None:
            refill = max(0.0, now - self._guest_shot_at) / _shot_cooldown(self._guest_shot_weapon)
            self._guest_shot_tokens = min(float(SHOT_BURST), self._guest_shot_tokens + refill)
        self._guest_shot_at = now
        if self._guest_shot_tokens < 1.0 - 1e-6:
            return None
        self._guest_shot_tokens = max(0.0, self._guest_shot_tokens - 1.0)
        self._guest_shot_weapon = shot["weapon"]
        return shot

    def _record_event(self, kind, **payload):
        self.event_seq += 1
        event = {"seq": self.event_seq, "kind": str(kind)}
        event.update(payload)
        self.event_log.append(event)
        del self.event_log[:-12]
        return event

    @staticmethod
    def _weapon_name(weapon):
        return str(WEAPON_DEFINITIONS.get(str(weapon), {}).get("name", str(weapon).title()))

    def _side_name(self, side):
        side = int(side)
        if self.hosting:
            return self.name if side == 0 else self.remote_name
        return self.remote_name if side == 0 else self.name

    def _kill_feed_text(self, shooter_side, target_side, weapon):
        return f"{self._side_name(shooter_side)}  [{self._weapon_name(weapon)}]  {self._side_name(target_side)}"

    def _host_feedback_for_hit(self, shooter_side, target_side, weapon, killed):
        if shooter_side == 0:
            self.sound("enemy_down" if killed else "enemy_hit")
            self.game.show_hit_marker(killed)
        if target_side == 0:
            self.sound("player_down" if killed else "player_hit")
            self.game.damage_flash_timer = .22
        if killed:
            self.game.add_kill_feed(self._kill_feed_text(shooter_side, target_side, weapon))

    def _guest_process_events(self, events):
        if not isinstance(events, list):
            return
        for event in events:
            if not isinstance(event, dict):
                continue
            try:
                seq = int(event.get("seq", 0))
            except (OverflowError, TypeError, ValueError):
                continue
            if seq <= self.last_guest_event_seq:
                continue
            self.last_guest_event_seq = seq
            kind = event.get("kind")
            try:
                side = int(event.get("side", -1))
                shooter = int(event.get("shooter", -1))
                target = int(event.get("target", -1))
            except (OverflowError, TypeError, ValueError):
                continue
            weapon = event.get("weapon", "pistol")
            if kind in ("shot", "hit") and (not isinstance(weapon, str) or weapon not in PVP_DAMAGE):
                continue  # only PvP guns: the name is drawn in the kill feed
            if kind == "shot":
                if side == 0:
                    self.sound(f"{weapon}_shot")
                    self.game.notify_remote_shot(weapon)
            elif kind == "hit":
                killed = bool(event.get("killed"))
                if shooter == 1:
                    self.sound("enemy_down" if killed else "enemy_hit")
                    self.game.show_hit_marker(killed)
                if target == 1:
                    self.sound("player_down" if killed else "player_hit")
                    self.game.damage_flash_timer = .22
                if killed:
                    self.game.add_kill_feed(self._kill_feed_text(shooter, target, weapon))

    def _host_state(self):
        now = time.monotonic()
        local = self.game.local_pose()
        remote = dict(self.remote_pose or _spawn_state(self.game.spawns, 1))
        respawned = {0: False, 1: False}

        for side, pose in ((0, local), (1, remote)):
            a = self.authority[side]
            if (
                a["health"] <= 0
                and a["dead_until"]
                and now >= a["dead_until"]
                and max(self.authority[0]["score"], self.authority[1]["score"]) < FIRST_TO_KILLS
            ):
                a["health"] = 100
                a["dead_until"] = 0.0
                a["protected_until"] = now + SPAWN_PROTECTION_SECONDS
                x, y, angle = self.game.spawns[side]
                pose.update({"x": x, "y": y, "angle": angle, "z": 0.0, "dead": False})
                respawned[side] = True
                if side == 0:
                    self.game.respawn(0)
                    local = self.game.local_pose()
                    pose = local
                else:
                    # The guest's next pose is measured from this spawn, not from where it died.
                    self.remote_pose = dict(pose)
                    self._guest_pose_at = now
                    remote = pose

            pose["health"] = a["health"]
            pose["score"] = a["score"]
            pose["dead"] = a["health"] <= 0
            pose["respawn"] = bool(respawned[side])
            pose["respawn_in"] = max(0.0, a["dead_until"] - now) if pose["dead"] and a["dead_until"] else 0.0
            pose["protection_in"] = max(0.0, a["protected_until"] - now)
            pose["protected"] = pose["protection_in"] > 0.0

        return {
            "type": "state",
            "host": local,
            "guest": remote,
            "host_name": self.name,
            "guest_name": self.remote_name,
            "first_to": FIRST_TO_KILLS,
            "arena": self.game.level_index,
            "events": self.event_log[-12:],
            "match_over": max(self.authority[0]["score"], self.authority[1]["score"]) >= FIRST_TO_KILLS,
        }

    def _apply_hit(self, shooter_side, shot):
        target_side = 1 - shooter_side
        now = time.monotonic()
        shooter_auth = self.authority[shooter_side]
        target_auth = self.authority[target_side]
        if shooter_auth["health"] <= 0 or target_auth["health"] <= 0:
            return False
        if now < float(target_auth.get("protected_until", 0.0)):
            return False

        shooter = self.game.local_pose() if shooter_side == 0 else dict(self.remote_pose or {})
        # Use the firing event's origin/angle so host validation is not shifted by the next pose packet.
        shooter.update({k: shot[k] for k in ("x", "y", "z", "angle", "weapon", "pitch") if k in shot})
        target = dict(self.remote_pose or {}) if target_side == 1 else self.game.local_pose()
        target["dead"] = target_auth["health"] <= 0
        if not _shot_hits(self.game.level, shooter, target):
            return False

        weapon = str(shot.get("weapon", "pistol"))
        damage = int(PVP_DAMAGE.get(weapon, 30))
        target_auth["health"] = max(0, target_auth["health"] - damage)
        killed = target_auth["health"] <= 0
        if killed:
            shooter_auth["score"] += 1
            target_auth["dead_until"] = now + RESPAWN_SECONDS
            target_auth["protected_until"] = 0.0

        if target_side == 0:
            self.game.health = target_auth["health"]
            if killed:
                self.game.game_over = True

        self._record_event(
            "hit",
            shooter=shooter_side,
            target=target_side,
            weapon=weapon,
            damage=damage,
            health=target_auth["health"],
            killed=killed,
        )
        self._host_feedback_for_hit(shooter_side, target_side, weapon, killed)
        return True

    def _process_network(self):
        # A disconnect after hello drops the peer, which ends this loop.
        while self.peer:
            try:
                m = self.peer.inbox.get_nowait()
            except queue.Empty:
                break
            if not isinstance(m, dict):
                continue
            kind = m.get("type")
            if kind == "status":
                self.status = str(m.get("text", self.status))[:120]
                if self.hosting and self.peer.code:
                    self.code = self.peer.code
            elif kind == "hello":
                # Only the first hello counts: a repeat must not rename or re-protect anyone.
                if not self.connected:
                    self._on_hello(m)
            elif kind == "disconnected":
                self._on_disconnect(str(m.get("text") or "Disconnected")[:120])
            elif kind == "action" and self.hosting and self.connected:
                self._on_guest_action(m)
            elif kind == "state" and not self.hosting:
                self._on_host_state(m)

    def _on_hello(self, m):
        self.connected = True
        self.remote_name = _peer_text(m.get("name", "Opponent"), "Opponent")
        self.status = f"Duel connected: {self.name} vs {self.remote_name}"
        self.game.local_name = self.name
        self.game.remote_name = self.remote_name
        self.game.spawn_protection_timer = SPAWN_PROTECTION_SECONDS
        if self.hosting:
            now = time.monotonic()
            self.authority[0]["protected_until"] = now + SPAWN_PROTECTION_SECONDS
            self.authority[1]["protected_until"] = now + SPAWN_PROTECTION_SECONDS
            self._reset_guest_checks()  # the guest starts at its spawn now
        self.game.capture_mouse()

    def _on_disconnect(self, text):
        was_connected = self.connected
        leaving_name = self.remote_name or "Opponent"
        self.connected = False
        if self.game:
            self.game.release_mouse()
        if not was_connected or not self.game:
            # Before hello: back to the lobby with the reason, as before.
            self.status = text
            return
        self.leave_notice_seq += 1
        self.leave_notice = f"{leaving_name} left the game."
        game = self.game
        if self.hosting:
            self._sync_host_result()  # a final kill may have arrived just before the disconnect
        opponent_left = text.startswith(OPPONENT_LEFT_TEXT)
        if not game.match_over:
            game.match_over = True
            if opponent_left:
                game.winner_text = "YOU WIN"
                game.winner_detail = f"{leaving_name} left the duel - win by forfeit"
            else:
                game.winner_text = "CONNECTION LOST"
                game.winner_detail = text
        # The relay's wording is about a poker table; say what happened to the duel instead.
        self.status = f"{leaving_name} left the duel." if opponent_left else text
        game.respawn_text = ""
        game.spawn_protection_timer = 0.0  # the frozen HUD shows no countdowns
        game.result_hint = FINISHED_HINT
        if self.peer:
            self.peer.close()
        self.peer = None
        self.finished = True
        self._finished_at = time.monotonic()

    def _on_guest_action(self, m):
        # Until the guest learns the selected map, its default-map pose/shot
        # cannot enter a custom arena. Old clients still work on the default.
        if _arena_index(m.get("arena", ARENA_LEVEL_INDEX)) != self.game.level_index:
            return
        action = m.get("action")
        if action == "pose":
            if self.authority[1]["health"] <= 0:
                return  # a dead guest does not move; it respawns where the host puts it
            now = time.monotonic()
            pose = self._clean_pose(m.get("pose"), self.remote_pose or _spawn_state(self.game.spawns, 1), now - self._guest_pose_at)
            # A pose marked dead was sent before the guest saw its respawn: it is where the
            # guest died, so it must not move the guest away from the spawn the host chose.
            if pose is not None and not pose["dead"]:
                self.remote_pose = pose
                self._guest_pose_at = now
        elif action == "shot":
            shot = self._clean_shot(m.get("shot"))
            if shot is None:
                return
            weapon = shot["weapon"]
            self._record_event("shot", side=1, weapon=weapon)
            self.sound(f"{weapon}_shot")
            self.game.notify_remote_shot(weapon)
            self._apply_hit(1, shot)

    def _on_host_state(self, m):
        """Apply the host's state message; a malformed one is ignored as a whole."""
        host_raw, guest = m.get("host"), m.get("guest")
        if not isinstance(host_raw, dict) or not isinstance(guest, dict):
            return
        arena = _arena_index(m.get("arena", ARENA_LEVEL_INDEX))
        if arena is None or (self._arena_locked and arena != self.game.level_index):
            return
        host = _pose_fields(host_raw, LEVELS[arena])
        if host is None:
            return
        try:
            host["health"] = int(_state_number(host_raw, "health", self.game.remote_health, 0, 100))
            host["score"] = int(_state_number(host_raw, "score", 0, 0, 1e6))
            health = int(_state_number(guest, "health", self.game.health, 0, 100))
            score = int(_state_number(guest, "score", 0, 0, 1e6))
            protection_in = _state_number(guest, "protection_in", 0.0, -math.inf, math.inf)
            respawn_protection = _state_number(guest, "protection_in", SPAWN_PROTECTION_SECONDS, -math.inf, math.inf)
            respawn_in = _state_number(guest, "respawn_in", 0.0, -math.inf, 3600.0)
        except ValueError:
            return
        for key in ("protected", "respawn"):
            host[key] = bool(host_raw.get(key, False))
        if arena != self.game.level_index:
            # Validate all numeric fields before moving the guest to a new map.
            self.game.select_arena(arena)
        self._arena_locked = True

        self.remote_name = _peer_text(m.get("host_name", self.remote_name), self.remote_name)
        self.game.local_name = self.name
        self.game.remote_name = self.remote_name
        self.remote_pose = host
        self.game.health = health
        self.game.local_score = score
        self.game.remote_score = host["score"]
        self.game.spawn_protection_timer = max(0.0, protection_in)
        self.game.set_remote(host, self.remote_name)
        self._guest_process_events(m.get("events", []))

        if guest.get("respawn"):
            self.game.respawn(1)
            self.game.spawn_protection_timer = max(self.game.spawn_protection_timer, respawn_protection)
            self.game.respawn_text = ""
        elif guest.get("dead"):
            self.game.game_over = True
            self.game.respawn_text = (
                f"Respawning in {max(1, math.ceil(respawn_in))}"
                if respawn_in > 0
                else "Respawning…"
            )
        else:
            self.game.game_over = False
            self.game.respawn_text = ""

        self.game.match_over = bool(m.get("match_over"))
        if self.game.match_over:
            self.game.winner_text = (
                "YOU WIN"
                if self.game.local_score > self.game.remote_score
                else f"{self.remote_name.upper()} WINS"
            )

    def _sync_host_result(self):
        """Host: copy the authoritative scores and the match result into the game."""
        self.game.local_score = self.authority[0]["score"]
        self.game.remote_score = self.authority[1]["score"]
        over = max(self.authority[0]["score"], self.authority[1]["score"]) >= FIRST_TO_KILLS
        self.game.match_over = over
        if over:
            self.game.winner_text = (
                "YOU WIN"
                if self.authority[0]["score"] > self.authority[1]["score"]
                else f"{self.remote_name.upper()} WINS"
            )

    def _back_to_lobby(self):
        if self.game:
            self.game.release_mouse()
        self.game = None
        self.finished = False

    def update(self, dt):
        self._process_network()
        if not self.game or not self.connected:
            return
        self.game.maintain_mouse_capture()
        self.game.update(dt, pygame.key.get_pressed())
        self._play_sound_events()
        now = time.monotonic()

        if self.hosting:
            for shot in self.game.pop_shots():
                weapon = str(shot.get("weapon", "pistol"))
                self._record_event("shot", side=0, weapon=weapon)
                self._apply_hit(0, shot)

            self.authority[0]["health"] = self.game.health
            self.game.local_score = self.authority[0]["score"]
            self.game.remote_score = self.authority[1]["score"]
            self.game.spawn_protection_timer = max(
                0.0, self.authority[0]["protected_until"] - now
            )

            if self.authority[0]["health"] <= 0 and self.authority[0]["dead_until"]:
                remaining = max(0.0, self.authority[0]["dead_until"] - now)
                self.game.respawn_text = (
                    f"Respawning in {max(1, math.ceil(remaining))}"
                    if remaining > 0
                    else "Respawning…"
                )
            else:
                self.game.respawn_text = ""

            if self.remote_pose:
                rp = dict(self.remote_pose)
                rp["health"] = self.authority[1]["health"]
                rp["dead"] = self.authority[1]["health"] <= 0
                rp["protection_in"] = max(
                    0.0, self.authority[1]["protected_until"] - now
                )
                rp["protected"] = rp["protection_in"] > 0.0
                self.game.set_remote(rp, self.remote_name)

            if now - self.last_sync >= SYNC_INTERVAL:
                self.peer.send(self._host_state())
                self.last_sync = now

            self._sync_host_result()
        else:
            for shot in self.game.pop_shots():
                self.peer.send({"type": "action", "action": "shot", "shot": shot, "arena": self.game.level_index})
            if now - self.last_sync >= SYNC_INTERVAL:
                self.peer.send({
                    "type": "action",
                    "action": "pose",
                    "pose": self.game.local_pose(),
                    "arena": self.game.level_index,
                })
                self.last_sync = now

    def handle_event(self, event, mouse):
        if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
            self.close(); return
        if self.finished:
            # Result screen: Enter or a click goes back to the duel lobby; nothing else reacts.
            # A click in the first moment is the player still shooting, so it is ignored.
            enter = event.type == pygame.KEYDOWN and event.key in (pygame.K_RETURN, pygame.K_KP_ENTER)
            click = (event.type == pygame.MOUSEBUTTONDOWN and event.button == 1
                     and time.monotonic() - self._finished_at >= RESULT_CLICK_DELAY)
            if enter or click:
                self._back_to_lobby()
            return
        if self.game and self.connected:
            # Reassert relative mouse capture whenever this instance regains focus.
            # This matters when two local PvP instances are being swapped between.
            focus_gained = getattr(pygame, "WINDOWFOCUSGAINED", None)
            if focus_gained is not None and event.type == focus_gained:
                self.game.capture_mouse(force=True)
            elif event.type == pygame.ACTIVEEVENT and getattr(event, "gain", 0) and getattr(event, "state", 0):
                self.game.capture_mouse(force=True)
            elif event.type == pygame.MOUSEMOTION: self.game.handle_mouse_motion(*event.rel)
            elif event.type == pygame.MOUSEBUTTONDOWN:
                if event.button == 1: self.game.set_trigger_held(True); self.game.fire()
                elif event.button == 3: self.game.set_aiming(True)
            elif event.type == pygame.MOUSEBUTTONUP:
                if event.button == 1: self.game.set_trigger_held(False)
                elif event.button == 3: self.game.set_aiming(False)
            elif event.type == pygame.MOUSEWHEEL: self.game.cycle_weapon(1 if event.y < 0 else -1)
            elif event.type == pygame.KEYDOWN:
                if pygame.K_1 <= event.key <= pygame.K_4: self.game.switch_weapon_by_slot(event.key - pygame.K_0)
                elif event.key == pygame.K_r: self.game.start_reload()
            return
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            if self.back_rect.collidepoint(mouse): self.close(); return
            if self.arena_prev_rect.collidepoint(mouse) or self.arena_next_rect.collidepoint(mouse):
                if not self.peer:
                    step = -1 if self.arena_prev_rect.collidepoint(mouse) else 1
                    self.arena_index = (self.arena_index + step) % len(LEVELS)
                return
            if self.relay_rect.collidepoint(mouse): self.focus = "relay"; pygame.key.start_text_input()
            elif self.code_rect.collidepoint(mouse): self.focus = "code"; pygame.key.start_text_input()
            elif self.host_rect.collidepoint(mouse): self._start(True)
            elif self.join_rect.collidepoint(mouse) and self.code.strip(): self._start(False)
        if event.type == pygame.TEXTINPUT:
            if self.focus == "relay": self.relay_address = (self.relay_address + event.text)[:128]
            else: self.code = (self.code + ''.join(c for c in event.text.upper() if c.isascii() and c.isalnum()))[:6]
        elif event.type == pygame.KEYDOWN and event.key == pygame.K_BACKSPACE:
            if self.focus == "relay": self.relay_address = self.relay_address[:-1]
            else: self.code = self.code[:-1]

    def draw(self, canvas, mouse):
        # The leave notice toast is drawn on top by multiplayer/main.py (LeaveToast, with self.small).
        # After a disconnect (finished) the frozen duel stays on screen under its result.
        if self.game and (self.connected or self.finished):
            self.game.draw(canvas)
            return
        canvas.fill((17, 23, 27))
        title = self.title.render("DEAD MAN'S HAND • PvP", True, (224, 56, 48)); canvas.blit(title, title.get_rect(center=(683, 135)))
        sub = self.small.render("1v1 prototype • First to 5 kills • Host-authoritative hit confirmation", True, (225, 215, 190)); canvas.blit(sub, sub.get_rect(center=(683, 190)))
        arena = LEVELS[self.arena_index]
        label = self.small.render(f"Host arena: {arena['name']} ({self.arena_index + 1}/{len(LEVELS)})", True, (245, 230, 195))
        canvas.blit(label, label.get_rect(center=(683, 256)))
        for rect, arrow in ((self.arena_prev_rect, "<"), (self.arena_next_rect, ">")):
            pygame.draw.rect(canvas, (82, 50, 32) if not self.peer else (48, 48, 48), rect, border_radius=6)
            pygame.draw.rect(canvas, (184, 139, 82), rect, 1, border_radius=6)
            image = self.font.render(arrow, True, (248, 235, 205))
            canvas.blit(image, image.get_rect(center=rect.center))
        draw_arena_preview(canvas, self.arena_preview_rect, arena)
        caption = self.small.render("Arena preview", True, (220, 210, 180))
        canvas.blit(caption, caption.get_rect(center=(self.arena_preview_rect.centerx, 452)))
        canvas.blit(self.small.render("Relay address", True, (235, 225, 200)), (325, 297))
        canvas.blit(self.small.render("Room code", True, (235, 225, 200)), (483, 388))
        relay_placeholder = not self.relay_address and self.focus != "relay"
        relay_text = "Default server" if relay_placeholder else self.relay_address
        for rect, text, active, dim in ((self.relay_rect, relay_text, self.focus == "relay", relay_placeholder), (self.code_rect, self.code, self.focus == "code", False)):
            pygame.draw.rect(canvas, (31, 65, 57), rect); pygame.draw.rect(canvas, (221, 183, 91) if active else (103, 142, 126), rect, 2)
            colour = (150, 165, 155) if dim else (248, 240, 216)
            clip = canvas.get_clip(); canvas.set_clip(rect.inflate(-10, -4)); canvas.blit(self.font.render(text, True, colour), (rect.x + 12, rect.y + 12)); canvas.set_clip(clip)
        for rect, label in ((self.host_rect, "Host Duel"), (self.join_rect, "Join Duel"), (self.back_rect, "Back")):
            pygame.draw.rect(canvas, (104, 65, 39) if rect.collidepoint(mouse) else (82, 50, 32), rect, border_radius=7); pygame.draw.rect(canvas, (184, 139, 82), rect, 2, border_radius=7)
            img = self.font.render(label, True, (248, 235, 205)); canvas.blit(img, img.get_rect(center=rect.center))
        status = self.small.render(self.status, True, (235, 205, 130)); canvas.blit(status, status.get_rect(center=(683, 625)))
        if self.hosting and self.peer and self.peer.code:
            code = self.title.render(self.peer.code, True, (245, 230, 130)); canvas.blit(code, code.get_rect(center=(683, 690)))


SPAWN_STATE = {
    0: {"x": SPAWNS[0][0], "y": SPAWNS[0][1], "angle": SPAWNS[0][2], "z": 0.0, "weapon": "pistol", "dead": False},
    1: {"x": SPAWNS[1][0], "y": SPAWNS[1][1], "angle": SPAWNS[1][2], "z": 0.0, "weapon": "pistol", "dead": False},
}


# ================================================================
# Six-player room foundation. The relay only routes targeted envelopes;
# the host owns the match state and guests own responsive local input.
# ================================================================
import random as _hill_random

DMH_ROOM_PROTOCOL = 13
ROOM_SHIELD_MAX = 200
DMH_MODES = ("ffa", "tdm", "ffa_one", "tdm_one", "koth", "koth_team")
DMH_TEAMS = ("tdm", "tdm_one", "koth_team")
DMH_ONE = ("ffa_one", "tdm_one")
DMH_HILL = ("koth", "koth_team")
DMH_TIMES = (0, 120, 300, 600)
DMH_DURATIONS = {mode: ((60,120,300) if mode in DMH_ONE else (180,300,600) if mode in DMH_HILL else DMH_TIMES) for mode in DMH_MODES}
DMH_KILLS = {"ffa": (5, 10, 15, 30), "tdm": (15, 30, 50),
             "ffa_one":(3,5,10), "tdm_one":(3,5,10), "koth":(30,60,120), "koth_team":(30,60,120)}
DMH_MODE_LABELS = {"ffa":"Free for All", "tdm":"Team Deathmatch", "ffa_one":"FFA - One Life", "tdm_one":"TDM - One Life", "koth":"King of the Hill", "koth_team":"Team King of the Hill"}
HILL_SECONDS = 30
HILL_HALF = .48
ROUND_BREAK = 3.0


def hill_cells(level):
    return tuple((x+.5,y+.5) for x,y in sorted(_reachable_floor(level["map"],level["player"])))


HILL_CELLS = tuple(hill_cells(level) for level in LEVELS)


def in_hill(pose, hill):
    return hill is not None and abs(pose["x"]-hill[0])<=HILL_HALF and abs(pose["y"]-hill[1])<=HILL_HALF

DMH_FILTERS = ("all", "pistol", "kar98k", "thompson", "scar20")
DMH_FRIENDLY_FIRE = (0, 50, 100)
DMH_TEAM_COLORS = {"red": (235, 85, 75), "blue": (85, 155, 250), "none": (222, 225, 218)}


# Multiplayer customization values are integer percentages, avoiding float
# serialization ambiguity between host and guests.
DMH_CUSTOM_OPTIONS = {
    "jump_height": (50, 75, 100, 125, 150),
    "gravity": (50, 75, 100, 125, 150),
    "recoil_strength": (0, 25, 50, 75, 100, 125, 150, 175, 200),
    "recoil_recovery": (50, 75, 100, 125, 150, 175, 200),
    "starting_health": (50, 75, 100, 125, 150, 175, 200),
    "weapon_damage": (25, 50, 75, 100, 125, 150, 175, 200),
}
DMH_CUSTOM_DEFAULTS = {"jump_height":125, "gravity":100,
                       "recoil_strength":100, "recoil_recovery":100,
                       "starting_health":100, "weapon_damage":100}
DMH_SETTINGS_KEYS = frozenset(("mode", "duration", "kills", "weapon",
    "friendly_fire", "sprint", "shields", "weather", *DMH_CUSTOM_OPTIONS))


def match_settings(mode="ffa", duration=0, kills=5, weapon="all", friendly_fire=0, sprint=False, shields=False, weather="clear", **custom):
    if any(key not in DMH_CUSTOM_OPTIONS for key in custom):
        return None
    custom = dict(DMH_CUSTOM_DEFAULTS, **custom)
    if any(type(value) is not int or value not in DMH_CUSTOM_OPTIONS[key]
           for key, value in custom.items()):
        return None
    if (mode not in DMH_MODES or type(duration) is not int or duration not in DMH_DURATIONS[mode]
            or type(kills) is not int or kills not in DMH_KILLS[mode]
            or weapon not in DMH_FILTERS or type(friendly_fire) is not int
            or friendly_fire not in DMH_FRIENDLY_FIRE or type(sprint) is not bool or not valid_shields(shields) or weather not in WEATHER_MODES):
        return None
    return {"mode":mode, "duration":duration, "kills":kills, "weapon":weapon,
            "friendly_fire":friendly_fire if mode in DMH_TEAMS else 0, "sprint":sprint, "shields":shields, "weather":weather, **custom}


def match_weapon_label(weapon):
    return {"all":"All weapons", "pistol":"Pistol", "kar98k":"Kar98K", "thompson":"Thompson", "scar20":"Sniper"}[weapon]


def match_time_label(seconds):
    return f"{seconds//60} min" if seconds else "No timer"

DMH_MAX_PLAYERS = 6


def room_spawns(level):
    """Deterministic, distinct spawn cells in the campaign's reachable area."""
    reachable = _reachable_floor(level["map"], level["player"])
    cells = sorted((x + .5, y + .5) for x, y in reachable)
    chosen = list(_spawn_pair(level))
    while len(chosen) < DMH_MAX_PLAYERS:
        unused = [p for p in cells if all(p != s[:2] for s in chosen)]
        if not unused:
            raise ValueError("Arena has fewer than six reachable spawn cells")
        x, y = max(unused, key=lambda p: min((p[0]-s[0])**2 + (p[1]-s[1])**2 for s in chosen))
        # Look towards an adjacent open tile, rather than directly into a wall.
        dx, dy = next(((dx, dy) for dx, dy in ((1, 0), (0, 1), (-1, 0), (0, -1))
                       if (int(x)+dx, int(y)+dy) in reachable), (1, 0))
        chosen.append((x, y, math.atan2(dy, dx)))
    return tuple(chosen)


# Authored maps are immutable for the life of a match; cache their spawn sets.
ROOM_SPAWNS = tuple(room_spawns(level) for level in LEVELS)


def _room_id(value):
    return type(value) is int and 0 <= value <= 2**31-1


def _room_int(value, lo=0, hi=2**31-1):
    return type(value) is int and lo <= value <= hi


DMH_STAT_KEYS = ("kills", "assists", "damage_dealt", "shots_fired", "shots_hit",
                 "streak", "best_streak", "hill_ms", "objective_score")


def room_damage(shield, health, damage):
    """Apply shield first and count only damage actually inflicted."""
    absorbed = min(shield, damage)
    inflicted = min(health, damage-absorbed)
    return shield-absorbed, health-inflicted, absorbed+inflicted


def dmh_new_stats():
    return dict.fromkeys(DMH_STAT_KEYS, 0)


def dmh_clean_stats(raw):
    if not isinstance(raw, dict) or set(raw) != set(DMH_STAT_KEYS):
        return None
    if any(not _room_int(v, 0, 2**31-1) for v in raw.values()):
        return None
    if raw["shots_hit"] > raw["shots_fired"] or raw["streak"] > raw["best_streak"] or raw["best_streak"] > raw["kills"]:
        return None
    return dict(raw)


def dmh_record_damage(players, shooter, victim, damage, friendly, killed):
    row, target = players[shooter], players[victim]
    stats = row["stats"]
    if not friendly:
        stats["shots_hit"] += 1
        stats["damage_dealt"] += damage
        target["contributors"].add(shooter)
    if not killed:
        return
    target["stats"]["streak"] = 0
    if not friendly:
        stats["kills"] += 1
        stats["streak"] += 1
        stats["best_streak"] = max(stats["best_streak"], stats["streak"])
        if row["team"] != "none":
            for who in target["contributors"] - {shooter}:
                helper = players.get(who)
                if helper is not None and helper["team"] == row["team"]:
                    helper["stats"]["assists"] += 1
    target["contributors"].clear()


DMH_MEDALS = {"double_kill":"Double Kill", "triple_kill":"Triple Kill",
              "overkill":"Overkill", "targeted":"Targeted",
              "medal_of_shame":"Medal of Shame", "hunting_spree":"Hunting Spree",
              "slaughter_spree":"Slaughter Spree", "immortal_spree":"Immortal Spree"}


def dmh_new_medals():
    return dict.fromkeys(DMH_MEDALS, 0)


def dmh_medal_state():
    return {"times":[], "tier":0, "victim":None, "target_count":0, "death_count":0}


def dmh_clean_medals(raw):
    if not isinstance(raw,dict) or set(raw)!=set(DMH_MEDALS):
        return None
    if any(not _room_int(v,0,10**6) for v in raw.values()):
        return None
    return dict(raw)


def dmh_record_medals(players, shooter, victim, friendly, now):
    """Called only after an authoritative elimination and statistics update."""
    row,target=players[shooter],players[victim]
    state,down=row["medal_state"],target["medal_state"]
    down["times"].clear(); down["tier"]=0
    down["death_count"]+=1
    if down["death_count"]==3:
        target["medals"]["medal_of_shame"]+=1
        down["death_count"]=0
    if down["victim"]==shooter:
        down["victim"]=None; down["target_count"]=0
    if friendly:
        return
    state["death_count"]=0
    times=state["times"]
    if times and now-times[-1]>4:
        times.clear(); state["tier"]=0
    times.append(now)
    del times[:-4]
    for count,window,key in ((2,4,"double_kill"),(3,6,"triple_kill"),(4,8,"overkill")):
        if count>state["tier"] and len(times)>=count and now-times[-count]<=window:
            row["medals"][key]+=1
            state["tier"]=count
    if state["victim"]!=victim:
        state["victim"]=victim; state["target_count"]=0
    state["target_count"]+=1
    if state["target_count"]==3:
        row["medals"]["targeted"]+=1
        state["target_count"]=0
    key={3:"hunting_spree",5:"slaughter_spree",10:"immortal_spree"}.get(row["stats"]["streak"])
    if key:
        row["medals"][key]+=1


def dmh_medal_changes(previous, current):
    return [key for key in DMH_MEDALS for _ in range(min(8,max(0,current[key]-previous[key])))]


from solitaireplus.games.dead_mans_hand import bot_team, respawn_selection, bot_objectives
from solitaireplus.games.dead_mans_hand.team_spawns import grouped_spawns
from solitaireplus.games.dead_mans_hand.room_bots import (
    BOT_IDS, BOT_DIFFICULTIES, RoomBot, reserved_bot_id,
)


class DMHRoomAuthority:
    """Host-only FFA rules, independent of the pygame screen and network transport."""
    def __init__(self, name, arena=ARENA_LEVEL_INDEX):
        if _arena_index(arena) is None:
            raise ValueError("Invalid room arena")
        self.roster = {0: _peer_text(name, "Host")}
        self.players = {}
        self.arena = arena
        self.phase = "lobby"
        self.match = 0
        self.winner = None
        self.winner_name = ""
        self.reason = ""
        self.event_seq = 0
        self.events = []
        self.settings = match_settings()
        self.teams = {0:"red"}
        self.team_scores = {"red":0,"blue":0}
        self.winner_team = None
        self.deadline = None
        self.round_number = 0
        self.round_reset_at = None
        self.round_message = ""
        self.hill = None
        self.hill_moves_at = None
        self.hill_tick_at = None
        self.hill_status = ""
        self.stats_at = None
        self.bots = {}  # Host-only; never received from a guest.

    def configure(self, **values):
        if self.phase != "lobby" or any(k not in self.settings for k in values):
            return False
        proposed = dict(self.settings, **values)
        if proposed["mode"] in DMH_MODES and proposed["kills"] not in DMH_KILLS[proposed["mode"]] and "kills" not in values:
            proposed["kills"] = DMH_KILLS[proposed["mode"]][0]
        if proposed["mode"] in DMH_MODES and proposed["duration"] not in DMH_DURATIONS[proposed["mode"]] and "duration" not in values:
            proposed["duration"] = DMH_DURATIONS[proposed["mode"]][0]
        clean = match_settings(**proposed)
        if clean is None:
            return False
        self.settings = clean
        return True

    def assign_team(self, identity, team):
        if self.phase != "lobby" or not _room_id(identity) or identity not in self.roster or team not in ("red","blue"):
            return False
        self.teams[identity] = team
        return True

    def _time_up(self, now):
        if self.phase != "playing" or self.round_reset_at is not None or self.deadline is None or now < self.deadline:
            return False
        if self.settings["mode"] in DMH_ONE:
            self._check_round(now, timed=True)
            return True
        if self.settings["mode"] in DMH_TEAMS:
            red, blue = self.team_scores["red"], self.team_scores["blue"]
            self.finish_team("red" if red>blue else "blue" if blue>red else None, "Time limit reached")
        else:
            key="hill_points" if self.settings["mode"]=="koth" else "score"
            best = max(row[key] for row in self.players.values())
            leaders = [who for who,row in self.players.items() if row[key]==best]
            self.finish(leaders[0] if len(leaders)==1 else None, "Time limit reached")
        return True

    @property
    def level(self):
        return LEVELS[self.arena]

    def select_arena(self, index):
        if self.phase != "lobby" or _arena_index(index) is None:
            return False
        self.arena = index
        return True

    def add_bot(self, name=None, difficulty="medium"):
        """Reserve one ordinary player seat for a host-owned controller."""
        if (self.phase != "lobby" or len(self.roster) >= DMH_MAX_PLAYERS
                or difficulty not in BOT_DIFFICULTIES):
            return None
        identity = next((i for i in BOT_IDS if i not in self.roster), None)
        if identity is None:
            return None
        self.roster[identity] = feed_customization.bot_name(
            feed_customization.read_config("bot_names.json"), self.roster.values(), name)
        self.teams[identity] = min(("red","blue"), key=lambda t: sum(v==t for v in self.teams.values()))
        self.bots[identity] = RoomBot(identity, difficulty)
        return identity

    def set_bot_difficulty(self, identity, difficulty):
        if self.phase != "lobby" or identity not in self.bots or difficulty not in BOT_DIFFICULTIES:
            return False
        self.bots[identity].difficulty = difficulty
        self.bots[identity].refresh_profile()
        return True

    def remove_bot(self, identity):
        if self.phase != "lobby" or identity not in self.bots:
            return False
        return self.leave(identity)

    def _sync_bots(self):
        for identity, bot in self.bots.items():
            row = self.players.get(identity)
            if self.phase == "playing" and row is not None:
                bot.observe(self.match, row)
            else:
                bot.reset()

    def join(self, identity, name):
        if reserved_bot_id(identity):
            return False
        if not _room_id(identity) or identity == 0 or identity in self.roster or len(self.roster) >= DMH_MAX_PLAYERS:
            return False
        self.roster[identity] = _peer_text(name, "Player")
        self.teams[identity] = min(("red","blue"), key=lambda t: sum(v==t for v in self.teams.values()))
        return True

    def leave(self, identity):
        if identity == 0 or identity not in self.roster:
            return False
        before = {row["team"] for row in self.players.values()}
        self.bots.pop(identity, None)
        self.roster.pop(identity)
        self.teams.pop(identity, None)
        self.players.pop(identity, None)
        for row in self.players.values():
            row["contributors"].discard(identity)
            if row["medal_state"]["victim"]==identity:
                row["medal_state"]["victim"]=None
                row["medal_state"]["target_count"]=0
        if self.phase == "playing":
            if self.settings["mode"] in DMH_TEAMS:
                remaining = {row["team"] for row in self.players.values()}
                if len(remaining)==1 and (len(before)==2 or len(self.players)==1):
                    self.finish_team(next(iter(remaining)), "Last team remaining")
            elif len(self.players)==1:
                self.finish(next(iter(self.players)), "Last player remaining")
        return True

    def start(self, now):
        if self.phase != "lobby" or not 2 <= len(self.roster) <= DMH_MAX_PLAYERS:
            return False
        self.match += 1
        self.phase = "playing"
        self.winner = None
        self.winner_name = self.reason = ""
        self.winner_team = None
        self.team_scores = {"red":0,"blue":0}
        self.deadline = now+self.settings["duration"] if self.settings["duration"] else None
        self.round_number = 1 if self.settings["mode"] in DMH_ONE else 0
        self.round_reset_at = None
        self.round_message = ""
        self.hill = None
        self.hill_moves_at = self.hill_tick_at = None
        self.hill_status = ""
        self.events.clear()
        self.event_seq = 0
        self.stats_at = now
        self.players = {}
        spawns = ROOM_SPAWNS[self.arena]
        if self.settings["mode"] in DMH_TEAMS:
            spawns = grouped_spawns(self.level, {slot: self.teams[identity] for slot, identity in enumerate(self.roster)}, spawns, PLAYER_RADIUS)
        for slot, identity in enumerate(self.roster):
            self.players[identity] = {
                "slot": slot, "pose": _spawn_state(spawns, slot), "health": self.settings["starting_health"],
                "last_spawn": spawns[slot][:2],
                "shield": shield_capacity(self.settings["shields"]),
                "team": self.teams[identity] if self.settings["mode"] in DMH_TEAMS else "none",
                "score": 0, "deaths": 0, "generation": 0, "round_wins":0, "hill_points":0,
                "dead_until": 0.0, "protected_until": now + SPAWN_PROTECTION_SECONDS,
                "pose_at": now, "shot_at": None, "shot_weapon": None, "sniper_shot_at": -math.inf,
                "shot_tokens": float(SHOT_BURST),
                "stats": dmh_new_stats(), "contributors": set(),
                "medals": dmh_new_medals(), "medal_state": dmh_medal_state(),
            }
        for row in self.players.values():
            if self.settings["weapon"]!="all":
                row["pose"]["weapon"] = self.settings["weapon"]
        assign_variants(self.players, dmh_paths.asset()/"dead_mans_hand"/"sprites")
        if self.settings["mode"] in DMH_HILL:
            self._move_hill(now)
        self._sync_bots()
        return True

    def _move_hill(self, now):
        cells = HILL_CELLS[self.arena]
        choices = [cell for cell in cells if cell != self.hill]
        self.hill = _hill_random.choice(choices or cells)
        self.hill_moves_at = now+HILL_SECONDS
        self.hill_tick_at = now+1.0
        self.hill_status = "Open"

    def _hill_owner(self):
        occupants = [(who,row) for who,row in self.players.items()
                     if row["health"]>0 and in_hill(row["pose"],self.hill)]
        if not occupants:
            return None, "Open"
        if self.settings["mode"]=="koth_team":
            teams = {row["team"] for _,row in occupants}
            if len(teams)!=1: return None, "Contested"
            team = next(iter(teams))
            return team, team.title()+" team"
        if len(occupants)!=1: return None,"Contested"
        who = occupants[0][0]
        return who,self.roster[who]

    def _update_hill(self, now):
        # Do not credit unobserved seconds after a long host stall or across a relocation.
        if now >= self.hill_moves_at:
            self._move_hill(now)
        owner,self.hill_status = self._hill_owner()
        if now < self.hill_tick_at: return
        self.hill_tick_at += 1.0
        if self.hill_tick_at <= now: self.hill_tick_at = now+1.0
        if owner is None: return
        if self.settings["mode"]=="koth_team":
            self.team_scores[owner]+=1
            # Each occupying teammate earns personal participation credit; team earns one point total.
            for row in self.players.values():
                if row["team"] == owner and row["health"] > 0 and in_hill(row["pose"], self.hill):
                    row["stats"]["objective_score"] += 1
            if self.team_scores[owner]>=self.settings["kills"]: self.finish_team(owner,"Hill score reached")
        else:
            row=self.players[owner]; row["hill_points"]+=1
            row["stats"]["objective_score"]+=1
            if row["hill_points"]>=self.settings["kills"]: self.finish(owner,"Hill score reached")

    def _check_round(self, now, timed=False):
        if self.phase!="playing" or self.round_reset_at is not None: return
        live=[(who,row) for who,row in self.players.items() if row["health"]>0]
        team_mode=self.settings["mode"]=="tdm_one"
        if team_mode:
            present={row["team"] for row in self.players.values()}
            alive={row["team"] for _,row in live}
            if not timed and (len(alive)>1 or (len(present)==1 and live)): return
            winner=None
            if len(alive)==1: winner=next(iter(alive))
            elif timed and live:
                counts={team:sum(row["team"]==team for _,row in live) for team in ("red","blue")}
                if counts["red"]!=counts["blue"]: winner=max(counts,key=counts.get)
            if winner is not None:
                self.team_scores[winner]+=1
                for row in self.players.values():
                    if row["team"] == winner:
                        row["stats"]["objective_score"] += 1
                if self.team_scores[winner]>=self.settings["kills"]:
                    self.finish_team(winner,"Round wins reached"); return
            label=winner.title()+" team wins" if winner else "Round drawn"
        else:
            if not timed and len(live)>1: return
            winner=live[0][0] if len(live)==1 else None
            if winner is not None:
                self.players[winner]["round_wins"]+=1
                self.players[winner]["stats"]["objective_score"]+=1
                if self.players[winner]["round_wins"]>=self.settings["kills"]:
                    self.finish(winner,"Round wins reached"); return
            label=self.roster[winner]+" wins" if winner is not None else "Round drawn"
        self.round_message=label
        self.round_reset_at=now+ROUND_BREAK
        self.deadline=None

    def _next_round(self,now):
        self.round_number+=1
        self.round_reset_at=None; self.round_message=""
        self.deadline=now+self.settings["duration"]
        spawns=ROOM_SPAWNS[self.arena]
        if self.settings["mode"] in DMH_TEAMS:
            spawns = grouped_spawns(self.level, {row["slot"]: row["team"] for row in self.players.values()}, spawns, PLAYER_RADIUS)
        for row in self.players.values():
            row["contributors"].clear()
            row["last_spawn"] = spawns[row["slot"]][:2]
            row.update(pose=_spawn_state(spawns,row["slot"]),health=self.settings["starting_health"],dead_until=0.0, shield=shield_capacity(self.settings["shields"]),
                       protected_until=now+SPAWN_PROTECTION_SECONDS,pose_at=now,
                       shot_at=None,shot_weapon=None,sniper_shot_at=-math.inf,shot_tokens=float(SHOT_BURST),generation=row["generation"]+1)
            if self.settings["weapon"]!="all": row["pose"]["weapon"]=self.settings["weapon"]

    def return_to_lobby(self):
        if self.phase != "finished":
            return False
        self.players.clear()
        self.round_number=0; self.round_reset_at=None; self.round_message=""
        self.hill=None; self.hill_moves_at=self.hill_tick_at=None; self.hill_status=""
        self.deadline = None
        self.winner_team = None
        self.team_scores = {"red":0,"blue":0}
        self.phase = "lobby"
        self._sync_bots()
        self.events.clear()
        return True

    def finish(self, winner, reason="Kill limit reached"):
        self.phase = "finished"
        self._sync_bots()
        self.winner = winner
        self.winner_name = self.roster.get(winner, "Player") if winner is not None else "Draw"
        self.reason = reason
        self.winner_team = None

    def finish_team(self, team, reason="Kill limit reached"):
        self.finish(None, reason)
        self.winner_team = team
        self.winner_name = f"{team.title()} team" if team else "Draw"

    def _event(self, kind, **fields):
        self.event_seq += 1
        self.events.append({"seq": self.event_seq, "kind": kind, **fields})
        del self.events[:-24]

    def _active(self, identity, match, generation):
        if (self.phase != "playing" or self.round_reset_at is not None or not _room_id(identity) or
                not _room_int(match) or match != self.match or not _room_int(generation)):
            return None
        row = self.players.get(identity)
        if row is None or row["health"] <= 0 or generation != row["generation"]:
            return None
        return row

    def accept_pose(self, identity, raw, now, match, generation):
        if self._time_up(now):
            return False
        row = self._active(identity, match, generation)
        if row is None:
            return False
        pose = _pose_fields(raw, self.level)
        if pose is None or pose["dead"] or self.settings["weapon"] not in ("all",pose["weapon"]):
            return False
        previous = row["pose"]
        ground = floor_height(self.level,pose["x"],pose["y"],pose["z"])
        old_ground = floor_height(self.level,previous["x"],previous["y"],previous["z"])
        room_max_z = (PVP_JUMP_IMPULSE**2 * (self.settings["jump_height"]/125.0)
                      / (2*PVP_JUMP_GRAVITY*(self.settings["gravity"]/100.0)) + .05)
        pose["z"] = min(pose["z"],max(ground+room_max_z,old_ground+room_max_z,previous["z"]))
        speed = PvPGame.MOVE_SPEED * (DeadMansHandGame.SPRINT_MULTIPLIER if self.settings["sprint"] and pose["ads"] < .1 else 1.0)
        limit = speed * max(0.0, now-row["pose_at"]) * MOVE_SLACK_FACTOR + MOVE_SLACK_TILES
        if not traversal_clear(self.level, previous["x"], previous["y"], previous["z"], pose["x"], pose["y"], pose["z"]):
            return False
        if math.hypot(pose["x"]-previous["x"], pose["y"]-previous["y"]) > limit:
            return False
        row["pose"] = pose
        row["pose_at"] = now
        return True

    def accept_shot(self, identity, raw, now, match, generation):
        if self._time_up(now):
            return False
        row = self._active(identity, match, generation)
        if row is None:
            return False
        shot = _pose_fields(raw, self.level)
        if shot is None or shot["dead"] or self.settings["weapon"] not in ("all",shot["weapon"]):
            return False
        anchor = row["pose"]
        if abs(shot["z"]-anchor["z"]) > .30:
            return False
        if math.hypot(shot["x"]-anchor["x"], shot["y"]-anchor["y"]) > SHOT_ORIGIN_TILES:
            return False
        if not traversal_clear(self.level, anchor["x"], anchor["y"], anchor["z"], shot["x"], shot["y"], shot["z"]):
            return False
        if shot["weapon"] == "scar20" and now - row.get("sniper_shot_at", -math.inf) < 1.0 - 1e-6:
            return False
        if row["shot_at"] is not None:
            refill = max(0.0, now-row["shot_at"]) / _shot_cooldown(row["shot_weapon"])
            row["shot_tokens"] = min(float(SHOT_BURST), row["shot_tokens"] + refill)
        # Do not advance the refill clock on a refused shot without updating
        # the corresponding token count (which would lose fractional credit).
        if row["shot_at"] is not None:
            row["shot_at"] = now
        if row["shot_tokens"] < 1.0-1e-6:
            return False
        row["shot_tokens"] = max(0.0, row["shot_tokens"]-1.0)
        row["shot_at"] = now
        row["shot_weapon"] = shot["weapon"]
        if shot["weapon"] == "scar20":
            row["sniper_shot_at"] = now
        row["stats"]["shots_fired"] += 1
        self._event("shot", shooter=identity, weapon=shot["weapon"])
        row["radar_shot"] = (shot["x"], shot["y"], now, row["generation"], self.event_seq)
        # One shot can hit at most one opponent. A nearer, protected opponent
        # blocks a farther opponent instead of being shot through.
        hits = []
        for other, target in self.players.items():
            if other != identity and target["health"] > 0 and _shot_hits(self.level, shot, target["pose"]):
                distance = math.hypot(shot["x"]-target["pose"]["x"], shot["y"]-target["pose"]["y"])
                hits.append((distance, other))
        if not hits:
            return True
        _, other = min(hits)
        target = self.players[other]
        if now < target["protected_until"]:
            return True
        weapon = shot["weapon"]
        friendly = row["team"] != "none" and row["team"]==target["team"]
        damage = max(1, (PVP_DAMAGE[weapon] * self.settings["weapon_damage"] + 50) // 100)
        if friendly:
            damage = (damage*self.settings["friendly_fire"]+50)//100
        if not damage:
            return True
        target["shield"], target["health"], actual_damage = room_damage(
            target["shield"], target["health"], damage)
        bearing = math.atan2(shot["y"]-target["pose"]["y"], shot["x"]-target["pose"]["x"])
        killed = target["health"] == 0
        dmh_record_damage(self.players, identity, other, actual_damage, friendly, killed)
        if killed:
            dmh_record_medals(self.players, identity, other, friendly, now)
            if friendly:
                row["score"] = max(0,row["score"]-1)
                if self.settings["mode"]=="tdm": self.team_scores[row["team"]] = max(0,self.team_scores[row["team"]]-1)
            else:
                row["score"] += 1
                if self.settings["mode"]=="tdm":
                    self.team_scores[row["team"]] += 1
            target["deaths"] += 1
            target["dead_until"] = 0.0 if self.settings["mode"] in DMH_ONE else now + RESPAWN_SECONDS
            target["protected_until"] = 0.0
            target["pose"]["dead"] = True
        self._event("hit", shooter=identity, target=other, weapon=weapon, killed=killed,
                    shooter_name=self.roster[identity], target_name=self.roster[other], bearing=bearing)
        if self.settings["mode"] in DMH_ONE:
            if killed: self._check_round(now)
        elif self.settings["mode"]=="tdm":
            if self.team_scores[row["team"]]>=self.settings["kills"]: self.finish_team(row["team"])
        elif self.settings["mode"]=="ffa" and row["score"]>=self.settings["kills"]:
            self.finish(identity)
        return True

    def update(self, now):
        self._update_room(now)
        if self.bots:
            self._sync_bots()
        if self.phase != "playing" or self.round_reset_at is not None:
            return
        for identity, bot in self.bots.items():
            row = self.players.get(identity)
            if self.phase != "playing" or self.round_reset_at is not None:
                break
            if row is None or not bot.alive or row["health"] <= 0:
                continue
            dt = min(.10, max(0., now-row["pose_at"]))
            bot.combat.equip(self.settings["weapon"], bot.rng)
            bot.combat.finish_reload(now)
            allies, report = bot_team.team_context(self.level, identity, row, self.players, self.bots, now, _shot_hits)
            destination, changed = bot.tactics.choose(self.level, row, bot.combat, now, PLAYER_RADIUS, bot.rng, _shot_hits, allies=allies, report=report)
            mode = self.settings["mode"]
            if mode in DMH_HILL or mode in DMH_ONE:
                destination, hold = bot_objectives.choose(mode, self.hill, row, bot.combat, now,
                    self.level, PLAYER_RADIUS, destination, allies)
                destination, hold = bot.elimination_search.choose(mode, self.level, row, bot.combat, now,
                    PLAYER_RADIUS, bot.rng, destination, hold, allies)
                changed = destination != bot.objective_destination
                bot.objective_destination = destination
            else:
                hold = False
            if changed:
                bot.waypoints.clear()
                bot.route_delay = 0.
                # Do not interrupt a jump or a partially consumed vertical edge.
            pose = bot.movement_pose(self.level, row["pose"], now - row["pose_at"],
                                     PvPGame.MOVE_SPEED * .75, PLAYER_RADIUS,
                                     impulse=PVP_JUMP_IMPULSE * math.sqrt(self.settings["jump_height"]/125.0),
                                     gravity=PVP_JUMP_GRAVITY * self.settings["gravity"]/100.0,
                                     destination=destination, hold=hold)
            if pose is not None:
                pose["weapon"] = bot.combat.equip(self.settings["weapon"], bot.rng)
                pose, ready = bot.combat.aim(self.level, identity, row, self.players, pose, now, dt, _shot_hits)
                if self.accept_pose(identity, pose, now, self.match, row["generation"]) and ready and now >= row["protected_until"]:
                    combat = bot.combat
                    shot = combat.shot(row["pose"], now, bot.rng)
                    if (shot is not None
                            and not bot_team.teammate_blocks(self.level, identity, row, self.players, shot, _shot_hits)
                            and self.accept_shot(identity, shot, now, self.match, row["generation"])):
                        combat.fired(now)

    def _update_room(self, now):
        if self.phase != "playing": return
        # Sample live occupancy, including contested time. Cap unobserved host stalls.
        elapsed = max(0.0, min(.25, now - self.stats_at)) if self.stats_at is not None else 0.0
        if self.deadline is not None:
            elapsed = min(elapsed, max(0.0, self.deadline - (self.stats_at if self.stats_at is not None else now)))
        self.stats_at = now
        if self.settings["mode"] in DMH_HILL and self.hill is not None and self.round_reset_at is None:
            for row in self.players.values():
                if row["health"] > 0 and in_hill(row["pose"], self.hill):
                    row["hill_fraction_ms"] = row.get("hill_fraction_ms", 0.0) + elapsed * 1000
                    whole = int(row["hill_fraction_ms"])
                    row["stats"]["hill_ms"] += whole
                    row["hill_fraction_ms"] -= whole
        if self.round_reset_at is not None:
            if now>=self.round_reset_at: self._next_round(now)
            return
        if self._time_up(now): return
        if self.settings["mode"] in DMH_ONE:
            self._check_round(now); return
        if self.settings["mode"] in DMH_HILL:
            self._update_hill(now)
            if self.phase!="playing": return
        spawns = ROOM_SPAWNS[self.arena] if any(p["health"] <= 0 and now >= p["dead_until"] for p in self.players.values()) else None
        if spawns is None:
            return
        for row in self.players.values():
            if row["health"] <= 0 and now >= row["dead_until"]:
                row["contributors"].clear()
                spawn = respawn_selection.select_spawn(self.level, row, self.players, PLAYER_RADIUS)
                if spawn is None:
                    continue
                row["last_spawn"] = spawn[:2]
                row.update(pose=_spawn_state((spawn,), 0), health=self.settings["starting_health"],
                           shield=shield_capacity(self.settings["shields"]),
                           dead_until=0.0, protected_until=now+SPAWN_PROTECTION_SECONDS,
                           pose_at=now, shot_at=None, shot_weapon=None, sniper_shot_at=-math.inf,
                           shot_tokens=float(SHOT_BURST), generation=row["generation"]+1)
                if self.settings["weapon"]!="all":
                    row["pose"]["weapon"] = self.settings["weapon"]

    def snapshot(self, identity, now):
        roster = [{"id": who, "name": name, "team":self.teams[who],
                   **({"bot_difficulty": self.bots[who].difficulty} if who in self.bots else {})}
                  for who, name in self.roster.items()]
        base = {"dmh_room": DMH_ROOM_PROTOCOL, "arena": self.arena, "match": self.match,
                "phase": self.phase, "roster": roster, "settings":dict(self.settings),
                "team_scores":dict(self.team_scores), "winner_team":self.winner_team,
                "time_left":max(0,math.ceil(self.deadline-now)) if self.deadline is not None else 0,
                "round_number":self.round_number,"round_break":max(0,math.ceil(self.round_reset_at-now)) if self.round_reset_at is not None else 0,
                "round_message":self.round_message,"hill":list(self.hill) if self.hill else None,
                "hill_time":max(0,math.ceil(self.hill_moves_at-now)) if self.hill_moves_at is not None else 0,"hill_status":self.hill_status}
        if self.phase == "lobby":
            return dict(base, type="lobby")
        if identity not in self.players:
            return dict(base, type="waiting")
        players = []
        for who, row in self.players.items():
            players.append(dict(row["pose"], id=who, name=self.roster[who], slot=row["slot"],
                                health=row["health"], shield=row["shield"], score=row["score"], deaths=row["deaths"], team=row["team"],
                                round_wins=row["round_wins"],hill_points=row["hill_points"],
                                stats=dict(row["stats"]), medals=dict(row["medals"]),
                                sprite_variant=row.get("sprite_variant", 0),
                                radar_shot=radar.snapshot_shot(row, now),
                                generation=row["generation"], dead=row["health"] <= 0,
                                respawn_in=max(0.0,row["dead_until"]-now) if row["health"]<=0 else 0.0,
                                protection_in=max(0.0,row["protected_until"]-now),
                                protected=now<row["protected_until"]))
        return dict(base, type="state", players=players, events=list(self.events),
                    winner=self.winner, winner_name=self.winner_name, reason=self.reason)


def _clean_room_snapshot(raw, identity):
    """Validate a whole snapshot before mutating a guest renderer or room view."""
    if not isinstance(raw, dict) or type(raw.get("dmh_room")) is not int or raw["dmh_room"] != DMH_ROOM_PROTOCOL:
        return None
    arena, match, phase, kind = raw.get("arena"), raw.get("match"), raw.get("phase"), raw.get("type")
    if (_arena_index(arena) is None or not _room_int(match) or
            phase not in ("lobby", "playing", "finished") or kind not in ("lobby", "waiting", "state")):
        return None
    if (phase == "lobby") != (kind == "lobby"):
        return None
    roster = raw.get("roster")
    if not isinstance(roster, list) or not 1 <= len(roster) <= DMH_MAX_PLAYERS:
        return None
    names, teams, bot_difficulties = {}, {}, {}
    settings_raw = raw.get("settings")
    if not isinstance(settings_raw,dict) or set(settings_raw)!=DMH_SETTINGS_KEYS:
        return None
    settings = match_settings(**settings_raw)
    scores = raw.get("team_scores")
    if (settings is None or not isinstance(scores,dict) or set(scores)!={"red","blue"}
            or any(not _room_int(v,0,10**6) for v in scores.values())
            or not _room_int(raw.get("time_left"),0,settings["duration"])):
        return None
    winner_team = raw.get("winner_team")
    if winner_team not in (None,"red","blue") or (winner_team is not None and settings["mode"] not in DMH_TEAMS):
        return None
    for item in roster:
        if not isinstance(item, dict) or not _room_id(item.get("id")) or item["id"] in names or not isinstance(item.get("name"), str):
            return None
        if item.get("team") not in ("red","blue"):
            return None
        names[item["id"]] = _peer_text(item["name"], "Player")
        teams[item["id"]] = item["team"]
        difficulty = item.get("bot_difficulty")
        if reserved_bot_id(item["id"]):
            if difficulty not in BOT_DIFFICULTIES:
                return None
            bot_difficulties[item["id"]] = difficulty
        elif difficulty is not None:
            return None
    if 0 not in names or identity not in names:
        return None
    clean = {"type":kind, "arena":arena, "match":match, "phase":phase, "roster":names,
             "teams":teams,"bot_difficulties":bot_difficulties,"settings":settings,"team_scores":dict(scores),
             "winner_team":winner_team,"time_left":raw["time_left"]}
    hill=raw.get("hill")
    if hill is not None:
        if (not isinstance(hill,list) or len(hill)!=2 or any(_num(v,0,1000) is None for v in hill)
                or tuple(hill) not in HILL_CELLS[arena] or settings["mode"] not in DMH_HILL): return None
    if (not _room_int(raw.get("round_number"),0,10**6) or not _room_int(raw.get("round_break"),0,3)
            or not _room_int(raw.get("hill_time"),0,HILL_SECONDS)): return None
    if kind=="state" and settings["mode"] in DMH_HILL and hill is None: return None
    clean.update(round_number=raw["round_number"],round_break=raw["round_break"],round_message=_peer_text(raw.get("round_message",""),"",60),
                 hill=tuple(hill) if hill else None,hill_time=raw["hill_time"],hill_status=_peer_text(raw.get("hill_status",""),"",40))
    if kind != "state":
        return clean
    rows = raw.get("players")
    if not isinstance(rows, list) or not 1 <= len(rows) <= DMH_MAX_PLAYERS:
        return None
    players, slots = {}, set()
    for row in rows:
        if not isinstance(row, dict):
            return None
        who, slot = row.get("id"), row.get("slot")
        if not _room_id(who) or who not in names or who in players or not _room_int(slot,0,DMH_MAX_PLAYERS-1) or slot in slots:
            return None
        pose = _pose_fields(row, LEVELS[arena])
        if pose is None or any(not _room_int(row.get(k),0,settings["starting_health"] if k=="health" else 10**6) for k in ("health","score","deaths","generation","round_wins","hill_points")):
            return None
        if not _room_int(row.get("shield"),0,shield_capacity(settings["shields"])):
            return None
        stats = dmh_clean_stats(row.get("stats"))
        medals = dmh_clean_medals(row.get("medals"))
        if stats is None or medals is None:
            return None
        respawn = _num(row.get("respawn_in"),0,RESPAWN_SECONDS+1)
        protection = _num(row.get("protection_in"),0,SPAWN_PROTECTION_SECONDS+1)
        if respawn is None or protection is None:
            return None
        expected_team = teams[who] if settings["mode"] in DMH_TEAMS else "none"
        if row.get("team")!=expected_team or settings["weapon"] not in ("all",pose["weapon"]):
            return None
        variant = row.get("sprite_variant", 0)
        if not valid_variant(variant):
            return None
        players[who] = dict(pose, sprite_variant=variant, id=who, name=names[who], slot=slot, health=row["health"],shield=row["shield"],team=expected_team,
                            score=row["score"], deaths=row["deaths"], generation=row["generation"],
                            round_wins=row["round_wins"],hill_points=row["hill_points"],
                            stats=stats, medals=medals,
                            dead=row["health"]<=0, respawn_in=respawn, protection_in=protection,
                            protected=protection>0)
        players[who]["radar_shot"] = radar.clean_shot(row.get("radar_shot"), map_size(LEVELS[arena]))
        slots.add(slot)
    if identity not in players or 0 not in players:
        return None
    winner = raw.get("winner")
    if winner is not None and not _room_id(winner):
        return None
    clean.update(players=players, winner=winner,
                 winner_name=_peer_text(raw.get("winner_name",""), "Player"),
                 reason=_peer_text(raw.get("reason",""), "Match complete", 60),
                 events=raw.get("events", []))
    return clean



# Room presentation uses the fixed 1366 x 768 multiplayer canvas.
DMH_GOLD = (222, 182, 112)
DMH_IVORY = (242, 232, 209)
DMH_MUTED = (158, 164, 157)
DMH_PANEL = (28, 34, 35)
DMH_EDGE = (92, 80, 60)


def leave_menu_rects():
    return pygame.Rect(410,422,260,54),pygame.Rect(696,422,260,54)


def dmh_room_layout():
    return {
        "players": pygame.Rect(36, 150, 388, 508),
        "arena": pygame.Rect(442, 150, 452, 508),
        "settings": pygame.Rect(912, 150, 418, 508),
        "rows": [pygame.Rect(52, 221+i*61, 356, 54) for i in range(6)],
        "preview": pygame.Rect(460, 226, 416, 285),
        "prev": pygame.Rect(460, 526, 52, 44),
        "next": pygame.Rect(824, 526, 52, 44),
        "options": {key:pygame.Rect(930, 211+i*54, 382, 50) for i,key in enumerate(("mode","duration","kills","weapon","friendly_fire","sprint","shields","weather"))},
        "start": pygame.Rect(1000, 680, 330, 58),
    }


def dmh_panel(surface, rect, fill=DMH_PANEL, border=DMH_EDGE):
    pygame.draw.rect(surface, fill, rect, border_radius=9)
    pygame.draw.rect(surface, border, rect, 1, border_radius=9)


def dmh_text(surface, font, value, rect, color=DMH_IVORY, align="left"):
    """Fit text without allowing long player names to invade other columns."""
    rect=pygame.Rect(rect)
    image=font.render(str(value),True,color)
    if image.get_width()>rect.width and rect.width>0:
        image=pygame.transform.smoothscale(image,(rect.width,max(1,round(image.get_height()*rect.width/image.get_width()))))
    dest=image.get_rect(midleft=rect.midleft) if align=="left" else image.get_rect(midright=rect.midright) if align=="right" else image.get_rect(center=rect.center)
    clip=surface.get_clip()
    surface.set_clip(clip.clip(rect))
    surface.blit(image,dest)
    surface.set_clip(clip)


def dmh_objective_stat(mode,row):
    return row["round_wins"] if mode in DMH_ONE else row["hill_points"] if mode in DMH_HILL else row["score"]


def dmh_objective_label(mode):
    return "Round wins" if mode in DMH_ONE else "Hill points" if mode in DMH_HILL else "Kills"


def dmh_spectator_ids(remotes, local_team):
    return sorted(who for who,record in remotes.items()
                  if not record["pose"]["dead"] and
                  (local_team=="none" or record["pose"]["team"]==local_team))


def dmh_spectator_next(ids, current, step=0):
    if not ids:
        return None
    if current not in ids:
        return ids[-1] if step<0 else ids[0]
    return ids[(ids.index(current)+step)%len(ids)]


def dmh_blend(rate, dt):
    return -math.expm1(-max(0.0,rate)*max(0.0,dt))


def dmh_hotbar_slots(owned, selected):
    return [(weapon, icon, label, "disabled" if weapon not in owned else
             "selected" if weapon==selected else "default")
            for weapon,icon,label in (("pistol","pistol","Pistol"),
                ("kar98k","kar98k","Kar98K"),("thompson","thompson","Thompson"),
                ("scar20","sniper","Sniper"))]


# Optional UI art is local-only, cached per room/game, and never sent over the relay.
from solitaireplus.app import paths as dmh_paths
from solitaireplus.games.dead_mans_hand import feed_customization
import json as dmh_json
import re as dmh_re


def dmh_ui_art(cache, filename, size):
    key=(filename,tuple(size))
    if key not in cache:
        try:
            image=pygame.image.load(str(dmh_paths.asset()/"dead_mans_hand"/"ui"/filename)).convert_alpha()
            cache[key]=pygame.transform.smoothscale(image,tuple(size))
        except (OSError,pygame.error):
            cache[key]=None
    return cache[key]


def dmh_ui_blit(surface,cache,filename,rect):
    rect=pygame.Rect(rect)
    image=dmh_ui_art(cache,filename,rect.size)
    if image is not None:
        surface.blit(image,rect)
    return image is not None


def dmh_mode_rows(rect):
    return [(mode,pygame.Rect(rect.x,rect.bottom+4+i*52,rect.w,52)) for i,mode in enumerate(DMH_MODES)]


def dmh_killfeed_message(template, killer, victim, weapon):
    # Replace only literal supported tokens, without format evaluation.
    values={"killer":killer,"victim":victim,"weapon":weapon}
    return dmh_re.sub(r"\{(killer|victim|weapon)\}",lambda match: str(values[match.group(1)]),template)


def dmh_killfeed_templates():
    return feed_customization.templates(feed_customization.read_config("killfeed.json"))


def dmh_scroll_step(current, delta):
    # Multiple deliveries during a single update are collapsed to one direction.
    return (1 if delta<0 else -1) if delta else current


def dmh_recap_outcome(identity, local_team, winner, winner_team):
    if winner_team is not None:
        return "victory" if local_team==winner_team else "defeat"
    if winner is None:
        return "draw"
    return "victory" if identity==winner else "defeat"


def dmh_recap_stats(row, mode):
    stats=row["stats"]
    kills, deaths=stats["kills"],row["deaths"]
    accuracy=round(100*stats["shots_hit"]/stats["shots_fired"]) if stats["shots_fired"] else 0
    result=[("KILLS",str(kills)),("DEATHS",str(deaths)),("ASSISTS",str(stats["assists"])),
            ("K/D RATIO",f"{kills/max(1,deaths):.2f}"),("ACCURACY",f"{accuracy}%"),
            ("DAMAGE DEALT",str(stats["damage_dealt"])),("BEST STREAK",str(stats["best_streak"])),
            ("SHOTS FIRED",str(stats["shots_fired"]))]
    if mode in DMH_HILL:
        seconds=stats["hill_ms"]//1000
        result.extend([("HILL POINTS",str(stats["objective_score"])),("TIME IN HILL",f"{seconds//60}:{seconds%60:02d}")])
    elif mode in DMH_ONE:
        result.append(("ROUNDS WON",str(stats["objective_score"])))
    else:
        result.append(("MATCH SCORE",str(row["score"])))
    return result


def dmh_recap_layout():
    return {"recap":pygame.Rect(36,154,300,48),"scoreboard":pygame.Rect(348,154,300,48),
            "lobby":pygame.Rect(36,694,480,54),"quit":pygame.Rect(1010,694,320,54)}


class DMHRoomGame(PvPGame):
    """Reuse the campaign renderer and local input, with one billboard per rival."""
    def __init__(self, identity, slot, arena):
        super().__init__(0, arena)
        self.identity = identity
        self.spawns = ROOM_SPAWNS[arena]
        self.remotes = {}
        self.spectator_id = None
        self._room_nameplates = []
        self.radar = radar.RadarState()
        self.radar_enabled = True
        self.damage_directions = []
        self._hotbar_art = {}
        self._room_ui_art = {}
        self.scoreboard = []
        self.medal_counts = dmh_new_medals()
        self.medal_notices = []
        self.recap_tab = "recap"
        self.recap_outcome = "disconnected"
        self.generation = -1
        self.settings = match_settings()
        self.sprint_enabled = False
        self.team_scores = {"red":0,"blue":0}
        self.time_left = 0
        self.local_team = "none"
        self.round_number=0; self.round_break=0; self.round_message=""
        self.hill=None; self.hill_time=0; self.hill_status=""
        self.respawn(slot)

    def add_custom_kill_feed(self, parts, config):
        if not parts:
            return
        self.kill_feed.insert(0,[parts,config["duration_seconds"]])
        del self.kill_feed[config["max_entries"]:]

    def apply_settings(self, settings):
        self.settings = dict(settings)
        # 125% jump is the already-approved enhanced movement baseline.
        # Velocity scales with sqrt(height), preserving the requested apex.
        self._room_jump_impulse_scale = math.sqrt(settings.get("jump_height", 125) / 125.0)
        self._room_gravity_scale = settings.get("gravity", 100) / 100.0
        self._room_recoil_strength_scale = settings.get("recoil_strength", 100) / 100.0
        self._room_recoil_recovery_scale = settings.get("recoil_recovery", 100) / 100.0
        self.sprint_enabled = settings.get("sprint", False)
        self.weather = settings.get("weather", "clear")
        allowed = settings["weapon"]
        self.owned_weapons = set(WEAPON_DEFINITIONS) if allowed=="all" else {allowed}
        if self.current_weapon_id not in self.owned_weapons:
            self.current_weapon_id = allowed

    def switch_weapon(self, weapon_id):
        if hasattr(self,"settings") and self.settings["weapon"] not in ("all",weapon_id):
            return False
        return super().switch_weapon(weapon_id)

    def respawn(self, side=None):
        super().respawn(side)
        if hasattr(self,"settings"):
            self.apply_settings(self.settings)

    def set_room_players(self, players):
        local = players[self.identity]
        if self.generation != local["generation"]:
            self.generation = local["generation"]
            self.spectator_id = None
            self.respawn(local["slot"])
            self.player_x, self.player_y = local["x"], local["y"]
            self.player_angle, self.player_z = local["angle"], local["z"]
            self._shot_events.clear()
            self.damage_directions.clear()
        self.radar.update(players, self.identity, time.monotonic())
        self.health = local["health"]
        self.shield = local["shield"]
        self.game_over = local["dead"] or bool(self.round_break)
        self.local_name = local["name"]
        self.local_score = local["score"]
        self.local_team = local["team"]
        self.spawn_protection_timer = local["protection_in"]
        self.respawn_text = (f"Respawning in {max(1,math.ceil(local['respawn_in']))}" if local["dead"] else "")
        if self.settings["mode"] in DMH_ONE:
            self.respawn_text = (f"{self.round_message} • Next round in {self.round_break}" if self.round_break else
                                 "Eliminated • Spectating" if local["dead"] else "")
        for who in list(self.remotes):
            if who not in players:
                del self.remotes[who]
        for who, row in players.items():
            if who == self.identity:
                continue
            current = self.remotes.get(who)
            if current is None or current["target"]["generation"] != row["generation"]:
                self.remotes[who] = {"pose":dict(row), "target":dict(row), "muzzle":0.0,
                                     "hurt":0.0, "walk_phase":0.0, "moving":False,
                                     "death_seen":time.monotonic() if row["dead"] else None}
            else:
                previous = current["target"]
                if row["dead"] and not previous["dead"]:
                    current["death_seen"] = time.monotonic()
                elif not row["dead"]:
                    current["death_seen"] = None
                if row["health"] < previous["health"] or row.get("shield",0) < previous.get("shield",0):
                    current["hurt"] = .18
                current["target"] = dict(row)
                for key in ("dead", "health", "shield", "protected", "weapon", "name"):
                    current["pose"][key] = row[key]
                current["pose"]["sprite_variant"] = row.get("sprite_variant", 0)
        mode=self.settings["mode"]
        self.scoreboard = sorted(players.values(), key=lambda row: (
            -(row["stats"]["objective_score"] if mode in DMH_ONE or mode in DMH_HILL else row["score"]),
            -row["stats"]["kills"], row["deaths"], row["id"]))
        # Keep inherited HUD attributes valid; the room scoreboard replaces the duel score.
        rivals = [r for r in self.scoreboard if r["id"] != self.identity]
        self.remote_score = rivals[0]["score"] if rivals else 0
        self.remote_name = rivals[0]["name"] if rivals else "Opponent"

    def _smooth_remote(self, dt):
        blend = dmh_blend(REMOTE_SMOOTH_RATE, float(dt))
        for record in self.remotes.values():
            pose, target = record["pose"], record["target"]
            record["moving"] = math.hypot(target["x"]-pose["x"], target["y"]-pose["y"]) > .025
            if record["moving"]:
                record["walk_phase"] = record.get("walk_phase",0.0) + dt
            record["hurt"] = max(0.0, record.get("hurt",0.0)-dt)
            for key in ("x","y","z"):
                pose[key] += (target[key]-pose[key])*blend
            pose["angle"] = normalize_angle(pose["angle"]+normalize_angle(target["angle"]-pose["angle"])*blend)
            for key, value in target.items():
                if key not in ("x","y","z","angle"):
                    pose[key] = value
            record["muzzle"] = max(0.0,record["muzzle"]-dt)

    def remote_shot(self, identity, weapon):
        record = self.remotes.get(identity)
        if record is not None:
            record["muzzle"] = .095

    def spectator_active(self):
        return self.settings["mode"] in DMH_ONE and self.game_over and not self.round_break and not self.match_over

    def cycle_spectator(self,step=0):
        if not self.spectator_active():
            return
        self.spectator_id=dmh_spectator_next(dmh_spectator_ids(self.remotes,self.local_team),self.spectator_id,step)

    def _remote_sprite(self, weapon_id=None, protected=False):
        sprite=super()._remote_sprite(weapon_id,protected)
        team=self.remote.get("team","none") if self.remote else "none"
        if team not in ("red","blue"):
            return sprite
        # Recolor only the inherited coat and shirt pixels; preserve weapon,
        # face, hat, silhouette, antialiasing and spawn-protection outline.
        coat=(164,43,39,250) if team=="red" else (37,83,165,250)
        shirt=(225,116,96,250) if team=="red" else (107,164,235,250)
        pixels=pygame.PixelArray(sprite)
        try:
            pixels.replace((61,36,30,250),coat)
            pixels.replace((28,30,31,250),shirt)
        finally:
            del pixels
        pygame.draw.rect(sprite,coat,(32,8,21,4),border_radius=2)
        return sprite

    def _render_remote(self):
        # Back-to-front in camera depth, with the existing per-column wall test.
        ca, sa = math.cos(self.player_angle), math.sin(self.player_angle)
        order = sorted(self.remotes.values(), key=lambda record: (
            (record["pose"]["x"]-self.player_x)*ca+(record["pose"]["y"]-self.player_y)*sa), reverse=True)
        saved = (self.remote,self.remote_name,self.remote_health,self.remote_weapon,self.remote_muzzle_timer)
        try:
            for record in order:
                row = record["pose"]
                from solitaireplus.games.dead_mans_hand.room_presentation import corpse_visible
                if row["dead"]:
                    seen = record.get("death_seen")
                    age = max(0.,time.monotonic()-seen) if seen is not None else 0.
                    if not corpse_visible(self.settings["mode"] in DMH_ONE, reserved_bot_id(row["id"]),
                                          age, row.get("respawn_in",0.), RESPAWN_SECONDS):
                        continue
                if self.spectator_active() and row["id"]==self.spectator_id:
                    continue
                self.remote = dict(row, sprite_frame=dmh_animation_frame(
                    row["dead"], record.get("hurt",0.0), record["muzzle"],
                    record.get("moving",False), record.get("walk_phase",0.0)))
                self.remote_name = (row["team"].upper()+" • " if row["team"]!="none" else "")+row["name"]
                self.remote_health = row["health"]
                self.remote_weapon = row["weapon"]
                self.remote_muzzle_timer = record["muzzle"]
                super()._render_remote()
        finally:
            self.remote,self.remote_name,self.remote_health,self.remote_weapon,self.remote_muzzle_timer = saved

    def _draw_hill(self):
        if self.hill is None: return
        # Draw the square's ground outline in world coordinates, testing wall depth
        # for every projected point; no marker is visible through solid walls.
        fov=FOV+(float(self.current_weapon_config()["ads_fov"])-FOV)*self.ads_blend
        hx,hy=self.hill; horizon=self.camera_horizon()
        for i in range(81):
            d=-HILL_HALF+2*HILL_HALF*i/80
            for x,y in ((hx+d,hy-HILL_HALF),(hx+d,hy+HILL_HALF),(hx-HILL_HALF,hy+d),(hx+HILL_HALF,hy+d)):
                dx,dy=x-self.player_x,y-self.player_y
                delta=normalize_angle(math.atan2(dy,dx)-self.player_angle)
                depth=math.hypot(dx,dy)*math.cos(delta)
                if depth<=.055 or abs(delta)>fov/2: continue
                sx=round((.5+delta/fov)*(RENDER_WIDTH-1))
                sy=horizon+round(RENDER_HEIGHT*.46/depth*FOV/max(.001,fov))+vertical_projection_offset(self.player_z,depth,FOV/max(.001,fov))
                if self.visible_column_spans(sx, depth, sy-3, sy+4) == [(sy-3,sy+4)]:
                    # Dense ground ribbon; each column still obeys wall depth.
                    pygame.draw.circle(self.render_surface,(177,99,22),(sx,sy),3)
                    pygame.draw.circle(self.render_surface,(255,204,61),(sx,sy),2)
                    pygame.draw.circle(self.render_surface,(255,250,190),(sx,sy),1)

    def draw(self,target):
        perf = performance.for_game(self)
        perf.begin_draw((self.level_index, self.weather))
        # Spectate a surviving player from their camera without mutating local input pose.
        saved=(self.player_x,self.player_y,self.player_angle,self.player_z,self.ads_blend,getattr(self,"player_pitch",0.0))
        spectator=None
        if self.spectator_active():
            self.cycle_spectator()
            record=self.remotes.get(self.spectator_id)
            if record:
                spectator=record["pose"]
                self.player_x,self.player_y,self.player_angle,self.player_z,self.ads_blend=(spectator[k] for k in ("x","y","angle","z","ads"))
                self.player_pitch=spectator.get("pitch",0.0)
        try:
            self._room_nameplates.clear()
            self._render_world(); self._draw_hill()
            perf.mark("world")
            self._render_remote()
            perf.mark("sprites")
            self._render_weather()
            perf.mark("weather")
            if not self.game_over and not self.round_break: self._render_weapon(); self._render_crosshair()
            perf.mark("viewmodel")
            target.blit(pygame.transform.scale(self.render_surface,target.get_size()),(0,0))
            self._draw_room_nameplates(target)
            self._draw_pvp_hud(target)
            if self.spectator_active() and not pygame.key.get_pressed()[pygame.K_TAB]:
                center=target.get_width()//2
                dmh_panel(target,pygame.Rect(center-300,128,600,86),(18,23,24),DMH_GOLD)
                dmh_text(target,self._font(32,True),"SPECTATING  /  "+spectator["name"] if spectator else "ELIMINATED",(center-284,134,568,40),DMH_GOLD,"center")
                dmh_text(target,self._font(24,False),"Q / E: Previous / next player" if spectator else "Waiting for next round",(center-284,176,568,30),DMH_IVORY,"center")
        finally:
            self.player_x,self.player_y,self.player_angle,self.player_z,self.ads_blend,self.player_pitch=saved
        perf.mark("hud")
        perf.finish_draw()
        perf.overlay(target, self)

    def _draw_room_nameplates(self,target):
        w,h=target.get_size()
        font=self._font(27,True)
        small=self._font(21,False)
        for x,y,name,team,weapon in self._room_nameplates:
            if self.local_team not in ("red", "blue") or team != self.local_team:
                continue
            cx=round(x*w/RENDER_WIDTH); cy=round(y*h/RENDER_HEIGHT)
            from solitaireplus.games.dead_mans_hand.room_presentation import friendly_player, FRIENDLY_COLOR
            friendly=friendly_player(self.local_team,team,False)
            color=DMH_TEAM_COLORS.get(team, FRIENDLY_COLOR)
            if friendly:
                name="ALLY • "+name
            dmh_text(target,font,name,(cx-155,cy-32,310,30),color,"center")
            if weapon:
                dmh_text(target,small,weapon,(cx-115,cy+12,230,22),DMH_GOLD,"center")

    def _hotbar_image(self,name,size):
        key=(name,size)
        if key not in self._hotbar_art:
            try:
                art=pygame.image.load(str(self.asset_root/"dead_mans_hand"/"ui"/"hotbar"/name)).convert_alpha()
                self._hotbar_art[key]=pygame.transform.smoothscale(art,(size,size))
            except (OSError,pygame.error):
                self._hotbar_art[key]=None
        return self._hotbar_art[key]

    def _draw_room_hotbar(self,target):
        if self.game_over or self.round_break or self.match_over:
            return
        w,h=target.get_size(); size=82; gap=12
        left=w//2-(4*size+3*gap)//2
        for i,(weapon,icon,label,state) in enumerate(dmh_hotbar_slots(self.owned_weapons,self.current_weapon_id)):
            x=left+i*(size+gap); y=h-135
            rect=pygame.Rect(x,y,size,size)
            bg=self._hotbar_image("weapon_slot_"+state+".png",size)
            dmh_panel(target,rect,(66,60,48) if state=="selected" else (28,34,35),DMH_GOLD if state=="selected" else DMH_EDGE)
            if bg is not None: target.blit(bg,rect)
            art=self._hotbar_image(icon+"_icon.png",size-14)
            if art is not None:
                if state=="disabled":
                    dim=art.copy(); dim.set_alpha(75); art=dim
                target.blit(art,(x+7,y+7))
            else:
                dmh_text(target,self._font(20,True),label,rect.inflate(-6,-6),DMH_IVORY,"center")
            pygame.draw.rect(target,(19,23,24),(x+4,y+4,22,23),border_radius=4)
            dmh_text(target,self._font(24,True),str(i+1),(x+4,y+4,22,23),DMH_IVORY,"center")
            if state=="selected": pygame.draw.rect(target,DMH_GOLD,rect,2,border_radius=3)
            dmh_text(target,self._font(23,True),label,(x-4,y+size+2,size+8,25),DMH_MUTED if state=="disabled" else DMH_GOLD if state=="selected" else DMH_IVORY,"center")

    def _draw_room_meter(self,target,rect,label,value,ratio,color):
        dmh_panel(target,rect,(14,19,20))
        dmh_text(target,self._font(25,True),label,(rect.x+13,rect.y+6,rect.w-26,27),DMH_MUTED)
        dmh_text(target,self._font(34,True),value,(rect.x+13,rect.y+33,rect.w-26,38),DMH_IVORY)
        bar=pygame.Rect(rect.x+13,rect.bottom-20,rect.w-26,9)
        pygame.draw.rect(target,(58,61,60),bar,border_radius=4)
        fill=round(bar.w*max(0,min(1,ratio)))
        if fill: pygame.draw.rect(target,color,(bar.x,bar.y,fill,bar.h),border_radius=4)

    def receive_medals(self, counts, now):
        awards=dmh_medal_changes(self.medal_counts, counts)
        self.medal_counts=dict(counts)
        self.medal_notices=[(key,end) for key,end in self.medal_notices if end>now]
        for key in awards:
            self.medal_notices.append((key,now+3.5))
        self.medal_notices=self.medal_notices[-3:]
        return awards

    def _draw_medal_notices(self,target):
        now=time.monotonic()
        self.medal_notices=[(key,end) for key,end in self.medal_notices if end>now]
        for index,(key,end) in enumerate(reversed(self.medal_notices)):
            tile=pygame.Surface((270,62),pygame.SRCALPHA)
            rect=tile.get_rect()
            dmh_panel(tile,rect,(24,29,30),DMH_GOLD)
            if not dmh_ui_blit(tile,self._room_ui_art,"medals/"+key+".png",(6,5,52,52)):
                pygame.draw.circle(tile,DMH_GOLD,(32,31),23,2)
                dmh_text(tile,self._font(28,True),"*",(8,8,48,46),DMH_GOLD,"center")
            dmh_text(tile,self._font(26,True),DMH_MEDALS[key],(66,4,198,32),DMH_GOLD)
            dmh_text(tile,self._font(21,False),"MEDAL EARNED",(66,34,198,24),DMH_IVORY)
            tile.set_alpha(round(255*min(1,(end-now)/.65)))
            target.blit(tile,(20,target.get_height()-200-index*68))

    def _draw_pvp_hud(self, target):
        w,h=target.get_size()
        center=w//2
        mode=self.settings["mode"]
        font=self._font(26,False)
        small=self._font(22,False)
        bold=self._font(30,True)
        big=self._font(42,True)
        from solitaireplus.games.dead_mans_hand.room_hud import draw_core
        mode_label=DMH_MODE_LABELS[mode].upper()
        timer=f"{self.time_left//60}:{self.time_left%60:02d}" if self.settings["duration"] else "NO TIMER"
        if mode in DMH_TEAMS:
            left_label,right_label="RED","BLUE"
            left_score,right_score=self.team_scores["red"],self.team_scores["blue"]
            left_color,right_color=DMH_TEAM_COLORS["red"],DMH_TEAM_COLORS["blue"]
        else:
            local=next((r for r in self.scoreboard if r["id"]==self.identity),None)
            left_label,right_label="YOU","LEAD"
            left_score=dmh_objective_stat(mode,local) if local else 0
            right_score=max((dmh_objective_stat(mode,r) for r in self.scoreboard),default=0)
            left_color,right_color=DMH_GOLD,DMH_IVORY
        sub=f"FIRST TO {self.settings['kills']} {dmh_objective_label(mode).upper()}"
        if mode in DMH_ONE: sub+=f"  |  ROUND {self.round_number}"
        cfg=self.current_weapon_config()
        draw_core(target,self._font,health=self.health,
                  shield=self.shield if self.settings["shields"] else None,
                  shield_max=shield_capacity(self.settings["shields"]),weapon=cfg["name"],ammo=self.current_ammo(),
                  mag=cfg["mag_size"],reloading=self.reloading,
                  reload_progress=1-self.reload_timer/max(.001,float(cfg["reload_seconds"])),
                  mode=mode_label,timer=timer,subtitle=sub,
                  left=(left_label,left_score,left_color),right=(right_label,right_score,right_color))
        self._draw_room_hotbar(target)
        if self.radar_enabled and not self.game_over and not self.match_over and not self.round_break and not pygame.key.get_pressed()[pygame.K_TAB]:
            radar.draw(target, self._font, self.radar, self.remotes, self.local_team,
                       self.player_x, self.player_y, self.player_angle, self.hill, time.monotonic())
        if mode in DMH_ONE and not self.match_over:
            from solitaireplus.games.dead_mans_hand.room_presentation import alive_counts
            counts=alive_counts(self.scoreboard)
            panel=pygame.Rect(center-210,128,420,34)
            dmh_panel(target,panel,(24,29,30),DMH_EDGE)
            if mode in DMH_TEAMS:
                for i,team in enumerate(("red","blue")):
                    alive,total=counts[team]
                    dmh_text(target,small,f"{team.upper()} ALIVE {alive}/{total}",
                             (panel.x+i*210,panel.y,210,panel.h),DMH_TEAM_COLORS[team],"center")
            else:
                alive,total=counts["all"]
                dmh_text(target,small,f"PLAYERS ALIVE {alive}/{total}",panel,DMH_IVORY,"center")
        if self.hill is not None and not self.match_over:
            dx,dy=self.hill[0]-self.player_x,self.hill[1]-self.player_y
            angle=normalize_angle(math.atan2(dy,dx)-self.player_angle)
            direction="AHEAD" if abs(angle)<.25 else "BEHIND" if abs(angle)>2.65 else "RIGHT" if angle>0 else "LEFT"
            dmh_panel(target,pygame.Rect(center-270,130,540,70),(34,31,20),DMH_GOLD)
            dmh_text(target,bold,f"HILL: {self.hill_status}",(center-258,133,516,32),DMH_GOLD,"center")
            dmh_text(target,small,f"{direction} {math.hypot(dx,dy):.1f}m  |  MOVES IN {self.hill_time}s",(center-218,165,476,28),DMH_IVORY,"center")
            ax,ay=center-240,166
            tip=(ax+round(math.sin(angle)*13),ay-round(math.cos(angle)*13))
            left=(ax+round(math.sin(angle+2.4)*9),ay-round(math.cos(angle+2.4)*9))
            right=(ax+round(math.sin(angle-2.4)*9),ay-round(math.cos(angle-2.4)*9))
            pygame.draw.polygon(target,DMH_GOLD,(tip,left,right))
            pygame.draw.rect(target,(74,61,34),(center-254,194,508,3))
            pygame.draw.rect(target,DMH_GOLD,(center-254,194,round(508*max(0,min(30,self.hill_time))/30),3))
        for i,(line,life) in enumerate(self.kill_feed):
            dmh_ui_blit(target,self._room_ui_art,"killfeed_bg.png",(w-375,132+i*30,355,28))
            if isinstance(line,list):
                images=[small.render(text,True,color) for text,color in line]
                width=sum(image.get_width() for image in images)
                if width:
                    height=max(image.get_height() for image in images)
                    combined=pygame.Surface((width,height),pygame.SRCALPHA)
                    x=0
                    for image in images:
                        combined.blit(image,(x,0)); x+=image.get_width()
                    if width>331:
                        combined=pygame.transform.smoothscale(combined,(331,max(1,round(height*331/width))))
                    target.blit(combined,combined.get_rect(midleft=(w-363,146+i*30)))
            else:
                dmh_text(target,small,line,(w-363,132+i*30,331,28),DMH_IVORY,"left")
        if self.spawn_protection_timer>0 and not self.game_over:
            dmh_text(target,small,f"SPAWN PROTECTED {self.spawn_protection_timer:.1f}s",(20,h-128,302,24),DMH_GOLD)
        if self.hit_marker_timer>0 or self.kill_marker_timer>0:
            radius=23 if self.kill_marker_timer>0 else 15
            color=(235,64,55) if self.kill_marker_timer>0 else DMH_IVORY
            for dx,dy in ((-1,-1),(1,1),(-1,1),(1,-1)):
                pygame.draw.line(target,color,(center+dx*4,h//2+dy*4),(center+dx*radius,h//2+dy*radius),3)
        if self.damage_flash_timer>0:
            flash=pygame.Surface(target.get_size(),pygame.SRCALPHA)
            flash.fill((190,20,20,int(115*min(1,self.damage_flash_timer/.22))))
            target.blit(flash,(0,0))
        now=time.monotonic()
        self.damage_directions[:]=[(angle,end) for angle,end in self.damage_directions if end>now]
        if self.damage_directions and not self.game_over:
            overlay=pygame.Surface(target.get_size(),pygame.SRCALPHA)
            for bearing,end in self.damage_directions:
                angle=normalize_angle(bearing-self.player_angle)
                dx,dy=math.sin(angle),-math.cos(angle)
                radius=min(w,h)*.25
                cx,cy=center+dx*radius,h/2+dy*radius
                points=[(round(cx+dx*24),round(cy+dy*24)),
                        (round(cx-dx*12-dy*32),round(cy-dy*12+dx*32)),
                        (round(cx-dx*12+dy*32),round(cy-dy*12-dx*32))]
                pygame.draw.polygon(overlay,(232,43,43,round(150*min(1,(end-now)/.85))),points)
            target.blit(overlay,(0,0))
        if not dmh_ui_blit(target,self._room_ui_art,"instructions.png",(center-310,h-32,620,30)):
            dmh_text(target,small,"TAB: Scores  |  B: Head bob  |  R: Reload  |  ESC: Menu",(center-310,h-25,620,23),DMH_IVORY,"center")
        if self.respawn_text and not self.match_over and not self.spectator_active():
            dmh_panel(target,pygame.Rect(center-310,h//2-38,620,76),(18,23,24),DMH_GOLD)
            dmh_text(target,big,self.respawn_text,(center-296,h//2-32,592,64),DMH_GOLD,"center")
        if not self.match_over:
            self._draw_medal_notices(target)
        if self.match_over or pygame.key.get_pressed()[pygame.K_TAB]:
            self._draw_room_scoreboard(target)

    def _draw_room_scoreboard(self,target):
        w,h=target.get_size(); center=w//2; mode=self.settings["mode"]
        small=self._font(23,False); font=self._font(28,False); bold=self._font(40,True)
        veil=pygame.Surface(target.get_size(),pygame.SRCALPHA); veil.fill((0,0,0,160)); target.blit(veil,(0,0))
        panel=pygame.Rect(center-486,128,972,512)
        dmh_panel(target,panel,(22,27,28),DMH_GOLD)
        dmh_ui_blit(target,self._room_ui_art,"scoreboard_bg.png",panel)
        dmh_text(target,bold,self.winner_text if self.match_over else "MATCH SCOREBOARD",(panel.x+24,145,924,40),DMH_GOLD,"center")
        dmh_text(target,small,self.winner_detail if self.match_over else DMH_MODE_LABELS[mode]+"  |  "+self.level["name"],(panel.x+24,189,924,26),DMH_MUTED,"center")
        columns=((panel.x+28,38,"#"),(panel.x+76,300,"PLAYER"),(panel.x+380,94,"TEAM"),
                 (panel.x+480,80,"KILLS"),(panel.x+566,84,"DEATHS"),(panel.x+656,92,"ASSISTS"),
                 (panel.x+756,92,"SCORE"),(panel.x+852,92,"HILL TIME" if mode in DMH_HILL else "ACC%"))
        for x,width,label in columns:
            dmh_text(target,small,label,(x,227,width,24),DMH_MUTED,"left" if label=="PLAYER" else "center")
        for i,row in enumerate(self.scoreboard[:6]):
            y=256+i*46
            local=row["id"]==self.identity
            color=DMH_TEAM_COLORS[row["team"]] if row["team"]!="none" else DMH_IVORY
            dmh_panel(target,pygame.Rect(panel.x+18,y,936,40),(51,46,34) if local else (32,39,40),DMH_GOLD if local else DMH_EDGE)
            stats=row["stats"]
            accuracy=round(100*stats["shots_hit"]/stats["shots_fired"]) if stats["shots_fired"] else 0
            hill_seconds=stats["hill_ms"]//1000
            values=(i+1,row["name"]+(" (YOU)" if local else ""),row["team"].upper() if row["team"]!="none" else "—",
                    stats["kills"],row["deaths"],stats["assists"],
                    stats["objective_score"] if mode in DMH_HILL or mode in DMH_ONE else row["score"],
                    f"{hill_seconds//60}:{hill_seconds%60:02d}" if mode in DMH_HILL else f"{accuracy}%")
            for j,((x,width,_),value) in enumerate(zip(columns,values)):
                dmh_text(target,font,value,(x,y+2,width,36),color if j in (1,2) else DMH_IVORY,"left" if j==1 else "center")
        if mode in DMH_TEAMS:
            dmh_text(target,font,f"RED {self.team_scores['red']}  —  {self.team_scores['blue']} BLUE",(panel.x+24,540,924,32),DMH_GOLD,"center")
        dmh_text(target,small,self.result_hint if self.match_over else "Release TAB to return to the match",(panel.x+24,596,924,30),DMH_MUTED,"center")


def dmh_bot_row_controls(row):
    return (pygame.Rect(row.right-124,row.y+9,80,36),
            pygame.Rect(row.right-40,row.y+9,34,36))


class DeadMansHandRoomMode(DeadMansHandPvPMode):
    """Room-v2 routing, six human seats, host-started matches and rematches."""
    def __init__(self, name, relay_address, sound=None, open_peer=None):
        super().__init__(name,relay_address,sound=sound,open_peer=open_peer)
        self.room = None
        self.identity = None
        self.pending_players = {}
        self.roster = {}
        self.room_match = -1
        self.room_phase = "lobby"
        self.waiting = False
        self.last_room_send = 0.0
        self.last_room_event = 0
        self.radar_enabled = True
        self.room_layout = dmh_room_layout()
        self.start_rect = self.room_layout["start"]
        self.settings = match_settings()
        self.teams = {}
        self.bot_difficulties = {}
        self.setting_buttons = self.room_layout["options"]
        self._settings_page = 0
        self._mode_dropdown = False
        self._advanced_connection = False
        self._advanced_rect = pygame.Rect(483, 292, 400, 40)
        self.relay_rect = pygame.Rect(325, 340, 716, 42)
        self.focus = None
        self._room_ui_art = {}
        feed_data = feed_customization.read_config("killfeed.json")
        self._killfeed_templates = feed_customization.templates(feed_data)
        self._killfeed_settings = feed_customization.settings(feed_data)
        self._scroll_step = 0
        self._scroll_game = None
        self._last_scroll = -1.0
        self.leave_menu = False
        self.status = "Host a room or enter a room code (2–6 players)."

    def _start(self, hosting):
        if self._open_peer is None:
            self.status = "Online play is not available."
            return
        if self.peer:
            self.peer.close()
        if self.game:
            self.game.release_mouse()
        self._mode_dropdown=False
        self.leave_menu=False
        self._scroll_step=0
        self.hosting=bool(hosting)
        self.connected=False
        self.finished=False
        self.game=None
        self.identity=0 if hosting else None
        self.pending_players.clear()
        self.bot_difficulties.clear()
        self.roster={0:self.name} if hosting else {}
        self.room=DMHRoomAuthority(self.name,self.arena_index) if hosting else None
        self.room_match=-1
        self.room_phase="lobby"
        self.waiting=False
        self.last_room_event=0
        self.last_room_send=0.0
        self.last_sync=0.0
        self.leave_notice=""
        self.peer=self._open_peer(self.hosting,self.relay_address or None,self.name,"" if hosting else self.code,version=2)
        self.status="Creating room…" if hosting else "Joining room…"
        self._set_connection_focus(None)

    def _set_connection_focus(self, field):
        self.focus = field
        if field is None:
            pygame.key.stop_text_input()
        else:
            pygame.key.start_text_input()

    def _connection_event(self, event, mouse):
        if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
            if self.focus is not None:
                self._set_connection_focus(None)
            elif self._advanced_connection:
                self._advanced_connection = False
            else:
                self.close()
            return
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            if mouse is None:
                return
            if self._advanced_rect.collidepoint(mouse):
                self._advanced_connection = not self._advanced_connection
                self._set_connection_focus(None)
            elif self._advanced_connection and self.relay_rect.collidepoint(mouse):
                self._set_connection_focus("relay")
            elif self.code_rect.collidepoint(mouse):
                self._set_connection_focus("code")
            else:
                self._set_connection_focus(None)
                if self.back_rect.collidepoint(mouse): self.close()
                elif self.host_rect.collidepoint(mouse): self._start(True)
                elif self.join_rect.collidepoint(mouse) and self.code.strip(): self._start(False)
            return
        if event.type == pygame.TEXTINPUT:
            if self.focus == "relay" and self._advanced_connection:
                self.relay_address = (self.relay_address + event.text)[:128]
            elif self.focus == "code":
                self.code = (self.code + ''.join(c for c in event.text.upper() if c.isascii() and c.isalnum()))[:6]
        elif event.type == pygame.KEYDOWN and event.key == pygame.K_BACKSPACE:
            if self.focus == "relay" and self._advanced_connection:
                self.relay_address = self.relay_address[:-1]
            elif self.focus == "code":
                self.code = self.code[:-1]

    def _leave_match_to_lobby(self):
        """Disconnect from the old room; a host opens a new empty room."""
        was_host = self.hosting and self.peer is not None
        settings = dict(self.settings)
        if self.game:
            self.game.release_mouse()
        if hasattr(self, "_environment_audio"):
            self._environment_audio.stop()
        if self.peer:
            self.peer.close()
        self.peer = None
        self.game = None
        self.room = None
        self.identity = None
        self.connected = False
        self.hosting = False
        self.finished = False
        self.waiting = False
        self.leave_menu = False
        self._mode_dropdown = False
        self._scroll_step = 0
        self._scroll_game = None
        self.pending_players.clear()
        self.roster = {}
        self.teams = {}
        self.bot_difficulties.clear()
        self.room_match = -1
        self.room_phase = "lobby"
        self.last_room_event = 0
        self.code = ""
        self._set_connection_focus(None)
        self.status = "Match left. Host a room or enter a room code."
        if was_host:
            self._start(True)
            if self.room is not None:
                self.room.configure(**settings)

    def _send_room(self, now):
        if not self.room or not self.peer:
            return
        for identity in list(self.room.roster):
            if identity and identity not in self.room.bots:
                self.peer.send(dict(self.room.snapshot(identity,now),target=identity))
        self.last_room_send=now

    def _host_start_match(self, now):
        if not self.room or not self.connected or not self.room.start(now):
            return False
        self._apply_room(self.room.snapshot(0,now))
        self._send_room(now)
        return True

    def _process_network(self):
        while self.peer:
            try:
                m=self.peer.inbox.get_nowait()
            except queue.Empty:
                break
            if not isinstance(m,dict):
                continue
            kind=m.get("type")
            now=time.monotonic()
            if kind=="status":
                self.status=_peer_text(m.get("text",self.status),self.status,120)
            elif kind in ("room","joined"):
                identity=m.get("identity")
                if not _room_id(identity) or (self.hosting != (identity==0)):
                    continue
                self.identity=identity
                self.code=_peer_text(m.get("code",self.peer.code),self.peer.code,6)
                if self.hosting:
                    self.connected=True
                    self.status="Share the room code with friends."
                else:
                    self.peer.send({"type":"action","action":"hello","dmh_room":DMH_ROOM_PROTOCOL})
                    self.status="Waiting for Dead Man's Hand host…"
            elif kind=="disconnected":
                self._room_disconnected(_peer_text(m.get("text","Disconnected"),"Disconnected",120))
            elif self.hosting and self.room:
                if kind=="peer_joined":
                    identity=m.get("identity")
                    if _room_id(identity) and identity!=0 and not reserved_bot_id(identity) and identity not in self.room.roster:
                        self.pending_players[identity]=_peer_text(m.get("name","Player"),"Player")
                elif kind=="peer_left":
                    identity=m.get("identity")
                    if not _room_id(identity) or reserved_bot_id(identity):
                        continue
                    self.pending_players.pop(identity,None)
                    name=self.room.roster.get(identity)
                    if self.room.leave(identity):
                        self.leave_notice=f"{name} left the game."
                        self.leave_notice_seq+=1
                        self._apply_room(self.room.snapshot(0,now))
                        self._send_room(now)
                elif kind=="action" and type(m.get("dmh_room")) is int and m["dmh_room"]==DMH_ROOM_PROTOCOL:
                    identity=m.get("sender")  # relay-stamped, never an id supplied by the guest
                    if not _room_id(identity) or identity==0 or reserved_bot_id(identity):
                        continue
                    action=m.get("action")
                    if action=="hello" and identity in self.pending_players:
                        if self.room.join(identity,self.pending_players.pop(identity)):
                            self._apply_room(self.room.snapshot(0,now))
                            self._send_room(now)
                    elif action=="pose":
                        self.room.accept_pose(identity,m.get("pose"),now,m.get("match"),m.get("generation"))
                    elif action=="shot":
                        self.room.accept_shot(identity,m.get("shot"),now,m.get("match"),m.get("generation"))
            elif not self.hosting and kind in ("lobby","waiting","state","party_state"):
                if type(m.get("dmh_room")) is not int or m["dmh_room"]!=DMH_ROOM_PROTOCOL:
                    self._room_disconnected("Room is not a compatible Dead Man's Hand room.")
                    continue
                self._apply_room(m)

    def _room_disconnected(self, text):
        if self.peer:
            self.peer.close()
        self.peer=None
        self.connected=False
        self.status=text
        self.waiting=False
        if self.game:
            self.game.release_mouse()
            if not self.game.match_over:
                self.game.match_over=True
                self.game.winner_text="CONNECTION LOST"
                self.game.winner_detail=text
                self.game.recap_outcome="disconnected"
            self.game.respawn_text=""
            self.game.result_hint="ENTER or click to return to lobby  •  ESC leave"
            self.finished=True
            self._finished_at=time.monotonic()
        else:
            self.roster={}

    def _room_events(self, events):
        if not isinstance(events,list):
            return
        for event in events[-24:]:
            if not isinstance(event,dict) or not _room_int(event.get("seq"),1,10**9) or event["seq"]<=self.last_room_event:
                continue
            weapon=event.get("weapon")
            shooter=event.get("shooter")
            if not isinstance(weapon,str) or weapon not in PVP_DAMAGE or not _room_id(shooter):
                continue
            self.last_room_event=event["seq"]
            if event.get("kind")=="shot" and shooter!=self.identity:
                record=self.game.remotes.get(shooter)
                spatial=getattr(self.sound,"spatial",None)
                if record is not None and callable(spatial):
                    pose=record["target"]
                    distance=math.sqrt((pose["x"]-self.game.player_x)**2+(pose["y"]-self.game.player_y)**2+(pose.get("z",0.)-self.game.player_z)**2)
                    spatial(f"{weapon}_shot",local_controls.shot_gain(distance))
                elif not callable(spatial):
                    self.sound(f"{weapon}_shot")
                self.game.remote_shot(shooter,weapon)
            elif event.get("kind")=="hit" and _room_id(event.get("target")):
                killed=bool(event.get("killed"))
                if shooter==self.identity:
                    self.sound("enemy_down" if killed else "enemy_hit")
                    self.game.show_hit_marker(killed)
                if event["target"]==self.identity:
                    self.sound("player_down" if killed else "player_hit")
                    self.game.damage_flash_timer=.22
                    bearing=_num(event.get("bearing"),-math.pi,math.pi)
                    if bearing is not None:
                        self.game.damage_directions.append((bearing,time.monotonic()+.85))
                        self.game.damage_directions=self.game.damage_directions[-6:]
                if killed:
                    a=_peer_text(event.get("shooter_name","Player"),"Player")
                    b=_peer_text(event.get("target_name","Player"),"Player")
                    template=feed_customization.choose(self._killfeed_templates,weapon,(self.room_match << 32) + event["seq"])
                    teams=self.teams if self.settings["mode"] in DMH_TEAMS else {}
                    parts=feed_customization.segments(template,a,b,self._weapon_name(weapon),teams.get(shooter,"neutral"),teams.get(event["target"],"neutral"),self._killfeed_settings)
                    self.game.add_custom_kill_feed(parts,self._killfeed_settings)

    def _apply_room(self, message):
        clean=_clean_room_snapshot(message,self.identity)
        if clean is None or clean["match"]<self.room_match:
            return False
        # A finished round may return to its lobby; never resurrect that round
        # on a delayed state packet once the host has returned to the lobby.
        if clean["match"]==self.room_match and self.room_phase=="lobby" and self.room_match>0 and clean["phase"]!="lobby":
            return False
        if self.game and clean["match"]==self.room_match and clean["type"]=="state" and (
                clean["arena"]!=self.game.level_index or clean["players"][self.identity]["slot"]!=self.game.side or
                clean["players"][self.identity]["generation"]<self.game.generation):
            return False
        if clean["match"]==self.room_match and self.room_phase=="finished" and clean["phase"]=="playing":
            return False
        fresh=clean["match"]!=self.room_match
        self.room_match=clean["match"]
        self.room_phase=clean["phase"]
        self.arena_index=clean["arena"]
        self.roster=clean["roster"]
        self.teams=clean["teams"]
        self.bot_difficulties=clean["bot_difficulties"]
        self.settings=clean["settings"]
        self.connected=True
        self.waiting=clean["type"]=="waiting"
        if clean["type"]!="state":
            self.leave_menu=False
            if self.game:
                self.game.release_mouse()
            self.game=None
            self.finished=False
            return True
        players=clean["players"]
        local=players[self.identity]
        if fresh or self.game is None:
            self.leave_menu=False
            if self.game:
                self.game.release_mouse()
            self.game=DMHRoomGame(self.identity,local["slot"],clean["arena"])
            self.game.radar_enabled = self.radar_enabled
            self.last_room_event=0
            self.last_sync=0.0
            self.finished=False
            if clean["phase"]=="playing":
                self.game.capture_mouse(force=True)
        self.game.apply_settings(self.settings)
        self.game.team_scores=clean["team_scores"]
        self.game.time_left=clean["time_left"]
        for key in ("round_number","round_break","round_message","hill","hill_time","hill_status"):
            setattr(self.game,key,clean[key])
        self.game.set_room_players(players)
        for medal in self.game.receive_medals(local["medals"],time.monotonic()):
            self.sound("dmh_medal_" + medal)
        self._room_events(clean["events"])
        if clean["phase"]=="finished":
            self.game.match_over=True
            team=clean["winner_team"]
            self.game.recap_outcome=dmh_recap_outcome(self.identity,local["team"],clean["winner"],team)
            if team is not None:
                self.game.winner_text=f"{team.upper()} TEAM WINS" + (" – YOU WIN" if team==local["team"] else "")
            elif clean["winner"] is None:
                self.game.winner_text="DRAW"
            else:
                self.game.winner_text="YOU WIN" if clean["winner"]==self.identity else f"{clean['winner_name'].upper()} WINS"
            self.game.winner_detail=clean["reason"]
            self.game.respawn_text=""
            self.game.result_hint=("ENTER or click to return everyone to the lobby  •  ESC leave" if self.hosting else "Waiting for host to return to lobby  •  ESC leave")
            if not self.finished:
                self.game.release_mouse()
                self.finished=True
                self._finished_at=time.monotonic()
        return True

    def _back_to_lobby(self):
        if self.game:
            self.game.release_mouse()
        if self.hosting and self.peer and self.room and self.room.return_to_lobby():
            now=time.monotonic()
            self._apply_room(self.room.snapshot(0,now))
            self._send_room(now)
        elif not self.peer:
            self.game=None
            self.finished=False
            self.room=None
            self.identity=None
            self.roster={}
            self.room_match=-1
            self.room_phase="lobby"
        # Guests stay on their result until the host returns to the lobby.

    @performance.measure_room
    def update(self, dt):
        self._process_network()
        if not self.peer:
            return
        now=time.monotonic()
        if self.hosting and self.room and self.connected:
            self.room.update(now)
            self._apply_room(self.room.snapshot(0,now))
        if self.game and self.connected and not self.finished:
            if self._scroll_step and self._scroll_game is self.game and not self.game.game_over and not self.game.round_break:
                self.game.cycle_weapon(self._scroll_step)
            self._scroll_step=0
            self._scroll_game=None
            if self.leave_menu:
                self.game.update(dt, collections.defaultdict(bool))
            else:
                self.game.maintain_mouse_capture()
                self.game.update(dt,pygame.key.get_pressed())
            self._play_sound_events()
            shots=self.game.pop_shots()
            pose=self.game.local_pose()
            if self.hosting:
                self.room.accept_pose(0,pose,now,self.room_match,self.game.generation)
                for shot in shots:
                    self.room.accept_shot(0,shot,now,self.room_match,self.game.generation)
                self._apply_room(self.room.snapshot(0,now))
            elif shots or now-self.last_sync>=SYNC_INTERVAL:
                common={"type":"action","dmh_room":DMH_ROOM_PROTOCOL,"match":self.room_match,"generation":self.game.generation}
                # Send the firing-frame pose before the shot, so the host can
                # validate its origin against the most recent accepted pose.
                self.peer.send(dict(common,action="pose",pose=pose))
                for shot in shots:
                    self.peer.send(dict(common,action="shot",shot=shot))
                self.last_sync=now
        if self.hosting and self.room and self.connected:
            interval=SYNC_INTERVAL if self.room.phase=="playing" else .25
            if now-self.last_room_send>=interval:
                self._send_room(now)

    def _toggle_leave_menu(self):
        if self.game: local_controls.finish_slider(self.game)
        self.leave_menu=not self.leave_menu
        self._scroll_step=0
        self._scroll_game=None
        if self.game:
            self.game.set_trigger_held(False)
            self.game.set_aiming(False)
            if self.leave_menu:
                self.game.release_mouse()
            elif not self.finished:
                self.game.capture_mouse(force=True)

    def _bot_lobby_click(self, mouse):
        if not (self.hosting and self.connected and self.room and self.room.phase == "lobby"):
            return False
        entries = list(self.room.roster)
        for i, row in enumerate(self.room_layout["rows"]):
            if not row.collidepoint(mouse):
                continue
            if i >= len(entries):
                # Leave capacity for human peers whose hello is in flight.
                if len(entries) + len(self.pending_players) < DMH_MAX_PLAYERS:
                    self.room.add_bot()
                return True
            who = entries[i]
            if who not in self.room.bots:
                return False
            difficulty, remove = dmh_bot_row_controls(row)
            if remove.collidepoint(mouse):
                self.room.remove_bot(who)
                return True
            if difficulty.collidepoint(mouse):
                current = self.room.bots[who].difficulty
                self.room.set_bot_difficulty(who, BOT_DIFFICULTIES[(BOT_DIFFICULTIES.index(current)+1)%len(BOT_DIFFICULTIES)])
                return True
            return False  # Existing team toggle handles the rest of the row.
        return False

    def handle_event(self,event,mouse):
        if self.game and event.type==pygame.KEYDOWN and event.key==pygame.K_ESCAPE:
            self._toggle_leave_menu()
            return
        if self.game and self.leave_menu:
            if local_controls.handle_slider(self.game,mouse,event): return
            if event.type==pygame.MOUSEBUTTONDOWN and event.button==1 and mouse is not None:
                resume,leave=leave_menu_rects()
                if resume.collidepoint(mouse): self._toggle_leave_menu()
                elif leave.collidepoint(mouse): self._leave_match_to_lobby()
            return
        if self.game and self.finished:
            # Reviewing results must never accidentally return everyone to the lobby.
            if event.type==pygame.KEYDOWN and event.key==pygame.K_ESCAPE:
                self.close()
            elif event.type==pygame.KEYDOWN and event.key==pygame.K_TAB:
                self.game.recap_tab="scoreboard" if self.game.recap_tab=="recap" else "recap"
            elif event.type==pygame.MOUSEBUTTONDOWN and event.button==1:
                if time.monotonic()-self._finished_at < RESULT_CLICK_DELAY:
                    return
                layout=dmh_recap_layout()
                for tab in ("recap","scoreboard"):
                    if layout[tab].collidepoint(mouse):
                        self.game.recap_tab=tab
                        return
                if layout["lobby"].collidepoint(mouse) and (self.hosting or not self.peer):
                    self._back_to_lobby()
                elif layout["quit"].collidepoint(mouse):
                    self._leave_match_to_lobby()
            return
        if (self.game and not self.finished and self.connected and event.type==pygame.KEYDOWN
                and event.key==pygame.K_m and not getattr(event,"repeat",False)):
            self.radar_enabled = not self.radar_enabled
            self.game.radar_enabled = self.radar_enabled
            return
        # Consume legacy scroll events at the room boundary even if the previous
        # patch removed their handlers in the inherited mode. Queue modern events
        # once per update, with a short duplicate-delivery guard across updates.
        if self.game and not self.finished and self.connected:
            if event.type==pygame.MOUSEBUTTONDOWN and event.button in (4,5):
                return
            if event.type==pygame.MOUSEWHEEL:
                now=time.monotonic()
                if event.y and not self.game.game_over and not self.game.round_break:
                    if self._scroll_game is not self.game and now-self._last_scroll>=.045:
                        self._scroll_step=dmh_scroll_step(0,event.y)
                        self._scroll_game=self.game
                        self._last_scroll=now
                return
        if self.game and not self.finished and self.game.spectator_active():
            if event.type==pygame.KEYDOWN and event.key in (pygame.K_q,pygame.K_e):
                self.game.cycle_spectator(-1 if event.key==pygame.K_q else 1)
                return
        if not self.peer or self.game:
            self._mode_dropdown=False
            if not self.peer and not self.game:
                self._connection_event(event,mouse)
                return
            super().handle_event(event,mouse)
            return
        if event.type==pygame.KEYDOWN and event.key==pygame.K_ESCAPE:
            if self._mode_dropdown:
                self._mode_dropdown=False
                return
            self.close()
            return
        if event.type==pygame.MOUSEBUTTONDOWN and event.button==1:
            if self.back_rect.collidepoint(mouse):
                self.close()
            elif self.hosting and self.room and self.room.phase=="lobby" and self.connected:
                if self._mode_dropdown:
                    self._mode_dropdown=False
                    for choice,rect in dmh_mode_rows(self.setting_buttons["mode"]):
                        if rect.collidepoint(mouse):
                            self.room.configure(mode=choice)
                            now=time.monotonic()
                            self._apply_room(self.room.snapshot(0,now))
                            self._send_room(now)
                            break
                    return
                if self._bot_lobby_click(mouse):
                    now=time.monotonic()
                    self._apply_room(self.room.snapshot(0,now))
                    self._send_room(now)
                    return
                if pygame.Rect(1238, 168, 72, 34).collidepoint(mouse):
                    self._settings_page = 1 - self._settings_page
                    return
                if self._settings_page == 0 and self.setting_buttons["mode"].collidepoint(mouse):
                    self._mode_dropdown=True
                    return
                if self.room_layout["prev"].collidepoint(mouse) or self.room_layout["next"].collidepoint(mouse):
                    step=-1 if self.room_layout["prev"].collidepoint(mouse) else 1
                    self.room.select_arena((self.room.arena+step)%len(LEVELS))
                    now=time.monotonic()
                    self._apply_room(self.room.snapshot(0,now))
                    self._send_room(now)
                elif self.start_rect.collidepoint(mouse):
                    self._host_start_match(time.monotonic())
                else:
                    options={"mode":DMH_MODES,"duration":DMH_DURATIONS[self.room.settings["mode"]],"kills":DMH_KILLS[self.room.settings["mode"]],"weapon":DMH_FILTERS,"friendly_fire":DMH_FRIENDLY_FIRE,"sprint":(False,True),"shields":(False,True,200),"weather":WEATHER_MODES,**DMH_CUSTOM_OPTIONS}
                    for key,rect in self._visible_setting_buttons().items():
                        if rect.collidepoint(mouse):
                            if key=="friendly_fire" and self.room.settings["mode"] not in DMH_TEAMS:
                                break
                            choices=options[key]
                            self.room.configure(**{key:choices[(choices.index(self.room.settings[key])+1)%len(choices)]})
                            break
                    else:
                        if self.room.settings["mode"] in DMH_TEAMS:
                            for i,who in enumerate(self.room.roster):
                                if self.room_layout["rows"][i].collidepoint(mouse):
                                    self.room.assign_team(who,"blue" if self.room.teams[who]=="red" else "red")
                                    break
                    now=time.monotonic()
                    self._apply_room(self.room.snapshot(0,now))
                    self._send_room(now)

    def _visible_setting_buttons(self):
        if self._settings_page == 0:
            return self.setting_buttons
        return {key:pygame.Rect(930, 211+i*62, 382, 58)
                for i,key in enumerate(DMH_CUSTOM_OPTIONS)}

    def _draw_results(self,canvas,mouse):
        game=self.game
        mode=game.settings["mode"]
        layout=dmh_recap_layout()
        canvas.fill((17,23,27))
        dmh_ui_blit(canvas,game._room_ui_art,"recap_bg.png",canvas.get_rect())
        dmh_panel(canvas,pygame.Rect(36,20,1294,122),(19,24,25),DMH_EDGE)
        outcome=game.recap_outcome
        color=(120,207,147) if outcome=="victory" else (237,113,104) if outcome=="defeat" else DMH_GOLD
        dmh_text(canvas,self.small,DMH_MODE_LABELS[mode].upper()+"  /  "+game.level["name"],(52,28,470,30),DMH_MUTED)
        dmh_text(canvas,self.font,game.winner_text,(52,62,470,40),DMH_IVORY)
        dmh_text(canvas,self.small,game.winner_detail,(52,103,470,28),DMH_MUTED)
        if outcome=="disconnected" or not dmh_ui_blit(canvas,game._room_ui_art,outcome+".png",(539,28,288,104)):
            dmh_text(canvas,self.title,"CONNECTION LOST" if outcome=="disconnected" else outcome.upper(),(529,28,308,104),color,"center")
        if mode in DMH_TEAMS:
            dmh_text(canvas,self.font,f"RED {game.team_scores['red']}  –  {game.team_scores['blue']} BLUE",(844,58,466,52),DMH_GOLD,"center")
        else:
            dmh_text(canvas,self.small,"FINAL MATCH RESULTS",(844,58,466,52),DMH_GOLD,"center")
        for tab,label in (("recap","PERSONAL RECAP"),("scoreboard","MATCH SCOREBOARD")):
            rect=layout[tab]
            dmh_panel(canvas,rect,(93,68,39) if game.recap_tab==tab else (30,38,39),DMH_GOLD if game.recap_tab==tab else DMH_EDGE)
            dmh_text(canvas,self.font,label,rect.inflate(-16,-6),DMH_IVORY,"center")
        if game.recap_tab=="recap":
            self._draw_personal_recap(canvas)
        else:
            self._draw_final_scoreboard(canvas)
        ready=bool(self.hosting or not self.peer)
        self._room_button(canvas,layout["lobby"],"RETURN TO LOBBY" if ready else "WAITING FOR HOST",mouse,ready)
        self._room_button(canvas,layout["quit"],"LEAVE ROOM",mouse)
        dmh_text(canvas,self.small,"TAB: Switch view",(536,694,450,54),DMH_MUTED,"center")

    def _draw_personal_recap(self,canvas):
        game=self.game
        local=next((row for row in game.scoreboard if row["id"]==game.identity),None)
        dmh_panel(canvas,pygame.Rect(36,214,644,462),(22,27,28),DMH_EDGE)
        dmh_panel(canvas,pygame.Rect(696,214,634,462),(22,27,28),DMH_EDGE)
        dmh_text(canvas,self.font,"PERSONAL STATISTICS",(52,225,612,42),DMH_GOLD)
        dmh_text(canvas,self.font,"MEDALS EARNED",(712,225,602,42),DMH_GOLD)
        if local:
            for i,(label,value) in enumerate(dmh_recap_stats(local,game.settings["mode"])):
                x=52+(i%2)*306; y=278+(i//2)*76
                dmh_panel(canvas,pygame.Rect(x,y,296,66),(31,38,39),DMH_EDGE)
                dmh_text(canvas,self.small,label,(x+10,y+4,276,24),DMH_MUTED)
                dmh_text(canvas,self.font,value,(x+10,y+27,276,34),DMH_IVORY)
        else:
            dmh_text(canvas,self.font,"No match statistics available",(52,285,612,48),DMH_MUTED,"center")
        counts=local["medals"] if local else game.medal_counts
        for i,(key,label) in enumerate(DMH_MEDALS.items()):
            x=712+(i%4)*151; y=278+(i//4)*174
            rect=pygame.Rect(x,y,142,162)
            count=counts.get(key,0)
            dmh_panel(canvas,rect,(39,38,29) if count else (30,34,34),DMH_GOLD if count else DMH_EDGE)
            art=dmh_ui_art(game._room_ui_art,"medals/"+key+".png",(86,86))
            if art is not None:
                if not count:
                    art=art.copy(); art.set_alpha(80)
                canvas.blit(art,(x+28,y+9))
            else:
                dmh_text(canvas,self.title,"★",(x+28,y+9,86,86),DMH_GOLD if count else DMH_MUTED,"center")
            dmh_text(canvas,self.small,label,(x+4,y+98,134,26),DMH_IVORY if count else DMH_MUTED,"center")
            dmh_text(canvas,self.font,"×"+str(count),(x+4,y+124,134,34),DMH_GOLD if count else DMH_MUTED,"center")

    def _draw_final_scoreboard(self,canvas):
        game=self.game; mode=game.settings["mode"]
        panel=pygame.Rect(36,214,1294,462)
        dmh_panel(canvas,panel,(22,27,28),DMH_EDGE)
        columns=((54,48,"#"),(110,402,"PLAYER"),(520,110,"TEAM"),(638,94,"KILLS"),(740,94,"DEATHS"),(842,102,"ASSISTS"),(952,132,"SCORE"),(1092,218,"HILL TIME" if mode in DMH_HILL else "ACCURACY"))
        for x,w,label in columns:
            dmh_text(canvas,self.small,label,(x,224,w,32),DMH_MUTED,"left" if label=="PLAYER" else "center")
        rows=game.scoreboard[:6]
        if mode in DMH_TEAMS:
            rows=sorted(rows,key=lambda row: (0 if row["team"]=="red" else 1))
        rank={row["id"]:i+1 for i,row in enumerate(game.scoreboard)}
        for i,row in enumerate(rows):
            y=266+i*63
            local=row["id"]==game.identity; stats=row["stats"]
            color=DMH_TEAM_COLORS[row["team"]] if row["team"]!="none" else DMH_IVORY
            dmh_panel(canvas,pygame.Rect(48,y,1270,55),(51,46,34) if local else (32,39,40),DMH_GOLD if local else DMH_EDGE)
            seconds=stats["hill_ms"]//1000
            accuracy=round(100*stats["shots_hit"]/stats["shots_fired"]) if stats["shots_fired"] else 0
            values=(rank[row["id"]],row["name"]+(" (YOU)" if local else ""),row["team"].upper() if row["team"]!="none" else "—",stats["kills"],row["deaths"],stats["assists"],stats["objective_score"] if mode in DMH_ONE or mode in DMH_HILL else row["score"],f"{seconds//60}:{seconds%60:02d}" if mode in DMH_HILL else f"{accuracy}%")
            for j,((x,w,_),value) in enumerate(zip(columns,values)):
                dmh_text(canvas,self.font,value,(x,y+5,w,45),color if j in (1,2) else DMH_IVORY,"left" if j==1 else "center")

    def _room_button(self, canvas, rect, text, mouse, enabled=True):
        color=(104,65,39) if enabled and rect.collidepoint(mouse) else (82,50,32) if enabled else (45,48,48)
        pygame.draw.rect(canvas,color,rect,border_radius=7)
        pygame.draw.rect(canvas,(184,139,82) if enabled else (90,95,95),rect,2,border_radius=7)
        dmh_text(canvas,ui_text.get_font(None,34),text,rect.inflate(-12,-6),(248,235,205) if enabled else (152,155,155),"center")

    def draw(self,canvas,mouse):
        mouse=mouse if mouse is not None else (-100,-100)
        if self.game:
            if self.finished:
                self._draw_results(canvas,mouse)
            else:
                self.game.draw(canvas)
            if self.leave_menu:
                overlay=pygame.Surface(canvas.get_size(),pygame.SRCALPHA)
                overlay.fill((0,0,0,155)); canvas.blit(overlay,(0,0))
                dmh_panel(canvas,pygame.Rect(383,245,600,330),(20,26,27),DMH_GOLD)
                dmh_text(canvas,self.title,"MATCH MENU",(403,259,560,62),DMH_GOLD,"center")
                dmh_text(canvas,self.small,"The multiplayer match continues.",(403,332,560,40),DMH_IVORY,"center")
                resume,leave=leave_menu_rects()
                self._room_button(canvas,resume,"RESUME",mouse)
                self._room_button(canvas,leave,"LEAVE MATCH",mouse)
                local_controls.draw_slider(canvas,self.small,getattr(self.game,"mouse_sensitivity",local_controls.DEFAULT))
            return
        if not self.peer:
            canvas.fill((17,23,27))
            dmh_ui_blit(canvas,self._room_ui_art,"mp_connect_bg.png",canvas.get_rect())
            dmh_panel(canvas,pygame.Rect(300,98,766,552),(20,26,27),DMH_EDGE)
            dmh_text(canvas,self.title,"DEAD MAN'S HAND",(320,112,726,66),DMH_GOLD,"center")
            dmh_text(canvas,self.font,"MULTIPLAYER  /  2–6 PLAYERS",(320,185,726,48),DMH_IVORY,"center")
            dmh_text(canvas,self.small,"Choose your arena after creating a room.",(320,240,726,44),DMH_MUTED,"center")
            self._room_button(canvas,self._advanced_rect,
                              "HIDE ADVANCED" if self._advanced_connection else "ADVANCED CONNECTION",mouse)
            dmh_text(canvas,self.small,"ROOM CODE",(483,388,400,30),DMH_GOLD)
            fields=[(self.code_rect,self.code,"code","Enter room code")]
            if self._advanced_connection:
                fields.append((self.relay_rect,self.relay_address,"relay","Relay address (default server)"))
            for rect,value,field,placeholder in fields:
                active=self.focus==field
                dmh_panel(canvas,rect,(42,53,49) if active else (31,42,40),DMH_GOLD if active else DMH_EDGE)
                if active:
                    pygame.draw.rect(canvas,DMH_GOLD,rect,3,border_radius=9)
                shown=value
                if active and int(time.monotonic()*2)%2==0:
                    shown += "|"
                dmh_text(canvas,self.font,shown if active or value else placeholder,
                         rect.inflate(-24,-8),DMH_IVORY if active or value else DMH_MUTED)
            self._room_button(canvas,self.host_rect,"HOST ROOM",mouse)
            self._room_button(canvas,self.join_rect,"JOIN ROOM",mouse,bool(self.code.strip()))
            self._room_button(canvas,self.back_rect,"Back",mouse)
            dmh_text(canvas,self.small,self.status,(320,586,726,48),DMH_GOLD,"center")
            return
        canvas.fill((17,23,27))
        layout=self.room_layout
        small=ui_text.get_font(None,32); font=ui_text.get_font(None,36)
        heading=ui_text.get_font(None,52)
        label_font=ui_text.get_font(None,27)
        pygame.draw.line(canvas,DMH_EDGE,(36,134),(1330,134),2)
        self._room_button(canvas,self.back_rect,"Leave",mouse)
        dmh_text(canvas,heading,"DEAD MAN'S HAND",(226,18,680,52),DMH_GOLD)
        dmh_text(canvas,label_font,"MULTIPLAYER  /  MATCH LOBBY",(230,74,660,28),DMH_MUTED)
        dmh_panel(canvas,pygame.Rect(1020,18,310,98),(34,36,33),DMH_GOLD)
        dmh_text(canvas,label_font,"ROOM CODE",(1034,24,282,25),DMH_MUTED,"center")
        dmh_text(canvas,heading,self.peer.code or self.code or "…",(1034,52,282,54),DMH_GOLD,"center")
        can_select=bool(self.hosting and self.room and self.room.phase=="lobby" and self.connected)
        for key in ("players","arena","settings"):
            dmh_panel(canvas,layout[key])
        dmh_text(canvas,font,f"PLAYERS  /  {len(self.roster)}/6",(52,164,356,42),DMH_GOLD)
        entries=list(self.roster.items())
        mode=self.settings["mode"]
        for i,row in enumerate(layout["rows"]):
            occupied=i<len(entries)
            who,name=entries[i] if occupied else (None,"Open seat")
            local=occupied and who==self.identity
            team=self.teams.get(who,"none") if occupied and mode in DMH_TEAMS else "none"
            color=DMH_TEAM_COLORS[team] if team in DMH_TEAM_COLORS and team!="none" else DMH_GOLD if local else DMH_IVORY
            dmh_panel(canvas,row,(49,44,34) if local else (38,45,45) if occupied else (24,29,30),DMH_GOLD if local else DMH_EDGE)
            pygame.draw.rect(canvas,color if occupied else DMH_EDGE,(row.x+4,row.y+8,4,row.h-16),border_radius=2)
            dmh_text(canvas,font,str(i+1).zfill(2),(row.x+14,row.y+5,36,44),DMH_MUTED,"center")
            is_bot = occupied and who in self.bot_difficulties
            controls = can_select and is_bot
            dmh_text(canvas,small,name if occupied or not can_select else "+ Add bot",
                     (row.x+58,row.y+1,row.w-70-(124 if controls else 0),30),color if occupied else DMH_MUTED)
            tags=[]
            if occupied and who==0: tags.append("HOST")
            if local: tags.append("YOU")
            if team!="none": tags.append(team.upper()+" TEAM")
            if is_bot: tags.append("BOT" if controls else "BOT / "+self.bot_difficulties[who].upper())
            if not occupied: tags.append("CLICK TO ADD" if can_select else "WAITING FOR PLAYER")
            dmh_text(canvas,label_font,"  /  ".join(tags),(row.x+58,row.y+29,row.w-70-(124 if controls else 0),24),DMH_MUTED)
            if controls:
                difficulty, remove = dmh_bot_row_controls(row)
                for rect, label in ((difficulty,self.bot_difficulties[who].title()),(remove,"X")):
                    dmh_panel(canvas,rect,(66,54,36) if rect.collidepoint(mouse) else (30,38,39),DMH_EDGE)
                    dmh_text(canvas,label_font,label,rect.inflate(-6,-4),DMH_IVORY,"center")
        dmh_text(canvas,label_font,"Click row to switch teams; open seat adds bot" if can_select and mode in DMH_TEAMS else "Click open seat to add bot" if can_select else "Invite friends using the room code",(52,595,356,43),DMH_MUTED,"center")
        level=LEVELS[self.arena_index]
        dmh_text(canvas,font,"ARENA",(460,164,416,42),DMH_GOLD)
        draw_arena_preview(canvas,layout["preview"],level,ROOM_SPAWNS[self.arena_index])
        self._room_button(canvas,layout["prev"],"<",mouse,can_select)
        self._room_button(canvas,layout["next"],">",mouse,can_select)
        dmh_text(canvas,font,level["name"],(518,526,300,44),DMH_IVORY,"center")
        width,height=map_size(level)
        dmh_text(canvas,label_font,f"MAP {self.arena_index+1:02d} / {len(LEVELS):02d}   |   {width} x {height} TILES",(460,588,416,30),DMH_MUTED,"center")
        dmh_text(canvas,font,"MATCH SETTINGS",(930,164,292,42),DMH_GOLD)
        tab=pygame.Rect(1238,168,72,34)
        dmh_panel(canvas,tab,(57,48,34) if can_select and tab.collidepoint(mouse) else (34,41,41),DMH_GOLD if self._settings_page else DMH_EDGE)
        dmh_text(canvas,label_font,"2 / 2" if self._settings_page else "1 / 2",tab,DMH_IVORY,"center")
        labels={"mode":("GAME MODE",DMH_MODE_LABELS[mode]),"duration":("ROUND TIME" if mode in DMH_ONE else "TIME LIMIT",match_time_label(self.settings["duration"])),"kills":(dmh_objective_label(mode).upper()+" TARGET",str(self.settings["kills"])),"weapon":("WEAPON FILTER",match_weapon_label(self.settings["weapon"])),"friendly_fire":("FRIENDLY FIRE",{0:"Off",50:"50%",100:"On"}[self.settings["friendly_fire"]] if mode in DMH_TEAMS else "Not applicable"),"sprint":("SPRINT (SHIFT)","On" if self.settings["sprint"] else "Off"),"shields":("SHIELDS",f"{shield_capacity(self.settings['shields'])} HP" if self.settings["shields"] else "Off"),"weather":("WEATHER",self.settings["weather"].title())}
        labels.update({key:(key.replace("_"," ").upper(),f"{self.settings[key]}%")
                       for key in DMH_CUSTOM_OPTIONS})
        for key,rect in self._visible_setting_buttons().items():
            enabled=can_select and (key!="friendly_fire" or mode in DMH_TEAMS)
            hovered=enabled and rect.collidepoint(mouse)
            dmh_panel(canvas,rect,(57,48,34) if hovered else (34,41,41),DMH_GOLD if hovered else DMH_EDGE)
            caption,value=labels[key]
            dmh_text(canvas,label_font,caption,(rect.x+12,rect.y,rect.w-24,21),DMH_MUTED)
            has_icon=key=="mode" and dmh_ui_blit(canvas,self._room_ui_art,"modes/"+mode+".png",(rect.x+12,rect.y+21,25,25))
            offset=50 if has_icon else 12
            dmh_text(canvas,small,value,(rect.x+offset,rect.y+20,rect.w-offset-42,29),DMH_IVORY)
            if enabled: dmh_text(canvas,font,"v" if key=="mode" else ">",(rect.right-38,rect.y+20,26,28),DMH_GOLD,"center")
        ready=can_select and len(self.room.roster)>=2
        if self.hosting:
            self._room_button(canvas,self.start_rect,"START MATCH",mouse,ready)
            status="Ready to start  |  Click settings to cycle" if ready else "Waiting for at least two players" if self.connected else self.status
        else:
            status="Match in progress. You'll join the next match." if self.waiting else "Waiting for host to start the match…" if self.connected else self.status
        dmh_text(canvas,small,status,(36,680,940,58),DMH_GOLD)
        if self._mode_dropdown and can_select and self._settings_page == 0:
            for choice,rect in dmh_mode_rows(self.setting_buttons["mode"]):
                selected=choice==mode
                dmh_panel(canvas,rect,(66,54,36) if selected or rect.collidepoint(mouse) else (23,29,30),DMH_GOLD if selected else DMH_EDGE)
                has_icon=dmh_ui_blit(canvas,self._room_ui_art,"modes/"+choice+".png",(rect.x+9,rect.y+6,40,40))
                offset=58 if has_icon else 12
                dmh_text(canvas,font,DMH_MODE_LABELS[choice],(rect.x+offset,rect.y+4,rect.w-offset-12,44),DMH_GOLD if selected else DMH_IVORY)
