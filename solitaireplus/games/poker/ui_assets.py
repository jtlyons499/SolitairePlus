from solitaireplus.ui.artwork import quality, scale_artwork
from solitaireplus.app import paths
import os
import pygame

POKER_LOGO_SOURCE_SIZE = (900, 240)
POKER_LOGO_DRAW_SIZE = (280, 75)

POKER_LOGO_PATHS = {
    "texas_holdem": str(paths.asset("poker/logos/texas_holdem.png")),
    "five_card_draw": str(paths.asset("poker/logos/five_card_draw.png")),
    "seven_card_stud": str(paths.asset("poker/logos/seven_card_stud.png")),
}

_logo_cache = {}


def get_poker_logo(game_id, size=POKER_LOGO_DRAW_SIZE):
    path = POKER_LOGO_PATHS.get(game_id)
    if not path:
        return None
    cache_key = (game_id, tuple(size), quality())
    if cache_key in _logo_cache:
        return _logo_cache[cache_key]
    try:
        image = pygame.image.load(path).convert_alpha()
        image = scale_artwork(image, size)
    except (pygame.error, FileNotFoundError):
        image = None
    _logo_cache[cache_key] = image
    return image


def draw_poker_logo(surface, game_id, rect):
    image = get_poker_logo(game_id, rect.size)
    if image is None:
        return False
    surface.blit(image, image.get_rect(center=rect.center))
    return True



def playoff_tracker_snapshot(game, player_name):
    """Rank the last completed hand, matching the cash-out settlement snapshot."""
    from solitaireplus.career import poker_playoffs as rules
    hands, chips, opponents = rules.settled_stacks(game)
    round_number = game.playoff_round
    cutoff = rules.qualifying_places(round_number)
    stacks = [chips, *opponents]
    names = [player_name, *(npc.get("name", "Opponent") for npc in game.npcs)]
    rows = []
    for seat in sorted(range(len(stacks)), key=lambda i: (-stacks[i], i)):
        stack = stacks[seat]
        rank = 1 + sum(other > stack for other in stacks)
        qualifies = stack > 0 and sum(other >= stack for other in stacks) <= cutoff
        if seat == 0 and stack == 0:
            rank = rules.bust_rank_for_game(game, chips, opponents)
            qualifies = rank <= cutoff
        rows.append((rank, names[seat], stack, qualifies, seat == 0))
    result = rules.evaluate_attempt(hands, chips, opponents, round_number=round_number,
        bust_rank=rules.bust_rank_for_game(game, chips, opponents))
    if result is not None:
        status = "QUALIFIED" if result["outcome"] == "advanced" else result["outcome"].upper()
        if round_number == rules.ROUND_COUNT and result["outcome"] == "advanced":
            status = "CHAMPION"
    elif hands < rules.hand_limits(round_number)[0]:
        status = f"CASH-OUT LOCKED UNTIL {rules.hand_limits(round_number)[0]}"
    elif any(row[3] and row[4] for row in rows):
        status = "CASH-OUT: ADVANCE"
    else:
        status = "OUTSIDE QUALIFYING PLACES"
    return cutoff, hands, rows, status


def draw_playoff_tracker(surface, game, player_name):
    from solitaireplus.ui import text as ui_text
    from solitaireplus.career import poker_playoffs as rules
    cutoff, hands, rows, status = playoff_tracker_snapshot(game, player_name)
    # Art remains in its original aspect ratio above an enlarged data panel.
    # 700x300 source: header ends at y=180, lower interior starts at (6,180).
    x, y, w, header_h = 22, 8, 300, 77
    panel_h = 130
    key = ("playoff_header", game.playoff_round, w, header_h, quality())
    if key not in _logo_cache:
        try:
            image = pygame.image.load(str(paths.asset(f"poker/playoffs/round_{game.playoff_round:02d}.png"))).convert_alpha()
            header = image.subsurface((0, 0, image.get_width(), round(image.get_height()*0.6)))
            _logo_cache[key] = scale_artwork(header, (w, header_h))
        except (pygame.error, OSError, ValueError):
            _logo_cache[key] = None
    def label(value, px, py, size, color, width=None, right=False):
        font = ui_text.get_font(("Arial", "Liberation Sans", "DejaVu Sans"), size, sysfont=True)
        text = str(value)
        if width is not None and font.size(text)[0] > width:
            while text and font.size(text + "...")[0] > width:
                text = text[:-1]
            text += "..."
        img = font.render(text, True, color)
        surface.blit(img, (px-img.get_width() if right else px, py))
    white = (245, 247, 244)
    green = (12, 88, 29)
    grey = (62, 66, 64)
    ink = (12, 15, 14)
    if _logo_cache[key] is not None:
        surface.blit(_logo_cache[key], (x,y))
    else:
        pygame.draw.rect(surface, (25,48,99), (x,y,w,header_h))
        label("POKER PLAYOFFS", x+12,y+5,27,white)
        label("S+TV  |  STREAMING LIVE", x+12,y+29,20,white)
        label(f"ROUND {game.playoff_round} / 8",x+12,y+51,20,white)
    top = y+header_h
    pygame.draw.rect(surface,(12,15,14),(x,top,w,panel_h))
    # Light backing ensures the original translucent grey art remains readable.
    pygame.draw.rect(surface,(245,246,244),(x+3,top+3,w-6,panel_h-6))
    label("WINNER TRACKER" if cutoff == 1 else f"TOP {cutoff} TRACKER",x+9,top+5,18,ink)
    label("Green = qualifying",x+w-9,top+8,13,ink,right=True)
    for i,(rank,name,stack,qualifies,local) in enumerate(rows):
        yy=top+25+i*16
        color=green if qualifies else grey
        if local:
            pygame.draw.rect(surface,(203,216,211),(x+5,yy-1,w-10,16))
        pygame.draw.circle(surface,color,(x+13,yy+7),4,0 if qualifies else 1)
        prefix = "OUT" if stack == 0 and not local else f"{rank}."
        label(f"{prefix} {name}" + (" (You)" if local else ""),x+23,yy,15,color,w-115)
        label(f"${stack:,}",x+w-10,yy,15,ink,right=True)
    bar_y=top+105
    pygame.draw.rect(surface,(22,48,110),(x+3,bar_y,w-6,22))
    label(f"HANDS {hands}/{rules.hand_limits(game.playoff_round)[1]}",x+8,bar_y+3,14,white)
    label(status,x+w-8,bar_y+3,13,white,w-112,right=True)
