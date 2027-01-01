"""Validate release resources; report optional cosmetics without blocking a build."""
from pathlib import Path
import json
import os
import sys
ROOT=Path(__file__).resolve().parent.parent
sys.path.insert(0,str(ROOT))
os.chdir(ROOT)
os.environ.setdefault('SDL_VIDEODRIVER','dummy')
os.environ.setdefault('SDL_AUDIODRIVER','dummy')
import pygame
pygame.init()
pygame.display.set_mode((1,1))
errors=[]
checked=0
for path in (ROOT/'assets').rglob('*'):
    if path.suffix.lower() in {'.png','.jpg','.jpeg','.bmp','.webp'}:
        checked+=1
        try: pygame.image.load(str(path))
        except Exception as exc: errors.append(str(path.relative_to(ROOT))+': '+str(exc))
for path in (ROOT/'data').rglob('*.json'):
    try: json.loads(path.read_text(encoding='utf-8-sig'))
    except Exception as exc: errors.append(str(path.relative_to(ROOT))+': '+str(exc))
required=['data/npcs.json','data/email_templates.json','assets/cards/backs/back_default.png']
for name in required:
    if not (ROOT/name).is_file(): errors.append('Missing required: '+name)
from solitaireplus.app.settings import MENU_BACKGROUNDS,FELTS,TITLES
missing=[]
for catalog in (MENU_BACKGROUNDS,FELTS,TITLES):
    for key,item in catalog.items():
        name=item.get('path')
        if name and not (ROOT/name).is_file(): missing.append(name)
# Validate the canonical dialogue books using the same runtime contract.
from check_wild_west_dialogue import audit
dialogue_errors, dialogue_warnings, dialogue_placeholders = audit(ROOT)
errors.extend('Wild West dialogue: '+item for item in dialogue_errors)
# Verify every intended progression reward and the shipped rocket audio.
# Missing optional artwork/audio is visible, but the runtime remains usable.
from solitaireplus.games.poker.wild_west_progression import COSMETICS
reward_dirs = {
    'background':'assets/ui/menu_ui/backgrounds',
    'title':'assets/ui/menu_ui/titles',
    'cursor':'assets/ui/cursors',
    'avatar_top':'assets/ui/profile/avatar/tops',
}
for _, kind, _, filename in COSMETICS.values():
    name = f'{reward_dirs[kind]}/{filename}'
    if not (ROOT/name).is_file(): missing.append(name)
rocket_missing=[]
for name in ('rocket_shot.wav','rocket_kill.wav'):
    path=ROOT/'assets/wild_west/sfx'/name
    if not path.is_file():
        rocket_missing.append(str(path.relative_to(ROOT)))
    elif pygame.mixer.get_init():
        try: pygame.mixer.Sound(str(path))
        except (pygame.error,OSError) as exc: errors.append(str(path.relative_to(ROOT))+': '+str(exc))
    else:
        errors.append('Audio mixer unavailable; cannot validate '+str(path.relative_to(ROOT)))
report={'images_checked':checked,'errors':errors,'optional_cosmetics_missing':sorted(set(missing)),
        'rocket_audio_missing':rocket_missing,'dialogue_warnings':dialogue_warnings,
        'dialogue_placeholders':dialogue_placeholders}
for name in rocket_missing: print('Optional rocket audio missing: '+name)
for name in sorted(set(missing)): print('Optional cosmetic missing: '+name)
for item in dialogue_warnings: print('Dialogue warning: '+item)
for item in dialogue_placeholders: print('Dialogue placeholder: '+item)
(ROOT/'release_preflight.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
print(f"Images checked: {checked}; errors: {len(errors)}; optional cosmetics missing: {len(set(missing))}")
for error in errors: print(error)
pygame.quit()
raise SystemExit(bool(errors))
