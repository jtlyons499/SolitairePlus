import json
import pygame
import builtins
from copy import deepcopy
import random as rng
from pathlib import Path
from typing import List, Tuple, Optional
from .combat_intent import CombatIntent, incoming_damage, opening_damage
from .combat_resources import CombatResources, resource_name, weapon_terms
from .class_tactics import ClassTactics, COMBOS
from .enemy_ai import EnemyBrain, personality
from .follower_tactics import PartyTactics, normalize_health, refresh_effect
from .boss_tactics import BossTactics
from .hud import XP_THRESHOLD
from . import inventory_view, preferences, campaign_progress
from .mind_maze import start_mind_maze, try_move, answer_question, get_room, room_art_key

PROJECT_ROOT = Path(__file__).resolve().parent
from .paths import ASSETS, save_directory, resolve_asset
IMAGES = ASSETS / "img"
FONTS  = ASSETS / "fonts"
SFX    = ASSETS / "sfx"
MUSIC = ASSETS / "music"

def music_asset(*parts: str) -> str:
    return str(MUSIC.joinpath(*parts))

# dev saves to ./saves; later you can move to AppData with platformdirs
SAVES = save_directory()
SAVES.mkdir(parents=True, exist_ok=True)
SAVE_FILE = SAVES / "savegame.json"
PREF_FILE = SAVES.parent / "preferences.json"
PREFS = preferences.load(PREF_FILE)

def asset(*parts: str) -> str:
    """Join path parts under /assets and return a string path for pygame."""
    return str(ASSETS.joinpath(*parts))

_LIBERATE_LINES = {}  # {key -> [str, str, ...]}

def load_liberate_dialogue(path="assets/liberate_dialogue.txt"):
    global _LIBERATE_LINES
    _LIBERATE_LINES = {}
    try:
        with open(resolve_asset(path), "r", encoding="utf-8") as f:
            for raw in f:
                line = raw.strip()
                if not line or line.startswith("#"):
                    continue
                if ":" not in line:
                    continue
                key, txt = line.split(":", 1)
                key = key.strip()
                txt = txt.strip()
                if key and txt:
                    _LIBERATE_LINES.setdefault(key, []).append(txt)
    except Exception:
        _LIBERATE_LINES = {}

def get_liberate_line(key, fallback=None):
    arr = _LIBERATE_LINES.get(key) or []
    if arr:
        return rng.choice(arr)
    return fallback or "Thanks for your help."

# ---------- UI Adapter (Console by default; __main__ may swap to Pygame) ----------
import sys, time

class ConsoleUI:
    def say(self, text: str):
        # Write straight to the real stdout so it never loops via patched print()
        sys.__stdout__.write(str(text) + "\n")

    def read_choice(self, prompt="> "):
        return input(prompt).strip().lower()

    def wait(self, seconds: float):
        time.sleep(seconds)

    def clear(self):
        # Optional: clear the terminal between "frames"
        # import os, platform; os.system('cls' if platform.system()=="Windows" else 'clear')
        pass

# Create a default UI now; __main__ may replace it (e.g., with PygameUI)
ui = ConsoleUI()

# Convenience shims that always talk to the active UI
def say(msg):              # NEVER call print() here
    ui.say(msg)

def read_choice(prompt="> "):
    return ui.read_choice(prompt)

def wait(sec: float):
    ui.wait(sec)

def dialogue_wait(sec: float):
    """Advance only presentation delays, never the combat engine's wait calls."""
    if hasattr(ui, "dialogue_wait"):
        ui.dialogue_wait(sec)
    else:
        ui.wait(sec)

def clear():
    ui.clear()

# --- global debug hook (safe in main.py) -----------------
if "DEBUG_SPRITES" not in globals():
    DEBUG_SPRITES = True  # set True so you see the lines; set False to silence

def _dbg(msg: str):
    """Minimal debug printer used by chat/combat helpers."""
    try:
        print(msg)
    except Exception:
        pass
# ---------------------------------------------------------

def get_options():
    # Difficulty remains a gameplay option; presentation settings are profile-local.
    st = globals().get("state")
    opts = st.setdefault("_options", {}) if isinstance(st, dict) else {}
    opts.setdefault("difficulty", "normal")
    opts["music_on"] = PREFS["music"] > 0
    return opts

def apply_preferences():
    if hasattr(ui, "dialogue_speed"):
        ui.dialogue_speed = PREFS["dialogue"]
    if pygame.mixer.get_init():
        pygame.mixer.music.set_volume(PREFS["music"] / 100)
        if SFX_CH: SFX_CH.set_volume(PREFS["sfx"] / 100)
        if getattr(ui, "click_snd", None): ui.click_snd.set_volume(PREFS["sfx"] / 100)

def options_menu():
    while True:
        opts = get_options()
        choices = [("D", "Dialogue: " + PREFS["dialogue"].title()),
                   ("M", f"Music volume: {PREFS['music']}%"),
                   ("S", f"Sound effects: {PREFS['sfx']}%")]
        if hasattr(ui, "screen"):
            choices.append(("F", "Display: " + ("Fullscreen" if PREFS["fullscreen"] else "Windowed")))
        if isinstance(globals().get("state"), dict):
            choices.append(("G", "Difficulty: " + opts["difficulty"].title()))
        key = read_menu("Settings", choices + [("R", "Restore presentation defaults"), ("B", "Back")]).lower()
        if key in ("b", "q"): return
        old_fullscreen = PREFS["fullscreen"]
        if key == "d":
            speeds = list(preferences.SPEEDS)
            choice = read_menu("Dialogue speed", [(str(i+1), v.title()) for i,v in enumerate(speeds)]+[("B","Back")])
            if choice in ("1","2","3","4"): PREFS["dialogue"] = speeds[int(choice)-1]
        elif key in ("m", "s"):
            field = "music" if key == "m" else "sfx"
            if hasattr(ui, "volume_slider"):
                value = ui.volume_slider(field.title()+" volume", PREFS[field])
                if value is not None: PREFS[field] = value
            else:
                choice = read_menu("Volume", [(str(i), f"{i*10}%") for i in range(11)]+[("B","Back")])
                if choice.isdigit() and 0 <= int(choice) <= 10: PREFS[field] = int(choice)*10
        elif key == "f" and hasattr(ui, "screen"):
            PREFS["fullscreen"] = not PREFS["fullscreen"]
        elif key == "g":
            choice = read_menu("Difficulty", [("E","Easy"),("N","Normal"),("H","Hard"),("B","Back")]).lower()
            if choice in ("e","n","h"): opts["difficulty"] = {"e":"easy","n":"normal","h":"hard"}[choice]
        elif key == "r":
            PREFS.update(preferences.DEFAULTS)
        if old_fullscreen != PREFS["fullscreen"] and hasattr(ui, "screen"):
            if not ui.change_display(PREFS["fullscreen"]):
                PREFS["fullscreen"] = old_fullscreen
                say("Display mode could not be changed.")
        apply_preferences()
        try: preferences.save(PREF_FILE, PREFS)
        except OSError: say("Settings could not be saved.")

# --- Audio globals / helpers (module-level) ---
SFX = {}
SFX_CH = None
_AUDIO_READY = False
_SFX_LOADED = False
_music_prev_vol = 1.0

def _init_audio_once():
    """Init mixer/channels and load SFX exactly once, even if mixer was pre-initialized."""
    global SFX_CH, _AUDIO_READY, _SFX_LOADED
    try:
        import pygame
        # If mixer not yet init, init it now (low-latency pre_init optional)
        if not pygame.mixer.get_init():
            try:
                pygame.mixer.pre_init(frequency=44100, size=-16, channels=2, buffer=512)
            except Exception:
                pass
            pygame.mixer.init()
        _AUDIO_READY = True

        # Ensure channels and our dedicated SFX channel exist
        try:
            pygame.mixer.set_num_channels(16)
        except Exception:
            pass
        if SFX_CH is None:
            SFX_CH = pygame.mixer.Channel(14)
        if SFX_CH:
            SFX_CH.set_volume(1.0)

        # Always ensure SFX are loaded at least once
        if not _SFX_LOADED or not SFX:
            init_sfx()          # your loader that calls _load_sfx(...) for each
            _SFX_LOADED = True

        # You can also set a sane default music volume here if you like
        try:
            if pygame.mixer.music.get_volume() == 0:
                pygame.mixer.music.set_volume(0.65)
        except Exception:
            pass

    except Exception:
        _AUDIO_READY = False

def _load_sfx(name, filename):
    try:
        import pygame
        snd = pygame.mixer.Sound(asset("sfx", filename))
        snd.set_volume(1.0)
        SFX[name] = snd
    except Exception:
        SFX[name] = None

def _audio_path_any(folder, base_no_ext):
    """
    Try MP3 first, fall back to WAV so old assets still work.
    base_no_ext should be the filename *without* extension.
    """
    mp3 = asset(folder, f"{base_no_ext}.mp3")
    wav = asset(folder, f"{base_no_ext}.wav")
    try:
        # cheap existence test
        open(mp3, "rb").close()
        return mp3
    except Exception:
        return wav

def _sfx_path(name):
    return _audio_path_any("sfx", name)

def _music_path(name):
    return _audio_path_any("music", name)

def init_sfx():
    _load_sfx("inspect_ok", "inspect_ok.mp3")
    _load_sfx("hit_1", "hit1.mp3")
    _load_sfx("hit_2", "hit2.mp3")
    _load_sfx("hit_3", "hit3.mp3")
    _load_sfx("hurt_1", "hurt1.mp3")
    _load_sfx("hurt_2", "hurt2.mp3")
    _load_sfx("hurt_3", "hurt3.mp3")
    _load_sfx("fight_end", "fight_end.mp3")
    _load_sfx("follower", "follower_join.mp3")
    _load_sfx("pool_start", "pool_start.mp3")
    _load_sfx("pool_end", "pool_end.mp3")
    _load_sfx("coin", "coin.mp3")

def play_sfx(name):
    if not _AUDIO_READY: return
    snd = SFX.get(name)
    if snd and SFX_CH:
        SFX_CH.play(snd)

def play_sfx_any(names):
    if not _AUDIO_READY:
        return
    pool = [SFX.get(n) for n in names if SFX.get(n)]
    if pool and SFX_CH:
        SFX_CH.play(rng.choice(pool))

def duck_music(to=0.35):
    if not _AUDIO_READY: return
    import pygame
    global _music_prev_vol
    _music_prev_vol = pygame.mixer.music.get_volume()
    pygame.mixer.music.set_volume(min(to, PREFS["music"] / 100))

def unduck_music():
    if not _AUDIO_READY: return
    import pygame
    pygame.mixer.music.set_volume(_music_prev_vol)

def read_menu(prompt: str, options: List[Tuple[str, str]]):
    """
    UI-agnostic menu:
    - Pygame: clickable buttons (via ui.read_menu)
    - Console: prints options and waits for input
    Returns chosen key (lowercased).
    """
    if hasattr(ui, "read_menu"):
        return ui.read_menu(prompt, options)

    # Console fallback
    say(prompt)
    for k, label in options:
        say(f"[{k}] {label}")
    return read_choice("> ")

# --- NEW: music helpers (place after the ConsoleUI + shims, before game logic) ---
def _music_try_load_and_play(path: str, loop: bool = False, fade_ms: int = 400):
    """Best-effort music play. Silently no-ops if pygame/mixer is unavailable."""
    try:
        import pygame
        pygame.mixer.music.load(path)
        pygame.mixer.music.set_volume(PREFS["music"] / 100)
        pygame.mixer.music.play(-1 if loop else 0, fade_ms=fade_ms)
        return True
    except Exception:
        return False

def play_special_mode_music(mode_name, app_id=None):
    opts = get_options()
    if not opts.get("music_on", True):
        return

    track = None

    if mode_name == "metro_desktop":
        # Optional desktop idle track
        track = music_asset("computer_desktop.mp3")

        if app_id == "art_studio":
            track = music_asset("art_studio.mp3")
        elif app_id == "solitaire":
            track = music_asset("solitaire.mp3")
        elif app_id == "notes":
            track = music_asset("notes.mp3")
        elif app_id == "limewire":
            track = music_asset("limewire.mp3")

    elif mode_name == "mind_maze":
        track = music_asset("mansion_maze.mp3")

    if track:
        _music_try_load_and_play(track, loop=True, fade_ms=400)

def _music_fadeout(ms: int = 500):
    try:
        import pygame
        pygame.mixer.music.fadeout(ms)
    except Exception:
        pass

def _play_combat_loop():
    """Start looping combat music (unique track in the Impound Lot)."""
    try:
        here = state.get("location")
    except Exception:
        here = None
    path = music_asset("impound.mp3") if here == "IMP" else music_asset("combat.mp3")
    return _music_try_load_and_play(path, loop=True, fade_ms=400) or True

def _end_music(ms: int = 500):
    """Fade out whatever is playing."""
    try:
        _music_fadeout(ms)
        return
    except NameError:
        pass
    try:
        import pygame
        pygame.mixer.music.fadeout(ms)
    except Exception:
        pass

### Other helpers and shit ###
def require_stat(player, stat, minimum, fail_line="liberate_dialogue.txt"):
    val = int(player.get(stat.upper(), 0))
    if val >= int(minimum):
        return True
    print(f"(Requires {stat.upper()} ≥ {minimum}.)")
    _say_from_file(fail_line)
    return False

def _npc_faction(npc: dict) -> str:
    # adapt if you store faction differently
    return (npc.get("faction") or "").upper()  # e.g., "RES", "PMA", "IDL"

def _maybe_say_liberated_line(npc: dict, state: dict):
    loc = state.get("location")
    if not loc or not _is_location_liberated(state, loc):
        return
    pf = player_faction(state)
    nf = _npc_faction(npc)
    # same faction (or treat IDL as wildcard if you prefer)
    if nf and nf == pf:
        _say_from_file("liberate_dialogue.txt")


def _say_from_file(rel_or_name: str = "placeholder.txt"):
    """
    Print a single random, non-empty, non-comment line from assets/<file>.
    Accepts either a bare filename (e.g., 'liberate_dialogue.txt') or a relative path.
    """
    # Normalize into assets/...
    fname = rel_or_name.replace("\\", "/")
    if not fname.startswith("assets/"):
        fname = f"assets/{fname}"

    try:
        with open(resolve_asset(fname), "r", encoding="utf-8") as f:
            lines = [ln.strip() for ln in f.readlines()]
        # skip blanks and comment lines starting with '#'
        choices = [ln for ln in lines if ln and not ln.lstrip().startswith("#")]
        if choices:
            print(rng.choice(choices))
        else:
            print("(They stare at you.)")
    except Exception:
        print("(They stare at you.)")

def _is_location_liberated(state, loc_code):
    if loc_code in ENCOUNTER_GAUNTLETS:
        return campaign_progress.cleared(state, loc_code, ENCOUNTER_GAUNTLETS)
    return bool(state.get("flags", {}).get(f"liberated_{loc_code}", False))

def _maybe_mark_location_liberated(state, loc_code):
    """
    If *all* non-repeatable POIs at loc_code are claimed, mark the location liberated
    and maybe set a global 'all_pois_liberated' when every liberation-eligible location is done.
    """
    if loc_code in ENCOUNTER_GAUNTLETS:
        return  # combat gauntlets alone determine liberation here
    node = WORLD.get(loc_code) or {}
    # Support both "poi" (what you actually use) and "pois" (old name)
    pois = node.get("poi") or node.get("pois", [])

    # treat POIs missing repeatable flag as non-repeatable by default
    remaining = [p for p in pois if not p.get("repeatable")]
    if not remaining:
        return  # nothing to liberate here

    # If any non-repeatable POI isn't claimed yet, bail
    for p in remaining:
        if not _already_claimed(state, loc_code, p.get("id")):
            return

    # Mark location liberated
    flags = state.setdefault("flags", {})
    flags[f"liberated_{loc_code}"] = True

    # OPTIONAL: check if all liberation-eligible locations are done.
    # For now: treat any location with at least one POI as liberation-eligible.
    lib_eligible = [
        code for code, node in WORLD.items()
        if (node.get("poi") or node.get("pois"))
    ]
    if lib_eligible and all(flags.get(f"liberated_{c}", False) for c in lib_eligible):
        flags["all_pois_liberated"] = True

### Spectral Sword ###
def ensure_spectral_sword_weapon(player, state):
    """
    Make Spectral Sword a usable weapon with limited charges (10 total).
    Shows as 'Spectral Sword (N/10)'. Removed when spent.
    """
    name_base = "Spectral Sword"
    weapons = player.setdefault("weapons", [])
    inv = player.setdefault("inventory", [])
    flags = state.setdefault("flags", {})

    # Detect ownership
    has_it = flags.get("sen_reward_sword") or any(
        name_base.lower() in str(i).lower() for i in inv
    )
    # If not owned, purge any stale entry and exit
    if not has_it:
        weapons[:] = [w for w in weapons if not (w.get("name", "").startswith(name_base))]
        return

    # Initialize charges only if this is the first time we've ever seen the sword
    if "spectral_sword_uses" not in state:
        state["spectral_sword_uses"] = 10

    uses = int(state.get("spectral_sword_uses", 0) or 0)

    # If spent, purge weapon entry and exit (inventory removal happens when it shatters on swing)
    if uses <= 0:
        weapons[:] = [w for w in weapons if not (w.get("name", "").startswith(name_base))]

        _remove_item_by_name(inv, "spectral sword")
        return

    # Ensure/update menu label
    label = f"{name_base} ({uses}/10)"
    existing = None
    for w in weapons:
        if w.get("name", "").startswith(name_base):
            existing = w
            break

    if existing is None:
        weapons.append({
            "name": label,
            "kind": "attack",
            "roll": "wis",
            "bonus": 7,
            "magic": True,
            "notes": "Strikes with holy force; uses best of STR/WIS; limited uses."
        })
    else:
        existing["name"] = label  # refresh remaining count in menu text
    # Remove any inventory copy so it no longer appears as a useable item
    _remove_item_by_name(inv, "spectral sword")


### Remove item when uses are exhausted ###
def _remove_item_by_name(inv, name_substr):
    """Remove the first inventory entry that matches name_substr (case-insensitive).
    Supports either string items or dicts with 'name'."""
    name_substr = (name_substr or "").lower()
    for i, it in enumerate(inv or []):
        if isinstance(it, str):
            if name_substr in it.lower():
                inv.pop(i)
                return True
        elif isinstance(it, dict):
            if name_substr in (it.get("name") or "").lower():
                inv.pop(i)
                return True
    return False

# Choose/rotate among a few ambient tracks
AMBIENT_TRACKS = [
    asset("music", "ambient1.mp3"),
    asset("music", "ambient2.mp3"),
    asset("music", "ambient3.mp3"),
    asset("music", "ambient4.mp3"),
]

# Location specific tracks
LOCATION_AMBIENCE = {
    "LCH": music_asset("lumi_chatter.mp3"),
    "DBB": music_asset("dusty_chatter.mp3"),
    "CVS": music_asset("cvs_beeps.mp3"),
    "SHR": music_asset("shire.mp3"),
    "ABA": music_asset("apt_eerie.mp3"),
    "RDC": music_asset("rdc_eerie.mp3"),
    "CHI": music_asset("chicago.mp3"),
    "MCP": music_asset("metro.mp3"),
    "IMP": music_asset("impound.mp3"),
    "FIL": music_asset("fillmore.mp3"),
    "COR": music_asset("circle.mp3")
}

def _play_ambient_for_location(code: str):
    path = LOCATION_AMBIENCE.get(code)
    if path:
        _music_try_load_and_play(path, loop=True, fade_ms=600)
    else:
        _start_ambient()

def _start_ambient():
    try:
        import pygame
        if not pygame.mixer.get_init():
            return
        if not pygame.mixer.music.get_busy():
            _music_try_load_and_play(rng.choice(AMBIENT_TRACKS), loop=True, fade_ms=600)
    except Exception:
        pass

# --- Enemy sprite helpers (prefix + suffix aware) ---------------------------
CLASS_PREFIXES = [
    "Tiny", "Lesser", "Greater", "Enraged", "Elite", "Mini", "Small", "Huge",
    "Giant", "Elder", "Alpha", "Beta", "Gamma", "Omega", "Young", "Old",
    "Boss"
]
CLASS_SUFFIXES = [
    "Boss", "Alpha", "Beta", "Prime", "Champion", "Lord", "King", "Queen"
]


def _strip_class_words(name: str) -> str:
    """Return the base enemy name by removing known prefixes and suffixes."""
    if not name:
        return name
    words = name.split()
    # strip a single leading prefix
    if words and words[0] in CLASS_PREFIXES:
        words = words[1:]
    # strip a single trailing suffix
    if words and words[-1] in CLASS_SUFFIXES:
        words = words[:-1]
    return " ".join(words).strip() or name

def resolve_enemy_sprite_path(enemy: dict, asset_fn) -> str:
    """
    Return the *base* (no extension) path for the enemy art.
    Falls back from class-modified name to real base name.
    """
    disp = (enemy.get("name") or "").strip()
    base = _strip_class_words(disp)
    # build a path WITHOUT extension; the UI loader will try .png/.jpg/.jpeg
    return asset_fn("img", "enemies", f"{base}")
# ---------------------------------------------------------------------------
def _enemy_sprite_path(name: str):
    """
    Return a base path (no extension) for an enemy sprite. We try the original
    name first (spaces/case intact), then a normalized lower_snake_case fallback.
    The pygame UI loader will try .png/.jpg/.jpeg on this base.
    """
    import os
    orig_base = asset("img", "enemies", name)
    norm_base = asset("img", "enemies", name.strip().lower().replace(" ", "_"))

    # If any extension exists for the original, use it; else fall back to normalized.
    for base in (orig_base, norm_base):
        for ext in (".png", ".jpg", ".jpeg"):
            if os.path.exists(base + ext):
                return base
    return norm_base

# Backward-compatability wrapper (remove later)
def _enemy_sprite_path(enemy):
    # Old callers can keep using this name; it now delegates to the new resolver.
    return resolve_enemy_sprite_path(enemy, asset)

# --- intro screen for PyGame ---
def _show_intro_screen(ui_obj):
    try:
        import pygame
        import math
    except Exception:
        return

    if not hasattr(ui_obj, "screen"):
        return

    screen = ui_obj.screen
    W, H = screen.get_size()

    # Load main intro image
    try:
        img = pygame.image.load(asset("img", "intro.png")).convert_alpha()
    except Exception:
        img = None

    # Load logo image (drawn on top)
    try:
        logo = pygame.image.load(asset("img", "logo.png")).convert_alpha()
    except Exception:
        logo = None

    # Start intro music (non-looping)
    intro_path = music_asset("intro.mp3")
    started_music = _music_try_load_and_play(intro_path, loop=False, fade_ms=300)

    # Try to get the exact length of the audio (ms)
    intro_len_ms = None
    if started_music:
        try:
            snd = pygame.mixer.Sound(intro_path)
            intro_len_ms = int(snd.get_length() * 1000)
        except Exception:
            intro_len_ms = None  # fall back to get_busy() polling

    clock = pygame.time.Clock()

    # Scale background intro image once (static)
    if img:
        iw, ih = img.get_size()
        scale = min(W / iw, H / ih)
        sw, sh = int(iw * scale), int(ih * scale)
        img = pygame.transform.smoothscale(img, (sw, sh))

    # Scale logo to 18% of screen width
    if logo:
        lw, lh = logo.get_size()
        max_logo_w = int(W * 0.18)
        if lw > max_logo_w:
            scale = max_logo_w / lw
            logo = pygame.transform.smoothscale(
                logo,
                (int(lw * scale), int(lh * scale))
            )

    fade_ms = 1000
    start = pygame.time.get_ticks()
    skipped = False
    SAFETY_CAP_MS = 120_000  # don't hang forever if a file is weird/looping

    while True:
        for e in pygame.event.get():
            if e.type == pygame.QUIT:
                raise SystemExit
            if e.type in (pygame.KEYDOWN, pygame.MOUSEBUTTONDOWN):
                skipped = True

        now = pygame.time.get_ticks()
        t = now - start

        # Fade-in alpha for both images
        alpha = max(0, min(255, int(255 * (t / fade_ms))))

        screen.fill((0, 0, 0))

        # Static intro background
        if img:
            surf = img.copy()
            surf.set_alpha(alpha)
            x = (W - surf.get_width()) // 2
            y = (H - surf.get_height()) // 2
            screen.blit(surf, (x, y))

        # Bobbing logo in bottom area
        if logo:
            logo_surf = logo.copy()
            logo_surf.set_alpha(alpha)

            padding_x = 190  # pixels from left edge
            padding_y = 0   # pixels from bottom edge

            # Base position
            base_lx = padding_x
            base_ly = H - logo_surf.get_height() - padding_y

            # Bobbing offset
            t_sec = t / 1000.0
            bob = int(math.sin(t_sec * 2.0) * 10)  # amplitude 10px, speed 2 rad/s

            lx = base_lx
            ly = base_ly + bob

            screen.blit(logo_surf, (lx, ly))

        pygame.display.flip()
        clock.tick(60)

        # Exit conditions:
        if skipped:
            break

        if intro_len_ms is not None and t >= intro_len_ms:
            break

        if intro_len_ms is None and started_music:
            try:
                if t > 200 and not pygame.mixer.music.get_busy():
                    break
            except Exception:
                pass

        if not started_music and t > SAFETY_CAP_MS:
            break

    _music_fadeout(400)


### Credit Screen ###
def _play_credits_sequence():
    """Final credits after defeating the Meter Lord at the Impound Lot."""
    ui_obj = globals().get("ui", None)
    try:
        import pygame
    except Exception:
        # Console or no pygame: simple text fallback
        print("\n*** LA FIN ***")
        print("Thanks for playing this garbage <3")
        print("I appreciate it.")
        wait(5)
        return

    if not ui_obj or not hasattr(ui_obj, "screen"):
        print("\n*** LA FIN ***")
        print("Thanks for playing this garbage <3")
        print("It means a lot!")
        wait(5)
        return

    screen = ui_obj.screen
    W, H = screen.get_size()

    # Try to load a credits background image
    try:
        bg = pygame.image.load(asset("img", "credits.png")).convert_alpha()
        bw, bh = bg.get_size()
        scale = min(W / bw, H / bh)
        bg = pygame.transform.smoothscale(bg, (int(bw * scale), int(bh * scale)))
    except Exception:
        bg = None

    # Start credits music (non-looping)
    credits_path = music_asset("credits.mp3")
    started_music = _music_try_load_and_play(credits_path, loop=False, fade_ms=500)

    # Simple static text lines
    lines = [
        "",
        "",
        "You faced tyranny, and did not flinch.",
        "You uninstalled ParkMobile, and smiled.",
        "The streets are finally free.",
        "",
        "Thanks for playing <3, here is some placeholder music.",
        "Feel free to chat up Meter Lord, he\'s sad now."
    ]

    clock = pygame.time.Clock()
    font = pygame.font.SysFont(None, 40)
    fade_ms = 1000
    start = pygame.time.get_ticks()
    SAFETY_CAP_MS = 180_000  # 3 minutes max
    skipped = False

    while True:
        for e in pygame.event.get():
            if e.type == pygame.QUIT:
                raise SystemExit
            if e.type in (pygame.KEYDOWN, pygame.MOUSEBUTTONDOWN):
                skipped = True

        now = pygame.time.get_ticks()
        t = now - start
        alpha = max(0, min(255, int(255 * (t / fade_ms))))

        screen.fill((0, 0, 0))

        # Background image
        if bg:
            surf = bg.copy()
            surf.set_alpha(alpha)
            x = (W - surf.get_width()) // 2
            y = (H - surf.get_height()) // 2
            screen.blit(surf, (x, y))

        # Credits text (centered)
        y_offset = H // 3
        for i, line in enumerate(lines):
            text_surf = font.render(line, True, (255, 255, 255))
            text_surf.set_alpha(alpha)
            tx = (W - text_surf.get_width()) // 2
            ty = y_offset + i * 45
            screen.blit(text_surf, (tx, ty))

        pygame.display.flip()
        clock.tick(60)

        if skipped:
            break

        # End when music finishes, if we know the length
        if started_music:
            try:
                if t > 200 and not pygame.mixer.music.get_busy():
                    break
            except Exception:
                pass

        if t > SAFETY_CAP_MS:
            break

    _music_fadeout(600)

# --- Color / style shim (works with or without colorama) ---
try:
    from colorama import init, Fore, Style

    init(autoreset=True)
    COLORAMA_OK = True
except Exception:
    COLORAMA_OK = False


    class _NoColor:
        def __getattr__(self, _): return ""

    Fore = Style = _NoColor()

# ---------- Config / Data ----------

# Color coding
BOLD = "\033[1m"
RED = "\033[91m"
RESET = "\033[0m"

TITLE_SLEEP = 0.2

def compute_damage(primary_stat, lvl, roll, attack_roll):
    """
    Keep early fights longer and reduce late-game snowballing.
    """
    base = max(1, (primary_stat // 3) + (lvl // 2))
    swing = (roll - attack_roll) // 2
    return max(0, base + swing)

# Player classes
CLASSES = {
    "1": {
        "name": "Mage",
        "description": "You are a mage. Wise, magically powerful, and completely socially inept.",
        "attrs": dict(hp=20, armor=2, STR=2, DEX=2, STAM=2, INT=10, WIS=9, CHR=1, lvl=1),
        "weapons": [
            {"name": "Silver Staff", "kind": "attack", "stat": "INT", "roll": "int",
             "effect": {"enemy_int_mod": -3, "duration_turns": 2}},
            {"name": "Evil Red Magic Bolt", "kind": "attack", "stat": "INT", "roll": "int"},
            {"name": "Blast of Oxy", "kind": "support", "heal": 5}
        ],
        "levelup_weights": [("INT", 3.0), ("WIS", 2.0), ("DEX", 1.0), ("STAM", 1.0), ("STR", 0.6), ("CHR", 0.4)],
    },
    "2": {
        "name": "Rogue",
        "description": "You are a rogue. Cunning, quick with daggers, and nearly incapable of trusting others.",
        "attrs": dict(hp=20, armor=5, STR=3, DEX=8, STAM=7, INT=6, WIS=2, CHR=10, lvl=1),
        "weapons": [
            {"name": "Silver Dagger", "kind": "attack", "stat": "DEX", "roll": "str"},
            {"name": "Dirty Pocketknife", "kind": "attack", "stat": "STAM", "roll": "str"},
            {"name": "Stinky Bomb", "kind": "support", "effect": {"enemy_dex_mod": -2, "duration_turns": 2}}
        ],
        "levelup_weights": [("DEX", 3.0), ("CHR", 1.5), ("STAM", 1.2), ("INT", 1.0), ("STR", 0.8), ("WIS", 0.5)],
    },
    "3": {
        "name": "Knight",
        "description": "You are a knight. Strong, heavily armored, physically slow, and fiercely loyal.",
        "attrs": dict(hp=30, armor=8, STR=9, DEX=3, STAM=8, INT=3, WIS=6, CHR=4, lvl=1),
        "weapons": [
            {"name": "Steel Whip", "kind": "attack", "stat": "STR", "roll": "str"},
            {"name": "Shield Slash", "kind": "attack", "stat": "STAM", "roll": "stam",
             "effect": {"enemy_str_mod": -1, "duration_turns": 2}},
            {"name": "Knight’s Pledge", "kind": "support", "effect": {"usr_armor_mod": +2, "duration_turns": 3}}
        ],
        "levelup_weights": [("STR", 2.5), ("STAM", 2.0), ("WIS", 1.2), ("DEX", 1.0), ("INT", 0.6), ("CHR", 0.6)],
    },
    "4": {
        "name": "Thief",
        "description": "You are a thief. Sleight of hand, sleeping in dumpsters, and always willing to bolt.",
        "attrs": dict(hp=22, armor=3, STR=4, DEX=10, STAM=6, INT=5, WIS=3, CHR=5, lvl=1),
        "weapons": [
            {"name": "Rusty Blade", "kind": "attack", "stat": "DEX", "roll": "dex"},
            {"name": "Spikey Ball on a Stick", "kind": "attack", "stat": "DEX", "roll": "dex",
             "effect": {"enemy_int_mod": -1, "duration_turns": 2}},
            {"name": "Pocket Sand", "kind": "support", "effect": {"enemy_dex_mod": -3, "duration_turns": 2}}
        ],
        "levelup_weights": [("DEX", 2.6), ("STAM", 1.5), ("INT", 1.2), ("CHR", 1.0), ("STR", 0.9), ("WIS", 0.6)],
    },
    "5": {
        "name": "Dandy",
        "description": "You are a dandy. The fop above all other fops. Charming, nimble, and terrified of physical fights.",
        "attrs": dict(hp=18, armor=2, STR=2, DEX=8, STAM=4, INT=5, WIS=4, CHR=10, lvl=1),
        "weapons": [
            {"name": "Doff Cap", "kind": "attack", "stat": "DEX", "roll": "dex"},
            {"name": "Snide Quip", "kind": "attack", "stat": "CHR", "roll": "chr",
             "effect": {"enemy_wis_mod": -2, "duration_turns": 2}},
            {"name": "Dandy Dance", "kind": "support",
             "effect": {"enemy_str_mod": -2, "enemy_dex_mod": -1, "duration_turns": 2}}
        ],
        "levelup_weights": [("CHR", 2.8), ("DEX", 1.7), ("INT", 1.2), ("WIS", 1.0), ("STAM", 0.8), ("STR", 0.5)],
    }
}

def get_skill(player, stat_key, skill_name):
    return int(((player.get("skills") or {}).get(stat_key, {}) or {}).get(skill_name, 0))

def add_skill_point(player, stat_key, skill_name):
    player.setdefault("skills", {}).setdefault(stat_key, {}).setdefault(skill_name, 0)
    player["skills"][stat_key][skill_name] += 1

def open_metro_computer(player, state, poi=None):
    if not hasattr(ui, "run_special_mode"):
        return
    state["mode"] = "metro_desktop"
    state["metro_desktop"] = {
        "selected_icon": None,
        "open_app": None,
        "app_window_rect": pygame.Rect(140, 70, 900, 620),
        "dragging_window": False,
        "drag_offset": (0, 0),
    }
    try:
        ui.run_special_mode(state, {
            "draw_metro_desktop": draw_metro_desktop,
            "handle_metro_desktop_click": handle_metro_desktop_click,
            "handle_metro_desktop_window_click": handle_metro_desktop_window_click,
            "draw_mind_maze": draw_mind_maze,
            "answer_question": answer_question,
            "try_move": try_move,
        })
    finally:
        state["mode"] = None
        state.pop("metro_desktop", None)
        state.pop("mind_maze", None)
        _play_ambient_for_location(state["location"])


def _desktop_music_once(state, mode, app=None):
    desktop = state.setdefault("metro_desktop", {})
    key = (mode, app)
    if desktop.get("music_key") != key:
        desktop["music_key"] = key
        play_special_mode_music(mode, app)


def draw_metro_desktop(screen, state):
    w, h = screen.get_size()

    # Wallpaper
    try:
        wallpaper = pygame.image.load(asset("img", "computer", "metro_desktop_wallpaper.png")).convert()
        wallpaper = pygame.transform.smoothscale(wallpaper, (w, h))
        screen.blit(wallpaper, (0, 0))
    except Exception:
        screen.fill((0, 128, 128))

    font = pygame.font.SysFont("Arial", 18)
    mouse_pos = pygame.mouse.get_pos()

    open_app = state.get("metro_desktop", {}).get("open_app")
    _desktop_music_once(state, "metro_desktop", open_app)
    if open_app:
        draw_desktop_app_window(screen, state, open_app)

    for i, icon in enumerate(METRO_DESKTOP_ICONS):
        col = i // DESKTOP_ICON_COLUMNS
        row = i % DESKTOP_ICON_COLUMNS

        x = DESKTOP_ICON_START_X + col * DESKTOP_ICON_SPACING_X
        y = DESKTOP_ICON_START_Y + row * DESKTOP_ICON_SPACING_Y

        rect = pygame.Rect(x, y, icon["w"], icon["h"])

        selected = state.get("metro_desktop", {}).get("selected_icon") == icon["id"]
        if selected:
            pygame.draw.rect(screen, (0, 0, 128), rect)

        if rect.collidepoint(mouse_pos) and not selected:
            pygame.draw.rect(screen, (180, 220, 255), rect, 1)

        draw_w = 32
        draw_h = 32
        try:
            img = pygame.image.load(icon["img"]).convert_alpha()
            scale = 2
            draw_w = int(icon["icon_w"] * scale)
            draw_h = int(icon["icon_h"] * scale)
            img = pygame.transform.scale(img, (draw_w, draw_h))
            ix = rect.x + (rect.w - draw_w) // 2
            iy = rect.y
            screen.blit(img, (ix, iy))
        except Exception:
            fallback = pygame.Rect(
                rect.x + (rect.w - 32) // 2,
                rect.y,
                32,
                32
            )
            pygame.draw.rect(screen, (210, 210, 210), fallback)
            pygame.draw.rect(screen, (40, 40, 40), fallback, 2)

        label = font.render(icon["label"], True, (255, 255, 255))
        lx = rect.x + (rect.w - label.get_width()) // 2
        ly = rect.y + draw_h + 12
        screen.blit(label, (lx, ly))

    # Taskbar image overlay
    try:
        taskbar = pygame.image.load(asset("img", "computer", "metro_taskbar.png")).convert_alpha()
        taskbar_h = taskbar.get_height()
        taskbar = pygame.transform.smoothscale(taskbar, (w, taskbar_h))
        screen.blit(taskbar, (0, h - taskbar_h))
    except Exception:
        pygame.draw.rect(screen, (192, 192, 192), (0, h - 40, w, 40))
        pygame.draw.rect(screen, (30, 30, 30), (0, h - 40, w, 40), 2)

        start_rect = pygame.Rect(8, h - 34, 90, 28)
        pygame.draw.rect(screen, (220, 220, 220), start_rect)
        pygame.draw.rect(screen, (30, 30, 30), start_rect, 2)

        start_text = font.render("Start", True, (0, 0, 0))
        screen.blit(start_text, (start_rect.x + 22, start_rect.y + 5))

    open_app = state.get("metro_desktop", {}).get("open_app")
    if open_app:
        draw_desktop_app_window(screen, state, open_app)

def handle_metro_desktop_click(pos, state):
    desktop = state.setdefault("metro_desktop", {})

    if desktop.get("open_app"):
        if handle_metro_desktop_window_click(pos, state):
            return

    now = pygame.time.get_ticks()

    last_click_time = desktop.get("last_click_time", 0)
    last_click_icon = desktop.get("last_click_icon")

    for i, icon in enumerate(METRO_DESKTOP_ICONS):
        col = i // DESKTOP_ICON_COLUMNS
        row = i % DESKTOP_ICON_COLUMNS

        x = DESKTOP_ICON_START_X + col * DESKTOP_ICON_SPACING_X
        y = DESKTOP_ICON_START_Y + row * DESKTOP_ICON_SPACING_Y
        rect = pygame.Rect(x, y, icon["w"], icon["h"])

        if rect.collidepoint(pos):
            desktop["selected_icon"] = icon["id"]

            double_click = (
                last_click_icon == icon["id"] and
                (now - last_click_time) <= 400
            )

            desktop["last_click_icon"] = icon["id"]
            desktop["last_click_time"] = now

            if double_click:
                if icon["id"] == "mind_maze":
                    state["mode"] = "mind_maze"
                    state["mind_maze"] = start_mind_maze()
                else:
                    desktop["open_app"] = icon["id"]

                    #start "program" specific state
                    if icon["id"] == "notes":
                        desktop.setdefault("notes_text", "")

                    elif icon["id"] == "art_studio":
                        desktop.setdefault("drawing_art", False)
                        desktop.setdefault("last_art_pos", None)
                        desktop.setdefault("art_color", (0, 0, 0))
                        desktop.setdefault("art_tool", "brush")
                        desktop.setdefault("art_brush_size", 3)
            return

    desktop["selected_icon"] = None

def handle_metro_desktop_window_click(pos, state):
    desktop = state.get("metro_desktop", {})
    frame = desktop.get("window_rects")
    if not frame:
        return False

    if frame["close"].collidepoint(pos):
        desktop["open_app"] = None
        desktop["dragging_window"] = False
        return True

    if frame["title_bar"].collidepoint(pos):
        desktop["dragging_window"] = True
        rect = desktop.get("app_window_rect")
        if rect:
            desktop["drag_offset"] = (pos[0] - rect.x, pos[1] - rect.y)
        return True

    return False

def draw_mind_maze(screen, state):
    mm = state.get("mind_maze")
    if not mm:
        screen.fill((20, 20, 40))
        return

    _desktop_music_once(state, "mind_maze")

    screen.fill((230, 230, 230))

    font_title = pygame.font.SysFont("Courier New", 42, bold=True)
    font_q = pygame.font.SysFont("Courier New", 24, bold=True)
    font_small = pygame.font.SysFont("Courier New", 18)
    font_btn = pygame.font.SysFont("Courier New", 22, bold=True)

    W, H = screen.get_size()

    banner_h = 140
    top_pad = banner_h + 16

    # Layout
    left_col_w = 280
    gap = 20

    difficulty_rect = pygame.Rect(20, top_pad, 180, 36)
    mm["difficulty_rect"] = difficulty_rect

    pygame.draw.rect(screen, (245, 245, 245), difficulty_rect)
    pygame.draw.rect(screen, (0, 0, 0), difficulty_rect, 2)
    diff_txt = font_small.render(f"Difficulty: {mm.get('difficulty', 1)}", True, (0, 0, 0))
    screen.blit(diff_txt, (difficulty_rect.x + 10, difficulty_rect.y + 8))

    map_rect = pygame.Rect(20, top_pad + 50, 220, 220)
    nav_rect = pygame.Rect(20, top_pad + 310, 240, 140)

    status_rect = pygame.Rect(left_col_w, top_pad, W - left_col_w - 40, 36)
    art_rect = pygame.Rect(left_col_w, top_pad + 44, W - left_col_w - 40, 440)
    question_rect = pygame.Rect(left_col_w, top_pad + 500, W - left_col_w - 40, 72)

    ans_a = pygame.Rect(left_col_w + 20, top_pad + 590, 470, 62)
    ans_b = pygame.Rect(left_col_w + 520, top_pad + 590, 470, 62)
    ans_c = pygame.Rect(left_col_w + 20, top_pad + 665, 470, 62)
    ans_d = pygame.Rect(left_col_w + 520, top_pad + 665, 470, 62)

    mm["ui_rects"] = {
        "map": map_rect,
        "nav": nav_rect,
        "art": art_rect,
        "question": question_rect,
        "answers": [ans_a, ans_b, ans_c, ans_d],
    }

    # Banner
    try:
        banner = pygame.image.load(asset("img", "computer", "mansion_maze_banner.png")).convert_alpha()
        banner = pygame.transform.smoothscale(banner, (W, 140))
        screen.blit(banner, (0, 0))
    except Exception:
        title = font_title.render("Mansion Maze", True, (0, 0, 0))
        screen.blit(title, (30, 25))

    # Room art panel
    pygame.draw.rect(screen, (240, 240, 240), art_rect)
    pygame.draw.rect(screen, (0, 0, 0), art_rect, 2)

    current_room = get_room(mm, mm["player_row"], mm["player_col"])
    art_key = room_art_key(current_room) if current_room else "dead_end"
    img_path = asset("img", "computer", "mansion_rooms", f"{art_key}.png")

    try:
        room_img = pygame.image.load(img_path).convert_alpha()
        room_img = pygame.transform.smoothscale(room_img, (art_rect.w, art_rect.h))
        screen.blit(room_img, art_rect.topleft)
    except Exception:
        fallback = font_q.render(art_key, True, (60, 60, 60))
        screen.blit(fallback, (art_rect.x + 30, art_rect.y + 30))

    # Status (drawn in own , so 'door stays locked' type outputs don't insersect with art)
    pygame.draw.rect(screen, (230, 230, 230), status_rect)
    pygame.draw.rect(screen, (80, 80, 80), status_rect, 1)

    status = font_small.render(mm.get("status", ""), True, (0, 0, 0))
    screen.blit(status, (status_rect.x + 10, status_rect.y + 8))

    # Minimap
    pygame.draw.rect(screen, (240, 240, 240), map_rect)
    pygame.draw.rect(screen, (0, 0, 0), map_rect, 2)

    cell_size = 38
    offset_x = map_rect.x + 12
    offset_y = map_rect.y + 12

    for r in range(mm["rows"]):
        for c in range(mm["cols"]):
            room = mm["grid"][r][c]
            if not room["revealed"]:
                continue

            x = offset_x + c * (cell_size + 4)
            y = offset_y + r * (cell_size + 4)
            rect = pygame.Rect(x, y, cell_size, cell_size)

            color = (200, 0, 0)
            if r == mm["exit_row"] and c == mm["exit_col"]:
                color = (0, 150, 0)

            pygame.draw.rect(screen, color, rect)

            if r == mm["player_row"] and c == mm["player_col"]:
                pygame.draw.rect(screen, (0, 0, 0), rect)
            elif r == mm["exit_row"] and c == mm["exit_col"]:
                pygame.draw.rect(screen, (0, 150, 0), rect)
            else:
                pygame.draw.rect(screen, (200, 0, 0), rect)

    # Movement buttons
    up_rect = pygame.Rect(95, 430, 90, 42)
    down_rect = pygame.Rect(95, 530, 90, 42)
    left_rect = pygame.Rect(20, 480, 90, 42)
    right_rect = pygame.Rect(170, 480, 90, 42)

    mm["move_rects"] = {
        "up": up_rect,
        "down": down_rect,
        "left": left_rect,
        "right": right_rect,
    }

    try:
        arrow_up_img = pygame.image.load(asset("img", "computer", "mansion_ui", "arrow_up.png")).convert_alpha()
        arrow_down_img = pygame.image.load(asset("img", "computer", "mansion_ui", "arrow_down.png")).convert_alpha()
        arrow_left_img = pygame.image.load(asset("img", "computer", "mansion_ui", "arrow_left.png")).convert_alpha()
        arrow_right_img = pygame.image.load(asset("img", "computer", "mansion_ui", "arrow_right.png")).convert_alpha()
    except Exception:
        arrow_up_img = arrow_down_img = arrow_left_img = arrow_right_img = None

    arrow_imgs = {
        "up": arrow_up_img,
        "down": arrow_down_img,
        "left": arrow_left_img,
        "right": arrow_right_img,
    }

    for direction, rect in mm["move_rects"].items():
        img = arrow_imgs.get(direction)
        if img:
            scaled = pygame.transform.smoothscale(img, (rect.w, rect.h))
            screen.blit(scaled, rect.topleft)
        else:
            pygame.draw.rect(screen, (245, 245, 245), rect)
            pygame.draw.rect(screen, (0, 0, 0), rect, 2)
            txt = font_btn.render(direction.upper(), True, (0, 0, 0))
            screen.blit(txt, (rect.x + (rect.w - txt.get_width()) // 2,
                              rect.y + (rect.h - txt.get_height()) // 2))

    # Question panel
    pygame.draw.rect(screen, (240, 240, 240), question_rect)
    pygame.draw.rect(screen, (0, 0, 0), question_rect, 2)

    if mm.get("question"):
        prefix = (mm.get("question_type") or "trivia").upper() + ": "
        q_text = prefix + mm["question"]
    else:
        q_text = "Click a direction to move."
    q_surf = font_q.render(q_text, True, (0, 0, 0))
    screen.blit(q_surf, (question_rect.x + 20, question_rect.y + 30))

    # Answer buttons
    answer_boxes = [ans_a, ans_b, ans_c, ans_d]
    opts = mm.get("question_options", [])
    mm["answer_rects"] = []

    for i, rect in enumerate(answer_boxes):
        if i < len(opts):
            pygame.draw.rect(screen, (245, 245, 245), rect)
            pygame.draw.rect(screen, (0, 0, 0), rect, 2)
            txt = font_q.render(opts[i], True, (0, 0, 0))
            screen.blit(txt, (rect.x + 20, rect.y + 24))
            mm["answer_rects"].append((rect, opts[i]))
        else:
            pygame.draw.rect(screen, (235, 235, 235), rect)
            pygame.draw.rect(screen, (120, 120, 120), rect, 1)

    back_rect = pygame.Rect(20, H - 58, 160, 42)
    mm["back_rect"] = back_rect

    pygame.draw.rect(screen, (245, 245, 245), back_rect)
    pygame.draw.rect(screen, (0, 0, 0), back_rect, 2)

    back_txt = font_btn.render("BACK", True, (0, 0, 0))
    screen.blit(
        back_txt,
        (
            back_rect.x + (back_rect.w - back_txt.get_width()) // 2,
            back_rect.y + (back_rect.h - back_txt.get_height()) // 2,
        )
    )

def draw_fake_win95_window(screen, title, rect):
    font = pygame.font.SysFont("Arial", 16)

    # outer window
    pygame.draw.rect(screen, (192, 192, 192), rect)
    pygame.draw.rect(screen, (255, 255, 255), rect, 2)
    pygame.draw.rect(screen, (80, 80, 80), rect, 1)

    # title bar
    title_bar = pygame.Rect(rect.x, rect.y, rect.w, 28)
    pygame.draw.rect(screen, (0, 0, 128), title_bar)

    title_surf = font.render(title, True, (255, 255, 255))
    screen.blit(title_surf, (rect.x + 8, rect.y + 6))

    # top-right buttons
    btn_w = 22
    gap = 4
    close_rect = pygame.Rect(rect.right - btn_w - 6, rect.y + 3, btn_w, 20)
    max_rect   = pygame.Rect(close_rect.x - btn_w - gap, rect.y + 3, btn_w, 20)
    min_rect   = pygame.Rect(max_rect.x - btn_w - gap, rect.y + 3, btn_w, 20)

    for r, label in [(min_rect, "_"), (max_rect, "□"), (close_rect, "X")]:
        pygame.draw.rect(screen, (192, 192, 192), r)
        pygame.draw.rect(screen, (0, 0, 0), r, 1)
        txt = font.render(label, True, (0, 0, 0))
        screen.blit(txt, (r.x + 6, r.y + 1))

    content_rect = pygame.Rect(rect.x + 8, rect.y + 36, rect.w - 16, rect.h - 44)
    pygame.draw.rect(screen, (255, 255, 255), content_rect)

    return {
        "window": rect,
        "title_bar": title_bar,
        "min": min_rect,
        "max": max_rect,
        "close": close_rect,
        "content": content_rect,
    }

def draw_trash_app(screen, state, content_rect):
    font = pygame.font.SysFont("Arial", 16)

    fake_files = [
        ("taxes_final_FINAL.doc", asset("img", "computer", "word_tiny.png")),
        ("meterlord_plan.txt", asset("img", "computer", "notes_tiny.png")),
        ("cats.png", asset("img", "computer", "image_tiny.png")),
    ]

    y = content_rect.y + 10
    for name, icon_path in fake_files:
        try:
            icon_img = pygame.image.load(icon_path).convert_alpha()
            icon_img = pygame.transform.scale(icon_img, (16, 16))
            screen.blit(icon_img, (content_rect.x + 10, y + 4))
        except Exception:
            icon_rect = pygame.Rect(content_rect.x + 10, y + 4, 16, 16)
            pygame.draw.rect(screen, (220, 220, 220), icon_rect)
            pygame.draw.rect(screen, (0, 0, 0), icon_rect, 1)

        label = font.render(name, True, (0, 0, 0))
        screen.blit(label, (content_rect.x + 34, y + 2))
        y += 26

def draw_solitaire_app(screen, state, content_rect):
    try:
        img = pygame.image.load(asset("img", "computer", "solitaire_window.png")).convert_alpha()
        img = pygame.transform.smoothscale(img, (content_rect.w, content_rect.h))
        screen.blit(img, content_rect.topleft)
    except Exception:
        font = pygame.font.SysFont("Arial", 20)
        msg = font.render("Cannot start a round without valid product key.", True, (0, 0, 0))
        screen.blit(msg, (content_rect.x + 20, content_rect.y + 20))

def draw_notes_app(screen, state, content_rect):
    desktop = state.setdefault("metro_desktop", {})
    text = desktop.get("notes_text", "")

    pygame.draw.rect(screen, (255, 255, 255), content_rect)
    pygame.draw.rect(screen, (0, 0, 0), content_rect, 1)

    font = pygame.font.SysFont("Courier New", 18)

    lines = text.split("\n")
    x = content_rect.x + 10
    y = content_rect.y + 10
    line_h = font.get_height() + 4

    for line in lines:
        surf = font.render(line, True, (0, 0, 0))
        screen.blit(surf, (x, y))
        y += line_h

def draw_limewire_app(screen, state, content_rect):
    try:
        img = pygame.image.load(asset("img", "computer", "limewire_window.png")).convert_alpha()
        img = pygame.transform.smoothscale(img, (content_rect.w, content_rect.h))
        screen.blit(img, content_rect.topleft)
    except Exception:
        font = pygame.font.SysFont("Arial", 20)
        msg = font.render("Limewire mockup missing.", True, (0, 0, 0))
        screen.blit(msg, (content_rect.x + 20, content_rect.y + 20))

def draw_art_studio_app(screen, state, content_rect):
    desktop = state.setdefault("metro_desktop", {})

    toolbar_rect = pygame.Rect(content_rect.x, content_rect.y, 90, content_rect.h)
    canvas_rect = pygame.Rect(content_rect.x + 90, content_rect.y, content_rect.w - 90, content_rect.h)

    desktop["art_toolbar_rect"] = toolbar_rect
    desktop["art_canvas_rect"] = canvas_rect

    pygame.draw.rect(screen, (212, 212, 212), toolbar_rect)
    pygame.draw.rect(screen, (0, 0, 0), toolbar_rect, 1)

    font = pygame.font.SysFont("Arial", 14)

    brush_rect = pygame.Rect(toolbar_rect.x + 10, toolbar_rect.y + 10, 70, 28)
    eraser_rect = pygame.Rect(toolbar_rect.x + 10, toolbar_rect.y + 46, 70, 28)
    clear_rect = pygame.Rect(toolbar_rect.x + 10, toolbar_rect.y + 82, 70, 28)

    desktop["art_brush_rect"] = brush_rect
    desktop["art_eraser_rect"] = eraser_rect
    desktop["art_clear_rect"] = clear_rect

    tool_buttons = [
        (brush_rect, "Brush", desktop.get("art_tool") == "brush"),
        (eraser_rect, "Eraser", desktop.get("art_tool") == "eraser"),
        (clear_rect, "Clear", False),
    ]

    for rect, label, selected in tool_buttons:
        pygame.draw.rect(screen, (255, 255, 255), rect)
        pygame.draw.rect(screen, (0, 0, 0), rect, 1)
        if selected:
            pygame.draw.rect(screen, (0, 0, 128), rect, 2)
        screen.blit(font.render(label, True, (0, 0, 0)), (rect.x + 8, rect.y + 6))

    # Brush size buttons
    size_y = toolbar_rect.y + 130
    size_rects = [
        (pygame.Rect(toolbar_rect.x + 10, size_y, 20, 20), 2),
        (pygame.Rect(toolbar_rect.x + 35, size_y, 20, 20), 4),
        (pygame.Rect(toolbar_rect.x + 60, size_y, 20, 20), 8),
    ]
    desktop["art_size_rects"] = size_rects

    for r, size in size_rects:
        pygame.draw.rect(screen, (255, 255, 255), r)
        pygame.draw.rect(screen, (0, 0, 0), r, 1)
        if desktop.get("art_brush_size", 3) == size:
            pygame.draw.rect(screen, (0, 0, 128), r, 2)

        cx, cy = r.center
        pygame.draw.circle(screen, (0, 0, 0), (cx, cy), max(1, size // 2))

    # Color palette
    colors = [
        (0, 0, 0),
        (255, 0, 0),
        (0, 120, 255),
        (0, 180, 0),
        (255, 255, 0),
        (255, 128, 0),
    ]

    color_rects = []
    cy = toolbar_rect.y + 175
    for i, color in enumerate(colors):
        r = pygame.Rect(toolbar_rect.x + 10, cy + i * 28, 24, 24)
        pygame.draw.rect(screen, color, r)
        pygame.draw.rect(screen, (0, 0, 0), r, 1)
        if desktop.get("art_color") == color and desktop.get("art_tool") == "brush":
            pygame.draw.rect(screen, (255, 255, 255), r, 3)
        color_rects.append((r, color))

    desktop["art_color_rects"] = color_rects

    canvas = desktop.get("art_canvas")
    if canvas is None or canvas.get_size() != (canvas_rect.w, canvas_rect.h):
        new_canvas = pygame.Surface((canvas_rect.w, canvas_rect.h))
        new_canvas.fill((255, 255, 255))

        if canvas is not None:
            old_w, old_h = canvas.get_size()
            copy_w = min(old_w, canvas_rect.w)
            copy_h = min(old_h, canvas_rect.h)
            new_canvas.blit(canvas, (0, 0), (0, 0, copy_w, copy_h))

        canvas = new_canvas
        desktop["art_canvas"] = canvas

    screen.blit(canvas, canvas_rect.topleft)
    pygame.draw.rect(screen, (0, 0, 0), canvas_rect, 1)

def draw_desktop_app_window(screen, state, app_id):

    desktop = state.setdefault("metro_desktop", {})
    rect = desktop.get("app_window_rect")

    if rect is None:
        rect = pygame.Rect(140, 70, 900, 620)
        desktop["app_window_rect"] = rect

    titles = {
        "trash": "Trash",
        "notes": "Notes",
        "limewire": "Limewire",
        "solitaire": "Solitaire",
        "art_studio": "Art Studio",
    }

    frame = draw_fake_win95_window(screen, titles.get(app_id, "Application"), rect)

    if app_id == "trash":
        draw_trash_app(screen, state, frame["content"])
    elif app_id == "notes":
        draw_notes_app(screen, state, frame["content"])
    elif app_id == "limewire":
        draw_limewire_app(screen, state, frame["content"])
    elif app_id == "solitaire":
        draw_solitaire_app(screen, state, frame["content"])
    elif app_id == "art_studio":
        draw_art_studio_app(screen, state, frame["content"])

    state.setdefault("metro_desktop", {})["window_rects"] = frame

# World map
# Zone coloring for the player marker
SAFE_ZONES = {"COR", "MCP", "LCH", "CVS", "ABA", "SHR", "FIL"}  # green
WARN_ZONES = {"DBB", "RDC", "CHI"}  # yellow/orange
BAD_ZONES = {"IMP"}  # red

# Render size for mini map
GRID_ROWS, GRID_COLS = 9, 9

FACTIONS = {
    "PMA": "Parking Meter Association",
    "RES": "The Resistance",
    "IDL": "The Idlers"
}

FACTION_RELATION = {
    ("RES", "RES"): +2,  # friendly
    ("PMA", "PMA"): +2,
    ("IDL", "IDL"): 0,
    ("RES", "PMA"): -3,  # hostile
    ("PMA", "RES"): -3,
    ("RES", "IDL"): 0,
    ("PMA", "IDL"): -1,
    ("IDL", "RES"): 0,
    ("IDL", "PMA"): -1
}

DESKTOP_ICON_COLUMNS = 2
DESKTOP_ICON_START_X = 40
DESKTOP_ICON_START_Y = 40
DESKTOP_ICON_SPACING_X = 130
DESKTOP_ICON_SPACING_Y = 145

METRO_DESKTOP_ICONS = [
    {
        "id": "mind_maze",
        "label": "Mansion Maze",
        "img": asset("img", "computer", "mind_maze.png"),
        "icon_w": 48,
        "icon_h": 48,
        "w": 120,
        "h": 130,
    },
    {
        "id": "trash",
        "label": "Trash",
        "img": asset("img", "computer", "trash.png"),
        "icon_w": 48,
        "icon_h": 48,
        "w": 120,
        "h": 130,
    },
    {
        "id": "notes",
        "label": "Notes",
        "img": asset("img", "computer", "notes.png"),
        "icon_w": 48,
        "icon_h": 48,
        "w": 120,
        "h": 130,
    },
    {
        "id": "solitaire",
        "label": "Pedestal Poker",
        "img": asset("img", "computer", "solitaire.png"),
        "icon_w": 48,
        "icon_h": 48,
        "w": 120,
        "h": 130,
    },
    {
        "id": "limewire",
        "label": "LimeWire",
        "img": asset("img", "computer", "limewire.png"),
        "icon_w": 48,
        "icon_h": 48,
        "w": 120,
        "h": 130,
    },
    {
        "id": "art_studio",
        "label": "Art Studio",
        "img": asset("img", "computer", "art_studio.png"),
        "icon_w": 48,
        "icon_h": 48,
        "w": 120,
        "h": 130,
    },
]

# Enemy dict or whatever
ENEMIES = [
    {
        "name": "Ghost of Christmas Past",
        "base": {"HP": 20, "ARMOR": 2, "STR": 2, "DEX": 4, "STAM": 9, "INT": 5, "WIS": 5, "CHR": 6, "lvl": 1},
        "abilities": [
            {"name": "Jumpscare", "kind": "attack", "stat": "STAM", "roll": "stam"},
            {"name": "Ectoblast", "kind": "attack", "stat": "DEX", "roll": "dex",
             "effect": {"enemy_str_mod": -1, "duration_turns": 2}},
        ],
        "weights": [0.65, 0.35],
        "resists": ["physical"],
        "weak": ["magic"],
    },
    {
        "name": "Parking Violation Paper",
        "base": {"HP": 22, "ARMOR": 3, "STR": 5, "DEX": 5, "STAM": 5, "INT": 4, "WIS": 4, "CHR": 1, "lvl": 1},
        "abilities": [
            {"name": "Ticket Punch", "kind": "attack", "stat": "STR", "roll": "str"},
            {"name": "9PM Meter Check", "kind": "support", "effect": {"enemy_dex_mod": -2, "duration_turns": 2}},
        ],
        "weights": [0.7, 0.3],
        "resists": ["physical"],
        "weak": ["magic"],
    },
    {
        "name": "Yuppie",
        "base": {"HP": 18, "ARMOR": 1, "STR": 5, "DEX": 3, "STAM": 7, "INT": 2, "WIS": 2, "CHR": 1, "lvl": 1},
        "abilities": [
            {"name": "Ramble about Father's Business", "kind": "attack", "stat": "STAM", "roll": "stam"},
            {"name": "Ramble about the Stock Market", "kind": "attack", "stat": "STAM", "roll": "stam",
             "effect": {"enemy_armor_mod": -1, "duration_turns": 2}},
        ],
        "weights": [0.6, 0.4],
        "resists": ["magic"],
        "weak": ["physical"],
    },
    {
        "name": "Hostile Survivor",
        "base": {"HP": 15, "ARMOR": 3, "STR": 6, "DEX": 4, "STAM": 2, "INT": 5, "WIS": 2, "CHR": 1, "lvl": 1},
        "abilities": [
            {"name": "All for Me", "kind": "attack", "stat": "STAM", "roll": "stam"},
            {"name": "Gimme Your Stuff", "kind": "attack", "stat": "STAM", "roll": "stam",
             "effect": {"enemy_armor_mod": -1, "duration_turns": 2}},
        ],
        "weights": [0.5, 0.5],
        "resists": ["magic"],
        "weak": ["physical"],
    },
    {
        "name": "Trash Can Blowing in the Wind",
        "base": {"HP": 13, "ARMOR": 8, "STR": 6, "DEX": 2, "STAM": 2, "INT": 1, "WIS": 1, "CHR": 1, "lvl": 1},
        "abilities": [
            {"name": "I'm Walkin' Here!", "kind": "attack", "stat": "STAM", "roll": "stam"},
            {"name": "Trash Talk", "kind": "attack", "stat": "STAM", "roll": "stam",
             "effect": {"enemy_armor_mod": -1, "duration_turns": 2}},
        ],
        "weights": [0.5, 0.5],
        "resists": ["magic"],
        "weak": ["physical"],
    },
    {
        "name": "Parking Meter",
        "base": {"HP": 7, "ARMOR": 8, "STR": 6, "DEX": 1, "STAM": 4, "INT": 1, "WIS": 1, "CHR": 1, "lvl": 1},
        "abilities": [
            {"name": "Ludicrous Fine", "kind": "attack", "stat": "STR", "roll": "str"},
            {"name": "Eyeballing", "kind": "attack", "stat": "CHR", "roll": "chr",
             "effect": {"enemy_armor_mod": -1, "duration_turns": 2}},
        ],
        "weights": [0.5, 0.5],
        "resists": ["magic"],
        "weak": ["physical"],
    },
    {
        "name": "Green Ghoul",
        "base": {"HP": 5, "ARMOR": 10, "STR": 3, "DEX": 10, "STAM": 10, "INT": 1, "WIS": 1, "CHR": 1, "lvl": 1},
        "abilities": [
            {"name": "Ghoul Grab", "kind": "attack", "stat": "DEX", "roll": "dex"},
            {"name": "Ghoul Climb", "kind": "attack", "stat": "STAM", "roll": "stam",
             "effect": {"enemy_armor_mod": -1, "duration_turns": 2}},
        ],
        "weights": [0.5, 0.5],
        "resists": ["physical"],
        "weak": ["magic"],
    },
    {"name": "Brontus the Educated",
     "unique": True,
     "base": {"HP": 13, "ARMOR": 2, "STR": 1, "DEX": 4, "STAM": 6, "INT": 10, "WIS": 6, "CHR": 3, "lvl": 2},
     "abilities": [
         {"name": "Condescend", "kind": "attack", "stat": "CHR", "roll": "chr"},
         {"name": "Pedantic Push", "kind": "attack", "stat": "INT", "roll": "int",
          "effect": {"enemy_wis_mod": -2, "duration_turns": 2}},
     ],
     "weights": [0.55, 0.45]},

    ### Liberation and Liberate / Gauntlet uniques (RDC) ###
    {
        "name": "Turnstile Tommy",
        "base": {"HP": 26, "ARMOR": 3, "STR": 6, "DEX": 5, "STAM": 7, "INT": 3, "WIS": 2, "CHR": 3, "lvl": 2},
        "abilities": [
            {"name": "Tommy Gun", "kind": "attack", "stat": "STR", "roll": "str"},
            {"name": "Tommy Heal", "kind": "support",
             "effect": {"enemy_dex_mod": -2, "duration_turns": 2}},
        ],
        "weights": [0.7, 0.3],
        "resists": ["physical"],
        "weak": ["magic"],
        "unique": True,
    },
    {
        "name": "Zombified Metro Cop",
        "base": {"HP": 24, "ARMOR": 4, "STR": 5, "DEX": 4, "STAM": 8, "INT": 2, "WIS": 2, "CHR": 1, "lvl": 2},
        "abilities": [
            {"name": "Ticket Check", "kind": "attack", "stat": "STR", "roll": "str"},
            {"name": "Baton", "kind": "support",
             "effect": {"enemy_int_mod": -1, "enemy_wis_mod": -1, "duration_turns": 2}},
        ],
        "weights": [0.65, 0.35],
        "resists": ["physical"],
        "weak": ["magic"],
        "unique": True,
    },
    {
        "name": "Impolite Politician",
        "base": {"HP": 22, "ARMOR": 2, "STR": 3, "DEX": 3, "STAM": 6, "INT": 5, "WIS": 3, "CHR": 7, "lvl": 2},
        "abilities": [
            {"name": "Filibuster", "kind": "attack", "stat": "CHR", "roll": "chr"},
            {"name": "Add More Lanes", "kind": "support",
             "effect": {"enemy_str_mod": -2, "duration_turns": 2}},
        ],
        "weights": [0.5, 0.5],
        "resists": ["magic"],
        "weak": ["physical"],
        "unique": True,
    },
    {
        "name": "Cyborg Lincoln",
        "base": {"HP": 30, "ARMOR": 4, "STR": 7, "DEX": 4, "STAM": 7, "INT": 4, "WIS": 4, "CHR": 5, "lvl": 3},
        "abilities": [
            {"name": "Justice for ALL", "kind": "attack", "stat": "STR", "roll": "str"},
            {"name": "Linking It", "kind": "support",
             "effect": {"enemy_dex_mod": -2, "duration_turns": 3}},
        ],
        "weights": [0.7, 0.3],
        "resists": ["physical"],
        "weak": ["magic"],
        "unique": True,
    },

    # --- CVS gauntlet uniques ---
    {
        "name": "Vampire Stocker",
        "base": {"HP": 24, "ARMOR": 2, "STR": 5, "DEX": 6, "STAM": 6, "INT": 3, "WIS": 3, "CHR": 2, "lvl": 2},
        "abilities": [
            {"name": "Venom", "kind": "attack", "stat": "DEX", "roll": "dex"},
            {"name": "Cape Twirl", "kind": "support",
             "effect": {"enemy_wis_mod": -2, "duration_turns": 2}},
        ],
        "weights": [0.7, 0.3],
        "resists": ["physical"],
        "weak": ["magic"],
        "unique": True,
    },
    {
        "name": "Pharm Tech",
        "base": {"HP": 22, "ARMOR": 2, "STR": 3, "DEX": 4, "STAM": 5, "INT": 6, "WIS": 5, "CHR": 2, "lvl": 2},
        "abilities": [
            {"name": "Glare", "kind": "attack", "stat": "DEX", "roll": "dex"},
            {"name": "Raise Rx Prices", "kind": "attack", "stat": "INT", "roll": "int",
             "effect": {"enemy_str_mod": -1, "enemy_stam_mod": -1, "duration_turns": 2}},
        ],
        "weights": [0.6, 0.4],
        "resists": ["magic"],
        "weak": ["physical"],
        "unique": True,
    },
    {
        "name": "Shampoo Bottle",
        "base": {"HP": 20, "ARMOR": 3, "STR": 2, "DEX": 4, "STAM": 6, "INT": 4, "WIS": 4, "CHR": 1, "lvl": 2},
        "abilities": [
            {"name": "Goop", "kind": "attack", "stat": "INT", "roll": "int"},
            {"name": "Healing Goop", "kind": "support",
             "effect": {"enemy_dex_mod": -1, "enemy_int_mod": -1, "duration_turns": 2}},
        ],
        "weights": [0.5, 0.5],
        "resists": ["magic"],
        "weak": ["physical"],
        "unique": True,
    },
    {
        "name": "Impatient Pharmacist",
        "base": {"HP": 26, "ARMOR": 3, "STR": 4, "DEX": 5, "STAM": 7, "INT": 5, "WIS": 3, "CHR": 1, "lvl": 3},
        "abilities": [
            {"name": "Gaslight", "kind": "attack", "stat": "STAM", "roll": "stam"},
            {"name": "Ignore", "kind": "support",
             "effect": {"enemy_chr_mod": -2, "duration_turns": 3}},
        ],
        "weights": [0.7, 0.3],
        "resists": ["physical"],
        "weak": ["magic"],
        "unique": True,
    },

    # --- Dusty Bones Bar gauntlet uniques ---
    {
        "name": "Biker Dude",
        "base": {"HP": 26, "ARMOR": 3, "STR": 7, "DEX": 4, "STAM": 7, "INT": 2, "WIS": 2, "CHR": 2, "lvl": 3},
        "abilities": [
            {"name": "Brass Knuckles", "kind": "attack", "stat": "STR", "roll": "str"},
            {"name": "Hog Shot", "kind": "support",
             "effect": {"enemy_dex_mod": -2, "duration_turns": 2}},
        ],
        "weights": [0.7, 0.3],
        "resists": ["physical"],
        "weak": ["magic"],
        "unique": True,
    },
    {
        "name": "Sheldon the Skeleton",
        "base": {"HP": 20, "ARMOR": 2, "STR": 4, "DEX": 5, "STAM": 5, "INT": 4, "WIS": 4, "CHR": 3, "lvl": 3},
        "abilities": [
            {"name": "Skeletonian Strike", "kind": "attack", "stat": "DEX", "roll": "dex"},
            {"name": "Morgue Magic", "kind": "attack", "stat": "CHR", "roll": "chr",
             "effect": {"enemy_wis_mod": -2, "duration_turns": 2}},
        ],
        "weights": [0.6, 0.4],
        "resists": ["magic"],
        "weak": ["physical"],
        "unique": True,
    },
    {
        "name": "Mop and Bucket",
        "base": {"HP": 24, "ARMOR": 3, "STR": 3, "DEX": 4, "STAM": 7, "INT": 2, "WIS": 2, "CHR": 1, "lvl": 3},
        "abilities": [
            {"name": "Disinfect", "kind": "attack", "stat": "DEX", "roll": "dex"},
            {"name": "Sweeping Swing", "kind": "support",
             "effect": {"enemy_dex_mod": -2, "duration_turns": 3}},
        ],
        "weights": [0.6, 0.4],
        "resists": ["physical"],
        "weak": ["magic"],
        "unique": True,
    },
    {
        "name": "Jukebox Julie",
        "base": {"HP": 28, "ARMOR": 4, "STR": 6, "DEX": 6, "STAM": 7, "INT": 3, "WIS": 3, "CHR": 4, "lvl": 4},
        "abilities": [
            {"name": "Sunglasses Shift", "kind": "attack", "stat": "DEX", "roll": "dex"},
            {"name": "Leather Jacket Warmth", "kind": "support",
             "effect": {"enemy_chr_mod": -2, "duration_turns": 2}},
        ],
        "weights": [0.7, 0.3],
        "resists": ["physical"],
        "weak": ["magic"],
        "unique": True,
    },

    # --- Impound Lot gauntlet uniques (final) ---
    {
        "name": "Meter Maestro",
        "base": {"HP": 30, "ARMOR": 4, "STR": 5, "DEX": 5, "STAM": 8, "INT": 5, "WIS": 4, "CHR": 4, "lvl": 4},
        "abilities": [
            {"name": "Ticket Tornado", "kind": "attack", "stat": "STAM", "roll": "stam"},
            {"name": "Beep Boop", "kind": "support",
             "effect": {"enemy_str_mod": -2, "duration_turns": 2}},
        ],
        "weights": [0.6, 0.4],
        "resists": ["magic"],
        "weak": ["physical"],
        "unique": True,
    },
    {
        "name": "The Purple Line",
        "base": {"HP": 32, "ARMOR": 3, "STR": 3, "DEX": 3, "STAM": 8, "INT": 6, "WIS": 5, "CHR": 6, "lvl": 4},
        "abilities": [
            {"name": "Almost Done!", "kind": "attack", "stat": "INT", "roll": "int"},
            {"name": "Just Get a Car LOL", "kind": "support",
             "effect": {"enemy_dex_mod": -2, "enemy_wis_mod": -1, "duration_turns": 3}},
        ],
        "weights": [0.5, 0.5],
        "resists": ["magic"],
        "weak": ["physical"],
        "unique": True,
    },
    {
        "name": "Blackbeard, the Meter Pirate",
        "base": {"HP": 34, "ARMOR": 4, "STR": 7, "DEX": 5, "STAM": 8, "INT": 3, "WIS": 3, "CHR": 4, "lvl": 4},
        "abilities": [
            {"name": "My Second Car is a Boat", "kind": "attack", "stat": "STR", "roll": "str"},
            {"name": "Meter Loot", "kind": "attack", "stat": "DEX", "roll": "dex",
             "effect": {"enemy_int_mod": -1, "duration_turns": 2}},
        ],
        "weights": [0.7, 0.3],
        "resists": ["physical"],
        "weak": ["magic"],
        "unique": True,
    },
    {
        "name": "The System",
        "base": {"HP": 40, "ARMOR": 5, "STR": 4, "DEX": 4, "STAM": 9, "INT": 6, "WIS": 6, "CHR": 2, "lvl": 5},
        "abilities": [
            {"name": "Chatbot Support", "kind": "attack", "stat": "INT", "roll": "int"},
            {"name": "Taxes!", "kind": "support",
             "effect": {"enemy_str_mod": -2, "enemy_chr_mod": -2, "duration_turns": 3}},
        ],
        "weights": [0.5, 0.5],
        "resists": ["magic"],
        "weak": ["physical"],
        "unique": True,
    },
    {
        "name": "Meter Lord",
        "base": {"HP": 60, "ARMOR": 6, "STR": 7, "DEX": 5, "STAM": 10, "INT": 7, "WIS": 7, "CHR": 6, "lvl": 6},
        "abilities": [
            {"name": "Tow Truck Tantrum", "kind": "attack", "stat": "INT", "roll": "int"},
            {"name": "Turbo Ticket Twister", "kind": "attack", "stat": "STAM", "roll": "stam",
             "effect": {"enemy_str_mod": -2, "enemy_dex_mod": -2, "duration_turns": 3}},
        ],
        "weights": [0.6, 0.4],
        "resists": ["magic", "physical"],
        "weak": [],  # final boss, no obvious weakness
        "unique": True,
    },
]

# ---------- Rolls / Helpers ----------
GHOST_ITEM_NAMES = ("Smudge Stick", "Ouija Board", "Haunted Mirror", "Holy Water")

def _remove_one_from_inventory(player, item_name):
    inv = player.get("inventory", [])
    for i, it in enumerate(inv):
        if it.get("name") == item_name:
            it["qty"] = it.get("qty", 1) - 1
            if it["qty"] <= 0:
                inv.pop(i)
            return True
    return False

def count_item(player, name, t=None):
    """Return total quantity of an item (matching name and optional type) in inventory."""
    name = name.lower()
    total = 0
    for it in player.get("inventory", []) or []:
        if not isinstance(it, dict):
            continue
        if it.get("name", "").lower() == name and (t is None or it.get("type") == t):
            total += int(it.get("qty", 1))
    return total


def remove_items(player, name, qty, t=None) -> bool:
    """Remove up to `qty` of an item from inventory; return True if fully satisfied."""
    name = name.lower()
    remaining = int(qty)

    inv = player.get("inventory", []) or []
    i = 0
    while i < len(inv) and remaining > 0:
        it = inv[i]
        if isinstance(it, dict) and it.get("name", "").lower() == name and (t is None or it.get("type") == t):
            cur = int(it.get("qty", 1))
            take = min(cur, remaining)
            cur -= take
            remaining -= take
            if cur <= 0:
                inv.pop(i)
                continue
            else:
                it["qty"] = cur
        i += 1

    return remaining == 0


def _give_trinket(player, name):
    inv = player.setdefault("inventory", [])
    inv.append({"name": name, "type": "trinket", "qty": 1})

def _give_attack_item(player, name, hint=None, qty=1):
    inv = player.setdefault("inventory", [])
    item = {"name": name, "type": "attack", "qty": qty}
    if hint: item["hint"] = hint
    inv.append(item)

def _all_sen_items_done(flags):
    return all(flags.get(k) for k in (
        "sen_has_smudge", "sen_has_ouija", "sen_has_mirror", "sen_has_holy"))

# --- Attack pop-up --- #
def _note_attack(ui, move_name: str, hp_delta: int,
                 target_side: str = "enemy",
                 target: Optional[str] = None):

    # prefer explicit 'target=' if provided
    if target is not None:
        target_side = target

    # Format label like (+5) / (-7)
    try:
        val = int(hp_delta)
        label = f"{move_name} ({val:+d})"
    except Exception:
        label = f"{move_name} ({hp_delta})"

    # Push popup (guarded — ui may be None or missing the method)
    if ui and hasattr(ui, "push_attack_note"):
        try:
            ui.push_attack_note(label, target=("ally" if target_side == "ally" else "enemy"), ttl_ms=1000)
        except Exception:
            pass

    # Tiny burst (optional flair)
    kind = "magic" if ("spell" in move_name.lower() or "beam" in move_name.lower()) else "physical"
    if ui and hasattr(ui, "trigger_hit_fx"):
        try:
            ui.trigger_hit_fx(kind=kind,
                              target=("ally" if target_side == "ally" else "enemy"),
                              count=12, ttl=14)
        except Exception:
            pass

def xp_needed(player):
    lvl = int(player.get("lvl", 1))
    # scales ~ quadratically; tweak constants to taste
    return 25 + int( (lvl - 1) ** 2 * 1.6 )

def npc_once(state, npc_key: str) -> bool:
    """
    Returns True the first time you talk to this NPC across sessions, else False.
    """
    seen = state.setdefault("_npc_once", set())
    if npc_key in seen:
        return False
    seen.add(npc_key)
    return True

def _restore_class_badge():
    if hasattr(ui, "set_context_icon"):
        try:
            ui.set_context_icon(asset("img", "classes", f"{state['player']['class'].lower()}.png"))
        except Exception:
            pass

def say_idle_once(npc: dict, state: dict):
    key = npc.get("id") or npc.get("name")
    if not key:
        return

    seen = state.setdefault("_idle_once_seen", set())

    if isinstance(seen, list):
        seen = set(seen)
        state["_idle_once_seen"] = seen

    if key in seen:
        return

    seen.add(key)

    idle = npc.get("idle")
    if idle:
        say(idle)

def player_faction(state):
    if state["flags"].get("resistance_joined"): return "RES"
    if state["flags"].get("pma_joined"): return "PMA"
    return "IDL"

def faction_relation(player_faction, npc_faction):
    if not player_faction or not npc_faction:
        return 0
    return FACTION_RELATION.get((player_faction, npc_faction), 0)

def _init_flags(state):
    state.setdefault("flags", {})
    state["flags"].setdefault("inspect_claimed", set())  # will be serialized as list later

def _flag_key(loc_code, poi_id):
    return f"{loc_code}:{poi_id}"

def _already_claimed(state, loc_code, poi_id):
    claimed = state["flags"].get("inspect_claimed", set())
    return _flag_key(loc_code, poi_id) in claimed

def _mark_claimed(state, loc_code, poi_id):
    state["flags"].setdefault("inspect_claimed", set()).add(_flag_key(loc_code, poi_id))

def roll_pack():
    return {
        "str": rng.randrange(0, 20),
        "dex": rng.randrange(0, 20),
        "stam": rng.randrange(0, 20),
        "int": rng.randrange(0, 20),
        "wis": rng.randrange(0, 20),
        "chr": rng.randrange(0, 20),
        "usr_defense_roll": rng.randrange(0, 5),
        "usr_attack_roll": rng.randrange(0, 5),
    }

def add_persistent_effect(effects_list, source_name, effect_dict, to_user=False):
    if not effect_dict:
        return
    duration = effect_dict.get("duration_turns", 1)
    mods = {k: v for k, v in effect_dict.items() if k.endswith("_mod")}
    if not mods:
        return
    refresh_effect(effects_list, {
        "source": source_name,
        "mods": mods,
        "remaining": duration,
        "to_user": to_user,
    })

def apply_combat_effect(effects, name, effect, *, enemy_cast=False):
    """Route player modifiers by target; enemy templates use enemy_ for their victim."""
    duration = effect.get("duration_turns", 1)
    player_mods = {"duration_turns": duration}
    enemy_mods = {"duration_turns": duration}
    for key, value in effect.items():
        if not key.endswith("_mod"):
            continue
        if enemy_cast and key.startswith("enemy_"):
            player_mods["usr_" + key[6:]] = value
        elif key.startswith("usr_"):
            player_mods[key] = value
        elif key.startswith("enemy_"):
            enemy_mods[key] = value
    add_persistent_effect(effects, name, player_mods, to_user=True)
    add_persistent_effect(effects, name, enemy_mods, to_user=False)


def weapon_damage_type(weapon):
    # Also handles weapons loaded from saves made before damage types were explicit.
    if weapon.get("name") in ("Silver Staff", "Evil Red Magic Bolt"):
        return "magic"
    return weapon.get("type", "physical")


def difficulty_damage(raw, difficulty):
    return int(raw * {"easy": 1.15, "hard": 0.9}.get(difficulty, 1.0))


def calc_current_stats(base_stats, effects_list, for_user=True):
    cur = base_stats.copy()
    for eff in effects_list:
        if eff["to_user"] != for_user:
            continue
        for key, val in eff["mods"].items():
            if key.endswith("_mod"):
                if for_user and key.startswith("usr_"):
                    stat = key.replace("usr_", "").replace("_mod", "").upper()
                    stat = "armor" if stat == "ARMOR" else stat
                    cur[stat] = max(0, cur.get(stat, 0) + val)
                elif (not for_user) and key.startswith("enemy_"):
                    stat = key.replace("enemy_", "").replace("_mod", "").upper()
                    stat = "armor" if stat == "ARMOR" else stat
                    cur[stat] = max(0, cur.get(stat, 0) + val)
    # --- NEW: passive item flags (e.g., Magic 8 Ball) ---
    try:
        if for_user and state.get("flags", {}).get("magic8_int_boost"):
            cur["INT"] = cur.get("INT", 0) + 1
        if for_user:
            cur["WIS"] = cur.get("WIS", 0) + int(state.get("flags", {}).get("orb_wis_bonus", 0))
            cur["STR"] = cur.get("STR", 0) + int(state.get("flags", {}).get("demon_str_bonus", 0))

    except Exception:
        pass
    return cur

def print_combat_status(player, enemy, effects):
    # Always safe to call even if old saves are missing fields
    try:
        _ensure_player_core(player)
    except Exception:
        pass

    you_hp = int(player.get("hp", 0))
    you_max = int(player.get("max_hp", you_hp))
    you = f"You  {you_hp}/{you_max}"

    e_hp = int(enemy.get("HP", 0))
    e_mx = int(enemy.get("MAX_HP", e_hp))
    foe = f"{enemy.get('name','Enemy')}  {e_hp}/{e_mx}"

    foll_lines = []
    for f in state.get("followers", []):
        _ensure_follower_hp(f)
        hp = int(f.get("hp", 0)); mx = int(f.get("max_hp", hp))
        tag = "(KO)" if f.get("ko") else f"{hp}/{mx}"
        foll_lines.append(f"{f.get('name','Ally')} {tag}")

    lines = [you, foe] + foll_lines

    if hasattr(ui, "update_combat_status"):
        try:
            ui.update_combat_status(*lines)
            return
        except Exception:
            pass

    print("\n".join(lines))

def tick_effects(effects_list):
    for eff in effects_list:
        eff["remaining"] -= 1
    effects_list[:] = [e for e in effects_list if e["remaining"] > 0]

def heal(target_base_stats, amount):
    _ensure_player_core(target_base_stats)
    before = target_base_stats["hp"]
    target_base_stats["hp"] = min(target_base_stats["max_hp"], before + max(0, int(amount)))
    return target_base_stats["hp"] - before

def weapon_damage(player, weapon, rolls=None, *, owner=None):
    """
    Returns damage as int.
    - Uses better of STR/WIS for Spectral Sword.
    - Spectral Sword spends 1 charge per swing and shatters at 0 (removed from inv + weapons).
    - Accepts already-effective player attributes; owner is the actual inventory holder.
    """

    def _pop_jitter(rs):
        if not rs: return 0
        try: return int(rs.pop(0))
        except Exception: return 0

    # Callers supply already-effective stats; do not apply modifiers twice.
    w = weapon or {}
    stats = player
    owner = player if owner is None else owner
    bonus = int((w.get("bonus", 0) or 0))
    jitter = _pop_jitter(rolls)

    # Normalize name (strip "(N/10)" etc. by checking prefix)
    wname = (w.get("name") or "").strip()

    if wname.startswith("Spectral Sword"):
        st = globals().get("state", {})
        # Spend a charge if available; if not, do scratch damage
        uses = int((st or {}).get("spectral_sword_uses", 0) or 0)
        if uses <= 0:
            base = int(stats.get("STR", 4))
            return max(3, (base // 4) + 6 + jitter)

        # Decrement then check for shatter
        uses -= 1
        st["spectral_sword_uses"] = uses

        if uses <= 0:
            # Remove from inventory
            _remove_item_by_name(owner.setdefault("inventory", []), "spectral sword")
            # Remove from weapon list immediately so it vanishes from the menu next redraw
            weps = owner.setdefault("weapons", [])
            weps[:] = [tw for tw in weps if not (tw.get("name", "").startswith("Spectral Sword"))]
            try:
                print("The Spectral Sword flickers and shatters after its final strike.")
            except Exception:
                pass

        # Dynamic scaling: higher of STR or WIS
        base_stat = max(int(stats.get("STR", 0) or 0), int(stats.get("WIS", 0) or 0))
        dmg = (base_stat // 2) + 3 + bonus + jitter
        return max(1, dmg)

    # --- default path ---
    roll_stat = str(w.get("stat") or w.get("roll") or "STR").upper()
    base = int(stats.get(roll_stat, 0) or 0)
    dmg  = (base // 2) + 1 + bonus + jitter
    return max(1, dmg)

def weighted_choice(pairs):
    total = sum(w for _, w in pairs)
    r = rng.random() * total
    upto = 0.0
    for label, w in pairs:
        upto += w
        if r <= upto:
            return label
    return pairs[-1][0]

def _pick_non_repeating_index(n: int, last_key: str, state: dict) -> int:
    """
    Picks an index in [0, n-1] that is guaranteed to not equal state['flags'][last_key],
    then stores the new index back into state['flags'][last_key].
    """
    state.setdefault("flags", {})
    last = state["flags"].get(last_key, None)

    # If only 1 option, repetition is unavoidable.
    if n <= 1:
        idx = 0
        state["flags"][last_key] = idx
        return idx

    idx = rng.randrange(n)
    while idx == last:
        idx = rng.randrange(n)

    state["flags"][last_key] = idx
    return idx


def do_watch_show():
    """
    Watch a show at Lumi's Comedy Hut. Guarantees no random encounter right after.
    Also prevents the greeting and joke from repeating twice in a row.
    """
    state.setdefault("flags", {})
    print("\nYou take a seat up front for a randomized show.")
    wait(2.2)

    greetings = [
        "Lumi: Good morning, Vietnaaaaaaam!",
        "Lumi: How's it hanging everybody?",
        "Lumi: I'll be going with my classic set, tonight.",
        "Lumi: Let's get into my set.",
        "Lumi: Check, check. Is this thing on?",
        "Lumi: Any fellow cats out here tonight?",
        "Lumi: Good evening, ladies and germs!",
        "Lumi: Time to serve y\'all up some comedy!"
    ]

    jokes = [
        ("Lumi: Ya know who's got a really stable job? A horse!",),
        ("Lumi: Did you hear the one about the deaf guy? He didn't.",),
        (
            "Lumi: Imagine being the guy who invented clocks, and you're like...always the only one on time.",
            "Lumi: Cuz nobody else would know the time.",
        ),
        ("Lumi: I saw this obese computer at McDonald's last week, he was taking some mega bites out of his burger.",),
        (
            "Lumi: Society is really slipping. Yesterday I went outside and I saw a man.",
            "Lumi: Any triggered MRAs out there??? Gotcha!",
        ),
        ("Lumi: I sleep in a burlap sack. Every day for work it\'s like...I let the cat out of the bag!,"),
        ("Lumi: You ever get so many bedbugs you become bed-really-annoyed?,")
    ]

    ran_greet = _pick_non_repeating_index(len(greetings), "last_lumi_greet", state)
    print(greetings[ran_greet])

    wait(2.2)

    ran_joke = _pick_non_repeating_index(len(jokes), "last_lumi_joke", state)
    for line in jokes[ran_joke]:
        print(line)
        if "Imagine being the guy who invented clocks" in line or "Society is really slipping" in line:
            wait(3)

    wait(3.4)
    print("Lumi: Thank you, thank you. You can pick up a CD by the front. Goodnight!")
    wait(2)
    print("*You feel a bit happier for a few turns. (Temp +1CHR)*")

    # Skip exactly the next random encounter roll after leaving this action
    state["flags"]["skip_next_encounter"] = True

    try:
        add_persistent_effect(
            state.setdefault("effects", {}),
            "Good Laugh",
            {"usr_chr_mod": +1, "duration_turns": 3},
            to_user=True
        )
    except Exception:
        pass

    return ""

HP_PER_LEVEL = {
    "knight": 2,
    "rogue": 4,
    "thief": 5,
    "mage": 5,
    "dandy": 7,
}

# --- Smaller improvements for user change (less runaway HP/Armor) ---
def level_up(player, class_key):
    data = CLASSES[class_key]
    player["lvl"] += 1

    # Small base gains (you already tuned these)
    hp_gain = rng.randrange(1, 4)
    armor_gain = 1 if rng.random() < 0.25 else 0
    _ensure_player_core(player)
    player["max_hp"] += hp_gain
    player["hp"] += hp_gain
    player["armor"] += armor_gain

    # How many picks this level? (steady 2, juicy 3 on every 5th)
    picks = 2 + (1 if player["lvl"] % 5 == 0 else 0)  # 2 or 3
    # Safety: allow at least 1
    picks = max(1, picks)

    print(f"\n*** Level Up to {player['lvl']} ***")
    print(f"+{hp_gain} HP, +{armor_gain} Armor")
    print("Choose your stat increases:")

    choices = [("1", "STR"), ("2", "DEX"), ("3", "STAM"),
               ("4", "INT"), ("5", "WIS"), ("6", "CHR")]

    while picks > 0:
        lbls = [f"{k}. {name} (current {player[name]})" for k, name in choices]
        opt = [(k, s) for (k, s) in zip([k for k,_ in choices], lbls)]
        ans = read_menu(f"Pick {picks} more stat{'s' if picks>1 else ''}:", opt)

        map_num = {"1":"STR","2":"DEX","3":"STAM","4":"INT","5":"WIS","6":"CHR"}
        chosen = map_num.get(ans)
        if not chosen:
            print("You hesitate—choose again.")
            continue
        player[chosen] += 1
        print(f"{chosen} +1 (now {player[chosen]})")
        picks -= 1

def you_marker(loc_code: str) -> str:
    """
    Color-coded 'YOU' marker by location zone.
    Always 3 visible chars so the ASCII grid stays aligned.
    """
    if not COLORAMA_OK:
        # Keep it to exactly 3 chars in plain consoles
        return "YOU"

    if loc_code in BAD_ZONES:
        blink_on = int(time.time() * 2) % 2 == 0
        style = Style.BRIGHT if blink_on else Style.DIM
        return f"{style}{Fore.RED}YOU{Style.RESET_ALL}"
    elif loc_code in WARN_ZONES:
        return f"{Style.BRIGHT}{Fore.YELLOW}YOU{Style.RESET_ALL}"
    else:
        return f"{Style.BRIGHT}{Fore.GREEN}YOU{Style.RESET_ALL}"

# ---------- Builders ----------

def make_player(choice_key, name):
    data = CLASSES[choice_key]
    attrs = data["attrs"].copy()
    player = {
        "name": name,  # <-- store name on player

        "class": data["name"],
        "desc": data["description"],
        "class_key": choice_key,
        "lvl": attrs.pop("lvl"),
        "hp": attrs.pop("hp"),
        "armor": attrs.pop("armor"),
        "STR": attrs.pop("STR"),
        "DEX": attrs.pop("DEX"),
        "STAM": attrs.pop("STAM"),
        "INT": attrs.pop("INT"),
        "WIS": attrs.pop("WIS"),
        "CHR": attrs.pop("CHR"),
        "xp": 0,
        "coins": 0,
        "weapons": deepcopy(data["weapons"]),
        # Start with one healing potion
        "inventory": [
            {"name": "Red Potion (HP)", "type": "heal", "amount": 8, "qty": 2},
            {"name": "Potion of Friendship", "type": "party_heal", "amount": 7, "qty": 3},
        ],
    }
    player["base_hp"] = player["hp"]
    player["max_hp"] = player["hp"]
    return player

def grant_class_starters(player, class_key):
    """
    Give starting combat items based on class. Runs once per save.
    Rogue -> Throwing Knife, Thief -> Splash Poison, Wizard/Mage -> Splash Poison.
    """
    if player.get("_starter_granted"):
        return  # don't double-grant on reloads

    inv = player.setdefault("inventory", [])
    cls = (class_key or "").lower()

    starters_by_class = {
        "rogue": [{"name": "Throwing Knife", "type": "attack", "qty": 2, "hint": "DEX"}],
        "thief": [{"name": "Splash Poison", "type": "attack", "qty": 2, "hint": "POIS"}],
        "mage": [{"name": "Splash Poison", "type": "attack", "qty": 1, "hint": "POIS"}],
        "knight": [{"name": "Mini-Bomb", "type": "attack", "qty": 1, "hint": "POIS"}],
        "dandy": [{"name": "Cap with Feathers", "type": "attack", "qty": 4, "hint": "POIS"}]
    }

    pack = starters_by_class.get(cls)
    if pack:
        inv.extend(pack)
        player["_starter_granted"] = True

def _ensure_player_core(player):

    ### --- Make sure player always has hp/max_hp/base_hp. --- ###
    ### Existing maximum HP is authoritative; current HP is capped. --- ###

    player.setdefault("lvl", 1)

    # Ensure hp exists
    if "hp" not in player:
        player["hp"] = 0
    player["hp"] = max(0, int(player["hp"]))

    # If base_hp missing (old saves), default to current hp (NOT STAM formula)
    if "base_hp" not in player or player["base_hp"] is None:
        player["base_hp"] = int(player["hp"])

    # If max_hp missing, default to at least current hp
    if "max_hp" not in player or player["max_hp"] is None:
        player["max_hp"] = max(int(player["base_hp"]), int(player["hp"]))
    else:
        player["max_hp"] = int(player["max_hp"])

    # Preserve saved maximum HP, but never grant permanent HP through healing.
    player["max_hp"] = max(1, player["max_hp"])
    player["hp"] = min(player["hp"], player["max_hp"])

def _ensure_follower_hp(f):

    if not f:
        return

    lvl = int(f.get("lvl", 1) or 1)

    # Level-scaled base. This is what allows followers to grow past 13 after lvl 1.
    level_base = max(8, 10 + lvl * 3)

    # If base_hp missing/old, bootstrap it, but never let it be below level_base.
    base_hp = f.get("base_hp")
    if base_hp is None:
        base_hp = level_base
    base_hp = max(int(base_hp), level_base)
    f["base_hp"] = base_hp

    # Existing max_hp might be present from old saves (often 13).
    max_hp = f.get("max_hp")
    if max_hp is None:
        max_hp = base_hp
    max_hp = int(max_hp)

    # Ensure max_hp is at least base_hp (so leveling actually increases max_hp)
    if max_hp < base_hp:
        max_hp = base_hp

    # Ensure hp exists; only default to full if hp is missing (not every call).
    hp = f.get("hp")
    if hp is None:
        hp = max_hp
    hp = int(hp)

    # If something pushed hp above max_hp, raise max_hp (never clamp down).
    if hp > max_hp:
        max_hp = hp

    # Clamp only the lower bound
    if hp < 0:
        hp = 0

    f["max_hp"] = max_hp
    f["hp"] = hp

    f.setdefault("armor", 0)
    f.setdefault("ko", False)

def _ensure_party_health(state, player):
    _ensure_player_core(player)
    for fol in state.get("followers", []) or []:
        _ensure_follower_hp(fol)

def get_enemy_template_by_name(name):
    if not name:
        return None
    for tpl in ENEMIES:
        if tpl.get("name") == name:
            return tpl
    return None

# --- Replace make_enemy to keep player under control but foes scale modestly ---
def make_enemy(tpl=None):
    if tpl is None:
        pool = [e for e in ENEMIES if not e.get("unique", False)]
        tpl = rng.choice(pool) if pool else ENEMIES[0]
    if isinstance(tpl, str):
        tpl = get_enemy_template_by_name(tpl)
    if tpl is None:
        raise ValueError("make_enemy() called with invalid template")

    e = tpl["base"].copy()
    e["name"] = tpl["name"]
    e["abilities"] = tpl["abilities"]
    e["ai_weights"] = tpl["weights"]

    e["resists"] = tpl.get("resists", [])
    e["weak"] = tpl.get("weak", [])

    if not tpl.get("unique", False):
        tiers = [
            ("Tiny",  0.28, {"HP": -3, "ARMOR": -1, "STR": -1, "STAM": -1}),
            ("",      0.67, {}),
            ("Boss",  0.05, {"HP": +5, "ARMOR": +1, "STR": +1, "DEX": +1}),
        ]
        r = rng.random()
        acc = 0.0
        label, delta = "", {}
        for name, w, d in tiers:
            acc += w
            if r <= acc:
                label, delta = name, d
                break
        for k, v in delta.items():
            e[k] = max(1, e.get(k, 0) + v)
        if label == "Tiny":
            e["name"] = f"Tiny {e['name']}"
        elif label == "Boss":
            e["name"] = f"{e['name']} Boss"

    # gentle level scaling with player
    lvl = state["player"]["lvl"]
    if lvl > 1:
        e["HP"] += max(0, (lvl - 1))            # +1 per level (was +2)
        # tiny offensive lift after midgame
        if lvl >= 6:
            e["STR"] += 1

    # slight regional bump (unchanged flavor, slightly toned)
    try:
        if state.get("location") in {"IMP", "DBB", "SHR", "ABA"}:
            e["HP"] += 1
            e["DEX"] = e.get("DEX", 0) + (1 if e.get("DEX", 0) <= 6 else 0)
    except Exception:
        pass

    e["MAX_HP"] = e["HP"]
    return e

def check_victory(state):
    # If player reaches the Parking Meter Lair *and* has flag
    if state.get("flags", {}).get("game_won") or state.get("flags", {}).get("boss_defeated"):
        print("You won!")
        print("Thank you for saving the city!")
        return True
    return False

# ---------- NPC Framework ----------
# Put your NPC rosters here. Keys are location codes from WORLD.
# Each entry is a dict: {"id": "<unique>", "name": "...", "script": callable}

def npc_parking_overlord(player, state):
    state.setdefault("flags", {})
    loc = state.get("location", "IMP")

    if state["flags"].get("game_won"):
        print("\nMeter Lord: I get it, you won. Enjoy your unearned, stress-free parking, you monster.")
        dialogue_wait(3.5)
        print("Meter Lord: Go on, keep NOT contributing to public funds that help us all.")
        dialogue_wait(3.5)
        print("Meter Lord: Free parking should\'ve never gone beyond Monopoly.")
        dialogue_wait(3.5)
        print("*Meter Lord sits quietly on his high horse*")
        dialogue_wait(3)
        return

    if not _gauntlet_is_cleared(state, "IMP"):
        print("\nMeter Lord: Oooooh, look who\'s here.")
        dialogue_wait(3.5)
        print("*Meter Lord laughs evily, in a way that is especially...evil*")
        dialogue_wait(3)
        print("Meter Lord: I\'m evil by the way.")
        dialogue_wait(3)
        print("Meter Lord: I\'ve enjoyed my reign over this city, punishing the idiots whom I saw clearly step away from their car for just a single second before paying.")
        dialogue_wait(4)
        print("Meter Lord: I even got this one lady coming out of the CVS, after spending her grocery money on life-saving prescriptions.")
        dialogue_wait(4)
        print("Meter Lord: Boom! $100 ticket, easy.")
        dialogue_wait(3.5)
        print("Meter Lord: Also I HATE poor people! That\'s how evil I am.")
        dialogue_wait(3.5)
        print("Meter Lord: If you really think you can defeat me and my best, ghastliest, grossest ghouls...")
        dialogue_wait(4)
        print("Meter Lord: ...then smash that Challenge Meter Lord button, and don\'t forget to like and subscribe am I right?")
        dialogue_wait(4)
        print("Meter Lord: Anyway, yea.")
        dialogue_wait(1.5)
    else:
        print("\nMeter Lord: I\'m so disgusted by myself...I think I\'m gonna vomit up the precious metals and collected fines that make up my diet.")
        dialogue_wait(1.5)
        print("Meter Lord: Go enjoy your free parking.")
        dialogue_wait(1.5)


def remove_npc(loc_code, npc_id):
    """Remove an NPC by id from a given location."""
    node = WORLD.get(loc_code)
    if not node:
        return
    node["npcs"] = [n for n in node.get("npcs", []) if n["id"] != npc_id]

def npc_sparrow(player, state):
    # First exchange
    print(f'Sparrow of the East: You think yourself worthy of my time, {player["class"]}?')

    # use clickable menu, not input()
    ans = read_menu(
        "How do you respond?",
        [("1", "Oh, you must think you're so fancy."),
         ("2", "Hey, relax, bird friend."),
         ("Q", "Leave")]
    )
    if ans == "q":
        print("You decide not to ruffle his feathers.")
        dialogue_wait(5)
        return

    if ans == "1":
        # keep your random reaction, but stay in menu mode for follow-ups
        rile_up = rng.randrange(0, 3)
        if rile_up == 0:
            print("Sparrow: I am. I'm a bird, and I survived the Great War. Do you know how easily birds die? Get outta here.")
            dialogue_wait(3)
            return
        elif rile_up == 1:
            print("Sparrow: Are you talking to me? Are you talking to ME?")
            dmg = rng.randrange(2, 6)
            player['hp'] -= dmg
            print(f"The sparrow pecks you for {dmg} damage!")
            play_sfx_any(["hurt_1", "hurt_2", "hurt_3"])
            # offer a follow-up via buttons (no typing)
            ans2 = read_menu(
                "Your move?",
                [("1", "Back off"),
                 ("2", "Keep provoking"),
                 ("Q", "Leave")]
            )
            if ans2 in ("q", "1"):
                print("*You back away slowly. The sparrow settles*")
                dialogue_wait(3)
                return
            if ans2 == "2":
                print("The sparrow loses interest in your antics and flutters to a nearby sign.")
                dialogue_wait(3)
                return
        else:
            print("Sparrow: Tsk. Come back when you have something worth saying.")
            dialogue_wait(3)
            return

    elif ans == "2":
        print("Sparrow: ...Alright, alright. Maybe I overreacted. My bad.")
        ans2 = read_menu(
            "Sparrow calms down. What do you do?",
            [("1", "Ask for advice."),
             ("2", "Challenge to a duel."),
             ("3", "Ask for lore-specific advice."),
             ("Q", "Leave")]
        )
        if ans2 == "q":
            print("You walk away, avoiding a bird brawl.")
            return
        if ans2 == "1":
            # Advice + (first-time) gift
            print('Sparrow: Watch the alleys near the MCP after dusk. Papers travel on the wind.')
            owns = any(it["name"] == "Sparrow's Feather" for it in player.get("inventory", []))
            if not owns:
                add_to_inventory(player, {"name": "Sparrow's Feather", "type": "trinket"}, qty=1)
                print("*The Sparrow drops a pale feather at your feet*")
                dialogue_wait(2)
                print("*You pick up Sparrow's Feather. Travel feels a touch safer*")
            else:
                print('Sparrow: You still carrying that feather? Good.')
            return

        if ans2 == "2":
            print("Sparrow: Another time. I'm off the clock.")
            return

        if ans2 == "3":
            print("Sparrow: Oh, you think you can save this place?")
            dialogue_wait(2)
            print("Sparrow: Just know that you\'ll need help, a lot of it.")
            dialogue_wait(2)
            print("Sparrow: See if you can find those two brothers in the city, they have some ideas...")
            dialogue_wait(2)
            return

def npc_morkus(player, state):
    first_time = True
    while True:
        if first_time:
            print('Morkus Porkz: Hey there, welcome to the Last - sorry, force of habit. What\'s up?')
            first_time = False
        else:
            print('\nMorkus Porkz: Need anything else?')

        ans = menu("Any questions?",
            ["What brings you here?",
             "How have you been managing?",
             "What did you do during the war, before the Parking Meter Alliance got everyone?",
             "Does this place have any food?",
             "What kinda music do you like?"]
        )
        if ans == "q":
            print('Morkus Porkz: Alright, hail Gein and all that.')
            break

        elif ans == "1":
            print('Morkus Porkz: Doing a show tonight, comedy, true crime, the magically macabre.')

        elif ans == "2":
            print('Morkus Porkz: I\'ve been okay. I tend my garden and play with my dog. Keeps me sane.')
            ans2 = menu("Any questions?", ["What kinda dog?", "What do you grow in your garden?", "Sounds pleasant."])
            if ans2 == "1":
                print('Morkus Porkz: Just a little terrier named Coconut. We met her owners, turns out she wasn\'t starving or anything, it was all an act.')
                continue
            elif ans2 == "2":
                print('Morkus Porkz: Mostly root vegetables, magic mushrooms, some bark for processing dimethyltryptamine. Variety is the spice of life. We also grow spices.')
                continue
            elif ans2 == "3":
                print('Morkus Porkz: It is. Part of being in your 40s is learning to love the present. I mean that\'s all of life I guess but it changes.')
                continue

        elif ans == "3":
            print('Morkus Porkz: I parked wherever I wanted, man. No fear of tickets raining down upon you like the wrath of a slandered god.')
            continue

        elif ans == "4":
            print('Morkus Porkz: There\'s some Fancy Feast in the back, I don\'t recommend it.')
            continue

        elif ans == "5":
            print('*Morkus Porkz begins describing the history of krautrock*')
            dialogue_wait(5)
            healed = 6
            print("*You awake from a nap, as Morkus tells you why your favorite, yet never declared, bands, are all trite and jejune*")
            heal(player, healed)
            print('*You feel rested (+6HP), but slightly insulted*')
            return

def npc_para(player, state):
    first_time = True
    while True:
        if first_time:
            print('Parasocial Fan: Heyyy. Are you here to see the Tiptoe Trio?')
            dialogue_wait(4)
            print('Parasocial Fan: I feel like they think of me as one of the crew.')
            first_time = False
        else:
            print('Parasocial Fan: I\'m in a great mood!')

        ans = menu("Hi!", [
            "That’s some serious commitment. Is it safe following their tour?",
            "I don’t know if comedians getting close with their fans is a good idea.",
            "I wasn’t planning to watch their show but it sounds fun.",
            "I’d love to, but I’m the protagonist in the ongoing war."
        ])
        if ans == "q":
            print("*You slowly walk back to the bar as she continues on about the comedians*")
            dialogue_wait(5)
            break

        elif ans == "1":
            print('Parasocial Fan: Mostly yea. They drive around in an armored bus.')
            dialogue_wait(5)
            sub = menu("I like \'em a lot!", [("A","Oh, so you ride along with them?"),
                            ("B","Armored busses are cool. Did ya know you can spell it buses, too?")])
            if sub == "a":
                print('Parasocial Fan: No, I\'m not at that Patreon tier. I just cling to the bottom of the bus.')
                dialogue_wait(3)
                print('Parasocial Fan: Trust me, it\'s safe enough.')
                continue
            elif sub == "b":
                print('Parasocial Fan: Isn\'t language fascinating? The boys did a great bit about words once.')
                dialogue_wait(3)
                print('Parasocial Fan: Just remember, what\'s a clear and sensical word here in America, will actually get you hanged in England.')
                dialogue_wait(3)
                print('Parasocial Fan: Not every country knows how to spell as well as America and France.')
                dialogue_wait(2.5)
                continue

        elif ans == "2":
            print('Parasocial Fan: Oh most of them are awwwfulll people, but I\'ve known these guys from afar for a decade.')
            dialogue_wait(7)
            print('Parasocial Fan: If I started dying during the show, they would rescue me. I kinda want to fake that just to see...')
            dialogue_wait(7)
            continue

        elif ans == "3":
            print('Parasocial Fan: You should! They go on in a few hours and they tailored their show around the bloodshed here.')
            dialogue_wait(5)
            print('Parasocial Fan: They had a sketch where a parking meter kills a baby, and they changed it last second. They care so much.')
            dialogue_wait(5)
            continue

        elif ans == "4":
            print('Parasocial Fan: It’s wild you’re out here fighting this war and still have so many dialogue choices with me.')
            dialogue_wait(6)
            print('Parasocial Fan: Really makes you think, "wow I am impressed with the world-building taking place here."')
            dialogue_wait(6)
            continue

def npc_henri(player, state):
    first_time = True
    while True:
        if first_time:
            print('Henri L\'Acteur: Hey, you got any, you know...')
            dialogue_wait(4); print('*Henri gestures as if he is smoking a joint*')
            dialogue_wait(3)
            first_time = False
        else:
            print('Henri: Anything else?')

        ans = menu("So...", [
            "I don't have any of the weed stuff dude.",
            "What brought you to Lumi's?",
            "Have I seen you before? In the movies?",
            "How's the comedy business these days?",
            "Will you accept the love of Jesus into your heart?"
        ])
        if ans == "q":
            print('Henri: Dope, catch ya later.')
            dialogue_wait(5)
            break

        elif ans == "1":
            print('Henri: That\'s cool, man. I still got a little saved backstage...')
            dialogue_wait(5)
            continue

        elif ans == "2":
            print('Henri: A man has got to eat, and an actor has got to perform. The Tiptoe Trio brings laughs to every town, even this dump.')
            dialogue_wait(3.5)
            sub = menu("No offense if you like it here.", [("A","The Tiptoe Trio?"), ("B","Party on, excellent.")])
            if sub == "a":
                print('Henri: We practiced in my mom\'s attic, had to be super quiet and all, thus the name...')
                dialogue_wait(7); print('Henri: Maybe we should rebrand. It hurts to tiptoe at my age.')
                dialogue_wait(5)
                continue
            elif sub == "b":
                print('Henri: Nice, that\'s a niche one! You know how to get a comedian laughing!')
                dialogue_wait(5)
                continue

        elif ans == "3":
            print('Henri: ...'); dialogue_wait(4)
            print('Henri: The Wolf of Wall Street was like the Harvard of 2010s movies, you KNOW I was in that!')
            dialogue_wait(5)
            continue

        elif ans == "4":
            print('Henri: Eh it\'s dwindled a bit. Tough crowd, those meters.')
            dialogue_wait(6); print('Henri: My good friend, Edvard, they threw a tomato at him.')
            dialogue_wait(6)
            sub = menu("Crazy, right?", [("A","That\'s terrible!"), ("B","Was he bombing?")])
            if sub == "a":
                print('Henri: Yeah, worst part? We had to divvy the tomato up because of the food shortage.')
                dialogue_wait(6); print('Henri: I think I\'m heading back west after this show...')
                dialogue_wait(5)
                continue
            elif sub == "b":
                print('Henri: We thought it was funny, especially the Jamaican accent...but he joked about old quarter meters, like from the 90s...')
                dialogue_wait(7); print('Henri: Turns out one meter he mentioned was some dude\'s dad. They turned on us quick.')
                dialogue_wait(5)
                continue

        elif ans == "5":
            print('Henri: I don\'t know, I got a whole Satanism thing going, no offense. Plus God is a wizard the Bible is a grimoire.')
            dialogue_wait(5)
            continue

def npc_eddie(player, state):
    first_time = True
    while True:
        if first_time:
            print(f'Edvard, Son of Lore: "Greetings, {player["name"]}."')
            first_time = False
        else:
            print('\nEdvard: And on we go.')

        ans = menu("So, what\'s up?", [
            "How did you know my name, Edvard?",
            "Got anything good for the set tonight?",
            "What was life like for you before...it all happened?",
            "Did you ever hear the one about the plumber and his tax accountant?",
            "Ham!"
        ])
        if ans == "q":
            print('Edvard: Catch ya later, Haminator.')
            break

        elif ans == "1":
            print('Edvard: I read about you on Wikipedia. You\'re supposed to save us.')
            dialogue_wait(3)
            print('Edvard: Well, the article was unfinished.')
            dialogue_wait(3)
            if player_faction(state) == "RES":
                print('Edvard: It did say you were in the Resistance, though, so that\'s like your thing.')
                dialogue_wait(3)
                continue

            elif player_faction(state) == "PMA":
                print('Edvard: Actually it did say you\'re part of the Parking Meter people.')
                dialogue_wait(3)
                print('Edvard: So maybe you\'re still saving us? From the others who told us they were saving us?')
                dialogue_wait(3)
                print('Edvard: I\'m not super up to date with the war stuff.')
                dialogue_wait(3)
                continue

            return

        elif ans == "2":
            print('Edvard: I got a great joke about poop lined up...')
            dialogue_wait(3)
            continue

        elif ans == "3":
            print('Edvard: It was incredible. Economy collapsing, fascism rising, climate change wiping out Florida...')
            dialogue_wait(2); print('Edvard: Maybe the Parking Meter Alliance had a point...')
            dialogue_wait(2)
            continue

        elif ans == "4":
            print('Edvard: ...'); dialogue_wait(5); print('Edvard: Please leave the comedy to the professionals.')
            dialogue_wait(3)
            continue

        elif ans == "5":
            print('Edvard: Ham! Here\'s a coin, fella.')
            player["coins"] += 1
            dialogue_wait(4); print('*Edvard gives you 1 coin*')
            play_sfx("coin")

def npc_lumi(player, state):
    first_time = True
    while True:
        if first_time:
            print('Lumi: Purrrrrrrr. Welcome to my club.')
            dialogue_wait(0.8)
            print('Lumi: purrrrrrrrrrrrrrrrrrrrrrr')
            dialogue_wait(0.6)
            print("Lumi: *vomits a bit*")
            first_time = False
        else:
            print('\nLumi: Anything else?')

        ans = menu("Got any questions?", ["Who's on Sunday Night Lumi today?", "How did you get this club?"])
        if ans == "q":
            print('Lumi: Next time bring some wet food.')
            dialogue_wait(3)
            break

        if ans == "1":
            print("Lumi: The Tip Toe Trio. I like that Polish guy, loud but funny. He does a great Cosby impression; it\'s a little insensitive but what can you do?")
            dialogue_wait(2.5)
            print("Lumi: Next week we\'ve got two of my best friends, Birdie & Philly, some cool cats in town. They\'re like the Rage Against the Machine of comedy.")
            dialogue_wait(2.5)
            print("Lumi: Well, not quite, these cats actually do stuff to enact change.")
            dialogue_wait(2.5)
            ans2 = menu("Have you heard of them?", [
                "Uh, I did hear about a cat duo around here. Is that them?",
                "No, fill me in.",
                "I caught them live in Duluth, they did a great bit about the Midwest."
            ])
            if ans2 == "1":
                print("Lumi: That\'s them! They live in the abandoned apartment complex with their loving owner, fighting for the cause.")
                dialogue_wait(3)
                continue
            elif ans2 == "2":
                print("Lumi: ’Kay so basically they’re two brothers, cat brothers, they run a podcast, and do radio work for the Resistance.")
                dialogue_wait(3)
                print("Lumi: They\'re up at the Apartment Complex. If you want to topple those parking meters, you gotta talk to them.")
                dialogue_wait(5)
                continue
            elif ans2 == "3":
                print("Lumi: Dawg, that is WILD. I was at that show back when I was a talent scout, that\'s why they\'re here now!")
                dialogue_wait(3)
                continue

        elif ans == "2":
            rumor_pick = rng.randrange(0, 4)
            if rumor_pick == 0:
                print("Lumi: Let's just say I have friends...abroad.")
                dialogue_wait(3)
                continue
            elif rumor_pick == 1:
                print("Lumi: I got money coming in from Europe, real mafia type shit.")
                dialogue_wait(3)
                continue
            elif rumor_pick == 2:
                print("Lumi: My Belgian connect, baby.")
                dialogue_wait(3)
                continue
            elif rumor_pick == 3:
                print("Lumi: A cat's always got their own back, ya know dat?")
                dialogue_wait(3)
                continue

def npc_linda(player, state):
    first_time = True
    while True:
        if first_time:
            print('Pastor Linda: Hiiiiii. I\'m Pastor Linda. I ran the church we used to have here.')
            dialogue_wait(2)
            print('Linda: Anywayyyy, what\'s up??? Wanna tawlk about God? Basketball? The parking meter thing?')
            first_time = False
        else:
            print('Linda: Yes?')

        ans = menu("Let\'s chat about something!", [
            "I'll talk about God.",
            "Can we chat basketball?",
            "What exactly is the parking meter thing?",
            "Are you single, perchance?",
            "I need guidance for my journey."
        ])
        if ans == "q":
            print('Linda: Okayyyy, byeeee.')
            break

        elif ans == "1":
            sub = menu("Linda: Okay, great. Pick one:", [
                "Yep, prayers up, Linda!",
                "I can get down with the Lord.",
                "Which God exactly?",
                "I hate God and America and freedom!"
            ])
            if sub == "1":
                print('Linda: Amen!')
                dialogue_wait(2)
                continue
            elif sub == "2":
                print('Linda: Same God is my faaavvvorite. God gang!\nHe\'s always flying around in the sky and doing magic, love him.')
                dialogue_wait(2.5)
                continue
            elif sub == "3":
                print('Linda: You knowwww...THE God. The American one.')
                dialogue_wait(2.5)
                continue
            elif sub == "4":
                print('Linda: That\'s very rude. You should leave, NOW.')
                dialogue_wait(2.5)
                return

        elif ans == "2":
            print("Linda: I love the Wizards. Wait...let me use my magical powers to check something.")
            dialogue_wait(3)
            cls = str(player.get("class", "")).strip()
            if cls.lower() == "mage":
                print("Linda: Oh my gaaawwwd! You're a Wizard! Here, take this!")
                player["coins"] += 5
                print("You received 5 coins from Pastor Linda!")
                play_sfx("coin")
                dialogue_wait(2)
                continue
            else:
                print(f"Linda: Sawwry, my psychic powers say you’re a {cls or '???'}. You’re no wizard.")
                dialogue_wait(2)
                continue

        elif ans == "3":
            print('Linda: Okay, so basically, meter cops dished out a ton of fines.')
            dialogue_wait(2)
            print('Linda: I\'m takling fifty dollahs a pop. It started an economic depression.')
            dialogue_wait(3)
            print('Linda: The government tried helping us with socialism, they let us buy Prozac with SNAP.')
            dialogue_wait(3)
            print('Linda: We just kinda got fat and apathetic, but they promised us it was our own fault.')
            dialogue_wait(2)
            print('Linda: Eventually, when the pills couldn\'t cut it, they just declared war on us for not being happy Americans.')
            dialogue_wait(4)
            print('Linda: That led to the beginning of...guerilla warfare!')
            dialogue_wait(2)
            print('Linda: Wait is it gorilla warfare? I dunno. Either way the meters decimated Silver Spring, backed by the government')
            dialogue_wait(4)
            print('Linda: We thought the patriots would rise up, and they did, but it was super awkward haha.')
            dialogue_wait(3.5)
            print('Linda: They came out with machine guns and asked the military if they could help, and then the military just sorta shot them all.')
            dialogue_wait(4)
            print('Linda: It just goes to show you, you never know who\'s really got ya\' back.')
            dialogue_wait(4)
            continue

        elif ans == "4":
            print('Linda: Awwwww, noooooo. Happily married! My husband lost his burger restaurant in the Great War, though, so now he\'s at Dusty Bones Bar.')
            dialogue_wait(3)
            print('Linda: I\'m using the fountain\'s magical powers to supercharge my teleportation prayers.')
            dialogue_wait(3)
            continue

        elif ans == "5":
            print("Linda: I\'m just a humble priest/priestess, so I can\'t say for sure that you are the One.")
            dialogue_wait(3)
            print("Linda: However, I do believe in fate, and the prophecies foretold on social media.")
            dialogue_wait(2.5)
            print("Linda: We have long awaited the hero who will reach the dreaded Impound Lot, and slay the Meter Lord.")
            ans2 = menu("You following?", [
                "What\'s the Impound Lot?",
                "The Meter Lord?",
                "Maybe that\'s me!"
            ])
            if ans2 == "1":
                print("Linda: Oh, it\'s a hawrible place. Parking meters, parking tickets, chemtrails, all sitting around plotting evil deeds.")
                dialogue_wait(2)
                print("Linda: Tall iron fences and spikes, supernatural locks to keep out the curious, and keep in the activists.")
                dialogue_wait(2)
                print("Linda: No soul can break through without the help of a team.")
                dialogue_wait(2)
                ans3 = menu("You will need assistance, if you really are the One.", [
                    "What kind of team?"
                ])
                if ans3 == "1":
                    print("Linda: Well, first off, the ominous padlock requires a special key.")
                    dialogue_wait(2)
                    print("Linda: A divine being up north, in the Shire, can tell you more.")
                    dialogue_wait(2)
                    print("Linda: Even after you enter, you\'ll need tactical support. I\'m talking mortars, drones, hackers, the whole nine yards.")
                    dialogue_wait(3)
                    print("Linda: The whole kit and kaboodle!")
                    dialogue_wait(2)
                    print("Linda: The whole shebang!")
                    dialogue_wait(2)
                    print("Linda: But seriously, you\'re not stopping these meters without strength, internal and external.")
                    dialogue_wait(2.5)
                    continue
            elif ans2 == "2":
                print("Linda: Oh, tha\' Meter Lord...what a wretched beast.")
                dialogue_wait(2)
                print("Linda: That creature of steel and spent quarters has a darkly divine hold on this land.")
                dialogue_wait(2.5)
                print("Linda: We will never be free as long as his cold, metallic heart still beats.")
                continue
            elif ans2 == "3":
                print("Linda: I mean maybe! Don\'t let the very high likelihood you\'ll perish in agony dissuade you.")
                dialogue_wait(2.5)
                print("Linda: We can all want to be a hero, but only the tapestry of fate will grant us the right.")
                dialogue_wait(2.5)
                print("Linda: Bring together the best this land has to offer, deliver us from the meters, and destroy the Impound Lot.")
                dialogue_wait(2.5)
                continue

def npc_brontus(player, state):
    first_time = True
    while True:
        if first_time:
            print("Brontus the Educated: Oh, hello there. Your lack of a doctorate must have rendered you invisible.")
            dialogue_wait(3); print('Brontus: Anyway...might I aid you in some endeavor? Have you read Kant?')
            first_time = False
        else:
            print('Brontus: Do you wish to converse further?')

        ans = menu("Proceed.", [
            "Do you happen to have...a doctorate?",
            "I’ve thought quite a bit about minorities, and how it takes a wealthy white man like you to save them.",
            "You know what I hate about the whole parking meter war? It’s unnecessary.",
            "Who am I to label myself a hero? Liberty will forever be temporary if it is not won by those who never had it, man.",
            ("W","Attack Brontus")
        ])
        if ans == "q":
            print("Brontus: Fare thee well. Aspire to my sophistication someday.")
            break

        if ans == "1":
            print('Brontus: As a matter of fact I do! Columbia. It\'s in the study of the study of the study of philosophy, really meta stuff.')
            dialogue_wait(3)
            continue
        elif ans == "2":
            print(f'Brontus: The most noble endeavor of the privileged is to toil for those who foolishly chose not to be privileged.')
            dialogue_wait(3)
            continue
        elif ans == "3":
            print("Brontus: Back when I lived with father, I was always against war. It\'s a nonverbal, obsolete debate amongst myriad rubes.")
            dialogue_wait(3)
            continue
        elif ans == "4":
            print("Brontus: I had that exact realization, just earlier than you. A rogue meter ate one of us in my last group and I refused to save him. My refined mind is here to observe, nothing further.")
            dialogue_wait(2)
            continue
        elif ans == "w":
            print("You attack Brontus!")
            won = run_combat(
                player, state["class_key"], state.get("effects", []),
                enemy_name="Brontus the Educated",
                intro="*Brontus scoffs, and reminds you his father was VP at Pierce & Pierce*"
            )
            if won:
                print("Brontus: And thus I descend, a victim of the abyss! How Kantian!")
                dialogue_wait(6)
                print("I can see it...the remove_npc function...I feel its embrace!")
                dialogue_wait(3)
                remove_npc(state["location"], "Brontus")
                break
            else:
                return

def npc_api(player, state):
    first_time = True
    while True:
        if first_time:
            print(f'Api: Guten Tag! What brings you to the theater?')
            dialogue_wait(1.5); first_time = False
        else:
            print("Api looks around quietly.")
        ans = menu("Anything I can answer?", [
            "What is this place?",
            "Are there still shows here? Concerts?",
            "How did you end up at the Fillmore?"
        ])
        if ans == "q":
            print(f'Api: Okey, Wiederschauen!')
            break
        elif ans == "1":
            print(f'Api: It\'s the Fillmore, duh! I mean, the Silver Spring Fillmore...not the cool one.\nWe still get cool artists here, though!')
            ans = menu("Fillmore for life!", [
                "Okay, like who?",
                "Sure...I believe you."
            ])
            if ans == "1":
                print(f'Api: Well we had that pop star here recently.')
                dialogue_wait(2)
                print("Api: Of course, it turned out he was a murderer, which was terrible for PR.")
                dialogue_wait(2.5)
                print("Api: Stupid d4vd, da-four-vid? Whatever his name is.")
                dialogue_wait(3.5)
                print(f'Api: Okay, I\'ll admit that maybe we\'ve been in a talent drought lately. Whatever.')
                continue
            if ans == "2":
                print("Api: I\'m glad you do.")
                print("*She senses your sarcasm and chooses to be a little more mature than you*")
                continue
        elif ans == "2":
            print('Api: I believe so, I just pass in and out as needed.\nSome death metal band got all the zombies hyped as F-WORD last week, that was cool.')
            dialogue_wait(3)
            print('Api: Last thing I heard was that Lumi of Lumi\'s Comedy Hut is in talks with the owner here about getting the Tiptoe Trio another gig.')
            dialogue_wait(3)
            print('Api: Do you find their toilet humor and largely inaccurate historical summaries entertaining?')
            ans = menu("Hmm?", [
                "I don\'t take it too seriously, I just listen to them to chill out and laugh.",
                "Haha, what? No, of course not. I only listen to NPR to be honest.",
                "No idea, never listened to them before."
            ])
            if ans == "1":
                print('Api: I can respect that, sorta.')
                break
            elif ans == "2":
                print('Api: That\'s a huge relief. I don\'t get that edgy humor garbage, glad someone else agrees.')
                break
            elif ans == "3":
                print('Api: Consider yourself lucky: their fanbase is insufferable, and their whole shtick is acting like 12 year olds.')
                break
        elif ans == "3":
            print('Api: The Fillmore? Oh, I\'ve just been traveling across the East Coast for a few years, total chance.')
            dialogue_wait(3)
            print('Api: I used to backpack across the West but I got tired of breathing in forest fire smoke.')
            dialogue_wait(3)
            print('Api: Did you know the U.S. Opera Excellence Committee has only recognized one single venue out there?')
            dialogue_wait(3.5)
            print('Api: If you ask me, the lyrics there should be <<Le cirque est plein, c\'est jour de gens bêtes!>>')
            dialogue_wait(4)
            print('Api: ...it\'s a funny French opera pun.')
            dialogue_wait(3)
            print('Api: ...')
            dialogue_wait(2)
            break

def npc_dan_mat(player, state):
    first_time = True
    while True:
        if first_time:
            print(f'Daniel the Scholar: Hey there, {player["name"]}.')
            dialogue_wait(3)
            print('Danny: I\'ve just been reading books about various mathematical topics.')
            first_time = False
        else:
            print("\'Sup?")
        ans = menu("Anything on your mind?", [
            "What kind of math do you like?",
            "I actually invented math.",
            "How are you doing?",
            "Against my better judgement, I humbly ask that you tell me a math joke.",
            "I\'m looking to defeat the Parking Meter Association, can you help?",
            "Can we discuss anything besides math?",
            "Where were you before the Great Wars?"
        ])

        math_jokes = [
            "A comathematician is a machine for turning cotheorems into ffee.",
            "A category theorist tells the manager:\nYour produce are mislabeled! A coconut is just a nut!",
            "What's the contour integral around Western Europe? Zero. All the Poles are in Eastern Europe.",
            "Why did the set theorist go birding? To find cardinals, of course!",
            "A Parabola goes to a dentist and the dentist tells it, \"I\'m afraid you have a concavity.\"",
            "Why is a math professor like God as described in Job 33:14-16? They both speak to you in your sleep."
        ]

        def tell_math_jokes():
            return rng.choice(math_jokes)

        def init_math_sack(state):
            if "math_sack" not in state:
                state["math_sack"] = list(math_jokes)
                rng.shuffle(state["math_sack"])

        def tell_math_jokes_no_repeat(state):
            init_math_sack(state)
            if not state["math_sack"]:
                state["math_sack"] = list(math_jokes)
                rng.shuffle(state["math_sack"])
            return state["math_sack"].pop()

        def npc_math_club(player, state):
            if read_menu("Want a math joke?", [("Y", "Yes"), ("N", "No")]).lower() == "y":
                print(tell_math_jokes_no_repeat(state))

        if ans == "q":
            print('Danny: Catch ya later.')
            dialogue_wait(2)
            break
        elif ans == "1":
            print('Danny: If I had to choose a favorite: number theory. I need my math to be pure, no outside variables...')
            dialogue_wait(2)
            continue
        elif ans == "2":
            print('Danny: Then release the Riemann hypothesis DLC.')
            dialogue_wait(2)
            continue
        elif ans == "3":
            print('Danny: Well, call me a number which eventually reaches 1 when the number is replaced by the sum of the square of each digit, because I\'m happy.')
            ans2 = menu("Eh? Get it?", [
                "Alright, then.",
                "Lol."
            ])
            if ans2 == "1":
                print('Danny: You wouldn\'t get it.')
            elif ans2 == "2":
                print('Danny: Glad ya liked that joke. Here\'s some coin for your trouble.')
                player["coins"] += 3
                dialogue_wait(4);
                print('*Danny gives you 3 coins*')
                play_sfx("coin")
                continue
        elif ans == "4":
            npc_math_club(player, state)
            dialogue_wait(3)
            continue
        elif ans == "5":
            print('Danny: It sounds like you\'re implying my mathematical prowess should translate to real world actions. Disgusting.')
            dialogue_wait(4)
            continue
        elif ans == "6":
            print('Danny: I don\'t know, does 2+2=5?')
            dialogue_wait(2)
            continue
        elif ans == "7":
            print('Danny: My family and I lived deep in the mathematical archives at Villanova.')
            dialogue_wait(3)
            print('Danny: We wanted to move to Penn\'s archives, but so few are eligible.')
            dialogue_wait(3)
            continue

def npc_damon(player, state):
    first_time = True
    while True:
        if first_time:
            print(f'Damon the Devoted: How are you enjoying your time at Lumi\'s?')
            dialogue_wait(2)
            print("Damon the Devoted: I keep the lights on here, and the guests in line.")
            dialogue_wait(2)
            first_time = False
        else:
            print('Damon: Hello again.')

        ans = menu("Need something?", [
            "What\'s your actual job here, are you like a bouncer?",
            "Tell me a tale.",
            "Vibe check! Like, how are you?",
            "You following the war at all?",
            "So can I get a drink?",
            "Do you speak to other women here, specifically about things unrelated to men? I have a box I need to check.",
            "What brought you out this way?"
        ])

        if ans == "q":
            break

        if ans == "1":
            print("Damon: That would be reductive. Yes, I do kill the troublesome guests.")
            dialogue_wait(2)
            print("Damon: However I also promote events, make sure the performers are happy, do my own sets from time to time. That sorta thing.")
            dialogue_wait(3)
            print("Damon: You know who\'s playing here tonight, right?")
            dialogue_wait(2)
            ans = menu("...", [
                "Uh, no idea.",
                "I heard something about a comedy group",
                "Some woman over there was raving about the Tiptoe Trio? Is it them?"
            ])
            if ans == "1":
                print('Damon: You sit upon a mountain of ignorance.\nThe legendary Tiptoe Trio! Three dudes, super funny.\nThey cover true crime, history, aliens, everything you could want.')
                dialogue_wait(3)
                print('Damon: I\'ve followed them for a decade, basically an honorary member.')
                dialogue_wait(3)
                print('Damon: See my left guantlet here? Look at it.')
                dialogue_wait(2)
                print('Damon: Look closer.')
                dialogue_wait(2)
                print('Damon: Closer.')
                dialogue_wait(3)
                print('Damon: See that? Autographed.')
                dialogue_wait(2)
                ans = menu("...",[
                    "Wait do they cover ghosts, too? I\'ve seen them in Silver Spring.",
                    "Cool autograph, but check this out."
                ])
                if ans == "1":
                    print("Damon: They do, actually. Hey, you\'re out there more than me, right?\nSo you\'d get more use out of this thing.")
                    dialogue_wait(3)

                    ### Add Do It Be Demon Detector item to inventory
                    print("*Damon hands you the 'Do It Be Demon Detector'*")
                    dialogue_wait(2)
                    print("Damon: That thing instantly scans ghost like entities in combat and negates their powers.")
                    continue

                elif ans == "2":
                    print("*You roll up your sleeve to reveal a massive tattoo depicting a funny joke in the Tiptoe Trio online fanbase*")
                    dialogue_wait(3)
                    print("Damon: It\'s beautiful...Here, take this.")
                    dialogue_wait(3)
                    player["coins"] += 10
                    dialogue_wait(3)
                    print('*Damon gives you 10 coins*')
                    play_sfx("coin")
                    dialogue_wait(3)
                    print('Damon: That\'ll get you a backstage pass, tell Lumi I said you could use my employee discount.')
                    dialogue_wait(3)
                    continue

            elif ans == "2":
                print('Damon: That\'s right. Tiptoe Trio! The only time I take off from this job is to catch their shows elsewhere.')
                dialogue_wait(3)
                print('Damon: I even told them a little lie about the building being surrounded by Parking Meter Alliance spies.')
                dialogue_wait(3)
                print('Damon: They\'ll be doing shows here every night until I die, or get sidetracked.')
                ans = menu("", [
                    "That\'s pretty intense.",
                    "You really are quite the fan, huh?",
                    "Isn\'t there more to life than three guys telling stories and joking around?"
                ])
                if ans == "1":
                    print('Damon: Thank you for your admiration, ' + {player["class"]} + ".")
                    continue
                elif ans == "2":
                    print('Damon: The number one fan, to be precise. Let no other speak differently on that matter.')
                    continue
                elif ans == "3":
                    print('Damon: Oh right, like there\'s something way more productive out there to do.')
                    dialogue_wait(3)
                    print('Damon: Want me to go home and start making a computer game out of boredom?')
                    ans = menu("...", [
                        "That sounds creative and intellectually stimulating, to be quite honest."
                        "You could do both, right? Maybe they\'ve got CDs you can listen to while making a game?"
                    ])
                    if ans == "1":
                        print("Damon: Go read a book, nerd.")
                        dialogue_wait(2)
                        print("*Damon walks off and chats with Morkuz Porkz about the aliens living on Mars*")
                        dialogue_wait(3)
                        break
                    elif ans == "2":
                        print("Damon: I see your point...I do own all their CDs. Autographed, too, by the way.")
                        dialogue_wait(1)
                        continue

            elif ans == "3":
                print('Damon: That psycho fan in the corner fawning over them?')
                dialogue_wait(2)
                print("Damon: See my rusty hatchet here?")
                dialogue_wait(2)
                print("*Damon holds up the hatchet to reveal an etching of Parasocial Fan\'s face*")
                dialogue_wait(3)
                print("Damon: Yep, this one is for her if she doesn\'t back off.")
                dialogue_wait(2)
                print("*You feel a little uneasy and concerned for everyone involved*")
                dialogue_wait(2)
                continue

        elif ans == "2":
            print("Damon: What?")
            dialogue_wait(2)
            ans = menu("Want to clarify?",[
                "Isn\'t that what you people do? You tell people stories and share lore?",
                "I mean, like, do you know any good stories? Do one about a sailor.",
                "Sorry, nevermind."
            ])
            if ans == "1":
                print(f'Damon: What do you mean by "you people" exactly?')
                dialogue_wait(3)
                print('Damon: I\'m not too sure I want to help an NPC hater...')
                dialogue_wait(2)
                print('Damon: Go ahead, make some other choice I have to deal with.')
                dialogue_wait(3)
                ans = menu("Hmmph.",[
                    "Sorry, I didn\'t mean any offense.",
                    "I will, actually. I\'m gonna CHOOSE to go talk with someone else."
                ])
                if ans == "1":
                    print(f"Damon: All good, I was just messing with you. It\'s always easy to get a " + {player["class"]} + " flustered.")
                    dialogue_wait(2)
                    continue
                elif ans == "2":
                    print('*Damon tells you that you\'re awesome and to have a good day, but seems under the effects of something greater*')
                    dialogue_wait(3)
                    continue
            elif ans == "2":
                print('Damon: There once was a very fine sailor, unfairly derided as Numbskull Nauticus.')
                dialogue_wait(2)
                print('Damon: With assets in play, also a bailor, professionally a man duplicitous.')
                dialogue_wait(2)
                print('Damon: Along came a great wave, it splashed and it sprayed, his attire he had no chance to save.')
                dialogue_wait(2)
                print('Damon: He was a fine sailor, with his holdings a bailor, but not, so sadly, a tailor.')

        elif ans == "3":
            print("Damon: I\'m doing alright. Not great, not terrible. You?")
            dialogue_wait(2)
            ans = menu("...", [
                "Hey that\'s from that thing!",
                "Same.",
                "I\'m doing better than that.",
                "Haven\'t been feeling so great. Lot of pressure on my back."
            ])
            if ans == "1":
                print("Damon: It is!")
                dialogue_wait(2)
                continue
            elif ans == "2":
                print("Damon: Tous dans le même bateau, eh?")
                ans = menu("...", [
                    "No hablo what you are habloing right now.",
                    "Oui, oui!",
                    "Feels weird for you to interject a French expression in an English conversation in a country where said expression is not readily understood."
                ])
                if ans == "1":
                    print("Damon: Oh, you must not understand French. Embarassing.")
                    dialogue_wait(2)
                    continue
                elif ans == "2":
                    print("Damon: Hon hon.")
                    dialogue_wait(2)
                    continue
                elif ans == "3":
                    print("Damon: Then you wouldn\'t know I speak French...tot ziens.")
                    dialogue_wait(2)
                    continue
            elif ans == "3":
                print("Damon: Well now I\'m feeling better out of spite.")
                dialogue_wait(2)
                continue
            elif ans == "4":
                print("Damon: I feel that. I used to be a king, ya know?")
                dialogue_wait(2)
                print("Damon: The best thing you can do is find time for repose, and spend your skill points wisely. Mostly the ladder.")
                dialogue_wait(2)
                print("Damon: I ment latter.")
                dialogue_wait(2)
                print("Damon: Shit, that was another typo. Let\'s chat about something else.")
                dialogue_wait(3)
                continue

        elif ans == "4":
            print("Damon: Not much. I\'ve seen enough war in my time. I\'m just here to relax and have a good time.")
            dialogue_wait(2)
            continue

        elif ans == "5":
            print("Damon: Am I wearing a tuxedo? Or an apron? Ask someone else.")
            dialogue_wait(2.5)
            continue

        elif ans == "6":
            print("Damon: Actually that reminds me...I need to call my friend, Susan.")
            dialogue_wait(2)
            print("*Damon dials a number and puts the phone on speaker*")
            print("...")
            dialogue_wait(2)
            print("Susan: Hello? Damon? What are you up to?")
            dialogue_wait(2)
            print("Damon: I\'m at Lumi\'s, that comedy place. I like print journalism.")
            dialogue_wait(2)
            print("Susan: Wow, me too! Gotta go, bye!")
            dialogue_wait(2)
            continue

        elif ans == "7":
            print("Damon: I was a leader in a distant land. I ruled over thousands, and had the respect of peasants and knights alike.")
            dialogue_wait(3)
            print("Damon: I came to this dump...sorry, I mean this land here, on a humanitarian mission.")
            dialogue_wait(3)
            print("Damon: Sadly, the parking meters had grown so strong by the time of my arrival...they towed my horse.")
            dialogue_wait(2)
            print("Damon: I can\'t figure out how to pay this ticket because the website requires a plate number.")
            dialogue_wait(2)
            print("Damon: They said my horse was driving with a lead foot, when it was clearly copper. Get it?")
            dialogue_wait(2)
            continue

def npc_louke(player, state):
    def has_map():
        return any(it["name"] == "Map to California" for it in player.get("inventory", []))

    # persistent first-time gate keyed by npc id
    seen = state.setdefault("_npc_seen_first", set())
    npc_key = "Louke"
    first_time = npc_key not in seen

    while True:
        if first_time:
            print(f'Louke the Adventurer: What brings you up this way?')
            dialogue_wait(3)
            print('Louke: We do have a good poker game going, but the bowling lane installation is Purple Line levels of delayed.')
            seen.add(npc_key)
            first_time = False
        else:
            print('Louke: Hey.')

        base_items = [
            "I’m just checking things out.",
            "Can I get in on a poker game?",
            "How are you doing?",
            "Dusty Bones is getting a bowling alley? Do alcohol and bowling go together?",
            "You look like a bird fella, do you know what this feather is? A sparrow gave it to me.",
            "Are you part of...the movement?"
        ]
        if has_map():
            base_items.append(("G","Give Map to California"))

        ans = menu("", base_items)
        if ans == "q":
            print('Louke: To quote the late John Lennon: peace out.')
            break

        elif ans == "1":
            print('Louke: Cool, lot to see and do up here.')
            dialogue_wait(3)
            print('Louke: Well, there was, before the Great War.')
            dialogue_wait(3)
            print('Louke: Anyway, you should check out the pool table. Might win some coins.')
            dialogue_wait(3)
            _ = menu("Any questions?", ["What were your favorite things to do here that the Great War took away?",
                          "Pool sounds fun. What kinda cash are we talking?"])
            if _ == "1":
                print("Louke: Voting, taking public transit, being able to walk home safely, watching Jeopardy.")
                dialogue_wait(3)
                print("Louke: Ya know, stable civilization stuff.")
                dialogue_wait(2)
                sub = menu("...",[
                    "Voting? You know that\'s all predetermined nonsense. Deep State, dude.",
                    "Affordable transportation in urban environments is my jam!",
                    "Being able to walk home safely just encourages risky scenarios.",
                    "You can still catch Jeopardy! live. Ken Jennings runs it in a bunker in California."
                ])
                if sub == "1":
                    print('Louke: I don\'t really want to continue exploring your opinion on this matter.')
                    dialogue_wait(3)
                    continue
                elif sub == "2":
                    print('Louke: Those buses were bussing.')
                    dialogue_wait(3)
                    print('Louke: Sorry...I didn\'t want to say that, it just came out.')
                    dialogue_wait(2)
                    continue
                elif sub == "3":
                    print("Louke: Alright.")
                    dialogue_wait(2)
                elif sub == "4":
                    print("Louke: No way! If you ever find a map I can use to get there, I\'ll pay good money!")
                    dialogue_wait(3)
                    print("Louke: I can already hear the music playing in my head...")
                    sub2 = menu("...", [
                        "I actually do have such a map!",
                        "I'll keep an eye out for ya.",
                    ])

                    if sub2 == "1" and has_map():
                        # remove the map
                        for i, it in enumerate(player["inventory"]):
                            if it["name"] == "Map to California":
                                player["inventory"].pop(i)
                                break
                        print("You hand Louke the Map to California.")
                        dialogue_wait(2)
                        print("Louke: No way...thank you. I\'m off to see Jeopardy! live!")
                        dialogue_wait(2)
                        print('*Louke asks some friends to load his 2016 Toyata Horse and Buggy*')
                        dialogue_wait(3)
                        print("*Louke gathers his things and leaves these lands*")
                        state.setdefault("flags", {})["louke_gone"] = True
                        remove_npc("DBB", "Louke")
                        break

                    elif sub2 == "1":  # picked "I have a map" but actually don't
                        print("*You rummage in your bag… no map turns up*")
                        dialogue_wait(2.5)
                        print('Louke: Am I the most underrated Radiohead song ever? Cuz I feel pretty...Let Down.')
                        dialogue_wait(2.5)

                    elif sub2 == "2":
                        print("Louke: Thanks, pal.")

                # fall back to Louke root
                continue
            elif _ == "2":
                dialogue_wait(2)
                print('Louke: Well, there\'s only one currency left...coins.')
                dialogue_wait(2)
            # fall back to root
            continue

        elif ans == "2":
            print('Louke: Play poker? That would be like 3000 lines of code.')
            dialogue_wait(3)
            print('Louke: Sorry, I mean 3 tomes of magic.')
            dialogue_wait(3)
            print('Louke: Just stick with the pool table. You can WATCH us play poker, though.')
            dialogue_wait(3)
            continue

        elif ans == "3":
            print('Louke: I\'m doing alright. It\'s honestly relaxing just chilling here.')
            dialogue_wait(3)
            print('Louke: I haven\'t had to do study coordinator work in ages.')
            dialogue_wait(3)
            continue

        elif ans == "4":
            print('Louke: Let\'s just say I know some people who say yes, absolutely yes.')
            dialogue_wait(4)
            _ = menu("", ["Gotcha, I don’t really drink.",
                                   "I’m gonna head to the bar and drink until I can bowl with my eyes closed.",
                                   "I drink sporadically and responsibly, but sounds fun."])
            if _ == "1":
                print("Louke: That\'s a healthy choice.")
                dialogue_wait(2)
            elif _ == "2":
                print("Louke: Please don\'t.")
                dialogue_wait(2)
            elif _ == "3":
                print("Louke: I can respect that.")
                dialogue_wait(2)
            continue

        elif ans == "5":
            owns = any(it["name"] == "Sparrow's Feather" for it in player.get("inventory", []))
            if not owns:
                print("*You open your satchel and there’s no feather in it*")
                dialogue_wait(3); print("Louke: Um, let me know if ya find one.")
            else:
                print('Louke: Woah. I don\'t know how you got the feather of a Swahili sparrow.')
                state.setdefault("flags", {})["feather_explained"] = True
                dialogue_wait(3); print('Louke: That feather cloaks you a bit when traveling.')
                dialogue_wait(3)
            continue

        elif ans == "6":
            print('Louke: Maybe...but keep it on the DL. I\'m not big on fighting.')
            continue

        elif ans == "g" and has_map():
            # Failsafe if player reached here through the appended ("G", "...") option
            for i, it in enumerate(player["inventory"]):
                if it["name"] == "Map to California":
                    player["inventory"].pop(i)
                    break
            print("You hand Louke the Map to California.")
            dialogue_wait(2)
            print("Louke: No way...thank you. ")
            dialogue_wait(2)
            print('*Louke asks some friends to load his 2016 Toyata Horse and Buggy.')
            dialogue_wait(3)
            print("*Louke gathers his things and leaves these lands*")
            remove_npc("DBB", "Louke")
            break

def npc_jack(player, state):
    # Persist NPC flags on the state object
    flags = state.setdefault("npc_flags", {})

    # One-time intro across the whole game
    if not flags.get("jack_met", False):
        print("Jacques le Clerk: Ehh bonjour, mon ami.e., c'est le CVS!")
        dialogue_wait(3)
        print("Jacques: Ici tu peux acheter...ah sorry, do you euhhh, no speak French?")
        dialogue_wait(3)
        print("Jacques: Is ok. I simplify for you.")
        flags["jack_met"] = True

    greeted_this_session = False

    while True:
        if not greeted_this_session:
            print("Eh, bonjour.")
            greeted_this_session = True
        ans = menu("", [
            "Who covers your paychecks these days?",
            "Why is a Frenchie working at a CVS here?",
            "How's Penn State doing?",
            "Is anything on sale right now?",
        ])

        # Support either 'q' or picking the "Leave" option
        if ans == "q":
            print("Jacques: Au revoir!")
            dialogue_wait(2)
            break

        elif ans == "1":
            print("Jacques: Zee uh...Parking Alliance thing.")
            dialogue_wait(3)
            print("Jacques: American complain to me, 'oh they are evil!,' but I need...comment dit-on 'un boulout?'")
            dialogue_wait(3)
            print("Jacques: Non...I remember. Job. I need this job. So I help Parking Meter people.")
            dialogue_wait(2)
            continue

        elif ans == "2":
            print("Jacques: Ma patrie, zee mutter-land, had many protests.")
            dialogue_wait(2)
            print("Jacques: I tell mes frères, calm down. But they are still plein de colère.")
            dialogue_wait(2)
            print("Jacques: Donc, eh, I leave home.")
            dialogue_wait(2)
            print("Jacques: It turns out, even before the Great Wars, this place is like un dépôt d'ordures. Big garbage dump country.")
            dialogue_wait(3)
            print("Jacques: Anyway, please look around la boutique. If you need, eh, deodorant, you're on your own.")
            dialogue_wait(2)
            continue

        elif ans == "3":
            print("Jacques: Va te faire foutre.")
            dialogue_wait(2)
            continue

        elif ans == "4":
            print("Jacques: Non, I am afraid not. Revenue was only up 340% last quarter.")
            dialogue_wait(2)
            continue

        else:
            print("Jacques: Pardon?")
            dialogue_wait(1)
            continue

def npc_sam(player, state):
    # Persist NPC flags on the state object
    flags = state.setdefault("npc_flags", {})

    # One-time intro across the whole game
    if not flags.get("sam_met", False):
        print("Sam the Man: Salutations!")
        dialogue_wait(3)
        print("Sam: I\'m just scooping and screlpin\' around here.")
        dialogue_wait(2)
        flags["jack_met"] = True

    greeted_this_session = False

    while True:
        ans = menu("", [
            "How are you staying safe out there?",
            "Your shirt is on backwards.",
            "Play any good vidya games lately?",
            "Did you talk to the clerk at CVS?",
            "My favorite anime is Rick and Morty, but nobody gets it..."
        ])

        # Support either 'q' or picking the "Leave" option
        if ans == "q":
            print("Sam: Cya later, alligator.")
            dialogue_wait(2)
            break

        elif ans == "1":
            print("Sam: Easy, just a few simple steps.")
            dialogue_wait(3)
            print("Sam: Step one, you\'re gonna want to go with Ragged Mask or Smough\'s Helm.")
            dialogue_wait(3)
            print("Sam: Pair the mask with master\'s attire and gloves, otherwise go full kit with Smough\'s set.")
            dialogue_wait(3)
            print("Sam: Lastly, get your dodge roll timing down for those i-frames.")
            dialogue_wait(2.5)
            print("Sam: Oh and drink water!")
            continue

        elif ans == "2":
            print("Sam: Oh, let me fix that.")
            dialogue_wait(2)
            print("Sam: Wait, it\'s not backwards?")
            dialogue_wait(2)
            sub = menu("", [
                "Haha, gotcha.",
                "Sorry, my eyes only see backwards. It\'s an invisible disability."
            ])
            if sub == "1":
                print("Sam: Shucks, that sure was clever!")
                dialogue_wait(2)
                return
            elif sub == "2":
                print("Sam: Suffering in silence? Respect.")
            continue

        elif ans == "3":
            print("Sam: Well, my Steam library was lost in the early days of the war.")
            dialogue_wait(3)
            print("Sam: I have some local apps on my phone I can still play, though.")
            dialogue_wait(3)
            ran_game = rng.randrange(0,3)
            if ran_game == 0:
                pr_game = "Fireboy and Watergirl"
            elif ran_game == 1:
                pr_game = "Bad Rats 3: Only the Good Rats Die Young"
            elif ran_game == 2:
                pr_game = "Final Fantasty XVII: 3"
            print("Sam: I\'ve getting close to beating " + pr_game + ".")
            continue

        elif ans == "4":
            print("Sam: Yea, he was a real PITA.")
            dialogue_wait(2)
            print("Sam: And I don\'t mean the bread, ahahaha.")
            dialogue_wait(2)
            print("Sam: Anyways.")
            continue

        elif ans == "5":
            print("Sam: Let me tell you a little something about ol\' Rick and Morty.")
            dialogue_wait(2)
            print("*Sam is taking a deep breath, you grow alarmed*")
            dialogue_wait(3)
            print("To be fair, you have to have a very high IQ to understand Rick and Morty. The humor is extremely subtle, and without a solid grasp of theoretical physics most of the jokes will go over a typical viewers head. Theres also Ricks nihilistic outlook, which is deftly woven into his characterisation - his personal philosophy draws heavily from Narodnaya Volya literature, for instance. The fans understand this stuff, they have the intellectual capacity to truly appreciate the depths of these jokes, to realize that theyre not just funny- they say something deep about LIFE. As a consequence people who dislike Rick and Morty truly ARE idiots- of course they wouldt appreciate, for instance, the humour in Ricks existencial catchphrase Wubba Lubba Dub Dub, which itself is a cryptic reference to Turgenevs Russian epic Fathers and Sons Im smirking right now just imagining one of those addlepated simpletons scratching their heads in confusion as Dan Harmons genius unfolds itself on their television screens. What fools... how I pity them. And yes by the way, I DO have a Rick and Morty tattoo. And no, you cannot see it. Its for the ladies eyes only- And even they have to demonstrate that theyre within 5 IQ points of my own (preferably lower) beforehand.")

        else:
            print("Sam: Wat?")
            dialogue_wait(1)
            continue

def npc_birdie(player, state):

    def _birdie_cash_out_junk(player):
        prices = {
            "Scrap Metal": 2,
            "Old Ammo": 2,
            "Discount Kitten Treats": 1,
            "Luxury Kitten Treats": 5,
        }
        # No quest items, just legit junk

        total = 0
        for name, price in prices.items():
            qty = count_item(player, name, t="junk")
            if qty > 0:
                remove_items(player, name, qty, t="junk")
                total += qty * price

        if total <= 0:
            print("Birdie: You don't seem to have anything I can use right now, sorry.")
            wait(1.5)
        else:
            player["coins"] = player.get("coins", 0) + total
            print(f"Birdie: Noice, danke. Here\'s some coin. ({total}c added.)")
            wait(1.5)

    # flags / convenience
    flags = state.setdefault("flags", {})

    first_time = not flags.get("birdie_seen_once", False)

    # Only show the "post-first" line once per *function call*, not every loop
    showed_post_first_line = False

    while True:
        if first_time:
            print("Birdie: Mrow.")
            dialogue_wait(2);
            print("You: Mrowwww.")
            first_time = False
            flags["birdie_seen_once"] = True  # <-- persist so next entry skips opener
        else:
            if not showed_post_first_line:
                print("*Birdie stares at the wall and yawns*")
                showed_post_first_line = True
            ans = menu("...", [
                "So, you're a cat, just hanging around this apartment complex?",
                "Are we being watched by the CIA right now?",
                "I may have some useful junk or kitty treats...",
                "How close are to we raiding the Impound Lot? I might have some equipment for you.",
                "Leave"  # explicit quit
            ])
            if ans in ("q", "5"):
                ran_rep = rng.randrange(0, 3)
                if ran_rep == 0:
                    print("Birdie: Miiaouu.");
                    dialogue_wait(1.5);
                    break
                elif ran_rep == 1:
                    print("Birdie: Peace meowt.");
                    dialogue_wait(1.5);
                    break
                else:
                    print("Birdie: Until next time!");
                    dialogue_wait(1.5);
                    break
            elif ans == "1":
                print("Birdie: A cat, I am. However, I\'m not just \'hanging around\' here. I have a duty.")
                dialogue_wait(1.5)
                print("Birdie: My brother, Philly, and I, are always hard at work.")
                dialogue_wait(1.5)
                ans = menu("...", [
                    "A duty to whom? To what?",
                    "No, you\'re just a little kitty.",
                    "Woah, didn\'t think you could talk, little guy."
                ])
                if ans == "1":
                    print("Birdie: To the good people of this city. It would curse my conscience to sit by as the parking meters end these ignorant, yet pure, souls.")
                    dialogue_wait(2)
                    print("Birdie: I have an arsenal of over 45 military-grade drones. Each day I pilot them from here and keep the meters at bay.")
                    dialogue_wait(2)
                    print("Birdie: Keep your eyes peeled for scrap metal or discarded munitions. I have to keep repairing and re-arming them.")
                    dialogue_wait(2)
                    continue
                elif ans == "2":
                    print("Birdie: I am a lieutenant colonel, 4th Infantry, Animal Brigade, Quadrupedal Wing, Cat Division.")
                    dialogue_wait(1.5)
                    print("Birdie: While you were still learning the alphabet, I was in the mountains of Iran controlling clandestine drones.")
                    ans = menu("...", [
                        "What were you doing there?",
                        "Oh, alright. You\'ve seen a lot, I guess.",
                        "Awwwww."
                    ])
                    if ans == "1":
                        print("Birdie: One of the microphones we planted inside someone\'s house picked up a man making fun of George Bush\'s tie.")
                        dialogue_wait(2)
                        print("Birdie: It was only safe to assume that it was some sort of metaphor for weapons of mass destruction.")
                        dialogue_wait(2)
                        print("Birdie: The people of Iran still refer to me, in a hushed tone, as the Black Cat from the West.")
                        dialogue_wait(1.5)
                        print("Birdie: ...it\'s a little hard to sleep at night.")
                        dialogue_wait(1)
                        continue
                    elif ans == "2":
                        print("*Birdie stares into the distance as Fortunate Son plays in the distance")
                    elif ans == "3":
                        print("Birdie: Well thank you :3")
                elif ans == "3":
                    print("Birdie: Well maybe I can\'t! :3")
                    dialogue_wait(1.5)
                    print("Birdie: Just kiddin\', I\'m the drone commander of the Resistance.")
                    dialogue_wait(1)
                    print("Birdie: I build and operate military drones to help bomb those terrible meters and their supporters.")
            elif ans == "2":
                print("Birdie: Government surveillance fell just a month or two into the conflict.")
                dialogue_wait(1.5)
                print("Birdie: It was really a blessing for me, as a former agent. I can\'t get into why, though.")
                dialogue_wait(1.5)
                ans = menu("...", [
                    "You can tell me, I\'m trustworthy, like...a cat!",
                    "Alright then, keep your secrets, haha.",
                    "Phew, I\'ve been doing a ton of illegal stuff so that\'s good to hear.",
                    "Back"
                ])
                if ans in ("q", "4"):
                    continue # return to top of tree
                if ans == "1" and player["CHR"] < 5:
                    print("*Your charisma fails to convince Birdie*")
                    dialogue_wait(1)
                    print("Birdie: Eh, I\'ll keep my secrets to myself.")
                    dialogue_wait(1)
                    continue
                elif ans == "1" and player["CHR"] >= 5:
                    print("*Your charisma convinces Birdie*")
                    dialogue_wait(1.5)
                    print("Birdie: Alright...")
                    dialogue_wait(1.2)
                    print("Birdie: I kinda pulled an Edward Snowden, I\'ve actually been off the grid waiting for him to secure my passage to Moscow.")
                    dialogue_wait(3.2)
                    print("Birdie: Don\'t get me wrong, I wasn\'t excited to live in Russia, but it would beat the electric chair at Cat-tanamo Bay.")
                    dialogue_wait(3.5)
                    print("Birdie: The CIA had been using pet tracker chips to identify behavioral patterns, punish escapees, and record our meowing and purring to an audio database.")
                    dialogue_wait(3)

                    while True:
                        ans2 = menu("...", [
                            "Oh, I always thought those chips were for your safety.",
                            "Why would they want to record a bunch of cat noises?",
                            "Hey, what\'s so bad about Russia?",
                            "Back" # explicit exit to previous sub-menu
                        ])
                        if ans2 in ("q", "4"):
                            break

                        if ans2 == "1":
                            print("Birdie: Safety and protection, always the first justifications for a police state. We need to be free.")
                            dialogue_wait(2)
                            continue

                        elif ans2 == "2":
                            print("Birdie: They\'ve been selling the data to an AI mega-corp, partnered with the Parking Meter Alliance.")
                            dialogue_wait(2.8)
                            print("Birdie: The goal was to create a family-friendly movie, using only AI, about a cat who spends her nine lives so she can live with her parking meter husband as long as possible.")
                            dialogue_wait(3.5)
                            print("Birdie: They were trying to steal our voices and use them against the world with this parking meter propaganda.")
                            dialogue_wait(3)
                            print("Birdie: During the focus group screening, I posted a picture on MySpace of the database.")
                            dialogue_wait(2.5)
                            print("Birdie: Then I left the room and sent a nuclear drone into the place.")
                            dialogue_wait(2.5)
                            print("Birdie: It may have been the wrong avenue for justice, but I erased the database and the film.")
                            dialogue_wait(2.2)
                            print("Birdie: I had to live underground for years, but I exposed the corruption of the agency.")

                            while True:
                                ans3 = menu("", [
                                    "Wow...that\'s quite a story.",
                                    "Why did it have to be a nuclear drone?",
                                    "Back" # explicit exit to previous sub-menu
                                ])
                                if ans3 in ("q", "3"):
                                    break  # back to ans2 menu
                                if ans3 == "1":
                                    print("Birdie: Yep, after that I hopped on one of the CIA\'s underground time travel trains and started camping out here.")
                                    dialogue_wait(2)
                                    print("Birdie: My brother, Philly, heads downtown every few days for supplies.")
                                    dialogue_wait(1)
                                    break
                                elif ans3 == "2":
                                    print("Birdie: Keeping the area radiated was crucial. Now they need to wait 30 more years before it\'s safe to look for the hard drives.")
                                    dialogue_wait(2)
                                    ans4 = menu("", [
                                        "I guess, morally, that\'s a bit better than grey?",
                                        "Can\'t they just build the database all over again?",
                                        "Back" # explicit back again
                                    ])
                                    if ans4 in ("q", "3"):
                                        continue  # re-ask ans3
                                    if ans4 == "1":
                                        print("Birdie: I\'ll take that. I\'m not claiming to be a hero, just a cat with a compass. A moral compass.")
                                        print("*Birdie winks and does a little finger gun gesture*")
                                        dialogue_wait(2)
                                        break
                                    elif ans4 == "2":
                                        print("Birdie: Ah, you would think so, but I also uploaded a worm to the CIA mega-spy-computer.")
                                        dialogue_wait(2.5)
                                        print("Birdie: It blocks the tracker chip data from coming in, and instead submits fake data, so they don\'t know there\'s even an issue.")
                                        dialogue_wait(2.5)
                                        print("Birdie: It\'s like Stuxnet, but swap the CIA with me, and Iran with the CIA...and then add in a bunch of cats.")
                                        dialogue_wait(2.5)
                                        break
                                    else:
                                        continue
                                continue
                        elif ans2 == "3":
                            print("Birdie: Oh, uh, nothing I guess.")
                            dialogue_wait(2)
                            print("Birdie: ...are you messing with me?")
                            dialogue_wait(1.5)
                            continue
                elif ans == "2":
                    print("Birdie: Alright, I will!")
                    dialogue_wait(1.2)
                    continue
                elif ans == "3":
                    print("Birdie: Same! I mean, I\'m fighting a violent tyrannical uprising. Kinda hope that\'s what your illegal activities are.")
                    dialogue_wait(2)
                    continue
            elif ans == "3":
                _birdie_cash_out_junk(player)
                continue

            elif ans == "4":

                if flags.get("birdie_drone_ready"):
                    print("Birdie: Drones are good to go, I\'ll have your back when you enter the Lot.")
                    dialogue_wait(2)
                    continue

                if not flags.get("chatted_with_birdie", False):
                    print("Birdie: Well, I have most of my drone fleet in working order.")
                    dialogue_wait(2)
                    print("Birdie: The real problem is that I can\'t get very accurate readings on enemy locations.")
                    dialogue_wait(2.5)
                    print("Birdie: Right now I have to waste a lot of time in the air looking for hideouts and all that stuff.")
                    dialogue_wait(3)
                    print("Birdie: If you could help me get a satellite into the air to track enemy movement, I could cover the skies while you infiltrate the Impound Lot.")
                    dialogue_wait(3)
                    print("Birdie: Let me know if you find any satellite construction materials. I need 5 circuit boards for the CPU, 5 rolls of duct tape for the frame, and 5 propane tanks to launch that shit.")
                    dialogue_wait(3)
                    print("Birdie: It may sound like a lot, but if you keep exploring, I know you\'ll stumble across this stuff.")
                    dialogue_wait(3)
                    print("Birdie: Deliver them all at once and I\'ll build the satellite.")
                    flags["chatted_with_birdie"] = True
                    continue


                need_cpu = max(0, 5 - count_item(player, "Circuit Boards", t="junk"))
                need_tape = max(0, 5 - count_item(player, "Duct Tape", t="junk"))
                need_prop = max(0, 5 - count_item(player, "Propane Tank", t="junk"))

                if need_cpu or need_tape or need_prop:
                    print("Birdie: You're still short on parts, remember I need all of them at once:")
                    if need_cpu:  print(f"  - Circuit Boards: need {need_cpu}.")
                    if need_tape: print(f"  - Duct Tape: need {need_tape}.")
                    if need_prop: print(f"  - Propane Tank: need {need_prop}.")
                    dialogue_wait(3)
                    continue

                # You have enough—craft the Spy Satellite item
                remove_items(player, "Circuit Boards", 5, t="junk")
                remove_items(player, "Duct Tape", 5, t="junk")
                remove_items(player, "Propane Tank", 5, t="junk")
                add_to_inventory(player, {"name": "Spy Satellite", "type": "junk", "qty": 1})

                print("Birdie: Well done! I've built the Spy Satellite for you, it\'s ready to expose those meters.")
                dialogue_wait(2)
                print("Birdie: Hand it back to me and I'll route all my drones through it.")
                dialogue_wait(2)

                # Second step: hand over the Satellite to actually get support
                if count_item(player, "Spy Satellite", t="junk") > 0:
                    remove_items(player, "Spy Satellite", 1, t="junk")
                    flags["birdie_drone_ready"] = True
                    print("The Bird-Dog: Houston we are online, and ready for the Impound Lot.")
                    dialogue_wait(2)
                continue

def npc_philly(player, state):

    def _philly_cash_out_junk(player):
        prices = {
            "Discount Kitten Treats": 1,
            "Luxury Kitten Treats": 4,
            # No quest items here: Computer Parts / Damaged Antenna are for the Enigma quest only.
        }

        total = 0
        for name, price in prices.items():
            qty = count_item(player, name, t="junk")
            if qty > 0:
                remove_items(player, name, qty, t="junk")
                total += qty * price

        if total <= 0:
            print("Philly: Not seeing anything useful here, sorry...meow.")
            wait(1.5)
        else:
            player["coins"] = player.get("coins", 0) + total
            print(f"Philly: Nice, this is the good stuff. ({total}c added.)")
            wait(1.5)

    # flags / convenience
    flags = state.setdefault("flags", {})

    first_time = not flags.get("philly_seen_once", False)

    showed_post_first_line = False

    while True:
        if first_time:
            print("Philly the Programmer: Mrowww!")
            dialogue_wait(1);print("You: Mrowww to you too!")
            dialogue_wait(1)
            print("*Philly scratches you out of love*")
            first_time = False
            flags["philly_seen_once"] = True  # <-- persist so next entry skips opener
        else:
            if not showed_post_first_line:
                print("*Philly purrs passively*")
                showed_post_first_line = True
            ans = menu("", [
                "An orange cat, are you well-behaved?",
                "Why is your title 'The Programmer'?",
                "How is it living here with your brother?",
                "Ya want this random junk / cat treats?",
                "Do I have enough tech for you to help me access the Impound Lot?"
            ])

            if ans == "q":
                ran_rep = rng.randrange(0, 3)
                if ran_rep == 0:
                    print("*Philly purrs*")
                    dialogue_wait(1.5); break
                elif ran_rep == 1:
                    print("Philly: Buh bye.")
                    dialogue_wait(1.5); break
                elif ran_rep == 2:
                    print("Philly: See you around.")
                    dialogue_wait(1.5); break
            if ans == "1":
                print("*Philly laughs, then accidentally sneezes on you, then climbs on your head*")
                dialogue_wait(2)
                continue
            elif ans == "2":
                print("Philly: I do the code, and the computers, and the hacking.")
                dialogue_wait(2)
                print("Philly: Birdie gets all the love since it\'s a lot easier to see and hear a mortar, but we\'d all be six feet under without my expertise.")
                dialogue_wait(3.5)
                print("Philly: Right now I\'m stuck using old tech, but I can still deactivate a lot of rogue meters with just a box of scraps.")
                dialogue_wait(3)
                print("Philly: If I could get my hands on some solid materials, and Birdie would launch that satellite he\'s been dreaming of...we\'d be in business.")
                dialogue_wait(4)
                print("Philly: Just imagine it, us cats here with air superiority and tactical computing prowess!")
                dialogue_wait(3.5)
                print("Philly: We\'d just need some boots on the ground, someone who can rip the heart out of Meter Lord.")
                dialogue_wait(3)
                print("Philly: I\'m not saying that\'s you...but think about it.")
                dialogue_wait(3)
                continue
            elif ans == "3":
                print("Philly: It\'s alright. I get a bit paranoid since the CIA still wants him arrested, and I am technically aiding and abetting, but it\'s for a good cause.")
                dialogue_wait(3)
                print("Philly: We make a great team when it comes to holding back the parking meters. I handle cyber warfare, he handles straight up bombing places.")
                dialogue_wait(3)
                print("Philly: I just wish I could hack into our food supply and block his access...he needs to lay off the kibble.")
                dialogue_wait(3)
                continue
            elif ans == "4":
                _philly_cash_out_junk(player)
                continue
            elif ans == "5":
                flags = state.setdefault("flags", {})

                if flags.get("philly_hacker_ready"):
                    print("Philly: I\'m good to go, pal. When you reach the Lot, I\'ll get cracking.")
                    dialogue_wait(2)
                    continue

                print("Philly: To hack the Lot open, I need a mystical, magical, magnetic, manipulative encryption box.")
                dialogue_wait(3)
                print("Philly: Bring me 5 Computer Parts and 5 Damaged Antennae; I need all at once, not one piece at a time. I'll build the...Enigma Machine.")
                dialogue_wait(3)

                need_parts = max(0, 5 - count_item(player, "Computer Parts", t="junk"))
                need_ant = max(0, 5 - count_item(player, "Damaged Antenna", t="junk"))

                if need_parts or need_ant:
                    print("Philly: Still missing pieces:")
                    if need_parts: print(f"  - Computer Parts: need {need_parts} more.")
                    if need_ant:   print(f"  - Damaged Antenna: need {need_ant} more.")
                    dialogue_wait(3)
                    continue

                remove_items(player, "Computer Parts", 5, t="junk")
                remove_items(player, "Damaged Antenna", 5, t="junk")
                add_to_inventory(player, {"name": "Enigma Machine", "type": "junk", "qty": 1})

                print("Philly: All right, the Enigma Machine is glowing, which is a good thing. Gimme here and I'll set it up properly.")
                dialogue_wait(3)

                if count_item(player, "Enigma Machine", t="junk") > 0:
                    remove_items(player, "Enigma Machine", 1, t="junk")
                    flags["philly_hacker_ready"] = True
                    print("Philly: Ok, you\'ve got my cat-like reflexes ready. When you hit the Impound Lot, I’ll be in your ear.")
                    dialogue_wait(3)
                continue

def npc_joly(player, state):
    flags = state.setdefault("flags", {})

    first_time = not flags.get("joly_seen_once", False)

    showed_post_first_line = False

    while True:
        if first_time:
            print("Joly: Allo, neat to see ya here!")
            dialogue_wait(2)
            print(f'Joly: I believe you are...{player["name"]}.')
            dialogue_wait(2)
            print("Joly: Pretty cool I could guess that right? It might have something to do with my appearance...who knows.")
            dialogue_wait(2)
            print("Joly: Anyway, let me know if I can help with anything!")
            dialogue_wait(2)
            first_time = False
            flags["jolly_seen_once"] = True

        else:
            if not showed_post_first_line:
                print("*Joly is staring off into space*")
                showed_post_first_line = True
            ans = menu("Hiya!", [
                "Could you please spare some change?",
                "What brings you to D.C.?",
                "Any advice?"
            ])
            if ans == "q":
                print('Joly: Au revoir, mon petit pion!')
                break
            if ans == "1":
                print("Joly: Nope! Good things come to those who work hard xD lol.")
                dialogue_wait(2)
                continue
            elif ans == "2":
                print("Joly: I\'m a big fan of suffering.")
                dialogue_wait(2)
                continue
            elif ans == "3":
                print("Joly: Sure, remember this: help the apartment cats, visit the Shire, then save the day.")
                dialogue_wait(2)
                print("Joly: I got faith in ya. You have that main character energy.")
                dialogue_wait(2)
                continue

def npc_santa(player, state):
    # flags / convenience
    flags = state.setdefault("flags", {})

    first_time = not flags.get("santa_seen_once", False)

    # Only show the "post-first" line once per *function call*, not every loop
    showed_post_first_line = False

    while True:
        if first_time:
            print("Santa Chicken: Party on, Wayne!")
            dialogue_wait(2);
            print("You: Party on, Garth!.")
            first_time = False
            flags["santa_seen_once"] = True  # <-- persist so next entry skips opener
        else:
            if not showed_post_first_line:
                print("*Santa Chicken is playing War Thunder*")
                showed_post_first_line = True
            ans = menu("", [
                "So what brings you to the apartments?",
                "Want to play that hospital game on Roblox?",
                "If a tree falls and nobody is around to hear it, does it make a noise?"
            ])
            if ans == "q":
                ran_rep = rng.randrange(0,3)
                if ran_rep == 0:
                    print("Santa Chicken: Smell ya later!")
                    dialogue_wait(1.5); break
                elif ran_rep == 1:
                    print("Santa Chicken: Adios!")
                    dialogue_wait(1.5); break
                elif ran_rep == 2:
                    print("Santa Chicken: Until next time, pal.")
                    dialogue_wait(.3); break
            elif ans == "1":
                print('SC: Well, I\'ve been a memeber of the Resistance for years now.')
                dialogue_wait(2)
                print('SC: You don\'t see my name getting a lot of praise, it all goes to the cats.')
                dialogue_wait(3)
                print('SC: People seem to think they\'re independent because they make bombs and all, but...')
                dialogue_wait(3)
                print('SC: Let\'s just say, those litter boxes do NOT empty themselves.')
                dialogue_wait(3)
                print('SC: Plus, last night they 100% stole my change to buy Whisker Wonders.')
                dialogue_wait(2)
                sub = menu("", [
                    "That sounds like a weird cat drug.",
                    "Well, tis\' noble of you to help the cause."
                ])
                if sub == "1":
                    print("SC: I thought so too, but nah, it\'s just some foul smelling wet food they like.")
                    dialogue_wait(3)
                    return
                elif sub == "2":
                    print("SC: Aye, thank you.")
                    dialogue_wait(2)
                    return
                continue
            elif ans == "2":
                print("SC: I would rather do literally anything else...unless I get a taser.")
                dialogue_wait(3)
                continue
            elif ans == "3":
                print("SC: A fascinating thought exercise.")
                dialogue_wait(3)
                print("SC: But no, I\'m too busy to get into it right now.")
                dialogue_wait(3)
                print("SC: Feel free to swing by in a later update where I have more functionality.")
                dialogue_wait(3)
                continue

def npc_wind(player, state):

    flags = state.setdefault("flags", {})
    first_time = not flags.get("wind_seen_once", False)
    showed_post_first_line = False

    while True:
        if first_time:
            print("Wsshhhhhooooshhh")
            dialogue_wait(3)
            first_time = False
            flags["wind_seen_once"] = True  # <-- persist so next entry skips opener
        else:
            if not showed_post_first_line:
                print("Swooooooshhhhhoooh")
                showed_post_first_line = True
            ans = menu("", [
                "Keeping cool?",
                "I like your style.",
                "I\'m glad I brought my jacket."
            ])
            if ans == "q":
                ran_rep = rng.randrange(0, 3)
                if ran_rep == 0:
                    print("Whiiiifff")
                    dialogue_wait(1.5);
                    break
                elif ran_rep == 1:
                    print("Pooofssshhhh")
                    dialogue_wait(1.5);
                    break
                elif ran_rep == 2:
                    print("Shassshashaaa")
                    dialogue_wait(.3);
                    break
            elif ans == "1":
                print('Whiiiissshhooozzz.')
                dialogue_wait(2)
                continue
            elif ans == "2":
                print("Whheeeeeeeeewwwshhhhhhpshshspshs")
            elif ans == "3":
                print("Gust of Wind: Good on you!")
                dialogue_wait(2)
                continue

def npc_caleb(player, state):
    # flags / convenience
    flags = state.setdefault("flags", {})

    first_time = not flags.get("caleb_seen_once", False)

    # Only show the "post-first" line once per *function call*, not every loop
    showed_post_first_line = False

    while True:
        if first_time:
            print("Caleb Billiams: Da Beaaaaarssss!!!!")
            dialogue_wait(2);
            print("You: Right on, man.")
            first_time = False
            flags["caleb_seen_once"] = True  # <-- persist so next entry skips opener
        else:
            if not showed_post_first_line:
                print("*Caleb is carefully painting his nails*")
                showed_post_first_line = True
            ans = menu("", [
                "You look familiar. Are you a football player?",
                "Why is there a place called Chicago in Silver Spring?",
                "You\'ve got a cool helmet there."
            ])
            if ans == "q":
                ran_rep = rng.randrange(0,3)
                if ran_rep == 0:
                    print("Caleb: Heading to an away game? Good luck!")
                    dialogue_wait(1.5); break
                elif ran_rep == 1:
                    print("Caleb: Touchdown! Bye!")
                    dialogue_wait(1.5); break
                elif ran_rep == 2:
                    print("Caleb: Hello. I mean goodbye.")
                    dialogue_wait(.3); break
            elif ans == "1":
                print('Caleb: Hah, I get that a lot. You must be thinking of my friend.')
                dialogue_wait(2)
                print('Caleb: He\'s Caleb WILLIAMS, I\'m Caleb BILLIAMS.')
                dialogue_wait(2)
                print('Caleb: Don\'t tell anyone, but we actually both played quarterback for the Chicago Bears.')
                dialogue_wait(2)
                print('Caleb: They switch us out every week. I\'m the one who plays well; he sucks, but I still get the blame.')
                dialogue_wait(2)
                continue
            elif ans == "2":
                print("Caleb: The Montgomery County executive, Shimmy Weems, struck some deal with AIPAC.")
                dialogue_wait(2)
                print("Caleb: Apparently, they love deep dish pizza out east, so we give them pizza and they give us money.")
                dialogue_wait(3)
                print("Caleb: Yea, I know it\'s confusing, but we needed that cash for more Blue Lives Matter flags.")
                dialogue_wait(3)
                print("Caleb: They also fixed all our textbooks for us! Updated those pesky Palestine sections.")
                dialogue_wait(2)
                continue
            elif ans == "3":
                print("Caleb: Oh, this old thing? Thanks.")
                dialogue_wait(2)
                print("Caleb: It used to hurt when my head got slammed into the ground, but now I feel nothing, ever.")
                dialogue_wait(2.5)
                print("Caleb: How can you not be romantic about football?")
                dialogue_wait(2)
                continue

def npc_bob(player, state):
    first_time = True
    while True:
        if first_time:
            print(f'Bob: Hi, {player["name"]}.')
            dialogue_wait(2)
            print("Bob: I\'ve heard about you...your adventures.")
            first_time = False
        else:
            print('Bob: Anyway.')
            ans = menu("", [
                "Good things, I hope?",
                "Thanks. I\'ve been battling the PMA, robot bastards.",
                "What are you up to?",
                "Could I get a burger?"
            ])
            if ans == "q":
                print('Bob: Alright, goodbye.')
                break
            elif ans == "1":
                print('Bob: I don\'t want to out myself here, but...I hate parking meters.')
                dialogue_wait(4)
                print('Bob: Please, just wipe them all out. I lost my restaurant over their nonsense.')
                sub = menu("", [
                    "I heard about that from Pastor Linda.",
                    "Hey, I\'ll do my best."
                ])
                if sub == "1":
                    print('Bob: Oh, you met my wife. She\'s been trying to contact me with prayer spells.')
                    dialogue_wait(3)
                    print('Bob: We write to each other, letters carried across the town by sparrows.')
                    dialogue_wait(3)
                    print('Bob: She keeps writing about her teleporation prayers, I have to go along to be supportive of her hobbies.')
                    return
                elif sub == "2":
                    print('Bob: Great. I\'ve got burgers if you\'re hungry.')
                    dialogue_wait(3)
                    print('Bob: You still gotta...pay, though. I have three kids whom I sorta want to attend college, if that still exists.')
                    dialogue_wait(3)
                    return
            elif ans == "2":
                print('Bob: Perfect. Each burger I smoosh into the grill, I imagine them to be those parking meters.')
                dialogue_wait(3)
                print('Bob: Sizzling, filthy little meters. My car broke down years ago, but you know the slogan of the resistance. Never forget.')
                dialogue_wait(3)
                continue
            elif ans == "3":
                print('Bob: Uh, a lot. I put on my apron. Make burgers.')
                dialogue_wait(3)
                print('Bob: When I\'m feeling a little crazy, I play darts.')
                dialogue_wait(3)
                print('Bob: I pretend it\'s super high stakes, and I play for the imaginary competitors. Pretty fun.')
                dialogue_wait(3)
                continue
            elif ans == "4":
                print('Bob: I wanted to make conversation, but yeah.')
                dialogue_wait(3)
                print('Bob: That\'ll be 4 coins. The economy and all.')
                sub = menu("", [
                    "Hey I\'ll take that any day.",
                    "Woof, if that\'s the price, sure.",
                    "Too rich for someone like me, sorry.",
                    "I\'m uh, a vegetarian."
                           ])
                if sub == "1":
                    if player["coins"] >= 4:
                        player["coins"] -= 4
                        heal(player, 5)
                        print("*You eat a delicious burger. (+5 HP)*")
                        print(f"(HP now {player['hp']}, Coins {player['coins']})")
                        dialogue_wait(4)
                        return
                    else:
                        print("*You don\'t have 4 coins. Bob sighs*")
                        return
                if sub == "2":
                    if player["coins"] >= 4:
                        player["coins"] -= 4
                        heal(player, 5)
                        print("*You eat a delicious burger. (+5 HP)*")
                        print(f"(HP now {player['hp']}, Coins {player['coins']})")
                        dialogue_wait(4)
                        return
                    else:
                        print("*You don\'t have 4 coins. Bob sighs*")
                        dialogue_wait(2)
                        return
                if sub == "3":
                    print('Bob: I get it. There is a good dumpster out back if you get desperate.')
                    dialogue_wait(3)
                    return
                if sub == "4":
                    print('Bob: I figured an apocalypse would bring that nonsense to an end.')
                    dialogue_wait(3)
                    print('Bob: Sorry, I meant...good on you.')
                    dialogue_wait(3)
                    return

def npc_gwen(player, state):
    first_time = True
    while True:
        if first_time:
            print(f'Gwen: \'Ello there, {player["class"]}!')
            dialogue_wait(1.5); first_time = False
        else:
            print("*Gwen glances gracefully*")
        ans = menu("", [
            "Good day, madam.",
            "You\'re in the Resistance, right?",
            "I was in a coma, ya know?"
        ])
        if ans == "q":
            print(f'Gwen: Very well, wanderer.')
            break
        elif ans == "1":
            print('Gwen: And a good day ta\' ye, traveller.\nIt\'s been near silent in the camp lately. Good to see a friendly face.')
            sub = menu("", [
                "Likewise, Lady Gwen.",
                "Do you get paranoid out here? Hiding from those parking meters?"
            ])
            if sub == "1":
                print("Gwen: T\'ree times I\'ve met a kind soul like yers! Let me know if I can help ya!")
                dialogue_wait(4)
                return
            elif sub == "2":
                print("Gwen: All ta\' time. The branches and twigs crackin\', whilst the pale moon gazes cruelly upon me soul.")
                dialogue_wait(3.5)
                print("Gwen: Until the last of those meters are in the trash, I won\'t sleep a wink!")
                dialogue_wait(3.5)
                return
        elif ans == "2":
            print('Gwen: Aye, it\'s me whole life now. Notin\' left at home, family died from laced parking tickets.')
            dialogue_wait(4.5)
            print('Gwen: I\'m not sure for whom I fight anymore...perhaps just the ghost of an ideology I never understood. Not in like a cringe emo way though.')
            continue
        elif ans == "3":
            print('Gwen: Sorry \'ta hear that...sometimes life itself feels like one big coma.')
            dialogue_wait(4.2)
            print('Gwen: Pardon me if I brought ya down. The weight of the night and the corpses of my company bring me down.')
            dialogue_wait(4)
            print('Gwen: Should\'ve been me who perished at the Battle of Expired Plates, not that poor soul, Jebediah Gear-Shift.')
            continue

def npc_laura(player, state):
    # flags / convenience
    flags = state.setdefault("flags", {})

    def _has_laura():
        return any(f.get("id") == "laura" for f in state.get("followers", []))

    # Show Laura's opener only the first time across the whole save
    first_time = not flags.get("laura_seen_once", False)
    # Show the post-first line only once per *function call*, not every loop cycle
    showed_post_first_line = False

    while True:
        already_res = flags.get("resistance_joined") or flags.get("faction") == "RES"
        already_pma = flags.get("pma_joined") or flags.get("faction") == "PMA"
        laura_is_with_you = _has_laura()

        if first_time:
            print(f'Laura: What brings you out this way, {player["class"]}?')
            dialogue_wait(1.5)
            first_time = False
            flags["laura_seen_once"] = True  # <-- persist so next entry skips opener
        else:
            if not showed_post_first_line:
                print("Laura looks out solemnly.")
                showed_post_first_line = True

        # Build options dynamically; use read_menu with explicit keys
        opts = []

        # 1) Join-faction pitch only if player is in no faction yet
        if not already_res and not already_pma:
            opts.append(("1", "I've just been roaming, seeing what's what. (Join Faction Opportunity)"))

        # 2–4) Lore / banter always available
        opts.append(("2", "I heard there is a Resistance against the Parking Meter Alliance."))
        opts.append(("3", "There was smoke above the treeline. Looking for survivors."))
        opts.append(("4", "Looking for the rumored Resistance—are you involved, Ms. Leaderstein?"))

        # 5) Ask to join as follower only if you’re already RES and Laura not with you
        if already_res and not laura_is_with_you:
            opts.append(("5", "I am in need of companionship."))

        opts.append(("Q", "Leave"))

        ans = read_menu("", opts).lower()
        if ans == "q":
            print(f'Laura: Stay safe, {player["class"]}.')
            break

        # ---- Branches ----
        if ans == "1":
            # This option is only present if not in a faction; no need to re-check,
            if already_res or already_pma:
                print("Laura: You’ve already chosen a side. No need to discuss this further, fella.")
                continue

            print("Laura: Well, you've roamed into the heart of the Resistance.")
            dialogue_wait(1.2); print("Laura: People from all over the DMV have come to lend a hand.")
            dialogue_wait(3); print("Laura: Most of them knights, mages, rogues, dandies, and thieves... unfortunately.")
            dialogue_wait(3); print(f'Laura: Are you willing to join our cause, {player["class"]}?')
            dialogue_wait(3); print('Laura: Or will you stand idly by, as more innocent lives perish, $50 at a time?')
            dialogue_wait(3); print('Laura: With you, we could finally reach the Impound Lot and end this thing.')

            sub = read_menu("", [
                ("1", "I'm willing to do whatever it takes to advance this poorly cobbled together story."),
                ("2", "I gotta think about it, but you seem cool. I'll get back to you soon."),
                ("3", "Those meters bring in revenue, fund services. Parking passes exist.")
            ]).lower()

            if sub == "1":
                flags["resistance_joined"] = True
                flags["faction"] = "RES"  # canonical
                print("Laura: Then welcome, friend, to the Resistance.")
                play_sfx("fight_end")
                dialogue_wait(1.2); print("*You have joined a faction: The Resistance*")

                # follower offer (only if she’s not already with you)
                if not laura_is_with_you:
                    sub2 = read_menu("Laura: Want me to come with you?", [
                        ("1", "Sure! Sounds great!"),
                        ("2", "Uh... I like doing my own thing, no offense."),
                        ("3", "No gurlz allowed.")
                    ]).lower()

                    if sub2 == "1":
                        print("Laura: Fantastic, we'll fight better together. Oh and I'm a...")
                        dialogue_wait(1.2)
                        laura_flavors = [("Ranger", {"STR": 5, "DEX": 7, "STAM": 5, "INT": 4}),
                                         ("Battlemage", {"STR": 3, "DEX": 5, "STAM": 5, "INT": 7}),
                                         ("Skirmisher", {"STR": 6, "DEX": 6, "STAM": 5, "INT": 3})]
                        pick = rng.choice(laura_flavors)
                        print(f"Laura: I just remembered, I'm a {pick[0]}!")
                        add_follower(state, {"id": "laura", "name": "Laura Leaderstein", "cls": pick[0], **pick[1],
                                             "lvl": max(1, player.get('lvl', 1))})
                        print("*Laura has joined you as a follower*")
                        break
                    elif sub2 == "2":
                        print("Laura: That’s cool. Check around camp—we can spare some gear.")
                        break
                    else:
                        print("Laura: Then you go on back to Jupiter.")
                        break
                else:
                    # already following; just end this branch
                    break

            elif sub == "2":
                print("Laura: That’s cool. Not as cool as helping us right now, but take your time.")
                dialogue_wait(1.0); print("Laura: Go talk to the others or something.")
                break

            elif sub == "3":
                print("Laura: Wow, those boots must taste great, huh? Pay me 5 coins or be labeled PMA forever.")
                opts = [("1", "Chill, here's your 5 coins.")]
                if player["coins"] < 5:
                    opts.append(("2", f"How about... {player['coins']} coins? That's all I got."))
                opts += [("3", "I take it back, I'll join you!"),
                         ("4", "I always wanted to join them anyway, I am OUT of here.")]
                sub2 = read_menu("", opts).lower()

                if sub2 == "4":
                    print("Laura: Enjoy your short life, robot lover.")
                    print("*You have joined a faction: The Parking Meter Alliance*")
                    flags["pma_joined"] = True
                    flags["faction"] = "PMA"
                    dialogue_wait(1.0); print("*You weren't really supposed to do that, so the story may go off the rails*")
                    break

                elif sub2 == "1":
                    if player["coins"] >= 5:
                        player["coins"] -= 5
                        print("*You give 5 coins to Laura*")
                        print("Laura: Thanks. This will cover drinks for my group at Lumi's.")
                        break
                    else:
                        print("Laura: That's... not 5 coins. Do better. Be better")
                elif sub2 == "2" and player["coins"] < 5:
                    print(f"Laura: Well let's see, you're a {player['class']}—charisma {player['CHR']}.")
                    if player["CHR"] >= 5:
                        print("Laura: Okay I'm cool with that. Gimme.")
                        player["coins"] = 0
                        dialogue_wait(1.0); print("*You give Laura all your coins*")
                        break
                    else:
                        print("Laura: Nah. Pay the full 5 or join the cause.")
                elif sub2 == "3":
                    print("Laura: Good. Welcome to the fight.")
                    flags["resistance_joined"] = True
                    flags["faction"] = "RES"
                    print("*You have joined a faction: The Resistance*")
                    break

        elif ans == "2":
            dialogue_wait(1)
            print("Laura: That would be us! We’ve seen horrors of which we cannot speak, down deep in the metallic and bloody trenches.")
            dialogue_wait(2)
            print("Laura: However, while resting here, we've had time to curate a little aesthetic. Check it out!")
            dialogue_wait(2)
            print("*You see some tattered flags upon which two cats have been emblazoned, the group has well-worn uniforms.")
            sub = read_menu("", [("1","Okay, pretty neat."), ("2","Wait, who are those cats?"), ("3","Looking great!")]).lower()
            if sub == "1":
                print("Laura: Yea I'll say so!")
                break
            elif sub == "2":
                print("Laura: Birdie and Philly, friends of Lumi at the comedy hut. Huge podcast we all like. Plus their radios help us coordinate attacks.")
                break
            elif sub == "3":
                print(f"Laura: Thanks! You're a kind {player['class']}, take this")
                print("*Laura gives you 10 coins and 1 health potion*")
                player["coins"] += 10
                play_sfx("coin")
                add_to_inventory(player, {"name": "Red Potion (HP)", "type": "heal", "amount": 8}, qty=1)
                break

        elif ans == "3":
            print("Laura: Well, you're here now, and you see our campfire. So... hello.")
            print("Laura: Hang out if you want, just no pro-PMA talking points.")
            continue

        elif ans == "4":
            print("Laura: Oh, you think I'm involved because of my name? That’s my spouse’s last name; they perished early on.")
            dialogue_wait(3); print("Laura: However, I *am* the leader of the Resistance. So yes, I'm involved.")
            dialogue_wait(2)
            print("Laura: I must ask, though, that you remember the legacy of my late husband, In\'Charj Leaderstein.")
            dialogue_wait(2)
            continue

        elif ans == "5":
            # Only added to menu if you're RES and Laura's not following
            if not (flags.get("resistance_joined") or flags.get("faction") == "RES"):
                print("Laura: Join the Resistance first. I don't run with the demons who feed the meters.")
            elif laura_is_with_you:
                print("Laura: I'm already with you, dotard.")
            else:
                dialogue_wait(2.5)
                print("Laura: Fine by me. Let's move.")
                dialogue_wait(3)
                add_follower(state, {"id": "laura", "name": "Laura Leaderstein",
                                     "cls": "Skirmisher", "STR": 6, "DEX": 6,
                                     "STAM": 5, "INT": 3,
                                     "lvl": max(1, player.get('lvl', 1))})
                print("*Laura has joined you as a follower*")
                play_sfx("fight_end")
                dialogue_wait(2)
                break

def npc_sen(player, state):
    # flags / convenience
    flags = state.setdefault("flags", {})

    def _has_sen():
        return any(f.get("id") == "sennessar" for f in state.get("followers", []))

    first_time = not flags.get("sen_seen_once", False)

    # Only show the "post-first" line once per *function call*, not every loop
    showed_post_first_line = False

    while True:
        already_res = flags.get("resistance_joined") or flags.get("faction") == "RES"
        already_pma = flags.get("pma_joined") or flags.get("faction") == "PMA"
        sen_is_with_you = _has_sen()

        if first_time:
            print("Sennessar the Studious: Oh, didn't see ya there!")
            dialogue_wait(2);
            print("You: Ok.")
            first_time = False
            flags["sen_seen_once"] = True  # <-- persist so next entry skips opener
        else:
            if not showed_post_first_line:
                print("Sennessar is watching a stream.")
                showed_post_first_line = True

        # Build the dynamic choices list (key, label)
        choices = []

        has_any = any(
            any(it.get("name") == nm for it in player.get("inventory", []))
            for nm in GHOST_ITEM_NAMES
        )
        if has_any:
            choices.append(("6", "I found a spiritual item for you."))

        # 1) Join-faction pitch only if player is in no faction yet
        if not already_res and not already_pma:
            choices.append(("1", "I wanna roll with youze guyz. (Join Faction Opportunity)"))

        # Baseline chatter prompts (give them their own keys)
        choices.extend([
            ("2", "Do you see this weather? I'm seeing ghosts in the air."),
            ("3", "Would you rather be an alien who lives forever, or a sentient, Machiavellian monkey who lives forever?"),
            ("4", "What does your name mean, O wise one?")
        ])

        # 5) Ask to join as follower (only if RES and not already following)
        if already_res and not sen_is_with_you:
            choices.append(("5", "Do y'all wanna partner up?"))

        # Always include Leave
        choices.append(("Q", "Leave"))

        ans = menu("", choices).lower().strip()

        if ans == "q":
            print(f"Sennessar: Peace out, {player['class']}.")
            break

        elif ans == "1":
            # Only present if not already in a faction
            flags["resistance_joined"] = True
            flags["faction"] = "RES"  # canonical
            print("Sennessar: Hope you meant that, cuz we just set resistance_joined to True and flag[Faction] to RES!")
            dialogue_wait(2)
            print("Sennessar: Welcome to the cause! You're locked in now. Seriously, it's impossible to change the lore.")
            dialogue_wait(2)
            print("Sennessar: Our quest will not end until we storm the gates of the Impound Lot and destroy Meter Lord.")
            dialogue_wait(3)
            print("Sennessar: I can see it in you, you have the potential to be the final piece we need in this war.")
            dialogue_wait(2.5)
            play_sfx("fight_end")
            continue

        elif ans == "5":
            # Only present if you're RES and Sennessar isn't already following
            if not (flags.get("resistance_joined") or flags.get("faction") == "RES"):
                print("Sennessar: Join the Resistance first. I can't be seen with the enemy.")
            elif sen_is_with_you:
                print("Sennessar: I'm already with you, bud.")
            else:
                print("Sennessar: Sounds swell, let's go crack some meters.")
                add_follower(state, {
                    "id": "sennessar",
                    "name": "Sennessar the Studious",
                    "cls": "Skirmisher",
                    "STR": 4, "DEX": 8, "STAM": 9, "INT": 9,
                    "lvl": max(1, player.get("lvl", 1))
                })
                print("*Sennessar the Studious has joined you as a follower*")
                play_sfx("fight_end")
                break

        elif ans == "2":
            print("Sennessar: Our camp is right next to a graveyard; I\'ve seen the ghosts, too.")
            dialogue_wait(2.9)
            print("Sennessar: The spirits have awoken for good reason. The parking meters arrested the local clerics, the people who kept those otherworldly beings suppressed.")
            dialogue_wait(3.2)
            print("Sennessar: The four clerics who perished each hid a powerful spiritual item throughout these lands.")
            dialogue_wait(3.2)
            print("Sennessar: If you find any, give them to me and I will extract their powers. When you have brought me all four, I can assemble a weapon whose power is divine.")
            dialogue_wait(2)
            continue

        elif ans == "3":
            print("Sennessar: If we\'re talking Alien vs Predator levels of power, then alien.")
            dialogue_wait(1.2)
            print("Sennessar: Otherwise, I guess I\'d be the monkey with no conscience.")
            continue

        elif ans == "4":
            print("Sennessar: It\'s pretty obvious.")
            dialogue_wait(1.2)
            continue

        elif ans == "6":
            # Build list of turn-in candidates you actually have AND haven't given before
            flags.setdefault("sen_has_smudge", False)
            flags.setdefault("sen_has_ouija", False)
            flags.setdefault("sen_has_mirror", False)
            flags.setdefault("sen_has_holy", False)

            have = []

            def have_item(nm):
                return any(it.get("name") == nm for it in player.get("inventory", []))

            if have_item("Smudge Stick") and not flags["sen_has_smudge"]:
                have.append(("1", "Smudge Stick"))
            if have_item("Ouija Board") and not flags["sen_has_ouija"]:
                have.append(("2", "Ouija Board"))
            if have_item("Haunted Mirror") and not flags["sen_has_mirror"]:
                have.append(("3", "Haunted Mirror"))
            if have_item("Holy Water") and not flags["sen_has_holy"]:
                have.append(("4", "Holy Water"))

            if not have:
                print("Sennessar: I sense nothing new on you. Keep searching.")
                continue

            have.append(("Q", "Back"))
            pick = menu("Which item will you hand over?", have).lower().strip()
            if pick == "q":
                continue

            # Turn-in switch
            if pick == "1":  # Smudge Stick -> Transformation Splash Potion
                if _remove_one_from_inventory(player, "Smudge Stick"):
                    flags["sen_has_smudge"] = True
                    print("*You hand over the Smudge Stick*")
                    _give_attack_item(player, "Transformation Splash Potion", hint="insta-win", qty=1)
                    print("*You received Transformation Splash Potion*")

            elif pick == "2":  # Ouija Board -> Orb of Clairvoyance (+3 WIS permanent)
                if _remove_one_from_inventory(player, "Ouija Board"):
                    flags["sen_has_ouija"] = True
                    print("*You hand over the Ouija Board*")
                    _give_trinket(player, "Orb of Clairvoyance")
                    state.setdefault("flags", {})
                    state["flags"]["orb_wis_bonus"] = 3
                    print("*Your wisdom increases permanently (+3 WIS)*")

            elif pick == "3":  # Haunted Mirror -> Ornate Looking Glass (10 charges reflect)
                if _remove_one_from_inventory(player, "Haunted Mirror"):
                    flags["sen_has_mirror"] = True
                    print("*You hand over the Haunted Mirror*")
                    _give_trinket(player, "Ornate Looking Glass")
                    state.setdefault("flags", {})
                    state["flags"]["looking_glass_charges"] = state["flags"].get("looking_glass_charges", 0) + 10
                    print("*You received Ornate Looking Glass (+10 reflect charges)*")

            elif pick == "4":  # Holy Water -> Demon's Horns (+5 STR permanent)
                if _remove_one_from_inventory(player, "Holy Water"):
                    flags["sen_has_holy"] = True
                    print("*You hand over the Holy Water*")
                    _give_trinket(player, "Demon's Horns")
                    state.setdefault("flags", {})
                    state["flags"]["demon_str_bonus"] = 5
                    print("*Your strength increases permanently (+5 STR)*")

            # If all four are done, award Spectral Sword (trinket; already in TRINKET_DESCS)
            if _all_sen_items_done(flags) and not flags.get("sen_reward_sword"):
                _give_trinket(player, "Spectral Sword")
                flags["sen_reward_sword"] = True
                state.setdefault("spectral_sword_uses", 10)
                dialogue_wait(2)
                print("*Sennessar assembles the spectral power into a blade*")
                print("*You received Spectral Sword*")

def npc_fountain_maiden(player, state):
    # per-visit counter resets when leaving MCP
    counts = state.setdefault("_fountain_toss_counts", {})
    first_time = True
    while True:
        if first_time:
            print(f'Fountain Maiden: Greetings, {player["class"]}. Welcome to this dirty fountain.')
            dialogue_wait(1.5)
            print("Fountain Maiden: I have kept this fountain for, like, a ton of moons. It can heal you. Pretty sick.")
            first_time = False
        else:
            print('\nFountain Maiden: Wuzzup?')

        ans = menu("How may I help you?", ["Toss a coin (1c)", "Hear any rumors lately?", "Where should I go from here?"])
        if ans == "q":
            print('Fountain Maiden: Stay away from that bar uptown!')
            break

        elif ans == "1":
            if player["coins"] < 1:
                print("*You have no coins to toss. Embarrassing*")
                return
            player["coins"] -= 1
            n = counts.get("MCP", 0)
            # heals: 3, then 2, then 1, then 0 until you leave the plaza
            heal_amt = 3 if n == 0 else 2 if n == 1 else 1 if n == 2 else 0
            counts["MCP"] = n + 1
            if heal_amt > 0:
                heal(player, heal_amt)
                print(f"*You toss a coin. (+{heal_amt} HP)*  (HP {player['hp']}, Coins {player['coins']}).")
                return
            else:
                print("*The waters are tired, let it sleep a little*")
                return

        elif ans == "2":
            rumor_pick = rng.randrange(0, 4)
            if rumor_pick == 0:
                print("Fountain Maiden: Since so many people died, the line at CVS for potions is almost bearable.")
            elif rumor_pick == 1:
                print("Fountain Maiden: I heard the group at Lumi's Comedy Hut killed it last night. Couldn’t go, though, cuz of the fountain watching thing.")
            elif rumor_pick == 2:
                print("Fountain Maiden: Up north...that's where the Parking Meters have their lair...")
            elif rumor_pick == 3:
                print("Fountain Maiden: There's a survivor in the apartments, they have two cats or something.")
            continue

        elif ans == "3":
            print("Fountain Maiden: Well, there\'s little to do at the Metro Center, but you\'ll find many a calling out in this land.")
            dialogue_wait(3)
            print("Fountain Maiden: With how the war wages on, against the current, borne back ceaselessly into the past, you might help turn the tides.")
            dialogue_wait(4.5)
            print("Fountain Maiden: Continue to roam and speak with those who have yet been slain by the meters, and they will guide you further.")
            dialogue_wait(4.5)
            print("Fountain Maiden: For now, all I can tell you is that intelligence lies in the Apartments, divinity in the Shire, and might in combat.")
            dialogue_wait(4)
            print("Fountain Maiden: Basically go assemble a team, start hitting the gym or whatever, and take down that tyrant who rules the Impound Lot.")
            dialogue_wait(3.5)
            continue

def npc_glob(player, state):
    # flags / convenience
    flags = state.setdefault("flags", {})

    first_time = not flags.get("glob_seen_once", False)

    showed_post_first_line = False

    while True:
        if first_time:
            print("Glob: I am omniscient, I am life, I am death, I am Glob.")
            dialogue_wait(2);
            print("You: Woah!")
            dialogue_wait(1.5)
            print("*Glob floats off the ground*")
            first_time = False
            flags["glob_seen_once"] = True  # <-- persist so next entry skips opener
        else:
            if not showed_post_first_line:
                print("*Glob basks in power*")
                showed_post_first_line = True
            ans = menu("Let me guide you, oh most mortal one!", [
                "Can I get some help from you?",
                "I liberated this land, my holy Glob. What shall I do next?",
                "Do you fear the Debbill? The Debbill of the Impound Lot?"
            ])
            if ans == "q":
                print('Glob: Khristos voskrese! Voistinu voskrese!')
                dialogue_wait(2.5)
                break
            if ans == "1":
                print("Glob: Well, not directly. You\'ve got free will. And everyone else? They also have free will.")
                dialogue_wait(2)
                print("Glob: If I helped you, that would hurt your enemy, thus messing up their free will, and you\'re their enemy.")
                dialogue_wait(4)
                print("Glob: If that wasn\'t clear enough, think about it like this...")
                dialogue_wait(3)
                print("Glob: I can make a rock that\'s so big that I can\'t move it, even though I can do anything I want.")
                dialogue_wait(3.5)
                print("Glob: But fr if you liberate every occupied location, I can give you the key to the Impound Lot.")
                dialogue_wait(3)
                continue
            elif ans == "2":
                # Lot Key check
                if not _all_liberated(state):
                    print("Glob: Well, ya lied to me, cuz I just used my Glob powers to check...")
                    dialogue_wait(2.5)
                    eligible = [code for code in ENCOUNTER_GAUNTLETS.keys() if code != "IMP"]
                    missing = [code for code in eligible if not _gauntlet_is_cleared(state, code)]

                    if missing:
                        pretty = []
                        for code in missing:
                            node = WORLD.get(code, {})
                            pretty.append(f"{code} ({node.get('name', 'Unknown')})")

                        print("Glob: You still gotta liberate these places:")
                        for line in pretty:
                            print(f" - {line}")

                    continue

                if flags.get("lot_key"):
                    print("Glob: Well, ya already got the key, go use it, my little steward of the Earth.")
                    dialogue_wait(2.5)
                    continue

                print("Glob: Damn, that was sick. I watched you liberate that last place.")
                dialogue_wait(3)
                print("Glob: I mean for a second I was worried, and I was gonna shoot lightning at your foes, but...")
                dialogue_wait(3)
                print("Glob: I\'m mainly here to just enjoy the ride, brah.")
                dialogue_wait(3.5)
                print("Glob: Take this key. It will open the Impound Lot, as long as you secured support from the cat squad.")
                dialogue_wait(3)

                flags["lot_key"] = True
                add_to_inventory(player, {"name": "Lot Key", "type": "junk", "qty": 1})
                print("*You have received the Lot Key*")
                dialogue_wait(2)
                continue

            elif ans == "3":
                print("Glob: Aye, me boy/lass, I do indeed fear it. Except I did make it I guess, so that\'s on me, little blunder.")
                dialogue_wait(2.5)
                print("Glob: Wait, I just remembered I can\'t make mistakes, so you must\'ve done something wrong for this to happen.")
                dialogue_wait(2.5)
                continue

def npc_fighter(player, state):
    # flags / convenience
    flags = state.setdefault("flags", {})

    first_time = not flags.get("cf_seen_once", False)

    showed_post_first_line = False

    while True:
        if first_time:
            print("Captive Fighter: You...you\'re the one from the prophecies!")
            dialogue_wait(2);
            print("You: I guess so.")
            dialogue_wait(1.5)
            print("*Captive Fighter tells you a really long story, full of great lore*")
            first_time = False
            flags["cf_seen_once"] = True
        else:
            if not showed_post_first_line:
                print("*Captive Fighter fidgets in their handcuffs*")
                showed_post_first_line = True
            ans = menu("Can I get a hand?", [
                "How long have you been here?",
                "It smells like grease and greed in here, sorry you got captured.",
                "I think I might be smart enough to pick this lock...(INT check, of course).",
                "I\'m gonna go ahead and ignore you, sorry."
            ])
            if ans == "q":
                print('CF: Ok, bye, but like...please come back for me.')
                dialogue_wait(2.5)
                break
            if ans == "1":
                print("CF: I was captured during the Great Paper Cut Collapse.")
                dialogue_wait(3)
                print("CF: We lost so many...I guess I was lucky to just be captured.")
                dialogue_wait(2.7)
                print("CF: I\'d do anything to be back in the time of peace, sitting at Lumi\'s Comedy Hut.")
                dialogue_wait(3.4)
                print("CF: Anyway, click the option that frees me next time, please.")
                continue
            elif ans == "2":
                print("CF: It\'s alright, I can\'t smell it anymore, actually.")
                dialogue_wait(3.5)
                print("CF: The parking meters told me my nostrils were here past hours and they took my sense of smell.")
                dialogue_wait(3.5)
                print("CF: Then gave me a $100 ticket.")
                continue
            elif ans == "3":
                print("CF: Oh cool, go for it.")
                dialogue_wait(2.5)
                print("*You attempt to unlock the shackles*")
                dialogue_wait(3)
                if player["INT"] < 10:
                    print("CF: Um...I don\'t think you know what you\'re doing.")
                    dialogue_wait(2.5)
                    print("CF: That\'s cool, I\'ll just keep suffering here.")
                    dialogue_wait(3)
                    continue
                elif player["INT"] >= 10:
                    print("CF: Ayyyyy you did it! Thanks, friend.")
                    dialogue_wait(3)
                    print("*The captive fighter quickly dives into the air vents and escapes*")
                    dialogue_wait(3)
                    remove_npc("IMP", "Captive Fighter")
                    break
            elif ans == "4":
                print("CF: ...")
                dialogue_wait(3)
                print("CF: I mean I still think you\'re the chosen one, you just suck.")
                dialogue_wait(3)
                continue

def npc_mike(player, state):
    # flags / convenience
    flags = state.setdefault("flags", {})

    first_time = not flags.get("mike_seen_once", False)

    showed_post_first_line = False

    while True:
        if first_time:
            print("Mike the Mechanic: Hey there! I don\'t have a dog in this fight, so please don\'t attack me.")
            dialogue_wait(3);
            print("Mike: I mean the Resistance people are always yelling at me, they don\'t understand I just don\'t do politics.")
            dialogue_wait(3.9)
            print("Mike: It kinda makes me like these parking meters more, I help them every day and they don\'t bring up politics.")
            first_time = False
            flags["mike_seen_once"] = True
        else:
            if not showed_post_first_line:
                print("*Mike does mechanic stuff with parts and gears*")
                showed_post_first_line = True
            ans = menu("Need something?", [
                "Don\'t you mechanics hate these parking meters?",
                "You have a cool bandana.",
                "I think we might be in the final boss level...be careful.",
            ])
            if ans == "q":
                print('Mike: Cya.')
                dialogue_wait(2.5)
                break
            if ans == "1":
                print('Mike: Eh, no strong feelings. I don\'t drive anyway, so they never did me no wrong.')
                dialogue_wait(3.5)
                print('Mike: I can\'t really get into *why* I don\'t drive, but the Resistance folk love mentioning it.')
                dialogue_wait(3.5)
                continue
            elif ans == "2":
                print("Mike: Thanks, it\'s teal!")
                dialogue_wait(3)
                continue
            elif ans == "3":
                print("Mike: The dialogue is really falling apart here at the end, huh?")
                dialogue_wait(3.5)
                continue


# --- Title / startup guards (not tied to `state`) ---
TITLE_DRAWN_ONCE = False         # print the title blurb only once per trip to title
SKIP_LOAD_PROMPT_ONCE = False    # skip the "Load game?" prompt exactly once

# --- Gauntlet sequences per location ---
ENCOUNTER_GAUNTLETS = {
    "RDC": [  # Remains of D.C. (lowest)
        "Turnstile Tommy",
        "Zombified Metro Cop",
        "Impolite Politician",
        "Cyborg Lincoln",
    ],
    "CVS": [  # CVS (medium)
        "Vampire Stocker",
        "Pharm Tech",
        "Shampoo Bottle",
        "Impatient Pharmacist",
    ],
    "DBB": [  # Dusty Bones Bar (hard)
        "Biker Dude",
        "Sheldon the Skeleton",
        "Mop and Bucket",
        "Jukebox Julie",
    ],
        "IMP": [  # Impound Lot (for beating the game)
        "Meter Maestro",
        "The Purple Line",
        "Blackbeard, the Meter Pirate",
        "The System",
        "Meter Lord",
    ],
}

def _gauntlet_progress(state, loc):
    g = state.setdefault("gauntlet", {"progress": {}, "cleared": set()})
    return g

def _gauntlet_is_cleared(state, loc):
    return campaign_progress.cleared(state, loc, ENCOUNTER_GAUNTLETS)

def _map_liberated_locations(state):
    return {code for code in ENCOUNTER_GAUNTLETS if code in WORLD and _gauntlet_is_cleared(state, code)}

def _gauntlet_index(state, loc):
    return campaign_progress.progress(state, loc, ENCOUNTER_GAUNTLETS)

def _gauntlet_mark_win(state, loc):
    g = _gauntlet_progress(state, loc)
    nxt = _gauntlet_index(state, loc) + 1
    total = len(ENCOUNTER_GAUNTLETS.get(loc, []))
    if nxt >= total:
        g["cleared"].add(loc)
        g["progress"][loc] = total
    else:
        g["progress"][loc] = nxt

def start_location_gauntlet(player, state):
    loc = state["location"]
    seq = ENCOUNTER_GAUNTLETS.get(loc)
    if not seq:
        print("(No gauntlet here.)")
        return
    if loc == "IMP" and not _impound_requirements_met(player, state):
        for reason in _impound_missing_reasons(player, state): print(reason)
        return
    idx = _gauntlet_index(state, loc)
    if idx >= len(seq):
        if loc == "IMP":
            state.setdefault("flags", {}).update(game_won=True, boss_defeated=True)
        print("This gauntlet is already cleared.")
        return

    # fight remaining enemies in order
    while idx < len(seq):
        name = seq[idx]
        won = run_combat(player, state["class_key"], state.get("effects", []), enemy_name=name,
                         intro=None)
        if not won:
            # you can retry later; keep your place
            return
        _gauntlet_mark_win(state, loc)
        idx += 1

    flags = state.setdefault("flags", {})
    flags[f"liberated_{loc}"] = True

    if _all_liberated(state):
        flags["all_liberated"] = True

    # Gauntlet cleared → unique reward / state change
    if loc == "RDC":
        add_to_inventory(player, {"name": "Sparrow's Feather", "type": "buff",
                                  "effect": {"usr_dex_mod": +1, "duration_turns": 3}}, qty=1)
        print("*For conquering RDC, you receive Sparrow's Feather*")
    elif loc == "CVS":
        # simple reward without changing shop pricing logic
        add_to_inventory(player, {"name": "Potion of Friendship", "type": "heal", "amount": 10}, qty=1)
        print("*For liberating CVS, you receive Potion of Friendship from the cashier*")
    elif loc == "DBB":
        player["weapons"].append({"name": "Chipped Stool Leg", "kind": "attack", "stat": "STR", "bonus": 2})
        print("*For liberating DBB, you receive Chipped Stool Leg (combat weapon)*")
    elif loc == "IMP":
        state.setdefault("flags", {})["game_won"] = True
        print("*The people of Silver Spring slowly emerge, feeling the warmth of freedom again*")
        try:
            _play_credits_sequence()
        except Exception:
            # Fallback if anything weird happens
            print("\n*** LA FIN ***")
            print("Thanks for playing this garbage!")
            wait(5)

SKILLS = {
  "weight_training": 0, "agility": 0, "marathoner": 0,
  "book_learning": 0, "innate_truth": 0, "suavity": 0
}

### World Dictionary: Locations, POIs, NPCs ###
WORLD = {
    "IMP": {
        "name": "The Impound Lot",
        "pos": (1, 1),
        "neighbors": ["DBB", "ABA"],
        "features": [],  # no shop / heal here (it's supposed to feel a bit hostile)
        "npcs": [
            {"id": "overlord", "name": "Meter Lord", "faction": "PMA", "script": npc_parking_overlord},
            {"id": "tow", "name": "Captive Fighter", "faction": "NEU", "script": npc_fighter},
            {"id": "boot", "name": "Mike the Mechanic", "faction": "NEU", "script": npc_mike},
        ],
        "poi": [
            {
                "id": "altima",
                "name": "Impounded Altima",
                "desc": "A Nissan Altima sits sadly in the corner, covered in dust and tickets.",
                "on_success_items": [
                    {"name": "Expired Snack Pouch (HP)", "type": "heal", "amount": 6}
                ],
                "on_success_effect": {"usr_wis_mod": +1, "duration_turns": 3},
                "on_success_effect_name": "Decently Snacked",
                "repeatable": False,
            },
            {
                "id": "meter_server",
                "name": "Parking Meter Master Server",
                "desc": "The machine that consumes money and returns nothing.",
                "on_success_items": [
                    {"name": "Physical Sadness", "type": "junk", "qty": 1}
                ],
                "on_success_effect": {"usr_dex_mod": +1, "duration_turns": 3},
                "on_success_effect_name": "Bleh",
                "repeatable": False,
            },
        ],
    },

    "DBB": {"name": "Dusty Bones Bar", "pos": (1, 3), "neighbors": ["IMP", "SHR", "ABA"], "features": [],
            "npcs": [
                {"id": "Bob", "name": "Bob the Chef", "faction": "RES", "script": npc_bob},
                {"id": "Louke", "name": "Louke the Adventurer", "faction": "RES", "script": npc_louke},
                {"id": "dan_math", "name": "Daniel the Scholar", "faction": "RES", "script": npc_dan_mat},
                {"id": "sam", "name": "Sam the Man", "faction": "RES", "script": npc_sam}
            ],
            "poi": [
                {
                    "id": "jukebox",
                    "name": "Old Jukebox",
                    "desc": 'A rusty jukebox in the corner of the bar, yet it still offers all of Radiohead\'s discography.',
                    "on_success_items": [{"name": "In Rainbows LP (HP)", "type": "heal", "amount": 5}],
                    "on_success_effect": {"usr_int_mod": +2, "duration_turns": 3},
                    "on_success_effect_name": "Indie Rock Vibes",  # how it shows up in Effects
                    "repeatable": False,
                },
                {
                    "id": "barrel",
                    "name": "Suspicious Bar Barrel",
                    "desc": 'A wooden barrel, required in any medieval tavern.',
                    "on_success_items": [{"name": "Barrel Shavings (HP)", "type": "heal", "amount": 5}],
                    "on_success_effect": {"usr_str_mod": +2, "duration_turns": 3},
                    "on_success_effect_name": "Barrel Shavings",  # how it shows up in Effects
                    "repeatable": False,
                }
            ]},
    "SHR": {"name": "The Shire", "pos": (1, 5), "neighbors": ["DBB", "ABA"], "features": [],
            "npcs": [
                {"id": "glob", "name": "Glob", "faction": "RES", "script": npc_glob}
            ],
            "poi": [
                {
                    "id": "trashcan",
                    "name": "Hobbit-sized trashcan.",
                    "desc": "A little trashcan sits under a lightpost. Something sticks out…",
                    "on_success_items": [{"name": "Map to California", "type": "trinket"}, {"name": "Old Ammo", "type": "junk", "qty": 4}],  # non-consumable
                    "repeatable": False,
                },
                {
                    "id": "dumpster",
                    "name": "Spooky dumpster.",
                    "desc": "A tied bundle of sage and sticks pokes out from the dumpster.",
                    "on_success_items": [{"name": "Smudge Stick"}, {"name": "Scrap Metal", "type": "junk", "qty": 2}],
                    "repeatable": False,
                },
            ],
            },
    "ABA": {"name": "Abandoned Apartments", "pos": (3, 3), "neighbors": ["IMP", "DBB", "SHR", "CVS", "FIL", "CHI"],
            "features": [],
            "npcs": [
                {"id": "birdie", "name": "Birdie", "faction": "RES", "script": npc_birdie},
                {"id": "philly", "name": "Philly", "faction": "RES", "script": npc_philly},
                {"id": "santa", "name": "Santa Chicken", "faction": "RES", "script": npc_santa}
            ],
            "poi": [
                {
                    "id": "laundry_room",
                    "name": "Haunted Laundry Room.",
                    "desc": "A spectral tumble of apparel...and spooky computer parts...",
                    "on_success_items": [{"name": "Ouija Board"}, {"name": "Computer Parts", "type": "junk", "qty": 3}],
                    "repeatable": False,
                },
            ]},
    "CVS": {"name": "CVS", "pos": (5, 1), "neighbors": ["ABA", "CHI"], "features": ["shop"], "npcs": [
        {"id": "jack", "name": "Jacques le Clerk", "faction": "PMA", "script": npc_jack}
    ],
            "poi": [
                {
                    "id": "aisle",
                    "name": "Quiet Aisle",
                    "desc": 'The vanity aisle has a creepy mirror left unlooted...',
                    "on_success_items": [{"name": "Haunted Mirror"}],
                    "repeatable": False,
                },
                {
                    "id": "pharmacy",
                    "name": "Unmonitored Pharmacy Door",
                    "desc": 'There is a glowing prescription bottle, you grab it instantly.',
                    "on_success_items": [{"name": "Rx Bottle", "type": "heal", "amount": 6}, {"name": "Duct Tape", "type": "junk", "qty": 6}],
                    "repeatable": False,
                },
            ]
            },
    "CHI": {"name": "Chicago, Illinois", "pos": (5, 3), "neighbors": ["CVS", "FIL", "LCH", "ABA"], "features": [], "npcs": [
        {"id": "caleb", "name": "Caleb Billiams", "faction": "IDL", "script": npc_caleb},
        {"id": "wind", "name": "Gust of Wind", "faction": "IDL", "script": npc_wind}
    ],
            "poi": [
                {
                    "id": "pizza_cart",
                    "name": "Abandoned Pizza Cart",
                    "desc": "A pizza cart remains, badly damaged, with a slice of cold pizza on it, and junk.",
                    "on_success_items": [{"name": "Deep Dish Slice (HP)", "type": "heal", "amount": 6}, {"name": "Old Ammo", "type": "junk", "qty": 5}],
                    "repeatable": False,
                },
                {
                    "id": "sports_palace",
                    "name": "Sports Palace",
                    "desc": "You rummage through the looted sports shop and find a Chicago Bears cap, it hardens your soul for 3 turns (+3HP).",
                    "on_success_items": [{"name": "Bears Hat", "type": "buff",
                                          "effect": {"usr_str_mod": +3, "duration_turns": 3}}],
                    "repeatable": False,
                }
            ]},
    "FIL": {"name": "The Fillmore", "pos": (5, 5), "neighbors": ["ABA", "CHI", "LCH"], "features": [],
            "npcs": [
                {"id": "Apiuba", "name": "Apiuba", "faction": "RES", "script": npc_api}
            ],
            "poi": [
                {
                    "id": "movie_poster",
                    "name": "Movie Poster",
                    "desc": 'An old movie poster for Ma & Pa Kettle is falling down, behind it you find a lockbox with some tech.',
                    "on_success_items": [{"name": "Computer Parts", "type": "junk", "qty": 4}],
                    "repeatable": False,
                },
                {
                    "id": "popcorn_machine",
                    "name": "Popcorn Machine",
                    "desc": 'A flickering popcorn machine, a.k.a. free electronics!',
                    "on_success_items": [{"name": "Circuit Boards", "type": "junk", "qty": 4}],
                    "repeatable": False,
                }]},
    "LCH": {"name": "Lumi’s Comedy Hut", "pos": (6, 5), "neighbors": ["FIL", "MCP", "CHI", "COR"], "features": [],
            "npcs": [
                {"id": "lumi", "name": "Lumi Lyons-van Winckel", "faction": "RES", "script": npc_lumi},
                {"id": "Morkus", "name": "Morkus Porkz", "faction": "IDL", "script": npc_morkus},
                {"id": "Eddie", "name": "Edvard, Son of Lore", "faction": "IDL", "script": npc_eddie},
                {"id": "Henri", "name": "Henri L'Acteur", "faction": "IDL", "script": npc_henri},
                {"id": "para", "name": "Parasocial Fan", "faction": "IDL", "script": npc_para},
                {"id": "Damon", "name": "Damon the Devoted", "faction": "RES", "script": npc_damon}
            ],
            "poi": [
                {
                    "id": "sticky_bar",
                    "name": "Cat Bar Counter",
                    "desc": 'Behind the bar sits duct tape and a row of glowing liquor bottles, labeled "non-addictive", with a crude drawing of a delirious cat.',
                    "on_success_items": [{"name": "Whiskey (HP)", "type": "heal", "amount": 5}, {"name": "Duct Tape", "type": "junk", "qty": 2}],
                    "on_success_effect": {"usr_int_mod": -2, "duration_turns": 3},  # <-- INT debuff for 3 turns
                    "on_success_effect_name": "Potent Whiskey",  # how it shows up in Effects
                    "repeatable": False,
                },
                {
                    "id": "trapdoor",
                    "name": "Trap Door",
                    "desc": 'The trap door on the stage opens up into a tiny crawlspace...that belonged to a mad scientist!',
                    "on_success_items": [{"name": "Damaged Antenna", "type": "junk", "qty": 5}],
                    "repeatable": False,
                }
            ]},
    "MCP": {"name": "Metro Center Plaza", "pos": (7, 5), "neighbors": ["LCH", "RDC", "COR"], "features": ["heal"],
            "npcs": [
                {"id": "maiden", "name": "Fountain Maiden", "faction": "RES", "script": npc_fountain_maiden},
                {"id": "sparrow", "name": "Sparrow of the East", "faction": "IDL", "script": npc_sparrow},
                {"id": "pastor", "name": "Pastor Linda", "faction": "RES", "script": npc_linda}
            ],
            "poi": [
                {
                    "id": "phone",
                    "name": "Collapsed Phone Booth",
                    "desc": "An old phone booth beyond repair, but the metal frame is useful.",
                    "on_success_items": [
                        {"name": "Scrap Metal", "type": "junk", "qty": 3}
                    ],
                    "repeatable": False,
                },
                {
                    "id": "vr_store",
                    "name": "Abandoned VR Headset Store",
                    "desc": "A fad of the past, but the doors are unlocked and some electronics are in there.",
                    "on_success_items": [
                        {"name": "Circuit Boards", "type": "junk", "qty": 3}
                    ],
                    "repeatable": False,
                },
                {
                    "id": "metro_computer",
                    "name": "Old Computer Terminal",
                    "desc": "An old computer terminal hums faintly.",
                    "repeatable": True,
                    "on_inspect": open_metro_computer,
                }
            ]},
    "RDC": {"name": "Remains of D.C.", "pos": (7, 3), "neighbors": ["MCP", "COR"], "features": [],
            "npcs": [
                {"id": "Brontus", "name": "Brontus the Educated", "faction": "PMA", "script": npc_brontus},
                {"id": "Joly", "name": "Joly", "faction": "IDL", "script": npc_joly},
            ],
            "poi": [
                {
                    "id": "wash_monument",
                    "name": "Dilapidated Washington Monument",
                    "desc": "A broken tower, pointing to the empty heavens, with some loot scattered around it.",
                    "req": {"INT": 8},
                    "on_success_items": [
                        {"name": "Crumpled Photo of Three Friends", "type": "junk"},
                        {"name": "Anti-Parking Meter War Plan", "type": "buff",
                         "effect": {"usr_wis_mod": +1, "duration_turns": 3}},
                        {"name": "Computer Parts", "type": "junk", "qty": 3},
                    ],
                    "on_fail_desc": "You search for a while, but cannot see the cool loot.",
                    "repeatable": False,
                }
            ]},
    "COR": {"name": "Circle of Resistance", "pos": (7, 7), "neighbors": ["MCP", "RDC", "LCH"], "features": [],
            "npcs": [
                {"id": "laura", "name": "Laura Leaderstein", "faction": "RES", "script": npc_laura},
                {"id": "gwen", "name": "Gwen the Ghost", "faction": "RES", "script": npc_gwen},
                {"id": "sennessar", "name": "Sennessar the Studious", "faction": "RES", "script": npc_sen},
            ],
            "poi": [
                {
                    "id": "fountain",
                    "name": "Rusty drinking fountain",
                    "desc": "An abandoned water fountain sits by the Metro.",
                    "on_success_items": [{"name": "Holy Water"}],
                },
{
                    "id": "grill",
                    "name": "Campfire Grill",
                    "desc": "The grill of the resistance. It has some gas tanks next to it.",
                    "on_success_items": [{"name": "Propane Tank", "type": "junk", "qty": 5}],
                    "repeatable": False,
                }
            ]},
}

MINIMAP_POS = {
    "IMP": (60, 90),      # Impound Lot
    "DBB": (240, 60),     # Dusty Bones Bar
    "SHR": (400, 90),     # The Shire
    "ABA": (240, 220),    # Abandoned Apartment Complex
    "CVS": (90, 370),     # CVS
    "CHI": (240, 400),    # Chicago Illinois
    "FIL": (390, 400),    # The Fillmore
    "LCH": (240, 520),    # Lumi’s Comedy Hut
    "RDC": (90, 690),     # Remains of D.C.
    "MCP": (240, 680),    # Metro Center Plaza
    "COR": (400, 700),    # Circle of Resistance
}

GHOST_ITEM_NAMES = ["Smudge Stick", "Ouija Board", "Haunted Mirror", "Holy Water"]
DC_GRAVEYARD_LOC_CODE = "RDC"   # you called Remains of D.C. the graveyard zone

TRINKET_DESCS = {
    "Sparrow's Feather": "You are unsure what this feather really does.",
    "Magic 8 Ball": "This holy orb boosts your intelligence when in your satchel.",
    "Map to California": "A map found in The Shire. Anyone heading west would love this.",
    "Smudge Stick": "Twigs wrapped together, its smoke radiates anti-demon powers.",
    "Ouija Board": "A board, an oh so spooky board.",
    "Haunted Mirror": "Its surface feels colder than the room.",
    "Holy Water": "A bottled blessing, liquid Glob and Jeebus.",
    "Orb of Clairvoyance": "Wisdom in a sphere, spherical scientia.",
    "Ornate Looking Glass": "The mirror\'s reflection reverses oncoming attacks.",
    "Transformation Splash Potion": "Toss this jawn to make the enemy transform into a germ!",
    "Spectral Sword": "Strength, wisdom, all in a blade imbued with the fantôme de la lune.",
    "Rx Bottle": "A glowing flask of pharma power.",
    "Demon's Horns": "A plastic prop from Spirit Halloween ~booooooo!~"
}

WEAPON_POOL = [
    # scrappy melee
    {"name": "Broken Glass Bottle", "kind": "attack", "stat": "DEX",  "bonus": 1,
     "type": "physical",
     "effect": {"enemy_dex_mod": -1, "duration_turns": 2}},  # wobble their aim a bit
    {"name": "Rusty Pipe",          "kind": "attack", "stat": "STR",  "bonus": 1},

    # brainy / caster-ish
    {"name": "Twig Wand",           "kind": "attack", "stat": "INT",  "bonus": 1,
     "type": "magic",},
    {"name": "MoCo Free Library Card",        "kind": "attack", "stat": "WIS",  "bonus": 1,
     "type": "magic",
     "effect": {"enemy_int_mod": -1, "duration_turns": 2}},

    # stamina/pressure
    {"name": "Toy that Launches Foam Fist",      "kind": "attack", "stat": "STAM", "bonus": 1,
     "type": "physical",
     },

    # finesse/noisy toy
    {"name": "Fidget Spinner",      "kind": "attack", "stat": "DEX",  "bonus": 1,
     "type": "physical",
     "effect": {"enemy_wis_mod": -1, "duration_turns": 1}},  # distracts briefly

    # extra
    {"name": "Funny Quip",         "kind": "attack", "stat": "CHR",  "bonus": 1,
     "type": "magic",
     },

    # utility (support)
    {"name": "Slightly Used Bandaid",    "kind": "support", "heal": 3},    # small self-heal
]

# --- Combat context (what to redraw after location art changes) ---
def _ensure_state_defaults(state):
    state.setdefault("in_combat", False)
    state.setdefault("followers", [])
    state.setdefault("combat_ctx", {
        "enemy": None,
        "enemy_img": None,
        "party_imgs": []
    })

def maybe_award_weapon(player, chance=0.25):
    if rng.random() < chance:
        w = rng.choice(WEAPON_POOL)
        # avoid duping same weapon name
        if not any(x["name"] == w["name"] for x in player["weapons"]):
            player["weapons"].append(w.copy())
            print(f"*You obtained a weapon: {w['name']}*")
            return w
    return None

JUNK_DESCS = {
    "Crumpled Photo of Three Friends": "A faded Polaroid print. It's junk, but melancholic.",

    # Endgame junk / crafting items
    "Scrap Metal": "Steel, aluminum, other jawns. The apartment cats could use this.",
    "Old Ammo": "The remains of street warfare, a cat would pay good money for this.",
    "Discount Kitten Treats": "A cat would pay good money for these.",
    "Luxury Kitten Treats": "The finest kitty treats, from the mines of Roubaix.",
    "Circuit Boards": "Sand and metal smooshed together and lasered. Might help those cats.",
    "Duct Tape": "A strong adhesive, might help those crafty cats craft something.",
    "Propane Tank": "This stuff is definitely explosive...someone could use it.",
    "Computer Parts": "An old CPU, a GPU...other computer stuff. Good crafting material.",
    "Damaged Antenna": "This can help get eyes up in the sky over the meters.",
    "Spy Satellite": "An assembled surveillance satellite, ready for launch, Houston.",
    "Enigma Machine": "Philly\'s elite hacking device...woah.",
    "Lot Key": "A key from Glob, which opens the Impound Lot."
}


EFFECT_FLAVOR = {
    "Potent Whiskey": "Your brain feels… smoother.",
    "Indie Rock Vibes": "You feel the warmth of the 2007 AOTY.",
    "Barrel Shavings": "Mmmm...tastes like barrel."
}

ITEM_USE_LINES = {
    "Red Potion (HP)": "You down the {name}. (+{amt} HP.)",
    "Potion of Friendship": "You pass the {name} around. (+{amt} HP to all followers.)",
    "Radiohead LP": "You put on some nice Sony XM4s and enjoy {name}.",
    "Barrel Shavings": "You chew on the {name}.",
    "Anti-Parking Meter War Plan": "You bask in the strategic knowledge of the plan."
}

ITEM_USE_LINES.update({
    "Deep Dish Slice (HP)": "You chow down the {name}. (+{amt} HP.)",
    "In Rainbows LP (HP)": "You listen to the incredible {name}. {flavor} (+{amt} HP.)",
    "Anti-Parking Meter War Plan": "You study the {name} and get some new ideas. (INT bonus).",
    "Chainmail Halloween Costume": "You equip the chainmail costume and feel a little safer.",
    "Strength in a Bottle": "You drink the glowing blue juice and feel a bit tougher.",
})

# Flavor snippets you already keyed elsewhere (reuse if you want)
EFFECT_FLAVOR = globals().get("EFFECT_FLAVOR", {})

def list_npcs_at(loc_code):
    """
    Return visible NPCs at this location, but hide any you've recruited as followers
    so you can't talk to their 'static' versions at their original POIs.
    """
    node = WORLD.get(loc_code, {})
    raw = node.get("npcs", []) or []

    # Build a set of follower ids we should hide
    have = set()
    for f in state.get("followers", []) or []:
        fid = (f.get("id") or f.get("name","")).lower()
        if fid:
            have.add(fid)

    # Keep only NPCs whose id isn't in followers
    out = []
    for npc in raw:
        nid = (npc.get("id") or npc.get("name","")).lower()
        if nid and nid in have:
            continue
        out.append(npc)
    return out

def _init_followers(state):
    state.setdefault("followers", [])

def has_follower(name_or_id: str) -> bool:
    """True if a follower with matching name or id is currently in your party."""
    if not state.get("followers"):
        return False
    key = name_or_id.strip().lower()
    for f in state["followers"]:
        if f.get("id", "").lower() == key:
            return True
        if f.get("name", "").lower() == key:
            return True
    return False

def _print_ui_safe(msg: str):
    """Use UI if present; fall back to stdout."""
    ui_obj = globals().get("ui", None)
    try:
        if ui_obj and hasattr(ui_obj, "print"):
            ui_obj.print(msg)
            return
    except Exception:
        pass
    print(msg)

def follower_dialogue(follower: dict):
    """
    Dispatch to the appropriate follower dialogue using the same NPC functions,
    but in 'follower' mode so you can't (re)recruit or break POI rules.
    Also sets/clears a left portrait for the chat session.
    """
    import os

    # Lint-safe, but *always* prints if DEBUG_SPRITES is True
    def _dbg_sprite(msg: str):
        if globals().get("DEBUG_SPRITES", False):
            dbg = globals().get("_dbg")
            if callable(dbg):
                try:
                    dbg(msg)
                    return
                except Exception:
                    pass
            # fallback print
            try:
                print(msg)
            except Exception:
                pass

    ui_obj = globals().get("ui", None)

    # Try a follower-specific portrait first (expects a filename stem like 'laura' in follower['sprite'] or name)
    stem = (follower.get("sprite") or follower.get("name") or follower.get("id") or "").strip()
    specific_png = asset("img", "followers", f"{stem}.png") if stem else None
    specific_jpg = asset("img", "followers", f"{stem}.jpg") if stem else None
    specific_jpeg = asset("img", "followers", f"{stem}.jpeg") if stem else None

    # Reliable generic with an extension (set_left_portrait needs the real file)
    generic_portrait = asset("img", "ui", "generic_follower.png")

    portrait_path = None
    for p in (specific_png, specific_jpg, specific_jpeg):
        if p and os.path.exists(p):
            portrait_path = p
            break
    if not portrait_path:
        portrait_path = generic_portrait

    #_dbg_sprite(f"[chat portrait] using: {portrait_path}")

    # Show the portrait for this chat session (best-effort)
    try:
        if ui_obj and hasattr(ui_obj, "set_left_portrait"):
            ui_obj.set_left_portrait(portrait_path)
    except Exception:
        pass

    # ---- route to the correct follower script in 'follower' mode ----
    fid = (follower.get("id") or "").lower()
    fname = (follower.get("name") or "").lower()

    try:
        if fid == "laura" or "laura" in fname:
            # Make sure npc_laura can accept mode="follower" if you added that
            return npc_laura(player, state, mode="follower") if "mode" in npc_laura.__code__.co_varnames else npc_laura(player, state)

        # Cover both spellings just in case id/name differs
        if fid in ("sennessar", "senessar") or "sen" in fname:
            return npc_sen(player, state, mode="follower") if "mode" in npc_sen.__code__.co_varnames else npc_sen(player, state)

        # Fallback generic chatter (placeholder text only)
        ans = menu(f"Chat with {follower.get('name','Follower')}:",
                   ["(placeholder) How are you holding up?", "(placeholder) Any tips for the next fight?", "Nevermind"])
        if ans == "1":
            print(f"{follower.get('name','Follower')}: (placeholder) I'm good. Ready when you are.")
        elif ans == "2":
            print(f"{follower.get('name','Follower')}: (placeholder) Watch your stamina and time your blocks.")
        return ""
    finally:
        # Clear portrait when chat ends
        try:
            if ui_obj and hasattr(ui_obj, "set_left_portrait"):
                ui_obj.set_left_portrait(None)
                #_dbg_sprite("[chat portrait] cleared")
        except Exception:
            pass

import re

def _sprite_stem_from(ally: dict) -> str:
    stem = (ally.get("sprite") or ally.get("id") or ally.get("name") or "").strip().lower()
    stem = re.sub(r"[^a-z0-9_]+", "_", stem).strip("_")
    return stem or "follower"

def add_follower(state, ally):
    """Add (or merge) a follower with safe defaults — without changing any dialogue."""
    ally = dict(ally)
    ally.setdefault("id", (ally.get("name") or "").lower())
    ally["sprite"] = _sprite_stem_from(ally)  # <— default sprite stem

    ally.setdefault("armor", 0)
    ally.setdefault("ko", False)

    # Compute a level-scaled base (same idea as _ensure_follower_hp)
    lvl = int(ally.get("lvl", 1) or 1)
    level_base = max(8, 10 + lvl * 3)

    # If base_hp not provided, use level_base
    base_hp = ally.get("base_hp")
    if base_hp is None:
        base_hp = level_base
    base_hp = max(int(base_hp), level_base)
    ally["base_hp"] = base_hp

    # If max_hp not provided, default to base_hp; otherwise never lower it
    if ally.get("max_hp") is None:
        ally["max_hp"] = base_hp
    else:
        ally["max_hp"] = max(int(ally["max_hp"]), base_hp)

    # If hp not provided, default to max_hp; otherwise clamp only the lower bound
    if ally.get("hp") is None:
        ally["hp"] = ally["max_hp"]
    else:
        ally["hp"] = max(0, int(ally["hp"]))

    followers = state.setdefault("followers", [])
    for f in followers:
        if f.get("id") == ally["id"]:
            f.update(ally)
            # Normalize after merge so old saves get upgraded
            _ensure_follower_hp(f)
            break
    else:
        followers.append(ally)
        _ensure_follower_hp(ally)

def remove_follower(state, follower_id):
    state["followers"] = [f for f in state.get("followers", []) if f.get("id") != follower_id]

def add_npc(loc_code, npc_id, name, script):
    node = WORLD.get(loc_code)
    if not node:
        print(f"(add_npc) Unknown location code: {loc_code}")
        return
    node.setdefault("npcs", [])
    node["npcs"].append({"id": npc_id, "name": name, "script": script})

def make_placeholder_npc(name, line="(They eye you warily and say nothing.)"):
    def _script(player, state):
        print(f"\n{name}: {line}")

    return _script

def _sprite_path(kind: str, key: str) -> str:
    safe = str(key).lower().replace(" ", "_").replace("'", "")
    return asset("img", kind, f"{safe}.png")

def _faction_color(faction: str):
    # Resistance = green, Neutral = yellow, PMA = red
    f = (faction or "").upper()
    if f in ("RES", "RESISTANCE"):
        return (80, 255, 120)
    if f == "PMA":
        return (255, 90, 90)
    return (255, 230, 80)  # neutral / unknown

def say_colored(text: str, color):
    # If UI supports colored lines, use it; otherwise print
    if hasattr(ui, "push_line"):
        try:
            ui.push_line(text, color)
            return
        except Exception:
            pass
    print(text)

# === replace your entire talk_to_npc with this ===
def talk_to_npc(player, state):
    loc = state["location"]
    roster = list_npcs_at(loc)
    if not roster:
        print("\nNo one here is down to talk, they're all depressed, pfft.")
        return

    opts = [(str(i + 1), npc['name']) for i, npc in enumerate(roster)]
    opts.append(("Q", "Back"))
    ans = read_menu("People nearby:", opts)
    if ans == "q":
        return

    try:
        idx = int(ans) - 1
        npc = roster[idx]
    except Exception:
        print("You talk to yourself, and think of a really funny joke about the Middle East.")
        return

    # --- first/again logic so intros don't repeat every time ---
    met_key = npc.get("id") or npc.get("name")

    raw_met = state.get("_met_npcs")
    if isinstance(raw_met, set):
        met_set = raw_met
    elif isinstance(raw_met, list):
        met_set = set(raw_met)
    else:
        met_set = set()

    state["_met_npcs"] = met_set  # ensure we store the repaired set

    first_meet = met_key not in met_set
    met_set.add(met_key)

    if first_meet:
        npc_faction = npc.get("faction")
        pf = player_faction(state)
        rel = faction_relation(pf, npc_faction)

        if rel < 0:
            print(f"{npc['name']} looks at you with contempt — your group and {FACTIONS.get(npc_faction, 'Unknown group')} don't get along.")
        elif rel > 0:
            print(f"{npc['name']} recognizes your greatness as a fellow member of {FACTIONS.get(npc_faction, 'Unknown group')}.")
        else:
            print(f"{npc['name']} nods with neutrality.")

        # NPC idle line only once as well
        say_idle_once(npc, state)
        _maybe_say_liberated_line(npc, state)

    # --- UI affordances while the script runs ---
    _had_hint = hasattr(ui, "set_idle_hint")
    if _had_hint:
        try:
            ui.set_idle_hint("NPC is thinking…")
        except Exception:
            _had_hint = False

    # Show NPC portrait in the options panel
    #if hasattr(ui, "set_context_icon"):
    #    try:
    #        key = npc.get("id", npc["name"])
    #        ui.set_context_icon(_sprite_path("npcs", key))
    #    except Exception:
    #        pass

    # in talk_to_npc(), right before set_left_portrait(...)
    if hasattr(ui, "set_context_icon"):
        try:
            ui.set_context_icon(asset("img", "classes", f"{state['player']['class'].lower()}.png"))
        except Exception:
            pass

    # Left-pane portrait while the conversation is active
    if hasattr(ui, "set_left_portrait"):
        try:
            key = npc.get("id") or npc.get("name")
            ui.set_left_portrait(_sprite_path("npcs", key))
        except Exception:
            pass

    # Colored “speaker name” line (doesn't echo your input, just a tag)
    fac = npc.get("faction") or "NEUTRAL"
    say_colored(npc["name"], _faction_color(fac))

    try:
        npc["script"](player, state)
    finally:
        # Always restore class badge + hint, even if the NPC code raises
        if hasattr(ui, "set_context_icon"):
            try:
                ui.set_context_icon(_sprite_path("classes", state["player"]["class"]))
            except Exception:
                try:
                    ui.set_context_icon(None)
                except Exception:
                    pass

        if hasattr(ui, "set_left_portrait"):
            try:
                ui.set_left_portrait(None)
            except Exception:
                pass

        if _had_hint and hasattr(ui, "reset_idle_hint"):
            try:
                ui.reset_idle_hint()
            except Exception:
                pass

# ---------- Save / Load ----------
import os, json, time, tempfile

def _json_default(o):
    if isinstance(o, (set, frozenset)):
        try:
            return sorted(o)
        except Exception:
            return list(o)

    try:
        import pygame
        if isinstance(o, pygame.Rect):
            return [o.x, o.y, o.w, o.h]
    except Exception:
        pass

    raise TypeError(f"Object of type {o.__class__.__name__} is not JSON serializable")

def _atomic_json_dump(data, path):
    """
    Write JSON atomically: write to a temp file in the same directory,
    flush & fsync, then rename over the destination. Prevents corrupt saves.
    """
    dirpath = os.path.dirname(path) or "."
    os.makedirs(dirpath, exist_ok=True)
    fd, tmppath = tempfile.mkstemp(prefix=".tmp_", suffix=".json", dir=dirpath)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2, default=_json_default)
            f.flush()
            os.fsync(f.fileno())
        # On Windows, os.replace works like atomic move over existing file
        os.replace(tmppath, path)
    except Exception:
        # Clean up the temp file on error
        try:
            os.remove(tmppath)
        except Exception:
            pass
        raise

SAVES_DIR = str(SAVES)

def save_game(player, class_key, location, effects):
    """
    Show current save files, allow selecting one to overwrite, or create a new name.
    """
    os.makedirs(SAVES_DIR, exist_ok=True)
    try:
        files = sorted(f for f in os.listdir(SAVES_DIR) if f.endswith(".json"))
    except FileNotFoundError:
        files = []

    opts = [(str(i+1), files[i]) for i in range(len(files))]
    opts.append(("N", "New save..."))
    opts.append(("Q", "Back"))
    choice_key = read_menu("Save game — choose a file to overwrite, or select 'New save...'", opts).lower()

    if choice_key == "q":
        print("Canceled.")
        return

    if choice_key == "n":
        default_name = time.strftime("%Y-%m-%d_%H-%M")
        name = input(f"Save name (Enter for {default_name}): ").strip() or default_name
        if name in (".", "..") or any(c in name for c in '/\\:*?"<>|') or name.endswith((" ", ".")):
            print("Invalid save name.")
            return
        path = os.path.join(SAVES_DIR, f"{name}.json")
    else:
        try:
            idx = int(choice_key) - 1
            path = os.path.join(SAVES_DIR, files[idx])
        except Exception:
            print("Invalid choice.")
            return

    data = {
        "player": player,
        "class_key": class_key,
        "location": location,
        "effects": effects,
        "state": state,
    }
    _atomic_json_dump(data, path)
    print(f"Game saved to {path}")

def _coerce_state_sets(state_obj):
    """Convert list-like fields back to sets after JSON load."""
    flags = state_obj.setdefault("flags", {})

    # inspect_claimed: originally stored as a set in flags
    ic = flags.get("inspect_claimed", set())
    if isinstance(ic, list):
        flags["inspect_claimed"] = set(ic)
    elif ic is None:
        flags["inspect_claimed"] = set()

    # _met_npcs: we want this to always be a set too
    met = state_obj.get("_met_npcs")
    if isinstance(met, list):
        state_obj["_met_npcs"] = set(met)
    elif met is None:
        state_obj["_met_npcs"] = set()

    g = state_obj.get("gauntlet")
    if isinstance(g, dict):
        cleared = g.get("cleared", set())
        if isinstance(cleared, list):
            g["cleared"] = set(cleared)
        elif cleared is None:
            g["cleared"] = set()

    return state_obj

def _pick_save_file():
    """Return a filepath chosen by the user, or None if canceled/none exist."""
    try:
        files = sorted(f for f in os.listdir(SAVES_DIR) if f.endswith(".json"))
    except FileNotFoundError:
        files = []
    if not files:
        print("No save files found.")
        return None

    if 'read_menu' in globals():
        opts = [(str(i+1), preferences.save_label(Path(SAVES_DIR)/f, WORLD)) for i,f in enumerate(files)]
        opts.append(("Q", "Back"))
        ans = read_menu("Load which save?", opts).lower()
        if ans == "q":
            return None
        try:
            idx = int(ans) - 1
            if not 0 <= idx < len(files): return None
            return os.path.join(SAVES_DIR, files[idx])
        except Exception:
            print("Invalid choice.")
            return None
    else:
        print("Choose a save:")
        for i, f in enumerate(files, 1):
            print(f"  {i}. {f}")
        ans = input("> ").strip()
        try:
            idx = int(ans) - 1
            return os.path.join(SAVES_DIR, files[idx])
        except Exception:
            print("Invalid choice.")
            return None

def load_game(filename=None, *, full_state=False):
    """
    Loads a save created by save_game(); returns:
      (player, class_key, location, effects, flags, followers)
    Also refreshes the global `state` dict if present.
    """
    if not filename:
        filename = _pick_save_file()
        if not filename:
            return False  # user canceled or none exist

    with open(filename, "r", encoding="utf-8") as f:
        blob = json.load(f)

    player    = blob.get("player", {})
    class_key = blob.get("class_key")
    location  = blob.get("location")
    effects   = blob.get("effects", [])
    state_obj = _coerce_state_sets(blob.get("state", {}))

    flags     = state_obj.get("flags", {})
    followers = state_obj.get("followers", [])

    state_obj.update(player=player, class_key=class_key, location=location, effects=effects, flags=flags, followers=followers, _fresh_start=False, in_combat=False)
    state_obj.pop("special", None)
    state_obj.pop("combat_ctx", None)
    _ensure_state_defaults(state_obj)
    if full_state:
        return state_obj
    # Preserve references held by the active exploration/combat loops.
    if 'state' in globals() and isinstance(state, dict):
        active_player = state.get("player")
        active_effects = state.get("effects")
        if isinstance(active_player, dict):
            active_player.clear(); active_player.update(player)
            player = active_player
        if isinstance(active_effects, list):
            active_effects[:] = effects
            effects = active_effects
        state_obj.update(player=player, effects=effects)
        state.clear()
        state.update(state_obj)
        globals()["class_key"] = class_key

    print(f"Loaded save: {os.path.basename(filename)}")
    return player, class_key, location, effects, flags, followers

# ---------- UI and menu helpers ----------
def _fmt_effect(eff, target_is_user):
    """
    Human-readable effect line. Hides internal keys like usr_int_mod/enemy_dex_mod.
    eff expects keys: 'source', 'remaining', and 'mods' (dict of *_mod entries).
    """
    src = eff.get("source", "Effect")
    rem = eff.get("remaining", 1)
    mods = eff.get("mods", {})

    bits = []
    for k, v in mods.items():
        if not k.endswith("_mod"):
            continue
        name = (
            k.replace("enemy_", "")
             .replace("usr_", "")
             .replace("_mod", "")
             .upper()
        )
        bits.append(f"{name}{v:+d}")

    pretty = ", ".join(bits) if bits else "affected"
    who = "You are" if target_is_user else "Enemy is"
    return f"{who} affected by {src} ({rem}T): {pretty}"

def show_followers_details(state):
    print("\n--- Followers ---")
    foll = state.get("followers", [])
    if not foll:
        print("None.")
        return
    for f in foll:
        # default hp/armor if not yet modeled
        fhp = f.get("hp", 15)
        farm = f.get("ARMOR", f.get("armor", 2))
        print(f"{f.get('name','???')} — {f.get('cls','???')}  Lvl {f.get('lvl',1)}")
        print(f"  HP {fhp}  Armor {farm}  STR {f.get('STR',0)}  DEX {f.get('DEX',0)}  STAM {f.get('STAM',0)}  INT {f.get('INT',0)}\n")

def show_weapon_view(player):
    weapons = player.get("weapons", []) or []
    say(f"Armor: {player.get('armor', 0)} (base)")
    while True:
        opts = [(str(i+1), w.get("name", "Unknown")) for i,w in enumerate(weapons)]
        ans = read_menu("Available weapons and abilities", opts + [("Q", "Back")])
        if ans == "q":
            return
        if ans in {k for k, _ in opts}:
            say(inventory_view.weapon_label(weapons[int(ans)-1]))
            read_menu("Weapon details", [("Q", "Back")])



def show_inventory_view(player):
    """Browse categories without changing the original bag or weapon rules."""
    group = None
    while True:
        items = player.get("inventory", []) or []
        if group is None:
            opts = inventory_view.category_options(items)
            if items:
                opts.insert(0, ("L", "All items"))
            opts += [("W", "Weapons and abilities"), ("Q", "Back")]
            ans = read_menu(f"Inventory | {player.get('coins', 0)} coins", opts)
            if ans == "q":
                return
            if ans == "w":
                show_weapon_view(player)
                continue
            if ans not in {k.lower() for k, _ in opts}:
                continue
            group = ans.upper()
        opts = inventory_view.item_options(items, None if group == "L" else group)
        if not opts:
            group = None
            continue
        ans = read_menu("Inventory | Select an item", opts + [("Q", "Categories")])
        if ans == "q":
            group = None
            continue
        if ans not in {k for k, _ in opts}:
            continue

        # Use / Inspect the chosen item
        try:
            idx = int(ans) - 1
            it = items[idx]
        except Exception:
            continue

        t = it.get("type")

        # Show description on click for trinkets/junk, but do not consume.
        if t in ("junk", "trinket"):
            name = it.get("name", "")

            if t == "junk":
                # Junk: pull from JUNK_DESCS
                desc = JUNK_DESCS.get(name, "Just some junk.")

            else:  # t == "trinket"
                # Special-case Sparrow's Feather
                if name == "Sparrow's Feather":
                    if state.get("flags", {}).get("feather_explained"):
                        desc = "Doubles fast-travel range (passive)"
                    else:
                        desc = "A delicate feather. (trinket)"
                else:
                    # Normal trinkets use TRINKET_DESCS, with a fallback
                    desc = TRINKET_DESCS.get(name) or "trinket"

            say(desc)
            continue

        if t == "attack":
            say(inventory_view.item_label(it) + " — available during combat.")
            continue
        if t in ("heal", "party_heal", "buff"):
            say(inventory_view.item_label(it))
            if read_menu("Use this item?", [("U", "Use"), ("Q", "Back")]) != "u":
                continue
        # Everything else uses the normal consume flow
        msg = consume_item(player, idx)
        if msg:
            print(msg)


def _ask_text_modal(ui_obj, prompt_text: str, initial: str = "") -> str:
    """Centered single-line text input for pygame mode. Returns the entered string (or empty on ESC)."""
    try:
        import pygame
    except Exception:
        return input(f"{prompt_text} ").strip()

    if not hasattr(ui_obj, "screen"):
        return input(f"{prompt_text} ").strip()

    screen = ui_obj.screen
    W, H = screen.get_size()
    clock = pygame.time.Clock()

    font = ui_obj._load_mono_font(32) if hasattr(ui_obj, "_load_mono_font") else pygame.font.SysFont("consolas", 32)
    small = ui_obj._load_mono_font(18) if hasattr(ui_obj, "_load_mono_font") else pygame.font.SysFont("consolas", 18)

    buf = list(initial)
    caret_on = True
    last_blink = 0

    # dim background
    bg = pygame.Surface((W, H), pygame.SRCALPHA)
    bg.fill((0, 0, 0, 160))

    # input box rect
    box_w = min(800, int(W * 0.8))
    box_h = 160
    box = pygame.Rect((W - box_w)//2, (H - box_h)//2, box_w, box_h)

    while True:
        for e in pygame.event.get():
            if e.type == pygame.QUIT:
                raise SystemExit
            if e.type == pygame.KEYDOWN:
                if e.key == pygame.K_ESCAPE:
                    return ""
                if e.key == pygame.K_RETURN:
                    return "".join(buf).strip()
                if e.key == pygame.K_BACKSPACE:
                    if buf:
                        buf.pop()
                else:
                    ch = e.unicode
                    # basic printable ASCII plus common accents
                    if ch and (ch.isprintable()):
                        buf.append(ch)

        # blink caret
        now = pygame.time.get_ticks()
        if now - last_blink > 500:
            caret_on = not caret_on
            last_blink = now

        # draw
        ui_obj.screen.blit(bg, (0, 0))
        pygame.draw.rect(screen, (245, 245, 245), box, border_radius=12)
        pygame.draw.rect(screen, (30, 30, 30), box, width=2, border_radius=12)

        prompt = font.render(prompt_text, True, (20, 20, 24))
        px = box.centerx - prompt.get_width() // 2
        py = box.y + 18
        screen.blit(prompt, (px, py))

        text = "".join(buf)
        text_surf = font.render(text, True, (10, 10, 12))
        tx = box.x + 24
        ty = box.y + 70
        screen.blit(text_surf, (tx, ty))

        # caret
        if caret_on:
            cx = tx + text_surf.get_width() + 2
            cy = ty
            pygame.draw.rect(screen, (10, 10, 12), (cx, cy, 2, text_surf.get_height()))

        hint = small.render("Press Enter to confirm · Esc to cancel", True, (80, 80, 84))
        hx = box.centerx - hint.get_width() // 2
        hy = box.bottom - 28
        screen.blit(hint, (hx, hy))

        pygame.display.flip()
        clock.tick(60)

def menu(prompt, items):
    if not items:
        return "q"

    options = []
    for i, item in enumerate(items, start=1):
        if isinstance(item, str):
            options.append((str(i), item))
        elif isinstance(item, (tuple, list)):
            if len(item) >= 2:
                k, lbl = item[0], item[1]
                options.append((str(k), str(lbl)))
            else:
                options.append((str(i), str(item)))
        else:
            options.append((str(i), str(item)))

    keys_lower = {k.lower() for k, _ in options}
    labels_lower = {str(lbl).lower() for _, lbl in options}
    if "q" not in keys_lower and "back" not in labels_lower and "leave" not in labels_lower:
        options.append(("Q", "Leave"))

    ans = read_menu(prompt, options)

    # spacer so the next NPC line isn't glued to the choice
    try:
        print("")  # one blank line in the transcript
    except Exception:
        pass

    return ans

def render_allies_line(state):
    followers = state.get("followers", [])
    if followers:
        names = ", ".join(f.get("name", "???") for f in followers)
        return f"Followers: {names}"
    return "Followers: none. Ouch. Must be lonely."

def add_poi(loc_code, poi):
    node = WORLD.get(loc_code)
    if not node:
        print(f"(add_poi) Unknown location: {loc_code}")
        return
    node.setdefault("poi", []).append(poi)

def list_pois(loc_code):
    return WORLD.get(loc_code, {}).get("poi", [])

def meets_req(player, req):
    if not req:
        return True
    for k, v in req.items():
        stat = k.upper().strip()
        if player.get(stat, 0) < v:
            return False
    return True

def inspect_here(player, state):
    loc = state["location"]
    pois = list_pois(loc)

    if not pois:
        print("\nYou look around. Nothing of note, just a plastic bag, blowing in the wind.\nKaty Perry would be proud.")
        if loc in BAD_ZONES and rng.random() < 0.08:
            print("This area feels...unsafe. Maybe it's best to leave.")
            run_combat(player, class_key, state["effects"])
        return

    # Build clickable list
    opts = []
    for i, p in enumerate(pois, 1):
        done = _already_claimed(state, loc, p["id"])
        tag = " (taken)" if done and not p.get("repeatable") else ""
        opts.append((str(i), f"{p['name']}{tag}"))
    opts.append(("Q", "Back"))

    ans = read_menu("\n--- Inspect ---", opts)
    if ans == "q":
        return
    try:
        idx = int(ans) - 1
        poi = pois[idx]
    except Exception:
        print("You look under some cars, on top of some trash heaps, nothing.")
        return

    # NEW: if the POI has an 'img' key, show it in the left portrait area
    try:
        if poi.get("img") and hasattr(ui, "set_left_portrait"):
            ui.set_left_portrait(poi["img"])
    except Exception:
        pass

    # Already looted and not repeatable?
    if _already_claimed(state, loc, poi["id"]) and not poi.get("repeatable", False):
        print("You already checked here, silly.")
        return

    # Flavor + stat gate
    print("\n" + poi.get("desc", "You take a closer look ahead…"))
    req = poi.get("req")
    if req and not meets_req(player, req):
        print(poi.get("on_fail_desc", "You don't notice anything...your intelligence might be too low, no offense."))
        fail_eff = poi.get("on_fail_effect")
        if fail_eff:
            add_persistent_effect(state["effects"], poi.get("on_fail_effect_name", "Bad Vibes"), fail_eff, to_user=True)
        return

    # Success: award items (if any)
    for it in poi.get("on_success_items", []) or []:
        qty = it.get("qty", 1)
        add_to_inventory(player, it, qty=qty)
        play_sfx("inspect_ok")
        if it.get("type") == "heal":
            print(f"You find {it['name']} (+{it['amount']} HP).")
        elif it.get("type") == "buff":
            mods = ", ".join(k.replace('usr_','').replace('_mod','').upper() + f"+{v}"
                             for k, v in it["effect"].items() if k.endswith("_mod"))
            turns = it["effect"].get("duration_turns", 3)
            print(f"You find {it['name']} ({mods} for {turns}T).")
        else:
            print(f"You find {it['name']}.")

    eff = poi.get("on_success_effect")
    if eff:
        add_persistent_effect(state["effects"], poi.get("on_success_effect_name", "Strange Aftertaste"), eff, to_user=True)
        mods = ", ".join(k.replace("usr_", "").replace("_mod", "").upper() + f"{v:+d}" for k, v in eff.items() if k.endswith("_mod"))
        turns = eff.get("duration_turns", 3)
        tag = poi.get("on_success_effect_name", "")
        line = EFFECT_FLAVOR.get(tag, "You feel… different.")
        print(f"{line} ({mods} for {turns}T)")

    if not poi.get("repeatable", False):
        _mark_claimed(state, loc, poi["id"])
        _maybe_mark_location_liberated(state, state["location"])

    callback = poi.get("on_inspect")
    if callback:
        callback(player, state, poi)
        return

    # Possible ambush after rummaging
    if state.get("flags", {}).pop("suppress_encounters", False):
        return
    if not state.get("flags", {}).get("suppress_encounters") and loc in BAD_ZONES and rng.random() < 0.20:
        state.setdefault("flags", {})["suppress_encounters"] = True
        run_combat(player, class_key, state["effects"], enemy_name="Ghost of Herb Baumeister")

def print_title():
    print("Silver");
    wait(TITLE_SLEEP)
    print("Spring");
    wait(TITLE_SLEEP)
    print("Streetcrawler\n");
    wait(1.8)
    print("You can click or enter your responses.")
    wait(1.8)

def print_title_once():
    """Render the title blurb once per visit to the title screen (no state access)."""
    global TITLE_DRAWN_ONCE
    if TITLE_DRAWN_ONCE:
        return
    print_title()        # your existing function that prints the title + hint lines
    TITLE_DRAWN_ONCE = True

def build_map_grid(current_code):
    grid = [["   " for _ in range(GRID_COLS)] for _ in range(GRID_ROWS)]
    for code, node in WORLD.items():
        r, c = node["pos"]
        if 0 <= r < GRID_ROWS and 0 <= c < GRID_COLS:
            grid[r][c] = code[:3]
    pr, pc = WORLD[current_code]["pos"]
    grid[pr][pc] = you_marker(current_code)
    return grid

def chat_with_followers(player, state):
    """Open a small menu to chat with any *current* follower."""
    flags = state.setdefault("flags", {})
    try:
        foll = state.get("followers", []) or []
        if not foll:
            _print_ui_safe("You don't have any followers yet.")
            wait(2)
            return ""

        labels = [f"Chat with {f.get('name','Follower')}" for f in foll] + ["Leave"]
        ans = menu("Chat with follower(s):", labels)

        # user backed out via UI
        if ans is None:
            return ""

        ans = str(ans).strip().lower()

        # 1) numeric choice
        try:
            n = int(ans)
            if 1 <= n <= len(foll):
                follower_dialogue(foll[n-1])
                return ""
        except Exception:
            pass

        # 2) 'leave'
        if ans in ("leave", "l", "q", "quit", "back", "b"):
            return ""

        # 3) full-label match
        for i, lab in enumerate(labels[:-1]):  # exclude "Leave"
            if ans == lab.lower():
                follower_dialogue(foll[i])
                return ""

        # 4) fuzzy single-follower default
        if len(foll) == 1:
            follower_dialogue(foll[0])
            return ""

        # otherwise just return to location menu
        return ""
    finally:
        # ALWAYS skip exactly one encounter roll immediately after chatting
        flags["skip_next_encounter"] = True

def followers_chat_menu():
    """
    Open a menu to chat with any current follower.
    Works regardless of whether `menu()` returns an index key or the label text.
    Also skips exactly one encounter after you close follower chat.
    """
    foll = state.get("followers", []) or []
    if not foll:
        _print_ui_safe("You don't have any followers yet.")
        wait(2)
        return ""

    # Build labels only; we’ll accept either numeric or label matches from `menu()`
    labels = [f"Chat with {f.get('name','Follower')}" for f in foll] + ["Leave"]

    ans = menu("Chat with follower(s):", labels)
    # Normalize
    if ans is None:
        state.setdefault("flags", {})["skip_next_encounter"] = True
        return ""
    ans = str(ans).strip().lower()

    # 1) numeric choice?
    try:
        n = int(ans)
        if 1 <= n <= len(foll):
            follower_dialogue(foll[n-1])
            state.setdefault("flags", {})["skip_next_encounter"] = True
            return ""
    except Exception:
        pass

    # 2) label match?
    if ans in ("leave", "l", "q", ""):
        state.setdefault("flags", {})["skip_next_encounter"] = True
        return ""

    # full-text label match like "chat with sennessar"
    for i, lab in enumerate(labels[:-1]):  # last is Leave
        if ans == lab.lower():
            follower_dialogue(foll[i])
            state.setdefault("flags", {})["skip_next_encounter"] = True
            return ""

    # 3) fuzzy last resort: if exactly one follower and user typed something else, open that one
    if len(foll) == 1:
        follower_dialogue(foll[0])

    state.setdefault("flags", {})["skip_next_encounter"] = True
    return ""

def show_quest_journal(player, state):
    while True:
        for line in campaign_progress.journal_lines(player, state, ENCOUNTER_GAUNTLETS, WORLD):
            say(line)
        choice = read_menu("Campaign journal", [("H", "Material source hints"), ("Q", "Back")]).lower()
        if choice != "h": return
        hints = list(campaign_progress.material_sources(state, WORLD))
        for line in hints: say(line)
        if not hints: say("No unclaimed construction material sources remain.")
        say("Construction materials may also drop after combat.")
        read_menu("Material sources", [("Q", "Back")])


def location_menu(loc_code):
    node = WORLD[loc_code]
    say(f"\nYou are at: {node['name']}")

    opts = [("T", "Travel")]
    has_shop = "shop" in node.get("features", [])
    if has_shop:
        opts.append(("B", "Browse shop"))
    if "heal" in node.get("features", []):
        opts.append(("R", "Rest at the fountain"))
    if list_npcs_at(loc_code):
        opts.append(("N", "Talk"))
    if list_pois(loc_code):
        opts.append(("X", "Inspect area"))
    if loc_code == "DBB":
        opts.append(("P", "Play pool (bet up to 20 coins)"))
    if loc_code == "LCH":
        opts.append(("W", "Watch a show"))

    # Fight (gauntlet) if present and not cleared
    if loc_code in ENCOUNTER_GAUNTLETS and not _gauntlet_is_cleared(state, loc_code):
        if loc_code == "IMP":
            # Final challenge wording
            opts.append(("B", "Challenge Meter Lord"))
        elif has_shop and loc_code == "CVS":
            opts.append(("V", "Liberate"))
        else:
            opts.append(("B", "Liberate"))

    # Quality-of-life: Followers chat, Load, Return to Title
    opts.extend([
        ("K", "Chat with follower(s)"),
        ("I", "Inventory"),
        ("C", "Character"),
        ("J", "Quest journal"),
        ("F", "Followers"),
        ("S", "Save"),
        ("L", "Load game"),
        ("M", "Return to Title"),
        ("Q", "Quit"),
        ("O", "Options"),
    ])

    if hasattr(ui, "map_choices"):
        ui.set_location(loc_code)
        ui.map_choices = {nb: "map:" + nb.lower() for nb in neighbors_of(loc_code)}
        ui.map_names = {code: node["name"] for code, node in WORLD.items()}
        ui.map_liberated = _map_liberated_locations(state)
    try:
        key = read_menu("Choose an action:", opts).lower().strip()
    finally:
        if hasattr(ui, "map_choices"):
            ui.map_choices = {}

    if key == "q":
        state.setdefault("flags", {})["suppress_encounters"] = True
        ans = read_menu("Are you sure you want to quit? Any unsaved progress will be lost.",
                        [("Y", "Yes"), ("N", "No")])
        if ans == "y":
            raise SystemExit
        return ""

    # Immediate handlers for the new QoL keys so callers don't need to change
    if key == "j":
        show_quest_journal(player, state)
        return "journal_closed"
    if key == "k":
        chat_with_followers(player, state)
        return ""   # let caller loop
    if key == "l":
        loaded = load_game()
        if loaded:
            p, ck, loc, eff, flags, followers = (loaded if len(loaded)==6 else (*loaded, {}, []))
            state.update({"player":p, "class_key":ck, "location":loc, "effects":eff, "flags":flags, "followers":followers})
            ui.set_location(loc) if hasattr(ui, "set_location") else None
            ui.set_location_art(asset("img", "locations", f"{loc}.png")) if hasattr(ui, "set_location_art") else None
            _play_ambient_for_location(loc)
            print("Game loaded.")
        return ""
    if key == "m":
        if read_menu("Return to title? Unsaved progress will be lost.", [("Y","Yes"),("N","No")]) == "y":
            return "q"
        return ""
    if key =="w":
        do_watch_show()
        return ""
    if key == "o":
        options_menu()  # simple wrapper that sets get_options()["difficulty"], music on/off, etc.
        return ""

    # Let the caller handle other keys as before
    return key

def show_character(player):
    print("\n--- Character ---")
    pname = (player.get('name', '') or '')
    pname = pname[:1].upper() + pname[1:]

    need = XP_THRESHOLD  # actual existing combat progression
    xp   = player.get("xp", 0)
    tag  = " (LVL+)" if xp >= need else ""

    print(f"{pname} — {player['class']}  Lvl {player['lvl']}")
    print(f"HP {player['hp']}  Armor {player['armor']}  Coins {player['coins']}  XP {xp}/{need}{tag}")
    print(
        f"STR {player['STR']}  DEX {player['DEX']}  STAM {player['STAM']}  INT {player['INT']}  WIS {player['WIS']}  CHR {player['CHR']}"
    )
    print("Weapons:")
    for i, w in enumerate(player["weapons"], 1):
        print(f"  {i}. {inventory_view.weapon_label(w)}")

def shop_menu(player):
    goods = [
        {"name": "Red Potion (HP)", "type": "heal", "amount": 8, "price": 6},
        {"name": "Chainmail Halloween Costume", "type": "buff",
         "effect": {"usr_armor_mod": +1, "duration_turns": 3}, "price": 9},
        {"name": "Strength in a Bottle", "type": "buff",
         "effect": {"usr_str_mod": +1, "duration_turns": 3}, "price": 9},
    ]

    while True:
        coins = player.get("coins", 0)
        opts = []
        for i, g in enumerate(goods, 1):
            label = f"{g['name']} - {g['price']}c"
            if g["type"] == "heal":
                label = f"{g['name']} (+{g['amount']} HP) - {g['price']}c"
            opts.append((str(i), label))
        if state.get("followers"):
            opts.append(("F", "Buy for a follower..."))
        opts.append(("Q", "Back"))

        ans = read_menu("CVS — What would you like?", opts).lower()
        if ans == "q":
            return None

        if ans == "f" and state.get("followers"):
            which = read_menu("Which item to buy for a follower?",
                              [(str(i+1), g["name"]) for i, g in enumerate(goods)] + [("Q","Back")]).lower()
            if which == "q":
                continue
            try:
                idx = int(which)-1
                if not 0 <= idx < len(goods): raise ValueError("Invalid item")
                item = goods[idx]
            except Exception:
                print("Come again?")
                continue
            if coins < item["price"]:
                print("You can't afford that.")
                continue
            player["coins"] -= item["price"]
            # Give the *item* to the follower's inventory — no auto-use loop
            follower = _choose_follower_target(state)
            if not follower:
                print("No one selected. Refunding."); player["coins"] += item["price"]; continue
            inv = follower.setdefault("inventory", [])
            inv.append({k:v for k,v in item.items() if k not in ("price",)})
            print(f"You hand {item['name']} to {follower['name']}. They'll decide when to use it.")
            continue

        # Normal self-purchase path
        try:
            idx = int(ans) - 1
            if not 0 <= idx < len(goods): raise ValueError("Invalid item")
            item = goods[idx]
        except Exception:
            print("Hmm?")
            continue

        if coins < item["price"]:
            print("You can't afford that.")
            continue

        player["coins"] -= item["price"]
        add_to_inventory(player, item, qty=1)

        if item["name"].startswith("Chainmail"):
            print("You buy the costume, it might be useful before a fight.")
        else:
            print(f"You buy {item['name']}. It goes into your satchel.")

        # Optional one-shot prompt to *use* on a follower right now (skip = keep)
        if item.get("type") == "heal" and state.get("followers"):
            use_now = read_menu("Use it now on a follower?", [("Y","Yes"),("N","No")]).lower()
            if use_now == "y":
                follower = _choose_follower_target(state)
                if follower:
                    # find one unit of that item in player inventory and apply
                    for i, it in enumerate(player["inventory"]):
                        if it["name"] == item["name"] and it.get("qty",0) > 0:
                            _ensure_follower_hp(follower)
                            before = follower["hp"]
                            follower["hp"] = min(follower["hp"] + it.get("amount",0),
                                                 follower.get("max_hp", before + it.get("amount",0)))
                            it["qty"] -= 1
                            if it["qty"] <= 0: player["inventory"].pop(i)
                            print(f"You give {item['name']} to {follower['name']} (+{it.get('amount',0)} HP).")
                            break


### CRAFTING ELEMENTS ###

CRAFTING_JUNK_DROP_TABLE = [
    ("Scrap Metal",          0.40),
    ("Old Ammo",             0.70),
    ("Discount Kitten Treats", 0.30),
    ("Luxury Kitten Treats", 0.10),
    ("Circuit Boards",       0.40),
    ("Duct Tape",            0.45),
    ("Propane Tank",         0.30),
    ("Computer Parts",       0.35),
    ("Damaged Antenna",      0.40),
]

def maybe_drop_crafting_junk(player):
    """40% chance of one junk item, weighted over the entire loot table."""
    if rng.random() > 0.40:
        return
    names, weights = zip(*CRAFTING_JUNK_DROP_TABLE)
    name = rng.choices(names, weights=weights, k=1)[0]
    add_to_inventory(player, {"name": name, "type": "junk", "qty": 1})
    print(f"*Loot* You found {name}.")

### CRAFTING ELEMENTS ###

# ---------- Combat ----------
def _death_prompt_load():
    """Show a PNG death screen with Load / Return to Title buttons (Pygame), or a text menu fallback."""
    try:
        import pygame  # <-- import before any pygame calls
        if hasattr(ui, "screen") and ui.screen:
            # Load art
            try:
                img = pygame.image.load(asset("img", "ui", "death.png")).convert_alpha()
            except Exception:
                img = None

            screen = ui.screen
            W, H = screen.get_size()

            if img is not None:
                iw, ih = img.get_size()
                scale = min(W / max(1, iw), H / max(1, ih))
                img = pygame.transform.smoothscale(img, (int(iw * scale), int(ih * scale)))

            # Buttons
            bw, bh = 220, 56
            bx = (W - (bw * 2 + 20)) // 2
            by = int(H * 0.78)
            btn_load  = pygame.Rect(bx, by, bw, bh)
            btn_title = pygame.Rect(bx + bw + 20, by, bw, bh)

            # Optional font
            font = ui._load_mono_font(28) if hasattr(ui, "_load_mono_font") else None

            # Show OS cursor during this modal and restore after
            prev_vis = pygame.mouse.get_visible()
            pygame.mouse.set_visible(True)

            clock = pygame.time.Clock()
            result = None
            try:
                while True:
                    for e in pygame.event.get():
                        if e.type == pygame.QUIT:
                            raise SystemExit
                        if e.type == pygame.MOUSEBUTTONDOWN and e.button == 1:
                            if btn_load.collidepoint(e.pos):
                                result = True
                                raise StopIteration
                            if btn_title.collidepoint(e.pos):
                                result = False
                                raise StopIteration
                        if e.type == pygame.KEYDOWN:
                            if e.key in (pygame.K_y, pygame.K_RETURN):
                                result = True
                                raise StopIteration
                            if e.key in (pygame.K_n, pygame.K_ESCAPE):
                                result = False
                                raise StopIteration

                    screen.fill((0, 0, 0))

                    # Center image if present
                    if img is not None:
                        x = (W - img.get_width()) // 2
                        y = (H - img.get_height()) // 2 - 40
                        screen.blit(img, (x, y))

                    # Buttons
                    for rect, label in ((btn_load, "Load"), (btn_title, "Return to Title")):
                        pygame.draw.rect(screen, (235, 235, 235), rect, border_radius=10)
                        pygame.draw.rect(screen, (30, 30, 34), rect, 2, border_radius=10)
                        if font:
                            text = font.render(label, True, (30, 30, 34))
                            tx = rect.centerx - text.get_width() // 2
                            ty = rect.centery - text.get_height() // 2
                            screen.blit(text, (tx, ty))

                    pygame.display.flip()
                    clock.tick(60)
            except StopIteration:
                pass
            finally:
                pygame.mouse.set_visible(prev_vis)

            return bool(result)
    except Exception:
        # If anything above fails, fall through to text menu.
        pass

    # Console/text fallback
    choice_key = read_menu("You have fallen. Load your last save?", [("Y", "Yes"), ("N", "No (quit to desktop)")])
    return choice_key.lower() == "y"

def play_billiards(player, state):

    # ---------- helpers you already expect ----------
    def _score_left():
        ys = len(solids) if your_group == "solids" else len(stripes) if your_group == "stripes" else 7
        os_ = len(solids) if opp_group == "solids" else len(stripes) if opp_group == "stripes" else 7
        return ys, os_

    def _leader(ys, os_):
        if ys < os_: return "you"
        if os_ < ys: return "opp"
        return "tie"

    def _log_key(msg, pause=0.6):
        print(msg)
        wait(pause)

    # ---------- choose opponent ----------
    def louke_is_available(): #check if Louke quest is done
        if state.get("flags", {}).get("louke_gone"):
            return False
        return True

    NAMES = ["Aseel", "Mark", "Ramzi", "Eleanor", "Ami", "Dave", "Brandon", "Elijah Wood"]
    opponent = "Louke" if (louke_is_available() and rng.random() < 0.30) else rng.choice(NAMES)

    # Show overlay but fall back to just a portrait if overlay not available
    overlay_on = hasattr(ui, "show_pool") and hasattr(ui, "update_pool") and hasattr(ui, "hide_pool")
    if overlay_on:
        try:
            ui.show_pool(
                asset("img", "ui", "pool_table.png"),
                set(range(1, 16)),
                balls_dir=asset("img", "ui", "balls"),
                target="top"
            )
            ui.pool_set_alive({1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15})

            # Random rack with constraints: 1 at apex, 8 in the center.
            rack_slots = [
                (0.50, 0.68),                          # 0: apex (row 1)
                (0.47, 0.73), (0.53, 0.73),            # 1–2: row 2
                (0.44, 0.78), (0.50, 0.78), (0.56, 0.78),  # 3–5: row 3 (index 4 is center)
                (0.41, 0.83), (0.47, 0.83), (0.53, 0.83), (0.59, 0.83),  # 6–9: row 4
                (0.38, 0.88), (0.44, 0.88), (0.50, 0.88), (0.56, 0.88), (0.62, 0.88),  # 10–14: row 5
            ]

            all_ids = list(range(1, 16))
            rem_ids = [b for b in all_ids if b not in (1, 8)]
            rng.shuffle(rem_ids)

            pos_map = {1: rack_slots[0], 8: rack_slots[4]}
            slot_indices = [1, 2, 3, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14]
            for bid, sidx in zip(rem_ids, slot_indices):
                pos_map[bid] = rack_slots[sidx]

            if hasattr(ui, "set_pool_positions"):
                ui.set_pool_positions(pos_map)

        except Exception:
            overlay_on = False

    # Context badge (optional)
    if hasattr(ui, "set_context_icon"):
        try:
            ui.set_context_icon(asset("img", "ui", "eightball.png"))
        except Exception:
            pass

    # Intro (Louke gets a minimal placeholder line if selected)
    print(f"\nYou chalk your cue. {opponent} sees you and heads on over. 'Let\'s play!'")
    if opponent == "Louke":
        print("Louke: Hey, nice to see you at the pool table. Just a heads up, I\'m a regular pool dude.")  # unique line when opponent is Louke

    duck_music(0.35)
    play_sfx("pool_start")
    wait(0.8)
    unduck_music()
    wait(3)

    # ----- Betting (tiered amounts) -----
    tiers = [1, 3, 5, 7, 10, 15, 20]
    coins = player.get("coins", 0)
    if coins <= 0:
        print("You have no coins. The bartender makes fun of you.")
        if overlay_on: ui.hide_pool()
        if hasattr(ui, "set_context_icon"): ui.set_context_icon(None)
        return

    avail = [t for t in tiers if t <= coins]
    if not avail:
        print("You don't even have 1 coin. Maybe hustle someone first.")
        if overlay_on: ui.hide_pool()
        if hasattr(ui, "set_context_icon"): ui.set_context_icon(None)
        return

    # Show as indexed menu for single-key selection
    opts = [(str(i + 1), f"Bet {amt} coin{'s' if amt != 1 else ''}") for i, amt in enumerate(avail)]
    opts.append(("Q", "Back"))
    ans = read_menu("How much do you bet?", opts)
    if ans == "q":
        print("You back away from the table.")
        if overlay_on: ui.hide_pool()
        if hasattr(ui, "set_context_icon"): ui.set_context_icon(None)
        return

    try:
        idx = int(ans) - 1
        bet = avail[idx]
    except Exception:
        print("You fumble your wallet.")
        if overlay_on: ui.hide_pool()
        if hasattr(ui, "set_context_icon"): ui.set_context_icon(None)
        return

    player["coins"] -= bet
    pot = bet * 2


    # ----- Odds & state -----
    you_odds = 0.50 + (player.get("DEX", 5) - 5) * 0.01 + (player.get("INT", 5) - 5) * 0.005
    you_odds = max(0.25, min(0.80, you_odds))

    # Louke has a small edge over a regular
    opp_odds = 0.53 if opponent == "Louke" else 0.50

    solids = set(range(1, 8))       # 1..7
    stripes = set(range(9, 16))     # 9..15
    remaining_balls = set(range(1, 16))  # for overlay updates
    your_group = None               # "solids" or "stripes"
    opp_group = None

    BEAT = 0.50

    # break
    starter = "you" if rng.random() < 0.5 else "opp"
    print(f"Break: {'you' if starter == 'you' else opponent}.")
    wait(BEAT)

    # ----- lead-change tracker -----
    prev_leader = "tie"

    def _maybe_announce_lead_change():
        nonlocal prev_leader
        ys, os_ = _score_left()
        cur = _leader(ys, os_)
        if cur != prev_leader:
            print("The lead has shifted.")  # lead changed (or tie now)
            prev_leader = cur

    def announce_score():
        your_left = len(solids) if your_group == "solids" else len(stripes) if your_group == "stripes" else 7
        opp_left  = len(solids) if opp_group  == "solids" else len(stripes) if opp_group  == "stripes" else 7
        print(f"Table — Your balls left: {your_left} · {opponent}'s: {opp_left}")
        wait(0.2)

    winner = None

    endgame_turns = 0

    # ----- Game loop -----
    while True:
        # Your inning
        if starter == "you":
            made = rng.random() < you_odds
            if your_group is None:
                if made:
                    # assign your group randomly; remove a ball from that set
                    your_group = "solids" if rng.random() < 0.5 else "stripes"
                    opp_group = "stripes" if your_group == "solids" else "solids"

                    if your_group == "solids" and solids:
                        bid = solids.pop()
                    elif your_group == "stripes" and stripes:
                        bid = stripes.pop()
                    else:
                        bid = None

                    # Visual update after first sink
                    if overlay_on and bid is not None:
                        # remove the specific ball right now
                        ui.pool_sink(bid)
                        if bid in remaining_balls:
                            remaining_balls.remove(bid)
                            # keep overlay's 'alive' set in sync this frame
                            if hasattr(ui, "pool_set_alive"):
                                ui.pool_set_alive(remaining_balls)
                            else:
                                ui.update_pool(remaining_balls)

                    # Original narration (unchanged)
                    _log_key(f"You sink one in and claim {your_group}.")
                    wait(3)
                    _log_key(f"{opponent} claims {opp_group}.")
                    wait(3)

                    if bid is not None and bid in remaining_balls:
                        remaining_balls.remove(bid)
                        if overlay_on: ui.pool_set_alive(remaining_balls)

                else:
                    print("Your break skitters wide. Nothing down.")
                wait(BEAT)
                _maybe_announce_lead_change()
                starter = "opp"
            else:
                if made:
                    bid = None
                    if your_group == "solids" and solids:
                        bid = solids.pop()
                        print("Thunk — a solid disappears.")
                        if overlay_on: ui.pool_sink(bid)
                    elif your_group == "stripes" and stripes:
                        bid = stripes.pop()
                        print("Clean cut — a stripe is gone.")
                        if overlay_on: ui.pool_sink(bid)
                    else:
                        # If your group is cleared, try the 8-ball
                        if rng.random() < (you_odds - 0.10):
                            print("You eye the corner...8-ball drops!")
                            if 8 in remaining_balls:
                                if overlay_on: ui.pool_sink(8)
                                remaining_balls.remove(8)
                                if overlay_on: ui.pool_set_alive(remaining_balls)
                            winner = "you"
                            break
                        else:
                            print("8-ball lips out. Close.")
                    if bid is not None and bid in remaining_balls:
                        remaining_balls.remove(bid)
                        if overlay_on: ui.pool_set_alive(remaining_balls)
                    wait(BEAT)
                    _maybe_announce_lead_change()
                    # you keep shooting after a make
                    continue
                else:
                    print("Your shot rattles and stays out.")
                    wait(BEAT)
                    _maybe_announce_lead_change()
                    starter = "opp"

        # Opponent's inning
        else:
            made = rng.random() < opp_odds
            if opp_group is None:
                if made:
                    opp_group = "solids" if rng.random() < 0.5 else "stripes"
                    your_group = "stripes" if opp_group == "solids" else "solids"
                    if opp_group == "solids" and solids:
                        bid = solids.pop()
                    elif opp_group == "stripes" and stripes:
                        bid = stripes.pop()
                    else:
                        bid = None
                    print(f"{opponent} claims {opp_group}.")
                    ui.pool_sink(bid)
                    if bid is not None and bid in remaining_balls:
                        remaining_balls.remove(bid)
                        if overlay_on: ui.pool_set_alive(remaining_balls)

                else:
                    print(f"{opponent} clanks the rack. Nothing down.")
                wait(BEAT)
                _maybe_announce_lead_change()
                starter = "you"
            else:
                if made:
                    bid = None
                    if opp_group == "solids" and solids:
                        bid = solids.pop()
                        print(f"{opponent} sinks a solid.")
                        ui.pool_sink(bid)
                    elif opp_group == "stripes" and stripes:
                        bid = stripes.pop()
                        print(f"{opponent} drops a stripe.")
                        ui.pool_sink(bid)
                    else:
                        if rng.random() < (opp_odds - 0.10):
                            print(f"{opponent} drops the 8-ball in cleanly!")
                            if 8 in remaining_balls and overlay_on:
                                ui.pool_sink(8)
                                remaining_balls.remove(8)
                                ui.pool_set_alive(remaining_balls)
                            winner = "opp"
                            break
                        else:
                            print(f"{opponent} rattles the 8 out.")
                    if bid is not None and bid in remaining_balls:
                        remaining_balls.remove(bid)
                        if overlay_on: ui.pool_set_alive(remaining_balls)

                    wait(BEAT)
                    _maybe_announce_lead_change()
                    # opponent keeps table after a make
                    continue
                else:
                    print(f"{opponent} leaves it on the jaws.")
                    wait(BEAT)
                    _maybe_announce_lead_change()
                    starter = "you"

        announce_score()

        if not solids and not stripes and 8 in remaining_balls:
            endgame_turns += 1
            # when shooting the 8, give a small assist (cap at +0.15)
            # for you:
            you_8_odds = min(you_odds + min(0.15, endgame_turns * 0.02), 0.95)
            # for opp:
            opp_8_odds = min((0.53 if opponent == "Louke" else 0.50) + min(0.15, endgame_turns * 0.02), 0.95)
            # then use you_8_odds / opp_8_odds in the 8-ball attempts instead of (you_odds - 0.10) etc.

        # safety: only trigger if literally no balls remain (including the 8-ball)
        if not solids and not stripes and 8 not in remaining_balls:
            print(
                "*In the haze of the bar, you both realize there are no balls left on the table, the bartender calls it in favor of your opponent*")
            wait(2)
            winner = "opp"
            break

    # ----- Resolve -----
    if winner == "you":
        print("Excellent! You win.")
        play_sfx("pool_end")
        player["coins"] += pot
        print(f"You collect {pot} coins. (Coins now {player['coins']})")
        if not state.get("flags", {}).get("has_magic8"):
            state.setdefault("flags", {})
            state["flags"]["has_magic8"] = True
            state["flags"]["magic8_int_boost"] = True
            add_to_inventory(player, {"name": "Magic 8 Ball", "type": "trinket"}, qty=1)
            print("*You also receive a Magic 8 Ball. You suddenly feel smarter. (+1 INT passive)*")
        ui.pool_set_alive(set())

    else:
        duck_music(0.35)
        play_sfx("pool_end")
        wait(0.8)
        unduck_music()
        print(f"*{opponent} takes the game, and your money*")
        ui.pool_set_alive(set())

    # clear visuals
    if overlay_on:
        ui.hide_pool()
    if hasattr(ui, "set_context_icon"):
        ui.set_context_icon(None)

def print_status(player, enemy, effects):
    cur_user = calc_current_stats(player, effects, for_user=True)
    if hasattr(ui, "set_player_bars"):
        special = player.get("SP", 0)
        special_max = player.get("SP_MAX", 10)
        label = player.get("SP_LABEL", "Special")  # e.g., "Mana", "Furtivity", etc.
        ui.set_player_bars(player["hp"], player.get("hp_max", 30), special, special_max, label)

    cur_enemy = calc_current_stats(
        {"hp": enemy["HP"], "armor": enemy["ARMOR"], "STR": enemy["STR"], "DEX": enemy["DEX"],
         "STAM": enemy["STAM"], "INT": enemy["INT"], "WIS": enemy["WIS"], "CHR": enemy["CHR"], "lvl": enemy["lvl"]},
        effects, for_user=False
    )
    print("\n--- Status ---")
    print(f"You  | HP {cur_user['hp']}  Armor {cur_user['armor']}  (Lvl {cur_user['lvl']})")
    print(f"Foe  | HP {cur_enemy['hp']}  Armor {cur_enemy['armor']}  ({enemy['name']})")
    if effects:
        print("Effects:")
        for eff in effects:
            print("  - " + _fmt_effect(eff, eff.get("to_user", False)))
    print(render_allies_line(state))

def _ensure_follower_hp(ally):
    if ally is not None:
        normalize_health(ally)

def _alive_followers():
    """Return followers that are conscious and >0 HP; normalize missing keys."""
    out = []
    for a in state.get("followers", []) or []:
        if not a:
            continue
        # defaults / normalization
        a.setdefault("ko", False)
        a.setdefault("armor", 0)
        # ensure max_hp & hp exist
        max_hp = a.get("max_hp")
        if max_hp is None:
            base = a.get("base_hp") or max(8, 10 + a.get("lvl", 1) * 3)
            max_hp = max(base, a.get("hp", 0) or base)
            a["max_hp"] = max_hp
        a.setdefault("hp", max(1, min(a.get("hp", max_hp), max_hp)))

        if not a["ko"] and a["hp"] > 0:
            out.append(a)
    return out

def _choose_follower_target(state):
    foll = [f for f in state.get("followers", [])]
    if not foll:
        return None
    opts = [(str(i+1), f.get("name","???")) for i,f in enumerate(foll)]
    opts.append(("Q","Back"))
    ans = read_menu("Give to which follower?", opts)
    if ans == "q":
        return None
    try:
        return foll[int(ans)-1]
    except Exception:
        return None

# --- Replace _pick_enemy_target so player is targeted more often and followers share the rest ---
def _pick_enemy_target(player):
    """
    50% player, 50% split evenly among alive followers.
    """
    alives = _alive_followers()
    player_weight = 0.50
    follower_total = 0.50 if alives else 0.0
    weights = [("player", player, player_weight)]
    if alives:
        split = follower_total / float(len(alives))
        for a in alives:
            weights.append(("ally", a, split))

    r = rng.random() * sum(w for _, _, w in weights)
    upto = 0.0
    for kind, unit, w in weights:
        upto += w
        if r <= upto:
            return kind, unit
    return "player", player

# --- Replace enemy_take_action (same logic, just kept here for completeness if you want) ---
def enemy_take_action(enemy, effects, player_view):
    abilities = enemy["abilities"]
    weights = enemy["ai_weights"]
    total = sum(weights)
    r = rng.random() * total
    upto = 0.0
    for ab, w in zip(abilities, weights):
        upto += w
        if r <= upto:
            return ab
    return abilities[0]


def _revive_fainted_followers(state, hp=10):
    for a in state.get("followers", []):
        _ensure_follower_hp(a)
        if a.get("ko") or a.get("hp", 0) <= 0:
            a["hp"] = min(a["max_hp"], max(1, hp))
            a["ko"] = False

# --- Main combat system --- #
def run_combat(player, class_key, effects, enemy_name=None, intro=None):
    import os  # needed for exists checks below

    # ensure ambient fades before combat starts to avoid music overlap
    _end_music(300)
    _play_combat_loop()

    # --- safety for old saves / any entry point ---
    _ensure_party_health(state, player)

    def _suppress():
        state.setdefault("flags", {})
        state["flags"]["suppress_encounters"] = True

    # --- small local shorthands ---
    BEAT = 0.28
    HALF = 0.18
    ui_obj = globals().get("ui", None)

    # Ensure there's a top box (some locations may lack art files)
    try:
        if hasattr(ui_obj, "location_art_rect") and not ui_obj.location_art_rect:
            if hasattr(ui_obj, "set_location_art"):
                ui_obj.set_location_art(asset("img", "locations", f"{state.get('location', '')}.png"))
    except Exception:
        pass

    # UI helper wrappers (no-ops if methods don't exist)
    def _hud_on():
        if ui_obj and hasattr(ui_obj, "set_combat_mode"):
            try:
                ui_obj.set_combat_mode(True)
            except Exception:
                pass

    def _hud_off():
        if ui_obj and hasattr(ui_obj, "set_combat_mode"):
            try:
                ui_obj.set_combat_mode(False)
            except Exception:
                pass

    def _hud_set_sprites(enemy_base_path, party_base_paths):
        if ui_obj and hasattr(ui_obj, "set_combat_sprites"):
            try:
                ui_obj.set_combat_sprites(enemy_base_path, party_base_paths)
            except Exception:
                pass

    def _hud_status(lines):
        if ui_obj and hasattr(ui_obj, "update_combat_status"):
            try:
                ui_obj.update_combat_status(*lines)
            except Exception:
                pass

    def _sparkle(kind, target):
        if ui_obj and hasattr(ui_obj, "trigger_hit_fx"):
            try:
                ui_obj.trigger_hit_fx(kind, target)
            except Exception:
                pass

    party_tactics = PartyTactics()
    resources = CombatResources()
    tactics = ClassTactics(player.get("class", ""))
    state["special"] = resources.snapshot()
    try:
        tpl = get_enemy_template_by_name(enemy_name)
        enemy = make_enemy(tpl)

        # --- Canonical, single-time HUD init (order matters) ---
        # 1) Clear exploration portrait so combat art never conflicts on first frame
        if ui_obj and hasattr(ui_obj, "set_left_portrait"):
            try:
                ui_obj.set_left_portrait(None)
            except Exception:
                pass

        # 2) Build enemy + party image paths (NO extension; loader tries png/jpg/jpeg)
        # Enemy: resolve base art from display name (e.g., 'Tiny Parking Meter' -> 'Parking Meter')
        enemy_img_base = resolve_enemy_sprite_path(enemy, asset)

        party_imgs = []

        # Player class portrait (fallback to generic if class image missing)
        player_class_base = asset("img", "classes", f"{class_key}")
        pc_try = (player_class_base + ".png", player_class_base + ".jpg", player_class_base + ".jpeg")
        if any(os.path.exists(p) for p in pc_try):
            party_imgs.append(player_class_base)
        else:
            party_imgs.append(asset("img", "ui", "generic_follower"))

        # Followers (prefer specific; let the UI loader try extensions and log attempts)
        for foll in (state.get("followers") or [])[:2]:
            stem = (foll.get("sprite") or foll.get("name") or foll.get("Name") or foll.get("id") or "").strip()
            stem = os.path.splitext(stem)[0]

            if stem:
                party_imgs.append(asset("img", "followers", stem))  # NO extension; loader will try .png/.jpg/.jpeg
            else:
                party_imgs.append(asset("img", "ui", "generic_follower"))  # base; loader will try extensions

        # 3) Enable combat and set sprites exactly once, before the first render
        _hud_on()
        if hasattr(ui_obj, "bind_hud_combat"):
            ui_obj.bind_hud_combat(state, enemy, effects)
        _hud_set_sprites(enemy_img_base, party_imgs)

        # ---- Force bars + status once immediately (before the first menu render) ----
        try:
            # HP
            hp = player.get("hp", 0)
            hp_max = player.get("max_hp", player.get("hp_max", 30))

            # Special meter
            cls = (player.get("class") or "").lower()
            sp_name = resource_name(cls)
            sp = state.setdefault("special", {}).get("value", 0)
            sp_max = state["special"].setdefault("max", 10)

            ui_obj.set_player_bars(hp, hp_max, sp, sp_max, sp_name)
        except Exception:
            pass

        try:
            # also force the “You/Foe” text stack once
            print_combat_status(player, enemy, effects)
        except Exception:
            pass

        print("\n" + (intro or (f"A wild {enemy['name']} appears!" if enemy_name is None else f"You engage {enemy['name']}!")))
        wait(BEAT)

        boss = BossTactics(enemy["name"], state.get("flags", {}) if state.get("location") == "IMP" else {})
        brain = EnemyBrain(personality(enemy["name"]))
        print(f"Enemy style: {brain.style.title()}")
        turn = 1
        intent = None
        opening = False
        while player["hp"] > 0 and enemy["HP"] > 0:
            # Ensure follower HP fields exist
            for ally in state.get("followers", []):
                _ensure_follower_hp(ally)

            # Live HUD (every turn top)
            print_combat_status(player, enemy, effects)  # drives HUD instead of center feed

            # Live HUD lines (keep your printed status too)
            try:
                cur_user = calc_current_stats(player, effects, for_user=True)
                cur_enemy_view = calc_current_stats(
                    {
                        "hp": enemy["HP"], "armor": enemy["ARMOR"],
                        "STR": enemy["STR"], "DEX": enemy["DEX"],
                        "STAM": enemy["STAM"], "INT": enemy["INT"],
                        "WIS": enemy["WIS"], "CHR": enemy["CHR"],
                        "lvl": enemy.get("lvl", 1),
                    },
                    effects, for_user=False
                )

                lines = [
                    f"You  | HP {player['hp']}  Armor {cur_user['armor']}",
                    f"Foe  | HP {enemy['HP']}  Armor {cur_enemy_view['armor']}",
                ]

                # Include up to two followers
                for ally in (state.get("followers") or [])[:2]:
                    _ensure_follower_hp(ally)
                    aname = ally.get("name", "Ally")
                    ahp = ally.get("hp", 0)
                    lines.append(f"{aname} | HP {ahp}")

                _hud_status(lines)

                if ui_obj and hasattr(ui_obj, "set_player_bars"):
                    hp = player.get("hp", 0)
                    hp_max = player.get("max_hp", 30)
                    # pick a class-based special meter name
                    cls = (player.get("class") or "").lower()
                    sp_name = resource_name(cls)
                    sp = state.setdefault("special", {}).get("value", 0)
                    sp_max = state["special"].setdefault("max", 10)
                    ui_obj.set_player_bars(hp, hp_max, sp, sp_max, sp_name)

            except Exception:
                pass

            guarded = False
            if intent is None:
                # Commit to a situational action before the player decides.
                enemy_view = calc_current_stats(
                    {"hp": enemy["HP"], "armor": enemy["ARMOR"],
                     **{k: enemy[k] for k in ("STR", "DEX", "STAM", "INT", "WIS", "CHR")},
                     "lvl": enemy.get("lvl", 1)}, effects, for_user=False)
                intent = brain.select(enemy, effects, player, enemy_view, turn, rng)
                intent, boss_notes = boss.prepare(intent, enemy, turn)
                for note in boss_notes:
                    print(note)
                print(f"Enemy intent: {intent.label}" + (f" | Opening: +{4 if tactics.name == 'knight' else 2} damage on your next attack." if opening else ""))

            ensure_spectral_sword_weapon(player, state)

            # Keep original numeric keys stable even when an ability is unavailable.
            action_opts = []
            terms = {}
            locked = []
            for i, w in enumerate(player["weapons"]):
                key = str(i + 1)
                cost, cooldown = weapon_terms(w)
                ability = "weapon:" + w["name"]
                if resources.available(ability, cost, turn):
                    extra = tactics.bonus(w["name"], turn, opening)
                    combo = COMBOS.get(tactics.name)
                    note = f", +{extra} bonus damage" if extra and w["kind"] == "attack" else ""
                    if combo and w["name"] == combo[0]:
                        note += f", sets up {combo[1]}"
                    if tactics.refund(w["name"]):
                        note += ", refunds 1 SP"
                    action_opts.append((key, f"{w['name']} [{cost} SP{note}]"))
                    terms[key] = (ability, cost, cooldown)
                else:
                    locked.append(f"{w['name']} ({resources.label(ability, cost, turn)})")
            action_opts += [("A", "Bash (STR) [+2 SP]"), ("Z", "Surge (STAM) [+2 SP]"),
                            ("P", f"Appeal (CHR) [+{tactics.gain('p')} SP]")]
            if resources.available("focus", 4, turn):
                action_opts.append(("K", "Focused Strike [4 SP, +2 damage]"))
                terms["k"] = ("focus", 4, 1)
            else:
                locked.append(f"Focused Strike ({resources.label('focus', 4, turn)})")
            action_opts += [("D", f"Defend (65% less damage; +{tactics.gain('d')} SP)"), ("I", "Use item"), ("S", "Save"), ("Q", "Flee")]
            if locked:
                print("Unavailable: " + "; ".join(locked))
            ans = read_menu(f"Choose your action: {intent.label} | {resource_name(player.get('class'))} {resources.value}/{resources.maximum}" + (f" | Opening +{4 if tactics.name == 'knight' else 2}" if opening else "") + (" | " + tactics.hint(turn) if tactics.hint(turn) else ""), action_opts)
            if ans not in {key.lower() for key, _ in action_opts}:
                continue

            skip_attack = False
            weapon = None

            # --- Player action routing ---
            if ans == "q":
                base = 0.80
                mod = 0.0
                if "Boss" in enemy["name"]:
                    mod -= 0.20
                if "Tiny" in enemy["name"]:
                    mod += 0.10
                mod -= max(0, enemy.get("lvl", 1) - player.get("lvl", 1)) * 0.03
                chance = max(0.30, min(0.95, base + mod))
                if rng.random() < chance:
                    print("You disengage from combat.")
                    _suppress()
                    return False
                else:
                    print("You try to flee, but get caught in the fight.")

            if ans == "s":
                save_game(player, class_key, state["location"], effects)
                continue

            turn_opening, opening = opening, False
            if ans in terms:
                resources.spend(*terms[ans], turn)
            else:
                resources.gain(tactics.gain(ans))
            ability_name = player["weapons"][int(ans)-1]["name"] if ans.isdigit() else ans
            class_bonus = tactics.bonus(ability_name, turn, turn_opening)
            tactics.commit(ability_name, turn)
            resources.gain(tactics.refund(ability_name))
            state["special"] = resources.snapshot()
            if tactics.hint(turn + 1):
                print(tactics.hint(turn + 1) + " next turn.")

            if ans == "d":
                print("You brace yourself. (−65% incoming damage this turn)")
                guarded = True
                skip_attack = True

            elif ans == "i":
                used = inventory_menu(player, enemy=enemy, effects=effects)  # allow combat items
                if used:
                    _ = roll_pack()
                    skip_attack = True
                else:
                    print("Your indecision costs you the turn.")

            elif ans in ("a", "z", "p", "k"):
                # universal attacks share a single implementation
                rolls = roll_pack()
                cur_enemy_view = calc_current_stats(
                    {"hp": enemy["HP"], "armor": enemy["ARMOR"], "STR": enemy["STR"], "DEX": enemy["DEX"],
                     "STAM": enemy["STAM"], "INT": enemy["INT"], "WIS": enemy["WIS"], "CHR": enemy["CHR"],
                     "lvl": enemy.get("lvl", 1)},
                    effects, for_user=False
                )
                cur_user = calc_current_stats(player, effects, for_user=True)
                if ans == "a":
                    stat, roll_key, name = "STR", "str", "Bash"
                elif ans == "z":
                    stat, roll_key, name = "STAM", "stam", "Surge"
                elif ans == "p":
                    stat, roll_key, name = "CHR", "chr", "Appeal"
                else:
                    best = max([("INT", "int"), ("DEX", "dex"), ("STR", "str")], key=lambda pr: cur_user[pr[0]])
                    stat, roll_key, name = best[0], best[1], "Focused Strike"

                raw = compute_damage(cur_user.get(stat, 1), player.get("lvl", 1), rolls[roll_key],
                                     rolls["usr_attack_roll"])
                raw = difficulty_damage(raw, get_options().get("difficulty", "normal"))
                dealt = max(1, min(int((raw * 1.05)) - cur_enemy_view["armor"], 8 + player.get("lvl", 1) * 2))

                attack_type = "magic" if name == "Focused Strike" else "physical"

                resists = enemy.get("resists", []) or []
                weak = enemy.get("weak", []) or []

                if attack_type in resists:
                    dealt = max(1, int(dealt * 0.5))
                elif attack_type in weak:
                    dealt = max(1, int(dealt * 1.5))

                dealt = opening_damage(dealt, turn_opening) + (2 if ans == "k" else 0) + class_bonus
                dealt = boss.direct_damage(dealt)
                enemy["HP"] -= dealt

                # center feed (keep your narration)
                #print(f"You use {name} and deal {dealt} damage.")
                play_sfx_any(["hit_1", "hit_2", "hit_3"])

                # FX + the small fading label
                if ui_obj and hasattr(ui_obj, "trigger_hit_fx"):
                    ui_obj.trigger_hit_fx("magic" if name == "Focused Strike" else "physical",
                                          "enemy", size=7, shape="circle", count=16, ttl=16)
                _sparkle("magic" if name == "Focused Strike" else "physical", "enemy")

                # NOTE LABEL: place it on the ally/bottom pane
                try:
                    _note_attack(ui_obj, name, -dealt, target_side="ally")
                except Exception:
                    pass

                skip_attack = True

                wait(BEAT)

            else:
                try:
                    weapon = player["weapons"][int(ans) - 1]
                except Exception:
                    print("You totally bungle the moment.")

            rolls = roll_pack()
            rolls["usr_defense_roll"] += player["armor"]

            cur_user = calc_current_stats(player, effects, for_user=True)
            cur_enemy_view = calc_current_stats(
                {"hp": enemy["HP"], "armor": enemy["ARMOR"], "STR": enemy["STR"], "DEX": enemy["DEX"],
                 "STAM": enemy["STAM"], "INT": enemy["INT"], "WIS": enemy["WIS"], "CHR": enemy["CHR"], "lvl": enemy.get("lvl", 1)},
                effects, for_user=False
            )

            # --- Player weapon turn ---
            if weapon and not skip_attack:
                if weapon["kind"] == "attack":
                    dmg = weapon_damage(cur_user, weapon, rolls, owner=player)
                    diff = get_options().get("difficulty", "normal")
                    dmg = difficulty_damage(dmg, diff)
                    mitigated = max(0, dmg - cur_enemy_view["armor"])
                    mitigated = int(mitigated * 1.05) + 1
                    cap = 8 + player.get("lvl", 1) * 2
                    dealt = max(1, min(mitigated, cap))

                    attack_type = weapon_damage_type(weapon)

                    resists = enemy.get("resists", []) or []
                    weak = enemy.get("weak", []) or []

                    if attack_type in resists:
                        dealt = max(1, int(dealt * 0.5))
                    elif attack_type in weak:
                        dealt = max(1, int(dealt * 1.5))

                    dealt = opening_damage(dealt, turn_opening) + class_bonus
                    dealt = boss.direct_damage(dealt)
                    enemy["HP"] -= dealt

                    #print(f"You use {weapon['name']} and deal {dealt} damage.")
                    play_sfx_any(["hit_1", "hit_2", "hit_3"])
                    if ui_obj and hasattr(ui_obj, "trigger_hit_fx"):
                        ui_obj.trigger_hit_fx("physical", "enemy", size=6, shape="square", count=10, ttl=12)
                    _sparkle("physical", "enemy")

                    # status effect from weapon
                    if "effect" in weapon:
                        apply_combat_effect(effects, weapon["name"], weapon["effect"])
                        #print(f"{enemy['name']} reels from {weapon['name']}.")

                    # NOTE LABEL: put weapon hits in the ally/bottom pane too
                    try:
                        _note_attack(ui_obj, weapon["name"], -dealt, target_side="ally")
                    except Exception:
                        pass

                elif weapon["kind"] == "support":
                    if "heal" in weapon:
                        healed = heal(player, weapon["heal"])
                        print(f"You use {weapon['name']} and heal {healed} HP.")
                        if ui_obj and hasattr(ui_obj, "trigger_hit_fx"):
                            ui_obj.trigger_hit_fx("magic", "ally", size=8, count=10, ttl=14)
                        _sparkle("magic", "ally")
                        # Show a (+HP) note on the ally/bottom pane
                        try:
                            _note_attack(ui_obj, weapon["name"], +healed, target_side="ally")
                        except Exception:
                            pass
                    elif "effect" in weapon:
                        apply_combat_effect(effects, weapon["name"], weapon["effect"])
                        print(f"You feel {weapon['name']} take hold.")
                        if ui_obj and hasattr(ui_obj, "trigger_hit_fx"):
                            ui_obj.trigger_hit_fx("magic", "ally", size=5, shape="circle", count=8, ttl=12)
                        _sparkle("magic", "ally")
                wait(BEAT)

            support_damage = boss.drone_damage(enemy, turn)
            if support_damage:
                enemy["HP"] -= support_damage
                print(f"Birdie provides drone support: {support_damage} damage!")

            # --- Allies act ---
            party_tactics.guarding.clear()
            for ally in _alive_followers():
                decision = party_tactics.choose(ally, player, enemy["HP"], intent.heavy)
                if decision == "skip":
                    continue
                if decision == "aid":
                    restored = heal(player, 3)
                    print(f"{ally.get('name', 'Ally')} offers aid: +{restored} HP.")
                    continue
                if decision == "guard":
                    print(f"{ally.get('name', 'Ally')} braces for the heavy attack.")
                    continue
                stat_pick = max(
                    (ally.get("DEX", 0), "DEX"),
                    (ally.get("STR", 0), "STR"),
                    (ally.get("INT", 0), "INT")
                )[1]
                arolls = roll_pack()
                cur_enemy_view = calc_current_stats(
                    {"hp": enemy["HP"], "armor": enemy["ARMOR"], "STR": enemy["STR"], "DEX": enemy["DEX"],
                     "STAM": enemy["STAM"], "INT": enemy["INT"], "WIS": enemy["WIS"], "CHR": enemy.get("CHR", 5),
                     "lvl": enemy.get("lvl", 1)},
                    effects, for_user=False
                )

                raw = compute_damage(
                    ally.get(stat_pick, 3),
                    ally.get("lvl", 1),
                    arolls[stat_pick.lower()],
                    arolls["usr_attack_roll"]
                )

                raw = max(0, int(raw * 0.85))

                armor = cur_enemy_view["armor"]
                # armor soft-cap: only half applies to normal hits
                dealt = max(0, raw - max(0, armor // 2))

                # Always show the ally's attempt so it never looks like a skipped turn
                try:
                    _note_attack(ui_obj, ally.get("name", "Ally"), (-dealt if dealt > 0 else 0), target_side="ally")
                except Exception:
                    pass

                if dealt > 0:
                    enemy["HP"] -= dealt
                    play_sfx_any(["hit_1", "hit_2", "hit_3"])
                    if ui_obj and hasattr(ui_obj, "trigger_hit_fx"):
                        ui_obj.trigger_hit_fx(kind="physical", target="enemy", size=7, shape="circle", count=18, ttl=16)
                    _sparkle("physical", "enemy")
                else:
                    # optional light feedback on 0-damage
                    play_sfx_any(["hit_3"])
                    if ui_obj and hasattr(ui_obj, "trigger_hit_fx"):
                        ui_obj.trigger_hit_fx(kind="physical", target="enemy", size=4, shape="square", count=8, ttl=10)

                wait(HALF)
                if enemy["HP"] <= 0:
                    break

            # --- Win check after allies ---
            if enemy["HP"] <= 0:
                print(f"The {enemy['name']} perishes.")
                gain_xp = 9 + rng.randrange(0, 5)         # slightly lower
                gain_coins = 4 + rng.randrange(0, 5)
                player["xp"] += gain_xp
                player["coins"] += gain_coins
                maybe_award_weapon(player, 0.15)      # 15% drop chance for rand wep
                print(f"You gain {gain_xp} XP and {gain_coins} coins.")
                maybe_drop_crafting_junk(player)
                play_sfx("fight_end")
                ui.clear_player_bars()
                while player["xp"] >= XP_THRESHOLD:
                    player["xp"] -= XP_THRESHOLD
                    level_up(player, class_key)
                _suppress()
                return True

            # --- Enemy turn: target ONE unit fairly ---
            cur_enemy_view = calc_current_stats(
                {"hp": enemy["HP"], "armor": enemy["ARMOR"], "STR": enemy["STR"], "DEX": enemy["DEX"],
                 "STAM": enemy["STAM"], "INT": enemy["INT"], "WIS": enemy["WIS"], "CHR": enemy["CHR"], "lvl": enemy.get("lvl", 1)},
                effects, for_user=False
            )
            e_choice = intent.action
            boss.resolved(e_choice)
            heavy = intent.heavy
            intent = None
            if not e_choice:
                print(f"The {enemy['name']} hesitates...")
                wait(BEAT)
                tick_effects(effects)
                guarded = False
                turn += 1
                continue

            e_rolls = roll_pack()

            kind = (e_choice.get("kind") or "attack").lower()

            if kind == "attack":
                stat = e_choice["stat"]
                roll_key = e_choice["roll"]

                tgt_kind, tgt_unit = _pick_enemy_target(player)

                # compute raw enemy damage vs armor, guarantee at least chip damage on hits
                raw = compute_damage(cur_enemy_view[stat], enemy["lvl"], e_rolls[roll_key], e_rolls["usr_attack_roll"])

                if tgt_kind == "player":
                    cur_def = calc_current_stats(player, effects, for_user=True)
                    armor_vs = tactics.armor(cur_def["armor"], player["armor"])
                else:
                    _ensure_follower_hp(tgt_unit)
                    armor_vs = tgt_unit.get("armor", 0)

                dmg = incoming_damage(raw, armor_vs, player.get("lvl", 1),
                                      heavy=heavy, guarded=tgt_kind == "player" and guarded)
                if tgt_kind == "player":
                    protected = tactics.protection(ability_name, dmg)
                    if protected < dmg:
                        print(f"{ability_name} prevents {dmg - protected} damage!")
                    dmg = protected
                if tgt_kind == "ally":
                    dmg = party_tactics.mitigate(tgt_unit, dmg)
                reflected = False

                # --- Ornate Looking Glass reflect (enemy turn) ---
                try:
                    charges = int(state.get("flags", {}).get("looking_glass_charges", 0))
                except Exception:
                    charges = 0

                if charges > 0 and dmg > 0:
                    # bounce the attack back at the enemy, consume 1 charge, and skip hurting the target
                    state["flags"]["looking_glass_charges"] = charges - 1
                    enemy["HP"] = max(0, enemy.get("HP", 0) - dmg)
                    print(f"*Your Ornate Looking Glass hums with power ({charges} reflect charges)*")

                    # UI note + FX on the ENEMY pane
                    try:
                        _note_attack(ui_obj, "Looking Glass Reflect", -dmg, target_side="enemy")
                    except Exception:
                        pass
                    if ui_obj and hasattr(ui_obj, "trigger_hit_fx"):
                        ui_obj.trigger_hit_fx("magic", "enemy", size=8, shape="circle", count=16, ttl=16)

                    print(f"*The Ornate Looking Glass reflects {dmg} damage back at the foe! "
                          f"({state['flags']['looking_glass_charges']} charges left)*")

                    dmg = 0
                    reflected = True  # prevent the “does no real harm” message below

                if tgt_kind == "player" and guarded and heavy and not reflected:
                    opening = True
                    print(f"You weather the heavy attack! Opening: +{4 if tactics.name == 'knight' else 2} damage on your next turn.")

                if dmg > 0:
                    if tgt_kind == "player":
                        drain = boss.drain(True, guarded)
                        if drain:
                            resources.gain(-min(drain, resources.value))
                            state["special"] = resources.snapshot()
                            print(f"Meter Maestro drains up to {drain} SP!")
                        player["hp"] = max(0, player["hp"] - dmg)
                        _note_attack(ui_obj, e_choice["name"], -dmg, target_side="ally")
                        play_sfx_any(["hurt_1", "hurt_2", "hurt_3"])
                        if ui_obj and hasattr(ui_obj, "trigger_hit_fx"):
                            ui_obj.trigger_hit_fx("physical", "ally", size=6, shape="square", count=8, ttl=12)

                        if player["hp"] <= 0:
                            player["hp"] = 0
                            player["ko"] = True
                    else:
                        tgt_unit["hp"] = max(0, tgt_unit["hp"] - dmg)
                        _note_attack(ui_obj, e_choice["name"], -dmg, target_side="ally")
                        play_sfx_any(["hurt_1", "hurt_2", "hurt_3"])
                        if ui_obj and hasattr(ui_obj, "trigger_hit_fx"):
                            ui_obj.trigger_hit_fx("physical", "ally", size=6, shape="square", count=8, ttl=12)

                        if tgt_unit["hp"] <= 0:
                            tgt_unit["hp"] = 0
                            tgt_unit["ko"] = True

                elif not reflected:
                    print(f"The {enemy['name']}'s {e_choice['name']} does no real harm.")

                if "effect" in e_choice and tgt_kind == "player":
                    apply_combat_effect(effects, e_choice["name"], e_choice["effect"], enemy_cast=True)

            elif kind == "heal":
                amt = int(e_choice.get("amount", 0))
                if amt <= 0:
                    # percentage support (e.g., {"percent_max_hp": 0.25})
                    pct = float(e_choice.get("percent_max_hp", 0.0))
                    amt = int(max(1, enemy.get("MAX_HP", enemy.get("HP", 1)) * pct))

                before = enemy["HP"]
                enemy["HP"] = min(enemy.get("MAX_HP", before + amt), enemy["HP"] + amt)
                healed = enemy["HP"] - before
                if healed > 0:
                    _note_attack(ui_obj, e_choice.get("name", "Heal"), +healed, target_side="enemy")
                    play_sfx_any(["heal_1", "heal_2"])
                else:
                    print(f"The {enemy['name']} tries to recover but gains nothing.")

                wait(BEAT)

            else:
                # support / debuff
                if "effect" in e_choice:
                    apply_combat_effect(effects, e_choice["name"], e_choice["effect"], enemy_cast=True)
                    #print(f"The {enemy['name']} uses {e_choice['name']} and you feel off-kilter.")
                wait(BEAT)

            wait(BEAT)

            # --- Death / respawn handling ---
            if player["hp"] <= 0:
                state.setdefault("flags", {})
                if player["lvl"] < 3 and not state["flags"].get("used_grace"):
                    state["flags"]["used_grace"] = True
                    state["flags"]["suppress_encounters"] = True
                    player["hp"] = 1
                    player["coins"] = max(0, player["coins"] - 3)
                    print("You pass out, then awaken at the Metro Center Plaza fountain with 1 HP.")
                    state["location"] = "MCP"
                    if ui_obj and hasattr(ui_obj, "set_location_art"):
                        try:
                            ui_obj.set_location_art(asset("img", "locations", f"{state['location']}.png"))
                        except Exception:
                            pass
                    _play_ambient_for_location(state["location"])
                    return False
                else:
                    print("You fall. Darkness closes in.")
                    if _death_prompt_load():
                        load_game()
                        return False
                    _suppress()
                    return False

            # end-of-round maintenance
            tick_effects(effects)
            guarded = False
            turn += 1

        # Loop ended: set suppression so we don't chain-encounter immediately
        state.setdefault("flags", {})
        state["flags"]["suppress_encounters"] = True
        return player["hp"] > 0 and enemy["HP"] <= 0

    finally:
        # Enemy-targeted modifiers cannot carry over to the next opponent.
        effects[:] = [e for e in effects if e.get("to_user")]
        state.pop("special", None)
        _hud_off()
        _restore_class_badge()
        _revive_fainted_followers(state, hp=10)
        _end_music(500)
        _play_ambient_for_location(state.get("location", ""))

# ---------- Travel and encounters ----------
def neighbors_of(loc_code):
    nbs = WORLD[loc_code]["neighbors"]
    # Lock the Impound Lot unless the player has joined the Resistance
    if not state.get("flags", {}).get("resistance_joined"):
        return [nb for nb in nbs if nb != "IMP"]
    return nbs

def _ambush_mod_for_alignment(state, loc_code):
    """Return a small +/- chance modifier based on faction alignment and region."""
    pf = "RES" if state["flags"].get("resistance_joined") else (
        "PMA" if state["flags"].get("pma_joined") else "IDL"
    )
    # Example: Resistance-friendly vs PMA-heavy areas
    res_lean = {"COR", "MCP", "LCH"}  # safe for Resistance
    pma_lean = {"IMP", "DBB"}  # hostile to Resistance
    if loc_code in res_lean and pf == "RES":
        return -0.06
    if loc_code in pma_lean and pf == "RES":
        return +0.06
    if loc_code in res_lean and pf == "PMA":
        return +0.06
    if loc_code in pma_lean and pf == "PMA":
        return -0.06
    return 0.0

def _impound_requirements_met(player, state):
    return not campaign_progress.entry_reasons(player, state, ENCOUNTER_GAUNTLETS)


def _impound_missing_reasons(player, state):
    return campaign_progress.entry_reasons(player, state, ENCOUNTER_GAUNTLETS)

def _all_liberated(state):
    return campaign_progress.all_liberated(state, ENCOUNTER_GAUNTLETS)

def travel(loc_code, selected=None):
    nbs = neighbors_of(loc_code)
    opts = [(str(i + 1), f"{WORLD[nb]['name']} ({nb})") for i, nb in enumerate(nbs)]
    opts.append(("Q", "Cancel"))

    if hasattr(ui, "map_choices"):
        ui.map_choices = {nb: str(i+1) for i, nb in enumerate(nbs)}
    try:
        ans = str(nbs.index(selected)+1) if selected in nbs else ("q" if selected is not None else read_menu("You can travel to: (or click a map marker)", opts))
    finally:
        if hasattr(ui, "map_choices"):
            ui.map_choices = {}
    if not ans or ans.lower() == "q":
        # Cancel means: stay put and do *nothing* (no roam text, no ambush)
        return loc_code

    try:
        idx = int(ans) - 1
        if not 0 <= idx < len(nbs):
            raise ValueError("Invalid destination")
        dest = nbs[idx]
    except Exception:
        say("You wander in a circle, nice job.")
        return loc_code

    # ---- The Impound Lot requirements check ----
    if dest == "IMP" and not _impound_requirements_met(player, state):
        reasons = _impound_missing_reasons(player, state)
        print("\nThe gates are securely locked.")
        if reasons:
            print("You still need:")
            for r in reasons:
                print(f" - {r}")
        else:
            # belt-and-suspenders, but if this ever happens you’ll see it
            print("Something feels off… (requirements look met but gate won’t open.)")
        return loc_code

    # If we just grace-revived, suppress the next travel encounter entirely
    if state.get("flags", {}).pop("suppress_encounters", False):
        print("\nYou steady yourself and keep moving.")
        return dest

    # Adjusted ambush chance for the destination
    base = 0.18
    mod = _ambush_mod_for_alignment(state, dest)  # e.g., ±0.06

    # Sparrow's Feather: travel feels safer (−0.06 ambush chance)
    feather_mod = -0.06 if _has_item(player, "Sparrow's Feather") else 0.0

    chance = max(0.0, min(0.8, base + mod + feather_mod))

    if rng.random() < chance:
        print("\nOn the way, something emerges from the dark.")
        run_combat(player, class_key, state["effects"])

        # NEW: if Grace-of-MCP fired, we got teleported and encounters are suppressed.
        flags = state.get("flags", {})
        if flags.get("suppress_encounters") and state.get("location") == "MCP":
            return state["location"]

        # Normal death case (no grace left)
        if player["hp"] <= 0:
            return state["location"]  # died/teleported; don't advance
    else:
        # quiet travel flavor
        roam_txt = rng.randrange(0, 5)
        if roam_txt == 0:
            print("\nYour journey is eerily quiet and calm. Nice night.")
        elif roam_txt == 1:
            print("The cracked concrete of the sidewalk keeps you on your toes.")
        elif roam_txt == 2:
            print("Along you go in the city of Silver Spring.")
        elif roam_txt == 3:
            print("The stars shine sweetly upon you.")
        elif roam_txt == 4:
            print("The pitter patter of the passing pedestrians provides for a palatable promenade.")

    return dest

def rest_here(player):
    node = WORLD[state["location"]]
    features = node.get("features", [])

    if "heal" in features:
        before = player["hp"]
        _ensure_player_core(player)
        target = player["max_hp"]

        # collect follower effect counts *before* mutating
        followers = state.get("followers", [])
        to_revive = 0
        to_topoff = 0
        for ally in followers:
            _ensure_follower_hp(ally)
            if ally.get("ko"):
                to_revive += 1
            elif ally.get("hp", 0) < ally.get("max_hp", ally.get("hp", 0)):
                to_topoff += 1

        # heal main player
        if before < target:
            player["hp"] = target
            gained = target - before
            main_line = f"You rest at the healing fountain. +{gained} HP (now {player['hp']})."
        else:
            main_line = "You rest at the healing fountain. You're already feeling strong."

        # apply follower heals
        for ally in followers:
            _ensure_follower_hp(ally)
            ally["hp"] = ally.get("max_hp", ally["hp"])
            ally["ko"] = False

        # compose party line if anyone benefited
        party_line = ""
        if to_revive or to_topoff:
            parts = []
            if to_revive:
                parts.append(f"{to_revive} follower{'s' if to_revive != 1 else ''} revived")
            if to_topoff:
                parts.append(f"{to_topoff} follower{'s' if to_topoff != 1 else ''} healed")
            party_line = " " + ("; ".join(parts)).capitalize() + "."

        print(main_line + party_line)

    else:
        amount = 6
        before = player["hp"]
        heal(player, amount)
        gained = player["hp"] - before
        print(f"You catch a quick nap on a bench. +{gained} HP (now {player['hp']}).")

def free_roam_event(player):
    flags = state.setdefault("flags", {})
    # If something (like a show) asked to skip exactly one encounter roll, do it.
    if flags.pop("skip_next_encounter", False):
        return
    # Skip a single random encounter if we just revived via grace
    if state.get("flags", {}).pop("suppress_encounters", False):
        return
    if rng.random() < 0.32:
        run_combat(player, class_key, state["effects"])

def debug_list_all_npcs():
    print("\n--- NPCs by Location ---")
    for code, node in WORLD.items():
        npcs = node.get("npcs", [])
        if npcs:
            names = ", ".join(n["name"] for n in npcs)
            print(f"{code} ({node['name']}): {names}")

# ---------- Game loop ----------

# --- Replace new_game so we can flag fresh starts and skip the map-grab line after loading ---
def new_game():
    global SKIP_LOAD_PROMPT_ONCE
    if not hasattr(ui, "title_menu"):
        print_title_once()
    # --- LOAD PATH ---
    while True:
        ans = ui.title_menu(asset("img", "intro.png")) if hasattr(ui, "title_menu") else read_menu("Silver Spring RPG", [("N", "New game"), ("L", "Load game"), ("O", "Settings"), ("Q", "Exit")])
        if ans == "q": raise SystemExit
        if ans == "o":
            options_menu()
            continue
        use_load = ans == "l"
        if use_load:
            try:
                state = load_game(full_state=True)
                if not state: continue
                _init_flags(state)
                _init_followers(state)
                _ensure_state_defaults(state)

                try:
                    if hasattr(ui, "set_location_art"):
                        ui.set_location_art(asset("img", "locations", f"{state['location']}.png"))
                        ui.set_left_portrait(None)  # ensure box exists
                    if hasattr(ui, "set_location"):
                        ui.set_location(state["location"])
                    _play_ambient_for_location(state["location"])
                except Exception:
                    pass

                return state
            except Exception as e:
                say(f"Load failed: {e}")
                read_menu("Unable to load save", [("B", "Back")])
                continue
        break

    # --- NEW GAME PATH ---
    say("Please enter the number of your desired class or click an option:")
    class_items = sorted(CLASSES.items(), key=lambda kv: int(kv[0]))
    class_opts = [(k, f"{v['name']} | HP {v['attrs']['hp']} | Armor {v['attrs']['armor']} | " + ", ".join(w["name"] for w in v["weapons"])) for k, v in class_items]
    ck = read_menu("> ", class_opts)
    if not ck or ck not in CLASSES:
        say("Try again, bucko.")
        raise SystemExit(0)

    player_name = read_choice("Enter your character name (make it cool): ").strip() or "Nameless Wanderer"
    p = make_player(ck, player_name)
    say(f"\n{p['desc']}\n")

    state = {
        "player": p,
        "class_key": ck,
        "location": "MCP",
        "effects": [],
        "flags": {},
        "followers": [],
        "_fresh_start": True,
    }
    _init_flags(state)
    _init_followers(state)
    _ensure_state_defaults(state)

    try:
        if hasattr(ui, "set_location_art"):
            ui.set_location_art(asset("img", "locations", f"{state['location']}.png"))
            ui.set_left_portrait(None)
        if hasattr(ui, "set_location"):
            ui.set_location(state["location"])
        _play_ambient_for_location(state["location"])
    except Exception:
        pass

    return state

def add_to_inventory(player, item, qty=1):
    # Merge stacks if same-name & type
    for it in player["inventory"]:
        if it["name"] == item["name"] and it.get("type") == item.get("type"):
            it["qty"] = it.get("qty", 1) + qty
            return
    new_item = item.copy()
    new_item["qty"] = qty
    player["inventory"].append(new_item)

def _has_item(player, name: str) -> bool:
    return any(it.get("name") == name for it in player.get("inventory", []))

def consume_item(player, idx):
    """Use item at index; returns a string describing what happened, or None."""
    try:
        it = player["inventory"][idx]
    except Exception:
        return "You fumble and drop… nothing. Wrong pocket."

    name = it.get("name", "item")
    t = it.get("type")

    # ---------- Verb helpers for heal copy ----------
    HEAL_VERB_OVERRIDES = {
        # explicit per-name tweaks (add anything you like here)
        "Red Potion (HP)": "drink",
        "Potion of Friendship": "share",   # party_heal also uses this
        "Pizza Slice": "devour",
        "Barrel Shavings": "munch on",
    }
    LIQUID_HINTS = ("potion", "elixir", "tonic", "tea", "coffee", "milk", "soup", "broth", "juice", "soda", "cola")
    SOLID_HINTS  = ("slice", "bar", "bread", "pizza", "shavings", "cookie", "sandwich", "berry", "jerky")

    def _heal_verb(item_name, item_dict, is_party=False):
        # 1) explicit item field wins
        if item_dict.get("verb"):
            return item_dict["verb"]
        # 2) override table (by exact name)
        if item_name in HEAL_VERB_OVERRIDES:
            return HEAL_VERB_OVERRIDES[item_name]
        # 3) heuristics on name
        low = item_name.lower()
        if any(w in low for w in LIQUID_HINTS):  return "share" if is_party else "drink"
        if any(w in low for w in SOLID_HINTS):   return "share" if is_party else "eat"
        # 4) generic defaults
        return "share" if is_party else "use"
    # ------------------------------------------------

    # Safe formatter for optional placeholders
    from collections import defaultdict
    def _fmt(line, extra=None):
        vals = {
            "name": name,
            "amt": it.get("amount", 0),
            "flavor": it.get("flavor", ""),
            "who": player.get("name", "You"),
        }
        if extra: vals.update(extra)
        return (line or "You use the {name}.").format_map(defaultdict(str, vals))

    # in consume_item(), in the t == "heal" branch
    if t == "heal":
        before = int(player.get("hp", 0))
        amt = int(it.get("amount", 0))
        heal(player, amt)
        it["qty"] = it.get("qty", 1) - 1
        if it["qty"] <= 0:
            player["inventory"].pop(idx)

        gained = max(0, int(player.get("hp", 0)) - before)

        line = ITEM_USE_LINES.get(name)
        if not line:
            verb = _heal_verb(name, it, is_party=False)
            # show actual healed
            return _fmt("You {verb} the {name}. (+{gained} HP.)", {"verb": verb, "gained": gained})
        else:
            return _fmt(line, {"amt": gained})

    elif t == "party_heal":
        alive = [a for a in state.get("followers", []) if (a and not a.get("ko"))]
        if not alive:
            # Don’t consume the item if no one can benefit
            return "You look around, but find nobody to heal."

        for ally in alive:
            _ensure_follower_hp(ally)
            cur = ally.get("hp", 0)
            cap = ally.get("max_hp", cur)  # hard cap = max_hp
            ally["hp"] = min(cur + it.get("amount", 0), cap)

        it["qty"] = it.get("qty", 1) - 1
        if it["qty"] <= 0:
            player["inventory"].pop(idx)

        line = ITEM_USE_LINES.get(name) or "You share the {name}. (+{amt} HP to all followers.)"
        return _fmt(line)

    elif t == "buff":
        eff = it.get("effect", {})
        add_persistent_effect(state["effects"], name, eff, to_user=True)

        it["qty"] = it.get("qty", 1) - 1
        if it["qty"] <= 0:
            player["inventory"].pop(idx)

        # Flavor priority: item.flavor -> EFFECT_FLAVOR[name] -> EFFECT_FLAVOR[on_success_effect_name] -> generic
        flavor = it.get("flavor") or EFFECT_FLAVOR.get(name) or EFFECT_FLAVOR.get(it.get("on_success_effect_name",""), "You feel...different.")
        line = ITEM_USE_LINES.get(name)
        if line:
            return _fmt(line, {"flavor": flavor})
        return _fmt("You feel {name} take hold.", {"flavor": flavor})

    elif t == "trinket":
        # SPECIAL: Arm the Ornate Looking Glass for one reflect
        if name.lower().strip() == "ornate looking glass":
            flags = state.setdefault("flags", {})
            charges = int(flags.get("looking_glass_charges", 0))
            if charges <= 0:
                return "You polish the glass, but nothing happens. (No charges left.)"
            # arm one reflect
            flags["looking_glass_ready"] = True
            return "You angle the Ornate Looking Glass. (Next incoming hit will be reflected.)"
        # default trinket behavior
        desc = TRINKET_DESCS.get(name) or f"You examine {name} carefully. Feels important."
        return desc

    elif t == "junk":
        desc = JUNK_DESCS.get(name) or f"Just some {name.lower()}."
        return desc

    return f"You stare at {name}. What does this even do?"

def inventory_menu(player, allow_cancel=True, enemy=None, effects=None):
    """Open inventory, choose and consume one item. Returns True if something was used."""
    items = player.get("inventory", [])
    if not items:
        print("\nYour bag is empty. Echoes rattle around.")
        return False

    # Same original item indices; no extra category step during combat.
    opts = inventory_view.item_options(items)

    if allow_cancel:
        opts.append(("Q", "Cancel"))  # keep case consistent with your other menus

    ans = read_menu(f"\n--- Inventory (Coins: {player.get('coins',0)}c) ---", opts)
    if allow_cancel and ans == "q":
        return False

    try:
        idx = int(ans) - 1
    except Exception:
        print("Inventory isn’t looking so good. (Invalid choice.)")
        return False

    if not 0 <= idx < len(items):
        return False
    it = player["inventory"][idx]
    # Special handling: healing items can be used on self or a follower
    if it.get("type") == "heal":
        tgt = read_menu("Use on…", [("S","Self"), ("F","Follower"), ("Q","Cancel")])
        if tgt == "q":
            return False
        if tgt == "f":
            follower = _choose_follower_target(state)
            if not follower:
                return False
            # apply heal to follower (do not exceed a simple cap)
            heal_amt = it["amount"]
            _ensure_follower_hp(follower)
            before = follower["hp"]
            follower["hp"] = min(follower["hp"] + heal_amt, follower.get("max_hp", before + heal_amt))
            it["qty"] -= 1
            if it["qty"] <= 0:
                player["inventory"].pop(idx)
            print(f"You hand {it['name']} to {follower['name']} (+{heal_amt} HP).")
            return True
        # else fall through to consume on self

    # --- Combat-only attack items ---
    if enemy is not None:
        if it.get("type") == "attack":
            name = it.get("name", "attack item")
            # Simple scaling helpers
            STR = player.get("STR", 0);
            DEX = player.get("DEX", 0);
            INT = player.get("INT", 0)
            dmg = 0
            flavor = ""
            kind = "physical"

            if "Throwing Knife" in name:
                base = 4 + (DEX // 2)
                roll = rng.randrange(2, 6)
                dmg = base + roll
                flavor = "The knife spins and bites deep!"
                kind = "physical"

            elif "Transformation Splash Potion" in name:
                enemy["HP"] = 0  # insta-“germ” = you win
                it["qty"] = it.get("qty", 1) - 1
                if it["qty"] <= 0:
                    player["inventory"].pop(idx)
                _note_attack(ui, "Germ-term!", -999, target_side="enemy")
                play_sfx_any(["hit_3"])
                return True

            elif "Splash Poison" in name:
                base = 3 + (INT // 3)
                roll = rng.randrange(2, 5)
                dmg = base + roll
                flavor = "Acid flies out from the shattered bottle."
                kind = "magic"

            elif "Mini-Bomb" in name:
                base = 10 + max(STR, DEX) // 2
                roll = rng.randrange(3, 7)
                dmg = base + roll
                flavor = "You toss a bomb on that jawn."
                kind = "physical"

            elif "Cap with Feathers" in name:
                base = 12 + max(STR, DEX) // 2
                roll = rng.randrange(3, 7)
                dmg = base + roll
                flavor = "You tickle the enemy with the feather in your cap."
                kind = "physical"

            # Apply damage
            enemy["HP"] = max(0, enemy.get("HP", 0) - max(0, int(dmg)))
            it["qty"] = it.get("qty", 1) - 1
            if it["qty"] <= 0:
                player["inventory"].pop(idx)

            # HUD sparkle + small wait if available
            try:
                if hasattr(ui, "trigger_hit_fx"):
                    ui.trigger_hit_fx(kind="magic" if kind == "magic" else "physical",
                                      target="enemy", size=6, shape="circle", count=16, ttl=18)
            except Exception:
                pass

            print(f"{flavor} (−{dmg} HP)")
            return True

    msg = consume_item(player, idx)
    if msg:
        print(msg)
        return True
    return False

# --- Replace the very beginning of run_game so the “you grab a city map…” line only appears on brand-new games ---
def run_game():
    global state, player, class_key
    global TITLE_DRAWN_ONCE, SKIP_LOAD_PROMPT_ONCE

    state = new_game()
    if hasattr(ui, "bind_hud_state"):
        ui.bind_hud_state(lambda: state)
    if hasattr(ui, "set_location_art"):
        ui.set_location_art(asset("img", "locations", f"{state['location']}.png"))
    if hasattr(ui, "set_location"):
        ui.set_location(state["location"])

    _play_ambient_for_location(state["location"])

    if hasattr(ui, "set_context_icon"):
        try:
            ui.set_context_icon(asset("img", "classes", f"{state['player']['class'].lower()}.png"))
        except Exception:
            pass

    state.setdefault("flags", {})["suppress_encounters"] = False
    if state["location"] not in WORLD:
        print(f"(Unknown location {state['location']}; you are teleported to the plaza.)")
        state["location"] = "MCP"

    player = state["player"]
    class_key = state["class_key"]

    wait(4)
    if state.get("_fresh_start", False):
        print("\nYou grab a city map from a kiosk, it's yellow and smelly, but you kinda need it to play the game...")
        grant_class_starters(state["player"], state["player"].get("class"))

    running = True
    while running and player["hp"] > 0:
        # keep something playing when we’re idle in the overworld
        _start_ambient()
        cmd = location_menu(state["location"])
        node = WORLD[state["location"]]

        if cmd == "q":
            # Soft return to Title (no exit, no immediate 'Load?' prompt)
            TITLE_DRAWN_ONCE = False  # allow the title to print again once
            SKIP_LOAD_PROMPT_ONCE = False  # skip the 'Load game?' prompt exactly once

            # restart a fresh game
            if hasattr(ui, "bind_hud_state"):
                ui.bind_hud_state(None)
            st = new_game()
            state.clear()
            state.update(st)
            if hasattr(ui, "bind_hud_state"):
                ui.bind_hud_state(lambda: state)
            player = state["player"]
            class_key = state["class_key"]

            if state.get("_fresh_start", False):
                grant_class_starters(player, player.get("class"))

            if hasattr(ui, "set_location_art"):
                ui.set_location_art(asset("img", "locations", f"{state['location']}.png"))
            if hasattr(ui, "set_location"):
                ui.set_location(state["location"])
            _play_ambient_for_location(state["location"])
            continue

        elif cmd == "journal_closed":
            continue
        elif cmd == "s":
            save_game(player, class_key, state["location"], state["effects"])
        elif cmd in ("i", "inv"):
            show_inventory_view(player)  # read-only, clickable “Back”
            continue
        elif cmd == "c":
            show_character(player)
        elif cmd == "t" or cmd.startswith("map:"):
            selected = cmd[4:].upper() if cmd.startswith("map:") else None
            if selected is not None and selected not in neighbors_of(state["location"]):
                continue
            state["location"] = travel(state["location"], selected)
            if hasattr(ui, "set_location_art"):
                ui.set_location_art(asset("img", "locations", f"{state['location']}.png"))
            if hasattr(ui, "set_location"):
                ui.set_location(state["location"])
            _play_ambient_for_location(state["location"])  # <-- add this
            free_roam_event(player)

        elif cmd == "n":
            talk_to_npc(player, state)
        elif cmd == "b" and "shop" in node["features"]:
            item = shop_menu(player)
            if item:
                if item["type"] == "heal":
                    heal(player, item["amount"])
                    print(f"You wolf that jawn down. +{item['amount']} HP.")
                else:
                    add_persistent_effect(state["effects"], item["name"], item["effect"], to_user=True)
                    print("You feel a bit better...temporarily.")
        elif cmd == "r" and "heal" in node["features"]:
            rest_here(player)
        elif cmd in ("x", "inspect"):
            inspect_here(player, state)
        elif cmd == "f":
            show_followers_details(state)
        elif cmd == "p" and state["location"] == "DBB":
            play_billiards(player, state)
        ### Handle CVS liberation ###
        elif cmd == "v" and state["location"] in ENCOUNTER_GAUNTLETS \
                and not _gauntlet_is_cleared(state, state["location"]):
            start_location_gauntlet(player, state)
        elif cmd == "b" and state["location"] in ENCOUNTER_GAUNTLETS and not _gauntlet_is_cleared(state, state[
            "location"]) and "shop" not in node["features"]:
            # Fight at non-shop nodes uses [B]
            start_location_gauntlet(player, state)
        else:
            #print("You look into the abyss, and obviously it stares back.")
            free_roam_event(player)

    print("\nGoodbye.")


if __name__ == "__main__":
    import sys
    use_pygame = ("--pygame" in sys.argv)
    if use_pygame:
        try:
            import pygame
            from .pygame_ui import PygameUI

            import os
            # SDL preserves the logical aspect ratio and maps pointer coordinates.
            os.environ.setdefault("SDL_RENDER_SCALE_QUALITY", "linear")
            pygame.display.init()
            pygame.font.init()

            # Keep original center+right size the same
            BASE_W, BASE_H = 1600, 1080  # gives you a bigger feed + options area
            SIDEBAR_W = 480                # <- must match PygameUI(sidebar_w=...)

            # Add the left pane width (so the center doesn't shrink)
            smoke = "--rpg-selftest" in sys.argv
            flags = 0 if smoke else pygame.SCALED | pygame.RESIZABLE
            screen = pygame.display.set_mode((BASE_W + SIDEBAR_W, BASE_H), flags)

            # Pass the same sidebar width into the UI so panes line up
            ui = PygameUI(screen, font_size=26, sidebar_w=SIDEBAR_W)

            # Set custom cursor
            if hasattr(ui, "set_custom_cursor"):
                ui.set_custom_cursor(asset("img", "ui", "cursor.png"), hotspot=(4, 4), size=(32, 32))

            # Map/minimap as before
            ui.configure_minimap(asset("img", "minimap.png"), MINIMAP_POS)
            ui.set_marker_offset(0, 40)  # tweak dy until it sits perfectly on your landmarks

            # Audio + click sound
            _init_audio_once()
            if _AUDIO_READY and hasattr(ui, "set_click_sound"):
                ui.set_click_sound(asset("sfx", "click.mp3"))

            apply_preferences()
            if PREFS["fullscreen"] and not ui.change_display(True):
                PREFS["fullscreen"] = False
            if smoke:
                from .release_check import validate_assets
                validate_assets(ASSETS, pygame)
                if not _AUDIO_READY:
                    raise RuntimeError("RPG audio initialization failed")
                pygame.quit()
                raise SystemExit(0)
            # Show intro once, then start ambient
            _show_intro_screen(ui)
            _start_ambient()

            # Patch print/input only in pygame mode
            import builtins
            def _pg_print(*a, **k):
                sep = k.get("sep", " "); end = k.get("end", "\n")
                msg = sep.join(str(x) for x in a)
                if end and end != "\n": msg += end
                ui.say(msg)
            builtins.print = _pg_print
            builtins.input = lambda prompt="> ": ui.read_choice(prompt)

        except Exception as e:
            raise RuntimeError("Silver Spring RPG graphical startup failed") from e
    else:
        ui = ConsoleUI()

    run_game()
# Batch 9.5E.1 interface foundations
