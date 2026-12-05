"""Noninteractive release smoke check; never touches player saves."""
import os
from pathlib import Path
import runpy
import sys
import tempfile
import traceback
import json

REQUIRED_ASSETS = ('data/mind_maze_questions.json', 'fonts/AovelSansRounded-rdDL.ttf', 'img/classes/mage.png', 'img/computer/art_studio.png', 'img/computer/image_tiny.png', 'img/computer/limewire.png', 'img/computer/limewire_window.png', 'img/computer/mansion_maze_banner.png', 'img/computer/mansion_rooms/dead_end.png', 'img/computer/mansion_rooms/down_left.png', 'img/computer/mansion_rooms/left.png', 'img/computer/mansion_rooms/right.png', 'img/computer/mansion_rooms/right_old.png', 'img/computer/mansion_rooms/up.png', 'img/computer/mansion_rooms/up_left.png', 'img/computer/mansion_rooms/up_right.png', 'img/computer/mansion_ui/arrow_down.png', 'img/computer/mansion_ui/arrow_left.png', 'img/computer/mansion_ui/arrow_right.png', 'img/computer/mansion_ui/arrow_up.png', 'img/computer/maze_face.png', 'img/computer/metro_desktop_wallpaper.png', 'img/computer/metro_taskbar.png', 'img/computer/mind_maze.png', 'img/computer/notes.png', 'img/computer/notes_tiny.png', 'img/computer/solitaire.png', 'img/computer/solitaire_window.png', 'img/computer/trash.png', 'img/computer/trash_tiny.png', 'img/computer/word_tiny.png', 'img/computer/wurd.png', 'img/credits.png', 'img/enemies/Blackbeard, the Meter Pirate.png', 'img/enemies/Brontus the Educated.png', 'img/enemies/Brontus.png', 'img/enemies/Ghost of Christmas Past.png', 'img/enemies/Green Ghoul.png', 'img/enemies/Hostile Survivor.png', 'img/enemies/Juxebox July.png', 'img/enemies/Meter Lord.png', 'img/enemies/Meter Maestro.png', 'img/enemies/Parking Meter.png', 'img/enemies/Parking Violation Paper.png', 'img/enemies/The Purple Line.png', 'img/enemies/The System.png', 'img/enemies/The System_old.png', 'img/enemies/Trash Can Blowing in the Wind.png', 'img/enemies/Turnstile Tommy.png', 'img/enemies/Yuppie.png', 'img/enemies/Zombified Metro Cop.png', 'img/followers/laura.png', 'img/followers/sennessar.png', 'img/intro.png', 'img/intro_no_version.png', 'img/intro_old.png', 'img/locations/ABA.png', 'img/locations/CHI.png', 'img/locations/COR.png', 'img/locations/CVS.png', 'img/locations/DBB.png', 'img/locations/FIL.png', 'img/locations/IMP.png', 'img/locations/LCH.png', 'img/locations/MCP.png', 'img/locations/RDC.png', 'img/locations/SHR.png', 'img/logo.png', 'img/minimap.png', 'img/npcs/Bob.png', 'img/npcs/Brontus the Educated.png', 'img/npcs/Brontus.png', 'img/npcs/apiuba.png', 'img/npcs/birdie.png', 'img/npcs/boot.png', 'img/npcs/caleb.png', 'img/npcs/damon.png', 'img/npcs/dan_math.png', 'img/npcs/eddie.png', 'img/npcs/glob.png', 'img/npcs/gwenn.png', 'img/npcs/henri.png', 'img/npcs/jack.png', 'img/npcs/joly.png', 'img/npcs/laura.png', 'img/npcs/louke.png', 'img/npcs/lumi.png', 'img/npcs/maiden.png', 'img/npcs/morkus.png', 'img/npcs/old_louke.png', 'img/npcs/overlord.png', 'img/npcs/para.png', 'img/npcs/pastor.png', 'img/npcs/philly.png', 'img/npcs/sam.png', 'img/npcs/santa.png', 'img/npcs/sennessar.png', 'img/npcs/sparrow.png', 'img/npcs/tow.png', 'img/ui/balls/ball_1.png', 'img/ui/balls/ball_10.png', 'img/ui/balls/ball_11.png', 'img/ui/balls/ball_12.png', 'img/ui/balls/ball_13.png', 'img/ui/balls/ball_14.png', 'img/ui/balls/ball_15.png', 'img/ui/balls/ball_2.png', 'img/ui/balls/ball_3.png', 'img/ui/balls/ball_4.png', 'img/ui/balls/ball_5.png', 'img/ui/balls/ball_6.png', 'img/ui/balls/ball_7.png', 'img/ui/balls/ball_8.png', 'img/ui/balls/ball_9.png', 'img/ui/cursor - Copie.png', 'img/ui/cursor.png', 'img/ui/death.png', 'img/ui/generic_follower.png', 'img/ui/pool_table.png', 'liberate_dialogue.txt', 'music/ambient1.mp3', 'music/ambient2.mp3', 'music/ambient3.mp3', 'music/ambient4.mp3', 'music/apt_eerie.mp3', 'music/chicago.mp3', 'music/circle.mp3', 'music/combat.mp3', 'music/credits.mp3', 'music/cvs_beeps.mp3', 'music/dusty_chatter.mp3', 'music/fillmore.mp3', 'music/impound.mp3', 'music/intro.mp3', 'music/lumi_chatter.mp3', 'music/metro.mp3', 'music/rdc_eerie.mp3', 'music/shire.mp3', 'sfx/click.mp3', 'sfx/coin.mp3', 'sfx/combat_old.mp3', 'sfx/fight_end.mp3', 'sfx/follower_join.mp3', 'sfx/hit1.mp3', 'sfx/hit2.mp3', 'sfx/hit3.mp3', 'sfx/hurt1.mp3', 'sfx/hurt2.mp3', 'sfx/hurt3.mp3', 'sfx/pool_end.mp3', 'sfx/pool_start.mp3')


def missing_assets(root):
    return [name for name in REQUIRED_ASSETS if not (root / name).is_file() or not (root / name).stat().st_size]


def validate_assets(root, pygame):
    missing = missing_assets(root)
    if missing:
        raise RuntimeError("Missing or empty RPG assets: " + ", ".join(missing))
    for name in REQUIRED_ASSETS:
        path = root / name
        suffix = path.suffix.lower()
        if suffix in {".png", ".jpg", ".jpeg", ".bmp", ".webp"}:
            pygame.image.load(str(path))
        elif suffix == ".ttf":
            pygame.font.Font(str(path), 16)
        elif suffix == ".json":
            json.loads(path.read_text(encoding="utf-8-sig"))
        elif suffix in {".mp3", ".ogg", ".wav"}:
            if name.startswith("music/"):
                pygame.mixer.music.load(str(path))
            else:
                pygame.mixer.Sound(str(path))


def run_startup_check():
    # This executes only in the dedicated child, before normal gameplay.
    report = os.environ.get("SOLITAIRE_RPG_SELFTEST_REPORT")
    try:
        with tempfile.TemporaryDirectory(prefix="ssr-smoke-") as directory:
            os.environ.update(SOLITAIRE_RPG_SAVE_SCOPE="guest", SOLITAIRE_RPG_GUEST_DIR=directory,
                              SDL_VIDEODRIVER="dummy", SDL_AUDIODRIVER="dummy")
            sys.argv = [sys.argv[0], "--pygame", "--rpg-selftest"]
            try:
                runpy.run_module("solitaireplus.games.silver_spring_rpg.main", run_name="__main__")
            except SystemExit as exc:
                if exc.code != 0:
                    raise RuntimeError(f"Unexpected RPG exit: {exc.code}") from exc
            else:
                raise RuntimeError("RPG startup check did not reach its exit checkpoint")
        message = f"PASSED: RPG startup and {len(REQUIRED_ASSETS)} runtime assets"
        code = 0
    except BaseException:
        message = "FAILED: RPG startup check\n" + traceback.format_exc()
        code = 1
    if report:
        Path(report).write_text(message + "\n", encoding="utf-8")
    return code
