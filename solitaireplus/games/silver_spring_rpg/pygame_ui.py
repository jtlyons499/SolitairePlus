from solitaireplus.ui.artwork import scale_artwork
import sys
import time

import pygame, re
from . import theme, map_view, preferences
from typing import Optional, List, Tuple, Dict, Union

import sys

from pygame import QUIT



def _dbg(msg):
    try: sys.__stdout__.write(str(msg) + "\n")
    except Exception: pass

DEBUG_SPRITES = True  # set to False to silence


_ANSI_RE = re.compile(r'\x1B\[[0-?]*[ -/]*[@-~]')

def _clean_text(s: str) -> List[str]:
    s = _ANSI_RE.sub("", s).replace("\r", "")
    return s.splitlines() or [""]

from . import hud

class PygameUI:
    def __init__(self, screen, font_size: int = 22, max_lines: int = 400, sidebar_w: int = 360):
        self.screen = screen
        self.lines = []  # may contain str or (str, (r,g,b))
        self.input_buf = ""
        self.max_lines = max_lines
        self._last_prompt = "> "

        self.scroll = 0  # how many lines up we’re viewing (0 = latest)
        self._scroll_step = 2
        self.wrap_cache = None  # (source snapshot, wrapped rows)
        self._dialogue_active = False
        self.dialogue_speed = "normal"
        self._hud_state = None
        self._hud_enemy = None
        self._hud_enemy_start = 1
        self._hud_effects = None
        self._hud_data = None

        pygame.font.init()
        self.font = self._load_mono_font(font_size)
        self.line_h = self.font.get_height() + 2
        self.char_w = max(8, self.font.size("M")[0])

        # Layout
        self.W, self.H = self.screen.get_size()
        self.sidebar_w = sidebar_w

        # left pane (art), center feed+buttons, right pane (map)
        self.left_rect = pygame.Rect(0, 0, self.sidebar_w, self.H)
        self.right_rect = pygame.Rect(self.W - self.sidebar_w, 0, self.sidebar_w, self.H)

        self.location_art = None
        self.location_art_rect = None  # <— new

        self.left_portrait = None  # <— new
        self.left_portrait_rect = None  # <— new

        self.left_portrait_box = None  # full box rect under the location art

        # Center column (feed + options)
        btn_h = 240
        center_x = self.left_rect.right
        center_w = self.W - (self.sidebar_w * 2)
        self.feed_rect = pygame.Rect(center_x, 0, center_w, self.H - btn_h)
        self.btn_rect = pygame.Rect(center_x, self.H - btn_h, center_w, btn_h)

        self.location_art = None

        # RIGHT: full-height map
        sidebar_x = self.W - self.sidebar_w + 10
        self.map_rect = pygame.Rect(sidebar_x, 10, self.sidebar_w - 20, self.H - 20)

        # Minimap (optional)
        self.minimap = None           # pygame.Surface
        self.minimap_scaled = None    # scaled to map_rect
        self.loc_positions = {}       # {"CPL": (x,y)}
        self.current_loc = None
        self.marker_offset = (0, 0)   # (dx, dy) applied after scaling
        self.map_choices = {}
        self.map_names = {}
        self.map_liberated = set()

        # Optional SFX
        self.click_snd = None

        self._in_menu = False

        # Customizable idle-hint (what shows in the button panel when not in a menu)
        self._default_idle_hint = "Typing mode — press Enter to submit"
        self._idle_hint = self._default_idle_hint

        # Context icon (NPC/enemy/class) in the options panel
        self.context_icon = None

        # --- Pool overlay state ---
        self.pool_overlay = {
            "enabled": False,
            "table": None,  # pygame.Surface
            "balls": {},  # {id:int -> pygame.Surface}
            "alive": set(),  # ids still on table
        }

        self.pool_pos_override = {}  # {ball_id: (x_norm, y_norm)} 0..1 coords in table image

        # Normalized ball positions inside the TABLE IMAGE (0..1)
        # tweak these later if you want them elsewhere
        self.pool_ball_pos_norm = {
            1: (0.50, 0.78),
            2: (0.47, 0.83), 3: (0.53, 0.83),
            4: (0.44, 0.88), 5: (0.50, 0.88), 6: (0.56, 0.88),
            7: (0.41, 0.93), 8: (0.47, 0.93), 9: (0.53, 0.93), 10: (0.59, 0.93),
            11: (0.38, 0.98), 12: (0.44, 0.98), 13: (0.50, 0.98), 14: (0.56, 0.98), 15: (0.62, 0.98),
        }

        # Custom cursor
        self.cursor_img = None
        self.cursor_hotspot = (0, 0)
        self._show_custom_cursor = False

        # Custom surface scaling
        self._cursor_base = None  # unscaled Surface
        self._cursor_scaled = None  # scaled Surface
        self._cursor_last_scale = 1.0
        self._cursor_hotspot_scaled = (0, 0)

        # --- Combat HUD state (exists from frame 1) ---
        self.combat = {
            "active": False,
            "enemy": None,  # pygame.Surface
            "party": [],  # list of pygame.Surface
            "status_lines": [],  # list of str
            "hit_fx": [],  # list of [x, y, ttl, kind]
        }

    def set_combat_mode(self, active: bool):
        """Turn combat UI on/off and reset transient layers."""
        # ensure dict exists
        if not hasattr(self, "combat") or not isinstance(getattr(self, "combat"), dict):
            self.combat = {}
        self.combat.setdefault("status_lines", [])
        self.combat.setdefault("hit_fx", [])
        self.combat.setdefault("float_labels", [])
        self.combat["active"] = bool(active)
        self._dirty = True
        if not active:
            # when leaving combat, drop enemy sprite + ephemera so location art shows again
            self.combat["enemy"] = None
            self.combat["float_labels"].clear()
            self.combat["hit_fx"].clear()

    def set_enemy_sprite(self, surf_or_path):
        """Provide an enemy surface (or path to one) for the left pane top slot."""
        import pygame
        img = None
        if isinstance(surf_or_path, str):
            try:
                img = pygame.image.load(surf_or_path).convert_alpha()
            except Exception:
                img = None
        else:
            img = surf_or_path
        if not hasattr(self, "combat") or not isinstance(getattr(self, "combat"), dict):
            self.combat = {}
        self.combat["enemy"] = img

    def set_player_bars(self, hp_now, hp_max, sp_now=None, sp_max=None, sp_label=""):
        self._bars = {
            "hp": int(hp_now),
            "hp_max": max(1, int(hp_max)),
            "sp": None if sp_now is None else int(sp_now),
            "sp_max": None if sp_max is None else max(1, int(sp_max)),
            "label": sp_label or ""
        }
        self._dirty = True
        _dbg(f"[HUD] set_player_bars -> {self._bars}")

    def clear_player_bars(self):
        self._bars = None
        self._dirty = True

    # ---- Cursor API ----
    def set_custom_cursor(self, img_path: str, hotspot=(0, 0), size=None):
        """
        Load a PNG cursor and draw it each frame, auto-scaled for SCALED/HiDPI.
        `size` is the *base* logical size (before DPI scaling); if None, uses image size.
        """
        try:
            base = pygame.image.load(img_path).convert_alpha()
            if size:
                base = pygame.transform.smoothscale(base, size)
            self._cursor_base = base
            self.cursor_hotspot = hotspot
            self._show_custom_cursor = True
            pygame.mouse.set_visible(False)
            self._refresh_cursor_scale(force=True)
        except Exception:
            # Fall back to system cursor
            self._cursor_base = None
            self._cursor_scaled = None
            self._show_custom_cursor = False
            pygame.mouse.set_visible(True)

    def clear_custom_cursor(self):
        self._cursor_base = None
        self._cursor_scaled = None
        self._show_custom_cursor = False
        pygame.mouse.set_visible(True)

    def _ui_scale(self) -> float:
        """Cursor is drawn in logical coordinates; SDL scales the entire frame."""
        return 1.0

    def _refresh_cursor_scale(self, force: bool = False):
        """Rebuild the scaled cursor surface if the UI scale changed."""
        if not self._cursor_base:
            self._cursor_scaled = None
            return
        scale = self._ui_scale()
        if force or abs(scale - self._cursor_last_scale) > 0.01:
            bw, bh = self._cursor_base.get_size()
            sw, sh = max(1, int(bw * scale)), max(1, int(bh * scale))
            self._cursor_scaled = pygame.transform.smoothscale(self._cursor_base, (sw, sh))
            # scale hotspot as well
            hx, hy = self.cursor_hotspot
            self._cursor_hotspot_scaled = (int(hx * scale), int(hy * scale))
            self._cursor_last_scale = scale

    def set_context_icon(self, img_or_path):
        """
        Set/clear the small badge icon used in menus and the top-right corner
        of the left portrait box. Accepts either a file path (str) or a
        pygame.Surface. Pass None/"" to clear.
        """
        import pygame

        if not img_or_path:
            self.context_icon = None
            return

        try:
            if isinstance(img_or_path, str):
                surf = pygame.image.load(img_or_path).convert_alpha()
            else:
                # assume it's a Surface already
                surf = img_or_path.convert_alpha()
            self.context_icon = surf
        except Exception:
            # Fail silently so a missing icon never crashes the UI
            self.context_icon = None

    def set_combat_mode(self, active: bool):
        self.combat["active"] = bool(active)
        if not active:
            self.combat.update({"enemy": None, "party": [], "status_lines": [], "hit_fx": [], "float_labels": []})
            self._hud_enemy = None
            self._hud_effects = None
            self._bars = None

    def set_combat_sprites(self, enemy_img_path: Optional[str], party_img_paths: Optional[list]):
        import pygame
        self.combat["enemy"] = None
        self.combat["party"] = []

        # Enemy ...
        if enemy_img_path:
            try:
                if DEBUG_SPRITES: _dbg(f"[combat sprites] enemy base: {enemy_img_path}")
                self.combat["enemy"] = self._load_image_any(enemy_img_path)
            except Exception as e:
                if DEBUG_SPRITES: _dbg(f"[combat sprites] enemy load failed: {e}")
                self.combat["enemy"] = None

        # Party (followers / you)
        if party_img_paths:
            for i, p in enumerate(party_img_paths):
                try:
                    if DEBUG_SPRITES: _dbg(f"[combat sprites] party[{i}] base: {p}")
                    img = self._load_image_any(p)
                except Exception as e:
                    if DEBUG_SPRITES: _dbg(f"[combat sprites] party[{i}] failed, placeholder: {e}")
                    img = self._placeholder_party()  # or keep your previous placeholder logic
                self.combat["party"].append(img)

        self._dirty = True

    from typing import List
    def update_combat_status(self, *lines):
        # Your main.py sometimes calls update_combat_status(lines_list)
        # so flatten that case.
        if len(lines) == 1 and isinstance(lines[0], (list, tuple)):
            lines = tuple(lines[0])

        if not hasattr(self, "combat") or not isinstance(getattr(self, "combat"), dict):
            self.combat = {}
        self.combat.setdefault("status_lines", [])

        cleaned = [str(l) for l in lines if l is not None]
        self.combat["status_lines"] = cleaned[:6]  # top 6 lines

        # keep backward compat with anything else that reads _hud_status
        self._hud_status = self.combat["status_lines"]
        self._dirty = True

    def trigger_hit_fx(self, kind="magic", target="enemy", size=5, shape="circle", count=10, ttl=14):
        """
        Spawn transient hit particles.
        kind:  "magic" | "physical"  -> color choice
        target:"enemy" | "ally"      -> which pane to spawn in
        size:  pixel radius (circle) or half-side (square)
        shape: "circle" | "square"
        count: number of particles to spawn
        ttl:   frames to live
        """
        import random
        box = self.location_art_rect if target == "enemy" else self.left_portrait_box
        if not box:
            return
        for _ in range(max(1, int(count))):
            x = random.randint(box.left + 10, box.right - 10)
            y = random.randint(box.top + 10, box.bottom - 10)
            # New format: [x, y, ttl, kind, size, shape]
            self.combat["hit_fx"].append([x, y, int(ttl), kind, int(size), shape])

    # --- Image loader that accepts png/jpeg/jpg (tries as-is, then tries extensions) ---
    def _load_image_any(self, path_or_base):
        import os, pygame, glob
        # 1) Try exact
        try:
            if DEBUG_SPRITES: _dbg(f"[enemy img] try exact: {path_or_base}")
            return pygame.image.load(path_or_base).convert_alpha()
        except Exception:
            if DEBUG_SPRITES: _dbg(f"[enemy img] exact failed: {path_or_base}")
            pass
        # 1) Try exact path as given
        try:
            return pygame.image.load(path_or_base).convert_alpha()
        except Exception:
            pass

        base, ext = os.path.splitext(path_or_base)

        # 2) Candidate list: with/without extension, and lowercase variants
        #    (so "Enemies/Goblin" will match enemies/goblin.png on case-sensitive FS)
        exts = (".png", ".jpg", ".jpeg")
        candidates = []

        if ext:
            # If caller provided an extension that failed, try alternates with same base
            candidates.extend([base + e for e in exts])
        else:
            candidates.extend([path_or_base + e for e in exts])

        # also try lowercase variants of each candidate
        lc = []
        for c in list(candidates):
            lc.append(os.path.join(os.path.dirname(c), os.path.basename(c).lower()))
        candidates.extend(lc)

        # Finally, if a directory or wildcard-like base was passed, try a loose glob
        # (useful if assets might have suffixes like "_v2")
        dirn, basen = os.path.dirname(base), os.path.basename(base)
        if os.path.isdir(dirn):
            for e in exts:
                pattern = os.path.join(dirn, f"{basen}*{e}")
                for g in sorted(glob.glob(pattern)):
                    candidates.append(g)

        for c in candidates:
            try:
                if DEBUG_SPRITES: _dbg(f"[enemy img] try candidate: {c}")
                return pygame.image.load(c).convert_alpha()
            except Exception:
                if DEBUG_SPRITES: _dbg(f"[enemy img] candidate failed: {c}")
                continue
        if DEBUG_SPRITES: _dbg(f"[enemy img] NOT FOUND for base: {path_or_base}")
        raise FileNotFoundError(path_or_base)

        raise FileNotFoundError(path_or_base)

    # ---- Colored feed lines ----
    def show_pool(self, table_path: str, ball_ids_alive, balls_dir: Optional[str] = None, target: str = "top"):
        """Enable the pool overlay and load table + requested balls.
           target: "top" -> replace location art; "bottom" -> replace portrait box
        """
        try:
            self.pool_overlay["table"] = pygame.image.load(table_path).convert_alpha()
        except Exception:
            self.pool_overlay["table"] = None

        self.pool_overlay["balls"].clear()
        alive = set(ball_ids_alive or [])
        for bid in alive:
            surf = None
            if balls_dir:
                try:
                    surf = pygame.image.load(f"{balls_dir}/ball_{bid}.png").convert_alpha()
                except Exception:
                    surf = None
            self.pool_overlay["balls"][bid] = surf
        self.pool_overlay["alive"] = alive
        self.pool_overlay["target"] = target  # <— NEW
        self.pool_overlay["enabled"] = True

    def update_pool(self, ball_ids_alive):
        self.pool_overlay["alive"] = set(ball_ids_alive or [])

    def set_pool_positions(self, pos_map):
        """Override normalized positions per ball id (0..1 inside table image)."""
        self.pool_pos_override = dict(pos_map or {})

    def hide_pool(self):
        self.pool_overlay["enabled"] = False
        self.pool_overlay["table"] = None
        self.pool_overlay["balls"].clear()
        self.pool_overlay["alive"].clear()
        self.pool_overlay["target"] = "top"
        self.pool_pos_override = {}

    def push_line(self, text: str, color: Optional[Tuple[int, int, int]] = None):
        """Append a line to the feed; color is (r,g,b) or None."""
        self.lines.append((text, color) if color else text)
        self._trim()

    # ---- Art & HUD setters ----
    def set_location_art(self, img_path: Optional[str], margin: int = 8):
        """
        Sets/updates the top image slot in the left column.
        Even if no image is provided or loading fails, we still create a rect
        so combat can draw the enemy there reliably.
        """
        try:
            img = None
            if img_path:
                try:
                    img = pygame.image.load(img_path).convert_alpha()
                except Exception:
                    img = None

            # Compute the target box (always)
            target_w = self.left_rect.width - margin * 2
            max_h = max(1, self.btn_rect.y - self.left_rect.y - margin * 2)
            # If we have an image, scale to fit width, then clamp height.
            if img:
                iw, ih = img.get_size()
                scale = target_w / float(iw)
                sw, sh = int(iw * scale), int(ih * scale)
                if sh > max_h:
                    scale = max_h / float(ih)
                    sw, sh = int(iw * scale), int(ih * scale)
                self.location_art = scale_artwork(img, (max(1, sw), max(1, sh)))
                ax = self.left_rect.x + (self.left_rect.width - sw) // 2
                ay = self.btn_rect.y - sh - margin
                self.location_art_rect = pygame.Rect(ax, ay, sw, sh)
            else:
                # If no art, keep a generic box.
                sw = target_w
                sh = int(max_h * 0.90)
                ax = self.left_rect.x + margin
                ay = self.btn_rect.y - sh - margin
                self.location_art = None
                self.location_art_rect = pygame.Rect(ax, ay, sw, sh)
        except Exception:
            # Last resort: give combat *somewhere* to render
            sw = self.left_rect.width - margin * 2
            sh = int((self.btn_rect.y - self.left_rect.y - margin * 2) * 0.90)
            ax = self.left_rect.x + margin
            ay = self.btn_rect.y - sh - margin
            self.location_art = None
            self.location_art_rect = pygame.Rect(ax, ay, sw, sh)

    def set_left_portrait(self, img_path: Optional[str], margin: int = 10):
        """
        Show an NPC portrait that fills the entire bottom area under the location art.
        Uses scale-to-cover: fills the box and may crop a little on one axis.
        """
        try:
            # 1) Compute the portrait BOX first
            top = self.left_rect.y + margin
            if self.location_art_rect:
                top = self.location_art_rect.bottom + margin

            box_x = self.left_rect.x + margin
            box_y = top
            box_w = self.left_rect.width - 2 * margin
            box_h = self.left_rect.bottom - margin - top
            if box_w < 1: box_w = 1
            if box_h < 1: box_h = 1
            self.left_portrait_box = pygame.Rect(box_x, box_y, box_w, box_h)

            # 2) If no path, clear image but keep the box (so you still see the slot)
            if not img_path:
                self.left_portrait = None
                self.left_portrait_rect = None
                return

            img = pygame.image.load(img_path).convert_alpha()
            iw, ih = img.get_size()

            # ---- scale-to-cover ----
            sx = box_w / float(iw)
            sy = box_h / float(ih)
            scale = max(sx, sy)  # cover = choose the *larger* scale
            sw, sh = max(1, int(iw * scale)), max(1, int(ih * scale))
            img = scale_artwork(img, (sw, sh))

            # crop centered to box size
            ox = (sw - box_w) // 2 if sw > box_w else 0
            oy = (sh - box_h) // 2 if sh > box_h else 0
            # create a subsurface safely
            cropped = pygame.Surface((box_w, box_h), pygame.SRCALPHA)
            cropped.blit(img, (-ox, -oy))

            self.left_portrait = cropped
            self.left_portrait_rect = pygame.Rect(box_x, box_y, box_w, box_h)

        except Exception:
            # keep the box; just clear the image if anything goes wrong
            self.left_portrait = None
            self.left_portrait_rect = None

    def set_idle_hint(self, text: Optional[str]):
        """Change the idle hint (None/'' hides it)."""
        self._idle_hint = (text or "").strip()

    def reset_idle_hint(self):
        """Restore the default idle hint."""
        self._idle_hint = self._default_idle_hint

    # ---- Menus ----
    def read_action_menu(self, title: str, actions: List[Tuple[str, str]]):
        """Like read_menu but shows a tighter prompt label; reuses paging/columns."""
        return self.read_menu(title, actions)

    def _layout_buttons(self, options, page=0):
        """
        Lay out options in self.btn_rect with wrapping + multiple columns.
        Returns (btn_rects, total_pages, page), where btn_rects is:
          [(pygame.Rect, key_lc, [surf_line1, surf_line2, ...]), ...]
        """
        # choose a sane column width so we can usually fit 2–3 columns
        max_cols = max(1, self.btn_rect.w // 320)  # 320px target per column
        col_w = self.btn_rect.w // max_cols
        text_w = col_w - 16  # padding inside a column

        # Reserve title and pager space; even an unusually long option must fit.
        usable_h = self.btn_rect.h - 66 - self.line_h
        max_lines = max(1, usable_h // self.line_h)

        # pre-wrap each option into line surfaces
        rendered = []
        for k, label in options:
            full = f"[{k}] {label}"
            lines = self._wrap_lines([full], text_w)  # returns ['line1', 'line2', ...]
            if len(lines) > max_lines:
                lines = lines[:max_lines]
                last = lines[-1]
                while last and self.font.size(last + "...")[0] > text_w:
                    last = last[:-1]
                lines[-1] = last + "..."
            surfs = [self.font.render(ln, True, theme.TEXT) for ln in lines]
            height = len(surfs) * self.line_h
            rendered.append((k.lower(), surfs, height))

        # function to "pack" as many options as will fit onto one page
        def pack_from(start_index):
            rects = []
            x0, y0 = self.btn_rect.x + 10, self.btn_rect.y + 10 + self.line_h + 6
            col = 0
            y = y0
            i = start_index
            bottom = self.btn_rect.bottom - 50  # reserve band for Prev/Next buttons
            while i < len(rendered):
                key_lc, surfs, h = rendered[i]
                # if this item won’t fit in current column, move to next column
                if y + h > bottom:
                    col += 1
                    if col >= max_cols:
                        break  # out of columns → stop (this page is full)
                    y = y0
                x = x0 + col * col_w
                rects.append((pygame.Rect(x, y, col_w - 16, h), key_lc, surfs))
                y += h + 6
                i += 1
            return rects, i  # i is the first index NOT placed

        # figure out page boundaries (so we know total_pages)
        page_starts = [0]
        while True:
            _, nxt = pack_from(page_starts[-1])
            if nxt >= len(rendered):
                break
            if nxt <= page_starts[-1]:
                raise RuntimeError("Menu panel cannot fit a single option")
            page_starts.append(nxt)

        total_pages = max(1, len(page_starts))
        page = max(0, min(page, total_pages - 1))
        start = page_starts[page]
        btn_rects, _ = pack_from(start)

        return btn_rects, total_pages, page

    # ---- Fonts ----
    def _load_mono_font(self, size: int):
        for name in ("Consolas","Courier New","DejaVu Sans Mono","Liberation Mono","Menlo","Monaco"):
            p = pygame.font.match_font(name)
            if p: return pygame.font.Font(p, size)
        return pygame.font.SysFont("couriernew", size)

    # ---- Left art pane ----
    def push_attack_note(self, label: str, target: str = "enemy", ttl_ms: int = 1000):
        """
        Queue a small fading label in the left pane (e.g., 'Bash (-6)').
        target: "enemy" (top art) or "ally" (bottom portrait box).
        De-duped against the most recent label to prevent accidental doubles.
        """
        import pygame
        now = pygame.time.get_ticks()
        fl = self.combat.setdefault("float_labels", [])

        # simple de-dupe: same text within 150ms
        if fl:
            last = fl[-1]
            if last.get("text") == label and (now - int(last.get("t0", 0))) < 150:
                return

        fl.append({
            "text": label,
            "target": target,
            "t0": now,
            "ttl": ttl_ms,
        })

    def bind_hud_state(self, provider):
        self._hud_state = provider
        self._hud_enemy = None
        self._hud_effects = None
        self._hud_data = None

    def bind_hud_combat(self, state, enemy, effects):
        if self._hud_state is None:
            self._hud_state = lambda: state
        self._hud_enemy = enemy
        self._hud_enemy_start = max(1, int(enemy.get("HP", 1)))
        self._hud_effects = effects

    def _hud_text(self, text, x, y, width, color=theme.TEXT):
        text = str(text)
        if self.font.size(text)[0] > width:
            while text and self.font.size(text + "…")[0] > width:
                text = text[:-1]
            text += "…"
        self.screen.blit(self.font.render(text, True, color), (x, y))

    def _hud_height(self):
        data = self._hud_data
        if not data:
            return 0
        return 2 * self.line_h + 90 + (2 * self.line_h + 82 if data["enemy"] else 0) + (self.line_h * min(2, len(data["effects"])))

    def _draw_character_hud(self):
        d = self._hud_data
        if not d:
            return
        x, y = 12, 8
        w = self.left_rect.w - 24
        pygame.draw.rect(self.screen, theme.PANEL, pygame.Rect(4, 4, self.left_rect.w - 8, self._hud_height() - 8), border_radius=6)
        self._hud_text(f"{d['name']}  |  Lv {d['level']}", x, y, w, theme.ACCENT)
        y += self.line_h
        self._hud_text(f"{d['class']}  •  Armor {d['armor']}  •  Coins {d['coins']}", x, y, w, theme.MUTED)
        y += self.line_h + 4
        def bar(label, values, color):
            nonlocal y
            now, maximum, ratio = values
            self._draw_progress_bar(x, y, w, 28, ratio, f"{label} {now}/{maximum}", color)
            y += 34
        bar("HP", d["hp"], (155, 53, 56))
        bar("XP", d["xp"], (59, 122, 94))
        if d["enemy"]:
            if "special" in d:
                bar(*d["special"], (48, 99, 145))
            name, values = d["enemy"]
            self._hud_text(name, x, y, w, theme.ACCENT if "boss" in name.lower() else theme.WARNING)
            y += self.line_h
            bar("Enemy HP", values, (139, 48, 47))
            if d["allies"]:
                self._hud_text("  |  ".join(f"{n}: {'KO' if ko else hp}" for n, hp, ko in d["allies"]), x, y, w, theme.MUTED)
                y += self.line_h
        for name, turns, user in d["effects"][:2]:
            self._hud_text(f"{'You' if user else 'Foe'}: {name} ({turns}T)", x, y, w, theme.DIALOGUE)
            y += self.line_h

    def _draw_left_art_pane(self):
        import pygame

        # Ensure combat dict exists
        if not hasattr(self, "combat") or not isinstance(getattr(self, "combat"), dict):
            self.combat = {
                "active": False,
                "enemy": None,
                "party": [],
                "status_lines": [],
                "hit_fx": [],
                "float_labels": [],
            }

        # Background column
        pygame.draw.rect(self.screen, (18, 18, 20), self.left_rect)

        # Safe access to pool overlay bits
        pool_enabled = False
        try:
            pool_enabled = bool(self.pool_overlay["enabled"] and (self.pool_overlay["table"] is not None))
        except Exception:
            pass
        target_top = False
        try:
            target_top = (self.pool_overlay.get("target", "top") == "top")
        except Exception:
            pass

        in_combat = bool(self.combat.get("active"))
        enemy_surf = self.combat.get("enemy")

        # --- TOP REGION (location art area) ---
        top_box = self.location_art_rect
        if not top_box:
            m = 8
            t_w = self.left_rect.width - m * 2
            t_h = int((self.btn_rect.y - self.left_rect.y - m * 2) * 0.90)
            t_x = self.left_rect.x + m
            t_y = self.left_rect.y + m
            top_box = pygame.Rect(t_x, t_y, t_w, t_h)

        if self._hud_data:
            hud_bottom = self._hud_height() + 6
            top_box = top_box.copy()
            if top_box.top < hud_bottom:
                top_box.height = max(1, top_box.bottom - hud_bottom)
                top_box.top = hud_bottom

        # Decide what to show in the top region:
        # If in combat and an enemy sprite exists, show the ENEMY (replacing location art).
        # Otherwise show location art or (if enabled/targeted) the pool table.
        drew_top_image = False
        if in_combat and enemy_surf is not None:
            # enemy takes priority
            try:
                self.blit_fit_center(self.screen, enemy_surf, top_box, bg=(18, 18, 20))
                drew_top_image = True
            except Exception:
                pass
        elif pool_enabled and target_top and self.pool_overlay["table"] is not None:
            # pool table should override location art when enabled
            try:
                import pygame
                table_surf = self.pool_overlay["table"]
                iw, ih = table_surf.get_size()
                bw, bh = top_box.w, top_box.h
                scale = min(bw / max(1, iw), bh / max(1, ih))
                fw, fh = max(1, int(iw * scale)), max(1, int(ih * scale))
                fitted = pygame.Rect(
                    top_box.x + (bw - fw) // 2,
                    top_box.y + (bh - fh) // 2,
                    fw, fh
                )
                # draw background then the scaled table
                pygame.draw.rect(self.screen, (22, 22, 24), top_box)
                self.screen.blit(pygame.transform.smoothscale(table_surf, (fw, fh)), fitted.topleft)

                # --- draw balls on top using normalized positions (0..1) ---
                alive = self.pool_overlay.get("alive") or []
                balls = self.pool_overlay.get("balls") or {}
                pos_map = (
                        self.pool_overlay.get("positions")
                        or self.pool_overlay.get("pos")
                        or getattr(self, "pool_pos_override", {})
                        or {}
                )
                for bid in sorted(alive):
                    surf = balls.get(bid)
                    if not surf:
                        continue
                    nx, ny = pos_map.get(bid, (0.5, 0.5))  # default center
                    bx = int(fitted.x + nx * fitted.w - surf.get_width() / 2)
                    by = int(fitted.y + ny * fitted.h - surf.get_height() / 2)
                    self.screen.blit(surf, (bx, by))

                drew_top_image = True
            except Exception:
                pass

        elif self.location_art is not None and self.location_art_rect is not None:
            if self._hud_data:
                self.blit_fit_center(self.screen, self.location_art, top_box, bg=theme.BACKGROUND)
            else:
                self.screen.blit(self.location_art, self.location_art_rect.topleft)
            drew_top_image = True

        # --- LOWER REGION (portrait/inspect art) ---
        if getattr(self, "left_portrait_rect", None):
            bottom_box = self.left_portrait_rect
        else:
            m = 8
            b_h = int((self.btn_rect.y - top_box.bottom - m * 2) * 0.95)
            b_h = max(80, b_h)
            b_w = top_box.width
            b_x = top_box.x
            b_y = max(top_box.bottom + m, self.left_rect.bottom - b_h - m - 4)
            bottom_box = pygame.Rect(b_x, b_y, b_w, b_h)

        if getattr(self, "left_portrait_rect", None):
            pygame.draw.rect(self.screen, (28, 28, 32), self.left_portrait_rect, 2)
            if getattr(self, "left_portrait", None):
                self.screen.blit(self.left_portrait, self.left_portrait_rect.topleft)

        # Pool overlay in the bottom region if targeted there
        if pool_enabled and not target_top and bottom_box and self.pool_overlay["table"] is not None:
            try:
                import pygame
                table_surf = self.pool_overlay["table"]
                iw, ih = table_surf.get_size()
                bw, bh = bottom_box.w, bottom_box.h
                scale = min(bw / max(1, iw), bh / max(1, ih))
                fw, fh = max(1, int(iw * scale)), max(1, int(ih * scale))
                fitted = pygame.Rect(
                    bottom_box.x + (bw - fw) // 2,
                    bottom_box.y + (bh - fh) // 2,
                    fw, fh
                )

                # draw background then the scaled table
                pygame.draw.rect(self.screen, (22, 22, 24), bottom_box)
                self.screen.blit(pygame.transform.smoothscale(table_surf, (fw, fh)), fitted.topleft)

                # --- draw balls on top using normalized positions (0..1) ---
                alive = self.pool_overlay.get("alive") or []
                balls = self.pool_overlay.get("balls") or {}
                pos_map = (
                        self.pool_overlay.get("positions")
                        or self.pool_overlay.get("pos")
                        or getattr(self, "pool_pos_override", {})
                        or {}
                )
                for bid in sorted(alive):
                    surf = balls.get(bid)
                    if not surf:
                        continue
                    nx, ny = pos_map.get(bid, (0.5, 0.5))  # default center
                    bx = int(fitted.x + nx * fitted.w - surf.get_width() / 2)
                    by = int(fitted.y + ny * fitted.h - surf.get_height() / 2)
                    self.screen.blit(surf, (bx, by))
            except Exception:
                pass

        # --- COMBAT HUD: legacy fallback ---
        if in_combat and not self._hud_data:
            lines = (self.combat.get("status_lines") or [])[:6]
            x = self.left_rect.x + 12
            anchor = top_box if top_box else self.location_art_rect
            y = (self.left_rect.y + 12) if not anchor else (anchor.bottom + 8)
            for ln in lines:
                surf = self.font.render(ln, True, (230, 230, 235))
                self.screen.blit(surf, (x, y))
                y += self.line_h

        # --- HIT FX ---
        if in_combat and top_box:
            new_fx = []
            for fx in self.combat.get("hit_fx", []):
                if len(fx) >= 6:
                    x, y, ttl, kind, size, shape = fx
                else:
                    x, y, ttl, kind = fx
                    size, shape = 5, "circle"
                col = (90, 160, 255) if kind == "magic" else (235, 60, 60)
                if shape == "square":
                    pygame.draw.rect(self.screen, col, pygame.Rect(x - size, y - size, size * 6, size * 6))
                else:
                    pygame.draw.circle(self.screen, col, (x, y), size)
                if ttl > 0:
                    if len(fx) >= 6:
                        new_fx.append([x, y - 1, ttl - 1, kind, size, shape])
                    else:
                        new_fx.append([x, y - 1, ttl - 1, kind])
            self.combat["hit_fx"] = new_fx

        # --- FADING ATTACK LABELS ("Bash (-6)") ---
        flist = self.combat.get("float_labels") or []
        if flist:
            now = pygame.time.get_ticks()
            enemy_anchor = top_box.inflate(-int(top_box.w * 0.20), -int(top_box.h * 0.60)).midtop
            # anchor near the *bottom* of the bottom portrait box, then lift by ~2 lines
            ally_anchor = (bottom_box.midbottom[0], bottom_box.midbottom[1] - int(self.line_h * 2)) if bottom_box else top_box.midbottom
            per_row_offset = 22
            keep = []
            for i, item in enumerate(flist[:4]):
                age = now - item.get("t0", now)
                ttl = max(1, int(item.get("ttl", 1000)))
                if age < ttl:
                    alpha = int(255 * (1.0 - (age / ttl)))
                    text = str(item.get("text", ""))
                    target = item.get("target", "enemy")
                    surf = self.font.render(text, True, hud.attack_color(text, target)).convert_alpha()
                    surf.fill((255, 255, 255, alpha), special_flags=pygame.BLEND_RGBA_MULT)
                    ax, ay = (ally_anchor if target == "ally" else enemy_anchor)
                    pos = (int(ax - surf.get_width() // 2), int(ay + i * per_row_offset))
                    self.screen.blit(surf, pos)
                    keep.append(item)
            self.combat["float_labels"] = keep

        # Context badge in the lower box
        if getattr(self, "context_icon", None) and bottom_box:
            try:
                badge = pygame.transform.smoothscale(self.context_icon, (64, 64))
            except Exception:
                badge = self.context_icon
            bx = bottom_box.right - badge.get_width() - 6
            by = bottom_box.top + 6
            self.screen.blit(badge, (bx, by))
            pygame.draw.rect(self.screen, (0, 0, 0),
                             pygame.Rect(bx, by, badge.get_width(), badge.get_height()), 1)

        # Column separators
        pygame.draw.line(self.screen, (45, 45, 50), (self.left_rect.right, 0),
                         (self.left_rect.right, self.left_rect.height))
        pygame.draw.line(self.screen, (45, 45, 50), (self.right_rect.left, 0),
                         (self.right_rect.left, self.right_rect.height))

    # ---- Minimap API ----
    def configure_minimap(self, image_path: str, positions: Dict[str, Tuple[int,int]]):
        self.minimap = pygame.image.load(image_path).convert_alpha()
        self.loc_positions = positions
        self._rescale_minimap()

    def set_marker_offset(self, dx: int, dy: int):
        """Shift the location marker by (dx, dy) pixels after scaling."""
        self.marker_offset = (dx, dy)

    def set_location(self, code: str):
        self.current_loc = code

    def _rescale_minimap(self):
        if self.minimap:
            self.minimap_scaled = pygame.transform.smoothscale(self.minimap, (self.map_rect.w, self.map_rect.h))

    # ---- Optional SFX ----
    def set_click_sound(self, path: str):
        """Load a sound that plays when the user confirms input (Enter)."""
        try:
            self.click_snd = pygame.mixer.Sound(path)
        except Exception:
            self.click_snd = None

    # ---- Rendering helpers ----

    #

    # --- Pool overlay helpers ---
    def pool_set_alive(self, ids):
        """Replace the set of visible ball IDs (ints) to draw."""
        try:
            self.pool_overlay["alive"] = set(int(i) for i in ids)
        except Exception:
            self.pool_overlay["alive"] = set()

    def pool_sink(self, ball_id):
        """Remove a single ball from the visible set immediately."""
        try:
            alive = self.pool_overlay.get("alive")
            if isinstance(alive, (set, list, tuple)):
                # mutate in place so the draw path sees it this frame
                if isinstance(alive, set):
                    alive.discard(int(ball_id))
                else:
                    # list/tuple fallback
                    self.pool_overlay["alive"] = {int(i) for i in alive if int(i) != int(ball_id)}
        except Exception:
            pass

    @staticmethod
    def blit_fit_center(surface, image, target_rect, bg=None):
        """Draw image into target_rect preserving aspect ratio, centered."""
        iw, ih = image.get_width(), image.get_height()
        tw, th = target_rect.width, target_rect.height
        scale = min(tw / iw, th / ih)
        nw, nh = max(1, int(iw * scale)), max(1, int(ih * scale))
        img2 = pygame.transform.smoothscale(image, (nw, nh))
        dx = target_rect.x + (tw - nw) // 2
        dy = target_rect.y + (th - nh) // 2
        if bg is not None:
            pygame.draw.rect(surface, bg, target_rect)
        surface.blit(img2, (dx, dy))
        return pygame.Rect(dx, dy, nw, nh)  # fitted rect

    def _blit_small_text(self, text, size, pos, color=(220, 220, 220)):
        font = pygame.font.SysFont(None, size)
        surf = font.render(text, True, color)
        self.screen.blit(surf, pos)

    def _wrap_lines(self, lines: List[str], width_px: int):
        """Wrap by measured glyph width, including unbroken long words."""
        wrapped = []
        width_px = max(1, width_px)
        for ln in lines:
            current = ""
            for word in ln.split(" "):
                candidate = current + " " + word if current else word
                if self.font.size(candidate)[0] <= width_px:
                    current = candidate
                    continue
                if current:
                    wrapped.append(current)
                    current = ""
                for char in word:
                    if current and self.font.size(current + char)[0] > width_px:
                        wrapped.append(current)
                        current = ""
                    current += char
            wrapped.append(current)
        return wrapped

    def _draw_text_pane(self, prompt_text: str):
        # Make a surface just for text, so we can clip and scroll
        surf = pygame.Surface((self.feed_rect.w, self.feed_rect.h))
        surf.fill(theme.FEED)

        # reserve 1 row for prompt at bottom
        max_rows = max(1, (self.feed_rect.h - 12) // self.line_h - (0 if self._in_menu else 1))

        # wrap lines but preserve optional colors
        # self.lines may contain either plain strings OR (text, color) tuples
        key = (self.feed_rect.w, tuple(self.lines[-800:]))
        if self.wrap_cache is None or self.wrap_cache[0] != key:
            wrapped = []
            for raw in key[1]:
                if isinstance(raw, tuple):
                    text, color = raw
                else:
                    text, color = raw, None
                color = color if color is not None else theme.message_color(text)
                wrapped.extend((p, color) for p in self._wrap_lines([text], self.feed_rect.w - 16))
            self.wrap_cache = (key, wrapped)
        wrapped = self.wrap_cache[1]

        total_rows = len(wrapped)

        # clamp scroll
        self.scroll = max(0, min(self.scroll, max(0, total_rows - max_rows)))

        # start index based on scroll (older lines when scroll>0)
        start = max(0, total_rows - max_rows - self.scroll)
        show = wrapped[start:start + max_rows]

        # draw visible rows
        y = 6
        for txt, col in show:
            color = col if col is not None else theme.message_color(txt)
            surf.blit(self.font.render(txt, True, color), (6, y))
            y += self.line_h

        # prompt line (only when *not* in a menu)
        if not self._in_menu:
            prompt = self.font.render(prompt_text + self.input_buf, True, theme.MUTED)
            surf.blit(prompt, (6, self.feed_rect.h - self.line_h - 2))

        # tiny scrollbar
        if total_rows > max_rows:
            bar_h = max(12, int(self.feed_rect.h * (max_rows / total_rows)))
            max_scroll = total_rows - max_rows
            t = 0 if max_scroll == 0 else (self.scroll / max_scroll)
            bar_y = int((self.feed_rect.h - bar_h) * (1 - t))
            pygame.draw.rect(surf, theme.BORDER, (self.feed_rect.w - 6, 0, 4, self.feed_rect.h))
            pygame.draw.rect(surf, theme.MUTED, (self.feed_rect.w - 6, bar_y, 4, bar_h))

        self.screen.blit(surf, self.feed_rect)

    def _map_points(self):
        if not self.minimap:
            return {}
        return map_view.marker_points(self.loc_positions, self.minimap.get_size(), tuple(self.map_rect), self.marker_offset)

    def _map_hit(self, pos):
        if not self.map_rect.collidepoint(pos):
            return None
        return map_view.hit(self._map_points(), pos)

    def _draw_minimap_pane(self):
        # bg
        pygame.draw.rect(self.screen, (12, 12, 14), self.map_rect)

        if self.minimap_scaled:
            self.screen.blit(self.minimap_scaled, (self.map_rect.x, self.map_rect.y))

        points = self._map_points()
        for code, point in points.items():
            if code == self.current_loc:
                continue
            if code in self.map_choices or code in self.map_liberated:
                color = theme.REWARD if code in self.map_liberated else theme.DIALOGUE
                pygame.draw.circle(self.screen, theme.BACKGROUND, point, 12)
                pygame.draw.circle(self.screen, color, point, 10, 3)
        hovered = self._map_hit(pygame.mouse.get_pos()) if self.map_choices else None
        # marker
        if self.current_loc and self.current_loc in self.loc_positions and self.minimap:
            # convert original coords to scaled coords
            ox, oy = self.loc_positions[self.current_loc]
            sx = int(ox * (self.map_rect.w / self.minimap.get_width()))
            sy = int(oy * (self.map_rect.h / self.minimap.get_height()))
            dx, dy = self.marker_offset
            cx = self.map_rect.x + sx + dx
            cy = self.map_rect.y + sy + dy
            pygame.draw.circle(self.screen, (255, 230, 50), (cx, cy), 7)   # dot
            pygame.draw.circle(self.screen, (20, 20, 22), (cx, cy), 9, 2)  # halo

            # label
            lbl = self.font.render(self.current_loc, True, (240, 240, 240))
            self.screen.blit(lbl, (self.map_rect.x + 8, self.map_rect.bottom - self.line_h - 6))
        if hovered:
            name = self.map_names.get(hovered, hovered)
            status = "Click to travel" if hovered in self.map_choices else ("Current location" if hovered == self.current_loc else "Not adjacent / unavailable")
            if hovered in self.map_liberated:
                status += " | Liberated"
            lines = [name, status]
            h = self.line_h * 2 + 12
            panel = pygame.Rect(self.map_rect.x, self.map_rect.bottom-h, self.map_rect.w, h)
            pygame.draw.rect(self.screen, theme.PANEL, panel)
            pygame.draw.rect(self.screen, theme.BORDER, panel, 1)
            previous = self.screen.get_clip()
            self.screen.set_clip(panel)
            for i, line in enumerate(lines):
                while line and self.font.size(line)[0] > panel.w-12:
                    line = line[:-1]
                self.screen.blit(self.font.render(line, True, theme.TEXT), (panel.x+6,panel.y+4+i*self.line_h))
            self.screen.set_clip(previous)

    def _draw_hud_and_art(self):
        self._hud_data = hud.snapshot(self._hud_state(), self._hud_enemy, self._hud_enemy_start, self._hud_effects) if self._hud_state else None
        self._draw_left_art_pane()
        self._draw_character_hud()
        if not self._hud_data:
            self._draw_player_bars()

    def _render_frame(self, prompt_text: str):
        self.screen.fill(theme.BACKGROUND)
        self._draw_text_pane(prompt_text)
        self._draw_minimap_pane()
        self._draw_hud_and_art()

        # Always show the options panel area
        pygame.draw.rect(self.screen, theme.PANEL, self.btn_rect)
        pygame.draw.rect(self.screen, theme.BORDER, self.btn_rect, 2)

        # If we're not in a menu, draw the idle hint inside the options box
        if not self._in_menu and getattr(self, "_idle_hint", ""):
            hint = self.font.render(self._idle_hint, True, theme.ACCENT)
            hx = self.btn_rect.x + 10
            hy = self.btn_rect.y + 10
            self.screen.blit(hint, (hx, hy))

        if self._dialogue_active:
            hint = self.font.render("Click or Space to continue", True, theme.ACCENT)
            self.screen.blit(hint, (self.btn_rect.x + 10, self.btn_rect.bottom - self.line_h - 10))

        # draw custom cursor last so it appears above everything
        if self._show_custom_cursor and self._cursor_base:
            self._refresh_cursor_scale()
            mx, my = pygame.mouse.get_pos()
            hx, hy = self._cursor_hotspot_scaled
            self.screen.blit(self._cursor_scaled, (mx - hx, my - hy))

        pygame.display.flip()

    def _draw_progress_bar(self, x, y, w, h, ratio, text, fill_color,
                           bg_color=(55, 55, 55), outline=(18, 18, 18)):
        # Clamp ratio
        ratio = max(0.0, min(1.0, float(ratio)))

        # Bar bg + fill
        r = 6  # corner radius
        pygame.draw.rect(self.screen, bg_color, pygame.Rect(x, y, w, h), border_radius=r)
        fill_w = int(w * ratio)
        if fill_w > 0:
            pygame.draw.rect(self.screen, fill_color, pygame.Rect(x, y, fill_w, h), border_radius=r)

        # Outline
        pygame.draw.rect(self.screen, outline, pygame.Rect(x, y, w, h), 2, border_radius=r)

        # Centered label text
        surf = self.font.render(text, True, (240, 240, 240))
        tx = x + (w - surf.get_width()) // 2
        ty = y + (h - surf.get_height()) // 2
        self.screen.blit(surf, (tx, ty))

    def _draw_player_bars(self):
        bars = getattr(self, "_bars", None)
        if not bars:
            return

        x = 14
        y = 14
        w = self.sidebar_w - 28
        h = 20
        gap = 10

        hp = int(bars.get("hp", 0))
        hp_max = max(1, int(bars.get("hp_max", 1)))
        hp_ratio = hp / hp_max

        self._draw_progress_bar(
            x, y, w, h,
            hp_ratio,
            f"HP {hp}/{hp_max}",
            (200, 40, 40),
        )

        sp = bars.get("sp", None)
        sp_max = bars.get("sp_max", None)
        if sp is not None and sp_max is not None:
            sp = int(sp)
            sp_max = max(1, int(sp_max))
            sp_ratio = sp / sp_max
            label = bars.get("label") or "Special"

            self._draw_progress_bar(
                x, y + h + gap, w, h,
                sp_ratio,
                f"{label} {sp}/{sp_max}",
                (40, 140, 200),
            )

    def run_special_mode(self, state, handlers):
        """Run the original desktop using the calling game's live state."""
        if getattr(self, "_special_context", None) is not None:
            raise RuntimeError("A special mode is already active")
        self._special_context = (state, handlers)
        clock = pygame.time.Clock()
        try:
            while state.get("mode") in ("metro_desktop", "mind_maze"):
                self._handle_special_mode()
                clock.tick(60)
        finally:
            self._special_context = None
            pygame.mouse.set_visible(not self._show_custom_cursor)

    def _handle_special_mode(self):
        import pygame
        context = getattr(self, "_special_context", None)
        if context is None:
            return False
        st, handlers = context

        mode = st.get("mode")

        if mode == "metro_desktop":
            pygame.mouse.set_visible(True)

            for e in pygame.event.get():
                if e.type == pygame.QUIT:
                    raise SystemExit
                desktop = st.setdefault("metro_desktop", {})

                if e.type == pygame.KEYDOWN and e.key == pygame.K_ESCAPE:
                    st["mode"] = None
                    try:
                        if hasattr(self, "_show_custom_cursor") and self._show_custom_cursor:
                            pygame.mouse.set_visible(False)
                        else:
                            pygame.mouse.set_visible(True)
                    except Exception:
                        pass
                    return True

                if e.type == pygame.MOUSEBUTTONUP and e.button == 1:
                    desktop["dragging_window"] = False
                    desktop["drawing_art"] = False
                    desktop["last_art_pos"] = None

                if e.type == pygame.MOUSEBUTTONDOWN and e.button == 1:
                    # If an app window is open, let it handle clicks first
                    if desktop.get("open_app"):
                        if handlers["handle_metro_desktop_window_click"](e.pos, st):
                            return True

                        frame = desktop.get("window_rects")
                        if desktop.get("open_app") == "art_studio" and frame:
                            brush_rect = desktop.get("art_brush_rect")
                            eraser_rect = desktop.get("art_eraser_rect")
                            clear_rect = desktop.get("art_clear_rect")
                            size_rects = desktop.get("art_size_rects", [])
                            color_rects = desktop.get("art_color_rects", [])
                            canvas_rect = desktop.get("art_canvas_rect")

                            if brush_rect and brush_rect.collidepoint(e.pos):
                                desktop["art_tool"] = "brush"
                                continue

                            if eraser_rect and eraser_rect.collidepoint(e.pos):
                                desktop["art_tool"] = "eraser"
                                continue

                            if clear_rect and clear_rect.collidepoint(e.pos):
                                canvas = desktop.get("art_canvas")
                                if canvas:
                                    canvas.fill((255, 255, 255))
                                continue

                            clicked_size = False
                            for r, size in size_rects:
                                if r.collidepoint(e.pos):
                                    desktop["art_brush_size"] = size
                                    clicked_size = True
                                    break
                            if clicked_size:
                                continue

                            clicked_color = False
                            for r, color in color_rects:
                                if r.collidepoint(e.pos):
                                    desktop["art_color"] = color
                                    desktop["art_tool"] = "brush"
                                    clicked_color = True
                                    break
                            if clicked_color:
                                continue

                            if canvas_rect and canvas_rect.collidepoint(e.pos):
                                desktop["drawing_art"] = True
                                local_x = e.pos[0] - canvas_rect.x
                                local_y = e.pos[1] - canvas_rect.y
                                desktop["last_art_pos"] = (local_x, local_y)
                                continue

                    # Otherwise treat it like a normal desktop click
                    handlers["handle_metro_desktop_click"](e.pos, st)
                    if st.get("mode") != "metro_desktop":
                        return True

                if e.type == pygame.MOUSEMOTION:
                    if desktop.get("dragging_window"):
                        rect = desktop.get("app_window_rect")
                        if rect:
                            off_x, off_y = desktop.get("drag_offset", (0, 0))
                            rect.x = e.pos[0] - off_x
                            rect.y = e.pos[1] - off_y

                            # keep window on screen
                            rect.x = max(0, min(rect.x, self.screen.get_width() - rect.w))
                            rect.y = max(0, min(rect.y, self.screen.get_height() - rect.h))

                    elif desktop.get("drawing_art"):
                        canvas_rect = desktop.get("art_canvas_rect")
                        canvas = desktop.get("art_canvas")
                        if canvas_rect and canvas and canvas_rect.collidepoint(e.pos):
                            local_x = e.pos[0] - canvas_rect.x
                            local_y = e.pos[1] - canvas_rect.y
                            local_x = max(0, min(local_x, canvas.get_width() - 1))
                            local_y = max(0, min(local_y, canvas.get_height() - 1))
                            last_pos = desktop.get("last_art_pos")
                            if last_pos is not None:
                                color = desktop.get("art_color", (0, 0, 0))
                                if desktop.get("art_tool") == "eraser":
                                    color = (255, 255, 255)
                                width = desktop.get("art_brush_size", 3)
                                pygame.draw.line(canvas, color, last_pos, (local_x, local_y), width)
                            desktop["last_art_pos"] = (local_x, local_y)

            handlers["draw_metro_desktop"](self.screen, st)
            pygame.display.flip()
            return True

        elif mode == "mind_maze":
            pygame.mouse.set_visible(True)
            mm = st.get("mind_maze")

            if not mm:
                st["mode"] = "metro_desktop"
                return True

            for e in pygame.event.get():
                if e.type == pygame.QUIT:
                    raise SystemExit

                if e.type == pygame.KEYDOWN and e.key == pygame.K_ESCAPE:
                    st["mode"] = "metro_desktop"
                    return True

                if e.type == pygame.MOUSEBUTTONDOWN and e.button == 1:
                    pos = e.pos

                    # difficulty button first
                    diff_rect = mm.get("difficulty_rect")
                    if diff_rect and diff_rect.collidepoint(pos):
                        mm["difficulty"] = 1 if int(mm.get("difficulty", 1)) >= 3 else int(mm.get("difficulty", 1)) + 1
                        mm["status"] = f"Difficulty set to {mm['difficulty']}."
                        continue

                    # answer clicks first if a question is active
                    if mm.get("question"):
                        for rect, opt in mm.get("answer_rects", []):
                            if rect.collidepoint(pos):
                                handlers["answer_question"](mm, opt)
                                break

                    # click to go back instead of esc
                    back_rect = mm.get("back_rect")
                    if back_rect and back_rect.collidepoint(pos):
                        st["mode"] = "metro_desktop"
                        return True

                    # otherwise movement clicks
                    else:
                        for direction, rect in mm.get("move_rects", {}).items():
                            if rect.collidepoint(pos):
                                handlers["try_move"](mm, direction, mm.get("questions", []))
                                break

            handlers["draw_mind_maze"](self.screen, st)
            pygame.display.flip()
            return True

        return False

    def _blocking_choice_loop(self, prompt_text: str):
        clock = pygame.time.Clock()
        self._in_menu = False
        self.input_buf = ""
        while True:
            if self._handle_special_mode():
                clock.tick(60)
                continue
            for e in pygame.event.get():
                if e.type == pygame.QUIT:
                    raise SystemExit

                # FEED-ONLY SCROLL: mouse wheel and page keys adjust the feed scroll
                if e.type == pygame.MOUSEWHEEL:
                    self.scroll = max(0, self.scroll + (e.y) * self._scroll_step)
                    continue

                if e.type == pygame.KEYDOWN:
                    if e.key == pygame.K_PAGEUP:
                        self.scroll = max(0, self.scroll + self._scroll_step)
                        continue
                    elif e.key == pygame.K_PAGEDOWN:
                        self.scroll = max(0, self.scroll - self._scroll_step)
                        continue
                    elif e.key == pygame.K_HOME:
                        self.scroll = 10 ** 9
                        continue
                    elif e.key == pygame.K_END:
                        self.scroll = 0
                        continue

                # Ignore any mouse input here (prevents wheel selecting)
                if e.type in (pygame.MOUSEBUTTONDOWN, pygame.MOUSEWHEEL):
                    continue

                if e.type == pygame.KEYDOWN:
                    if e.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                        if self.click_snd:
                            self.click_snd.play()
                        ans = self.input_buf.strip().lower()
                        self.input_buf = ""
                        return ans or ""
                    elif e.key == pygame.K_BACKSPACE:
                        self.input_buf = self.input_buf[:-1]
                    else:
                        if e.unicode and e.unicode.isprintable():
                            self.input_buf += e.unicode

            self._render_frame(prompt_text)
            clock.tick(60)

    def _trim(self):
        if len(self.lines) > self.max_lines:
            self.lines = self.lines[-self.max_lines:]

    def change_display(self, fullscreen):
        try:
            flags = pygame.SCALED | (pygame.FULLSCREEN if fullscreen else pygame.RESIZABLE)
            self.screen = pygame.display.set_mode((self.W, self.H), flags)
            return True
        except pygame.error:
            return False

    def _menu_cursor(self):
        if self._show_custom_cursor and self._cursor_base:
            self._refresh_cursor_scale()
            mx, my = pygame.mouse.get_pos()
            hx, hy = self._cursor_hotspot_scaled
            self.screen.blit(self._cursor_scaled, (mx-hx, my-hy))

    def title_menu(self, artwork):
        try:
            art = pygame.image.load(artwork).convert()
            ratio = min(self.W/art.get_width(), self.H/art.get_height())
            art = pygame.transform.smoothscale(art, (int(art.get_width()*ratio), int(art.get_height()*ratio)))
        except (OSError, pygame.error):
            art = None
        options = [("n","New Game"),("l","Load Character"),("o","Settings"),("q","Exit RPG")]
        w, h = 440, 64
        rects = [pygame.Rect((self.W-w)//2, self.H-340+i*76,w,h) for i in range(4)]
        clock = pygame.time.Clock()
        while True:
            for e in pygame.event.get():
                if e.type == pygame.QUIT: return "q"
                if e.type == pygame.KEYDOWN and e.unicode.lower() in "nloq" and e.unicode:
                    return e.unicode.lower()
                if e.type == pygame.MOUSEBUTTONDOWN and e.button == 1:
                    for rect,(key,_) in zip(rects,options):
                        if rect.collidepoint(e.pos): return key
            self.screen.fill(theme.BACKGROUND)
            if art: self.screen.blit(art,art.get_rect(center=(self.W//2,self.H//2)))
            heading = self.font.render("SILVER SPRING RPG",True,theme.ACCENT)
            panel = pygame.Rect((self.W-500)//2,self.H-410,500,398)
            pygame.draw.rect(self.screen,theme.PANEL,panel,border_radius=12)
            self.screen.blit(heading,heading.get_rect(center=(self.W//2,panel.y+35)))
            for rect,(key,label) in zip(rects,options):
                pygame.draw.rect(self.screen,theme.HOVER if rect.collidepoint(pygame.mouse.get_pos()) else theme.BUTTON,rect,border_radius=6)
                pygame.draw.rect(self.screen,theme.BORDER,rect,2,border_radius=6)
                txt=self.font.render(f"[{key.upper()}] {label}",True,theme.TEXT)
                self.screen.blit(txt,txt.get_rect(center=rect.center))
            self._menu_cursor()
            pygame.display.flip()
            clock.tick(60)

    def volume_slider(self, title, value):
        track=pygame.Rect(self.W//2-280,self.H//2,560,24)
        panel=pygame.Rect(self.W//2-340,self.H//2-140,680,320)
        ok=pygame.Rect(panel.x+45,panel.bottom-80,270,56)
        cancel=pygame.Rect(panel.right-315,panel.bottom-80,270,56)
        drag=False
        clock=pygame.time.Clock()
        while True:
            for e in pygame.event.get():
                if e.type == pygame.QUIT: raise SystemExit
                if e.type == pygame.KEYDOWN:
                    if e.key == pygame.K_ESCAPE: return None
                    if e.key == pygame.K_RETURN: return value
                    if e.key == pygame.K_LEFT: value=max(0,value-5)
                    if e.key == pygame.K_RIGHT: value=min(100,value+5)
                if e.type == pygame.MOUSEBUTTONDOWN and e.button == 1:
                    if ok.collidepoint(e.pos): return value
                    if cancel.collidepoint(e.pos): return None
                    drag=track.inflate(0,30).collidepoint(e.pos)
                if e.type == pygame.MOUSEBUTTONUP and e.button == 1: drag=False
                if drag and e.type in (pygame.MOUSEBUTTONDOWN,pygame.MOUSEMOTION):
                    value=max(0,min(100,round((e.pos[0]-track.x)*100/track.w)))
            self.screen.fill(theme.BACKGROUND)
            pygame.draw.rect(self.screen,theme.PANEL,panel,border_radius=10)
            txt=self.font.render(f"{title}: {value}%",True,theme.ACCENT)
            self.screen.blit(txt,txt.get_rect(center=(self.W//2,panel.y+60)))
            pygame.draw.rect(self.screen,theme.BORDER,track,border_radius=8)
            pygame.draw.rect(self.screen,theme.DIALOGUE,(track.x,track.y,round(track.w*value/100),track.h),border_radius=8)
            pygame.draw.circle(self.screen,theme.ACCENT,(track.x+round(track.w*value/100),track.centery),15)
            for rect,label in ((ok,"Apply"),(cancel,"Cancel")):
                pygame.draw.rect(self.screen,theme.BUTTON,rect,border_radius=5)
                txt=self.font.render(label,True,theme.TEXT)
                self.screen.blit(txt,txt.get_rect(center=rect.center))
            self._menu_cursor()
            pygame.display.flip()
            clock.tick(60)

    def read_menu(self, prompt: str, options: List[Tuple[str, str]]):
        self._last_prompt = prompt
        self.input_buf = ""
        self._in_menu = True

        clock = pygame.time.Clock()
        page = 0
        cached_page = None

        while True:
            if self._handle_special_mode():
                clock.tick(60)
                continue
            # 1) Layout for this frame
            if cached_page != page:
                btn_rects, total_pages, page = self._layout_buttons(options, page)
                cached_page = page

            # 2) Precompute pager hit-targets BEFORE handling events
            prev_rect = next_rect = None
            if total_pages > 1:
                prev_rect = pygame.Rect(self.btn_rect.x + 10, self.btn_rect.bottom - 40, 80, 28)
                next_rect = pygame.Rect(self.btn_rect.right - 90, self.btn_rect.bottom - 40, 80, 28)

            # 3) Events
            for e in pygame.event.get():
                if e.type == pygame.QUIT:
                    raise SystemExit

                # Feed scrolling stays active while menus are up
                if e.type == pygame.MOUSEWHEEL:
                    self.scroll = max(0, self.scroll + (e.y) * self._scroll_step)
                    continue
                if e.type == pygame.KEYDOWN:
                    if e.key == pygame.K_PAGEUP:
                        self.scroll = max(0, self.scroll + self._scroll_step); continue
                    if e.key == pygame.K_PAGEDOWN:
                        self.scroll = max(0, self.scroll - self._scroll_step); continue
                    if e.key == pygame.K_HOME:
                        self.scroll = 10 ** 9; continue
                    if e.key == pygame.K_END:
                        self.scroll = 0; continue

                # CLICK to choose option or page
                if e.type == pygame.MOUSEBUTTONDOWN and getattr(e, "button", 0) == 1:
                    mx, my = e.pos

                    # Map selections are enabled only by the overworld/travel menu.
                    if self.map_choices:
                        code = self._map_hit((mx, my))
                        if code in self.map_choices:
                            if self.click_snd: self.click_snd.play()
                            self._in_menu = False
                            return self.map_choices[code]
                    # option clicks
                    for rect, key_lc, _surfs in btn_rects:
                        if rect.collidepoint(mx, my):
                            if self.click_snd: self.click_snd.play()
                            self._in_menu = False
                            return key_lc

                    # pager clicks
                    if total_pages > 1:
                        if prev_rect and prev_rect.collidepoint(mx, my):
                            page = max(page - 1, 0); continue
                        if next_rect and next_rect.collidepoint(mx, my):
                            page = min(page + 1, total_pages - 1); continue

                # Keyboard paging + quick-select
                if e.type == pygame.KEYDOWN:
                    if e.key in (pygame.K_RIGHT, pygame.K_PAGEDOWN):
                        page = min(page + 1, total_pages - 1); continue
                    if e.key in (pygame.K_LEFT, pygame.K_PAGEUP):
                        page = max(page - 1, 0); continue

                    ch = (e.unicode or "").lower()
                    if ch:
                        for _rect, key_lc, _ in btn_rects:
                            if ch == key_lc:
                                if self.click_snd: self.click_snd.play()
                                self._in_menu = False
                                return key_lc

                    if e.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                        ans = self.input_buf.strip().lower()
                        if self.click_snd: self.click_snd.play()
                        self._in_menu = False
                        return ans
                    elif e.key == pygame.K_BACKSPACE:
                        self.input_buf = self.input_buf[:-1]
                    else:
                        if e.unicode and e.unicode.isprintable():
                            self.input_buf += e.unicode

            # 4) Render
            self.screen.fill(theme.BACKGROUND)
            self._draw_text_pane(prompt)
            self._draw_minimap_pane()
            self._draw_hud_and_art()

            # Panel background + border
            pygame.draw.rect(self.screen, theme.PANEL, self.btn_rect)
            pygame.draw.rect(self.screen, theme.BORDER, self.btn_rect, 2)

            # ------- CLIP: keep all following draws inside the options panel -------
            self.screen.set_clip(self.btn_rect)

            # Title
            if prompt:
                title = self.font.render(prompt, True, theme.ACCENT)
                self.screen.blit(title, (self.btn_rect.x + 10, self.btn_rect.y + 10))

            # Options
            mx, my = pygame.mouse.get_pos()
            for rect, _key_lc, surfs in btn_rects:
                hovered = rect.collidepoint(mx, my)
                pygame.draw.rect(self.screen, theme.HOVER if hovered else theme.BUTTON, rect, border_radius=6)
                pygame.draw.rect(self.screen, theme.ACCENT if hovered else theme.BORDER, rect, 2 if hovered else 1, border_radius=6)

                y = rect.y
                for surf in surfs:
                    self.screen.blit(surf, (rect.x + 6, y))
                    y += self.line_h

            # Pager + hover
            if total_pages > 1 and prev_rect and next_rect:
                if prev_rect.collidepoint(mx, my):
                    pygame.draw.rect(self.screen, theme.HOVER, prev_rect, border_radius=6)
                    pygame.draw.rect(self.screen, theme.BORDER, prev_rect, 1, border_radius=6)
                else:
                    pygame.draw.rect(self.screen, theme.BUTTON, prev_rect, border_radius=6)

                if next_rect.collidepoint(mx, my):
                    pygame.draw.rect(self.screen, theme.HOVER, next_rect, border_radius=6)
                    pygame.draw.rect(self.screen, theme.BORDER, next_rect, 1, border_radius=6)
                else:
                    pygame.draw.rect(self.screen, theme.BUTTON, next_rect, border_radius=6)

                self.screen.blit(self.font.render("◀ Prev", True, theme.TEXT), (prev_rect.x + 8, prev_rect.y + 4))
                self.screen.blit(self.font.render("Next ▶", True, theme.TEXT), (next_rect.x + 8, next_rect.y + 4))

            # ------- UNCLIP -------
            self.screen.set_clip(None)

            # Custom cursor last
            if self._show_custom_cursor and self._cursor_base:
                self._refresh_cursor_scale()
                mx, my = pygame.mouse.get_pos()
                hx, hy = self._cursor_hotspot_scaled
                self.screen.blit(self._cursor_scaled, (mx - hx, my - hy))

            pygame.display.flip()
            clock.tick(60)

    # --- Meter Lord Minigame --- #
    def meter_lord_minigame(player, duration_sec=20):
        arena = pygame.Rect(...)
        p = pygame.Rect(...)

        projectiles = []
        hits = 0
        start = time.time()

        while time.time() - start < duration_sec:
            for event in pygame.event.get():
                if event.type == QUIT: return False

            keys = pygame.key.get_pressed()
            # move p, clamp to arena

            # spawn projectiles on timer
            # move projectiles
            # collision => set_player_hp(player, get_player_hp(player)-dmg)

            # spacebar near boss => hits += 1
            if hits >= 3:
                return True

            # draw arena, player, boss, projectiles
            pygame.display.flip()
            clock.tick(60)

        return True  # survived

    # --- Public API used by game ---
    def say(self, text: str):
        for ln in _clean_text(str(text)):
            self.lines.append(ln)
        self._trim()
        self._render_frame(self._last_prompt)

    def print(self, text: str):
        # Alias for compatibility with older code paths
        self.say(text)

    def read_choice(self, prompt="> "):
        self._last_prompt = prompt
        return self._blocking_choice_loop(prompt)

    def dialogue_wait(self, seconds: float):
        self._wait(seconds, skippable=True)

    def wait(self, seconds: float):
        self._wait(seconds, skippable=False)

    def _wait(self, seconds: float, skippable: bool):
        # A conversation may invoke combat; never skip its presentation timing.
        skippable = skippable and not self.combat.get("active", False)
        if skippable:
            seconds *= preferences.SPEEDS.get(self.dialogue_speed, 1.0)
        end = pygame.time.get_ticks() + int(seconds * 1000)
        clock = pygame.time.Clock()
        self._dialogue_active = skippable
        try:
            while pygame.time.get_ticks() < end:
                if self._handle_special_mode():
                    clock.tick(60)
                    continue
                advance = False
                for e in pygame.event.get():
                    if e.type == pygame.QUIT:
                        raise SystemExit
                    if e.type == pygame.MOUSEWHEEL:
                        self.scroll = max(0, self.scroll + e.y * self._scroll_step)
                    elif e.type == pygame.KEYDOWN:
                        if e.key == pygame.K_PAGEUP:
                            self.scroll += self._scroll_step
                        elif e.key == pygame.K_PAGEDOWN:
                            self.scroll = max(0, self.scroll - self._scroll_step)
                        elif e.key == pygame.K_HOME:
                            self.scroll = 10 ** 9
                        elif e.key == pygame.K_END:
                            self.scroll = 0
                        elif skippable and e.key == pygame.K_SPACE and not getattr(e, "repeat", False):
                            advance = True
                    elif skippable and e.type == pygame.MOUSEBUTTONDOWN and e.button == 1:
                        advance = True
                if advance:
                    # Consume the entire event batch, not a later menu action.
                    break
                self._render_frame(self._last_prompt)
                clock.tick(60)
        finally:
            self._dialogue_active = False

    def clear(self):
        self.lines.clear()
        self.scroll = 0
        self._render_frame(self._last_prompt)
# Batch 9.5E.1 interface foundations
