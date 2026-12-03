"""Review and rename the permanent reserve NPCs. Run from repository root."""
from pathlib import Path
import json
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import pygame
from solitaireplus.npc import portraits
from solitaireplus.career import ratings
import random


def main():
    path = Path('data/npcs.json')
    roster = json.loads(path.read_text(encoding='utf-8'))
    reserves = [npc for npc in roster if npc.get('playoff_reserve')]
    if not reserves:
        raise SystemExit('No reserve NPCs found. Apply 8C.6 first.')
    pygame.init()
    surface = pygame.display.set_mode((950, 620))
    pygame.display.set_caption('Poker Playoff Reserve NPCs - naming utility')
    font = pygame.font.SysFont('arial', 23)
    small = pygame.font.SysFont('arial', 18)
    clock = pygame.time.Clock()
    i = 0
    name = reserves[i]['name']
    notice = ''
    def save():
        temp = path.with_suffix('.json.tmp')
        temp.write_text(json.dumps(roster, indent=2, ensure_ascii=False)+'\n', encoding='utf-8')
        temp.replace(path)
    running = True
    while running:
        npc = reserves[i]
        surface.fill((25, 36, 44))
        image = portraits.draw_layered_portrait(npc, 340)
        if image is not None:
            surface.blit(image, (25, 85))
        else:
            surface.blit(small.render('Avatar art unavailable', True, (240,180,110)), (35, 180))
        def line(text, x, y, f=font):
            surface.blit(f.render(text, True, (239,242,245)), (x,y))
        line(f'{i+1}/{len(reserves)}  |  {npc["id"]}', 25, 22)
        line(f'Age {npc["age"]} | {npc["hometown"]}', 390, 90)
        line(f'{npc["skill_tier"].title()} | {npc["game_personality"].title()}', 390, 125)
        rating = ratings.ensure_npc_career_state({}, npc, rng=random.Random(npc['avatar']['seed']))['ratings']
        line(f"Example initial poker rating: {rating['poker']:.0f}", 390, 157, small)
        line(npc['bio'], 390, 181, small)
        for n,(key,value) in enumerate(npc['personality_traits'].items()):
            line(f'{key.title()}: {value}/10', 390, 211+n*27, small)
        line('Name (type here):', 30, 460)
        pygame.draw.rect(surface, (74,93,106), (30,495,890,38), border_radius=5)
        line(name, 40, 500)
        line('Enter: save name  |  Page Up/Down: previous/next  |  Esc: quit', 30, 550, small)
        line(notice, 30, 580, small)
        pygame.display.flip()
        for event in pygame.event.get():
            if event.type == pygame.QUIT: running=False
            elif event.type == pygame.KEYDOWN:
                if event.key == pygame.K_ESCAPE: running=False
                elif event.key == pygame.K_RETURN:
                    if name.strip():
                        npc['name']=name.strip(); save(); notice='Saved. IDs and portraits unchanged.'
                elif event.key in (pygame.K_PAGEUP,pygame.K_PAGEDOWN):
                    i=(i+(-1 if event.key==pygame.K_PAGEUP else 1))%len(reserves)
                    name=reserves[i]['name']; notice=''
                elif event.key == pygame.K_BACKSPACE: name=name[:-1]
                elif event.key == pygame.K_a and event.mod & pygame.KMOD_CTRL: name=''
                elif event.unicode.isprintable() and len(name)<42: name+=event.unicode
        clock.tick(30)
    pygame.quit()

if __name__ == '__main__':
    main()
