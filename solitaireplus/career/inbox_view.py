"""Career email overlay with independent scrolling and optional PNG stationery."""
import copy
from random import Random
from types import SimpleNamespace
import pygame
from solitaireplus.app import state, paths
from solitaireplus.app.lazy import lazy
from solitaireplus.career import inbox, correspondence, duels, mail_subscriptions
from solitaireplus.ui.image_cache import ImageCache
from solitaireplus.ui.text import get_font

window = lazy('solitaireplus.app.window')
sounds = lazy('solitaireplus.app.sounds')
career_saving = lazy('solitaireplus.career.career_saving')
hub = lazy('solitaireplus.career.hub_screen')
_art = ImageCache(paths.root(), maximum=64)

PANEL = pygame.Rect(104, 38, 1158, 692)
ALL = pygame.Rect(128, 113, 75, 35)
UNREAD = pygame.Rect(209, 113, 98, 35)
READ = pygame.Rect(313, 113, 70, 35)
MARK_ALL = pygame.Rect(389, 113, 122, 35)
SEARCH = pygame.Rect(560, 113, 608, 35)
CLEAR = pygame.Rect(1174, 113, 36, 35)
SETTINGS = pygame.Rect(960, 56, 135, 38)
SUB_PANEL = pygame.Rect(325, 67, 716, 636)
SUB_CLOSE = pygame.Rect(831, 646, 170, 37)
SUB_ALL = pygame.Rect(362, 646, 155, 37)
SUB_NONE = pygame.Rect(527, 646, 155, 37)
LIST = pygame.Rect(128, 159, 361, 499)
LIST_TRACK = pygame.Rect(497, 159, 14, 499)
ROW_STEP = 68
BODY = pygame.Rect(560, 155, 650, 455)
BODY_TEXT = pygame.Rect(578, 237, 600, 354)
BODY_TRACK = pygame.Rect(1185, 237, 14, 354)
REPLY = [pygame.Rect(560 + i * 220, 641, 210, 33) for i in range(3)]
CLOSE = pygame.Rect(1080, 680, 130, 30)
DELETE = pygame.Rect(936, 680, 132, 30)
CONFIRM = pygame.Rect(735, 340, 310, 132)
YES = pygame.Rect(750, 420, 135, 34)
NO = pygame.Rect(895, 420, 135, 34)
INK = (27, 43, 48)
MUTED = (78, 93, 94)
GOLD = (226, 190, 112)
CREAM = (242, 238, 220)
TEAL = (31, 85, 90)


def _new_ui():
    return SimpleNamespace(unread_only=False, read_only=False, query="", search_focus=False, list_scroll=0., list_target=0.,
                           body_scroll=0., body_target=0., tick=None, drag=None,
                           confirm=None, subscriptions_open=False, _selected_index=-1, _line_cache=None,
                           view_cache=None)


_ui_state = _new_ui()
_textures = {}


def _font(size=23, bold=False):
    return get_font(('Arial', 'Liberation Sans', 'DejaVu Sans', 'Segoe UI'), size-3, bold=bold or size <= 20, sysfont=True)


def _texture(size, base):
    key = (size, base)
    if key not in _textures:
        surface = pygame.Surface(size)
        surface.fill(base)
        rng = Random(170)
        w, h = size
        for _ in range(w*h//17):
            n = rng.choice((-7, -4, 4, 7))
            surface.set_at((rng.randrange(w), rng.randrange(h)),
                           tuple(max(0, min(255, c+n)) for c in base))
        _textures[key] = surface
    return _textures[key]


def _skin(s, rect, name, fill, border=None):
    img = _art.load('assets/career/email/' + name + '.png', rect.size)
    if img is None:
        s.blit(_texture(rect.size, fill), rect)
    else:
        s.blit(img, rect)
    if border:
        pygame.draw.rect(s, border, rect, 1)


def _line(s, value, x, y, color=INK, font=None, width=None):
    font = font or _font()
    if width is not None:
        value = _fit(value, font, width)
    s.blit(font.render(value, True, color), (x, y))


def _button(s, rect, label, active=False, enabled=True):
    mouse = state.game_mouse_pos
    hover = enabled and mouse is not None and rect.collidepoint(mouse)
    base = (204, 224, 218) if active or hover else (235, 231, 212)
    if not enabled:
        base = (149, 157, 151)
    _skin(s, rect, 'button_hover' if hover else 'button', base, (129, 151, 145))
    if active:
        pygame.draw.rect(s, GOLD, rect, 2)
    font = _font(23, active)
    for size in (21, 19, 17):
        if font.size(label)[0] <= rect.width-12:
            break
        font = _font(size, active)
    suffix = label.rsplit(' (', 1)
    if len(suffix) == 2 and suffix[1].startswith(('+', '-')) and suffix[1].endswith(')'):
        tail = ' (' + suffix[1]
        label = _fit(suffix[0], font, rect.width-12-font.size(tail)[0]) + tail
    image = font.render(_fit(label, font, rect.width-12), True, INK)
    s.blit(image, image.get_rect(center=rect.center))


def _visible():
    messages = state.career_inbox
    cache = _ui_state.view_cache
    prefs = mail_subscriptions.normalize(getattr(state, "career_mail_subscriptions", None))
    if cache is None or cache[0] is not messages or cache[1] != len(messages) or cache[4] != prefs:
        rows = inbox.visible(state)
        unread = [m for m in rows if not m['read']]
        cache = (messages, len(messages), rows, unread, prefs)
        _ui_state.view_cache = cache
    rows = cache[3] if _ui_state.unread_only else cache[2]
    if _ui_state.read_only:
        rows = [m for m in rows if m['read']]
    query = _ui_state.query.strip().casefold()
    if query:
        rows = [m for m in rows if all(word in (str(m.get('subject', '')) + ' ' + _sender(m) + ' ' + str(m.get('body', ''))).casefold() for word in query.split())]
    return rows


def _invalidate():
    _ui_state.view_cache = None


def _rows():
    rows = _visible()
    offset = int(_ui_state.list_scroll)
    start = max(0, offset // ROW_STEP)
    end = min(len(rows), (offset + LIST.height)//ROW_STEP + 1)
    return [(pygame.Rect(LIST.x, LIST.y+i*ROW_STEP-offset, LIST.width, ROW_STEP-5), rows[i])
            for i in range(start, end)]


def _selected():
    messages = state.career_inbox
    key = state.career_inbox_selected
    if key is None:
        return None
    i = _ui_state._selected_index
    if 0 <= i < len(messages) and messages[i]['id'] == key:
        return None if messages[i].get('deleted') else messages[i]
    for i, m in enumerate(messages):
        if m['id'] == key:
            _ui_state._selected_index = i
            return None if m.get('deleted') else m
    return None


def _save():
    try:
        career_saving.auto_save_career()
    except OSError:
        hub.career_hub_controls.show_message('Could not save inbox changes.', pygame.time.get_ticks())


def _select(m):
    state.career_inbox_selected = m['id']
    state.career_inbox_body_scroll = 0
    _ui_state.body_scroll = _ui_state.body_target = 0.
    if not m['read']:
        m['read'] = True
        _invalidate()
        _save()


def open_inbox(selected=None):
    inbox.welcome(state)
    duels.expire(state)
    vars(_ui_state).clear()
    vars(_ui_state).update(vars(_new_ui()))
    state.career_inbox_open = True
    state.career_inbox_page = 0
    state.career_inbox_selected = None
    state.career_inbox_body_scroll = 0
    if selected:
        for i, m in enumerate(_visible()):
            if m['id'] == selected:
                _ui_state.list_scroll = _ui_state.list_target = min(i*ROW_STEP, _max_scroll('list'))
                _select(m)
                break


def _fit(text,font,width):
    if font.size(text)[0]<=width: return text
    while text and font.size(text+'...')[0]>width: text=text[:-1]
    return text+'...'


def wrap(value,font,width):
    """Respect paragraphs and split overlong words, including custom report text."""
    result=[]
    for paragraph in value.split('\n'):
        current=''
        for word in paragraph.split():
            trial=(current+' '+word).strip()
            if font.size(trial)[0]<=width: current=trial; continue
            if current: result.append(current); current=''
            while word and font.size(word)[0]>width:
                cut=len(word)
                while cut>1 and font.size(word[:cut])[0]>width: cut-=1
                result.append(word[:cut]); word=word[cut:]
            current=word
        result.append(current)
    return result


_ui_state._line_cache = None


def _message_lines(m,font):
    # Key on the actual text and font, not message ID: profiles can reuse IDs.
    body=m['body']
    if _ui_state._line_cache is not None and _ui_state._line_cache[0] is font and _ui_state._line_cache[1] == body:
        return _ui_state._line_cache[2]
    original_body = body
    # Old Windows fonts may lack the arrow glyphs; preserve the direction in a readable fallback.
    if hasattr(font,'metrics'):
        for char,replacement in [('↑','UP '),('↓','DOWN ')]:
            if char in body and not font.metrics(char)[0]: body=body.replace(char,replacement)
    lines = tuple(wrap(body,font,BODY_TEXT.width))
    _ui_state._line_cache = (font, original_body, lines)
    return lines


def _max_scroll(area):
    if area == 'list':
        return max(0, len(_visible())*ROW_STEP-LIST.height)
    m = _selected()
    font = _font()
    return max(0, len(_message_lines(m, font))*(font.get_linesize()+4)-BODY_TEXT.height) if m else 0


def _clamp(area, value):
    return max(0., min(float(_max_scroll(area)), value))


def _move(area, pixels):
    target = area + '_target'
    setattr(_ui_state, target, _clamp(area, getattr(_ui_state, target)+pixels))


def _advance():
    now = pygame.time.get_ticks()
    dt = min(0.05, (now-_ui_state.tick)/1000) if _ui_state.tick is not None else 0.016
    _ui_state.tick = now
    factor = min(1., max(0., dt*16))
    for area in ('list', 'body'):
        a, b = area+'_scroll', area+'_target'
        current, target = _clamp(area, getattr(_ui_state, a)), _clamp(area, getattr(_ui_state, b))
        setattr(_ui_state, b, target)
        setattr(_ui_state, a, target if abs(target-current)<0.5 else current+(target-current)*factor)


def _thumb(area):
    track = LIST_TRACK if area == 'list' else BODY_TRACK
    maximum = _max_scroll(area)
    if maximum <= 0:
        return track.copy()
    height = max(24, round(track.height*track.height/(track.height+maximum)))
    y = track.y+round((track.height-height)*_clamp(area, getattr(_ui_state, area+'_scroll'))/maximum)
    return pygame.Rect(track.x+2, y, track.width-4, height)


def _scrollbar(s, area):
    track = LIST_TRACK if area == 'list' else BODY_TRACK
    pygame.draw.rect(s, (64, 84, 86) if area == 'list' else (198, 204, 190), track, border_radius=5)
    if _max_scroll(area):
        pygame.draw.rect(s, GOLD if area == 'list' else TEAL, _thumb(area), border_radius=4)


def _drag_to(area, y, offset):
    track = LIST_TRACK if area == 'list' else BODY_TRACK
    travel = track.height-_thumb(area).height
    if travel > 0:
        value = _clamp(area, (y-track.y-offset)*_max_scroll(area)/travel)
        setattr(_ui_state, area+'_scroll', value)
        setattr(_ui_state, area+'_target', value)


def _duel_unavailable(m):
    from solitaireplus.npc.manager import NPCS
    return duels.unavailable_reason(state, m, NPCS)


def _sender(m):
    # Display the new brand on historical mail without modifying saved messages.
    return 'S+Mail' if m['sender'] == 'AceMail' and (not m.get('sender_id') or m['id'].endswith(':result')) else m['sender']


def _footer_buttons(m):
    # Reserve space only when relationship, reply or duel controls need it.
    if m and (m.get('kind') == 'duel' or m.get('replyable') or m.get('reply')):
        y = CLOSE.y
    elif m and m.get('sender_id'):
        y = 644
    else:
        y = 622
    return DELETE.move(0, y-DELETE.y), CLOSE.move(0, y-CLOSE.y)


def _panel_ink(s, x, y):
    # The optional panel artwork may be light, while the fallback is dark.
    r, g, b = s.get_at((x, y))[:3]
    return INK if 0.299*r + 0.587*g + 0.114*b > 120 else CREAM


def _relationship(s, m):
    if not m.get('sender_id'):
        return
    value = correspondence.affinity(state, m['sender_id'])
    label = 'Hostile' if value <= -25 else 'Friendly' if value >= 25 else 'Neutral'
    _line(s, 'Relationship: '+label, 560, 616, _panel_ink(s, 560, 616), _font(23, True), 250)
    bar = pygame.Rect(826, 614, 310, 22)
    pygame.draw.rect(s, (68, 84, 83), bar, border_radius=4)
    half = round((bar.width//2-2)*abs(value)/100)
    if half:
        pygame.draw.rect(s, (215, 100, 91) if value<0 else (109, 205, 156),
                         (bar.centerx-half if value<0 else bar.centerx, bar.y+3, half, bar.height-6))
    pygame.draw.line(s, CREAM, (bar.centerx, bar.y+1), (bar.centerx, bar.bottom-2), 2)
    _line(s, f'{value:+d}', 1145, 616, _panel_ink(s, 1145, 616), _font(23, True))


def _draw_confirmation(s, m):
    shade = pygame.Surface(PANEL.size, pygame.SRCALPHA)
    shade.fill((0, 0, 0, 132))
    s.blit(shade, PANEL)
    pygame.draw.rect(s, CREAM, CONFIRM, border_radius=5)
    pygame.draw.rect(s, GOLD, CONFIRM, 2, border_radius=5)
    _line(s, 'Delete and decline invitation?' if m.get('duel_status') == 'pending' else 'Delete this message?',
          CONFIRM.x+15, CONFIRM.y+18, INK, _font(25, True), CONFIRM.width-30)
    _line(s, 'This removes it from your inbox.', CONFIRM.x+15, CONFIRM.y+49, MUTED, _font(21))
    _button(s, YES, 'Delete')
    _button(s, NO, 'Cancel')


def draw():
    _advance()
    s = window.game_surface
    shade = pygame.Surface(s.get_size(), pygame.SRCALPHA)
    shade.fill((0, 0, 0, 180))
    s.blit(shade, (0, 0))
    _skin(s, PANEL, 'panel', (23, 46, 52), GOLD)
    # Keep the existing custom panel visible but provide sufficient contrast for controls.
    header = pygame.Rect(PANEL.x+1, PANEL.y+1, PANEL.width-2, 66)
    s.blit(_texture(header.size, (26, 58, 65)), header)
    pygame.draw.line(s, GOLD, (header.left, header.bottom), (header.right-1, header.bottom), 2)
    _line(s, 'S+Mail', 128, 50, GOLD, get_font('Georgia', 42, bold=True, sysfont=True))
    _button(s, SETTINGS, "Settings")
    _visible()
    _, _, all_rows, unread_rows, _ = _ui_state.view_cache
    count = _font(25, True).render(f'{len(unread_rows)} unread', True, CREAM)
    s.blit(count, count.get_rect(midright=(1210, 77)))
    _button(s, ALL, 'All', not _ui_state.unread_only and not _ui_state.read_only)
    _button(s, UNREAD, 'Unread', _ui_state.unread_only)
    _button(s, READ, 'Read', _ui_state.read_only)
    _button(s, MARK_ALL, 'Mark all read', enabled=bool(unread_rows))
    pygame.draw.rect(s, CREAM, SEARCH, border_radius=4)
    pygame.draw.rect(s, GOLD if _ui_state.search_focus else MUTED, SEARCH, 2, border_radius=4)
    font = _font(23)
    value = _ui_state.query
    while value and font.size(value)[0] > SEARCH.width-24:
        value = value[1:]
    _line(s, value or (' ' if _ui_state.search_focus else 'Search sender, subject or message...'), SEARCH.x+10, SEARCH.y+7, INK if value else MUTED, font)
    if _ui_state.search_focus and pygame.time.get_ticks() % 1000 < 500:
        x = SEARCH.x+10+font.size(value)[0]
        pygame.draw.line(s, INK, (x, SEARCH.y+7), (x, SEARCH.bottom-7), 2)
    _button(s, CLEAR, 'X', enabled=bool(_ui_state.query))
    pygame.draw.rect(s, (17, 35, 41), LIST)
    old = s.get_clip()
    s.set_clip(LIST.clip(old))
    for rect, m in _rows():
        selected = m['id'] == state.career_inbox_selected
        kind = 'row_selected' if selected else 'row_unread' if not m['read'] else 'row_normal'
        _skin(s, rect, kind, (201, 225, 218) if selected else (244, 235, 208) if not m['read'] else (233, 234, 220))
        if selected:
            pygame.draw.rect(s, TEAL, (rect.x, rect.y, 5, rect.height))
        if not m['read']:
            pygame.draw.circle(s, (174, 111, 29), (rect.right-12, rect.y+15), 4)
        _line(s, m['subject'], rect.x+12, rect.y+7, INK, _font(23, not m['read']), rect.width-35)
        _line(s, _sender(m)+('  |  '+m['date'] if m.get('date') else ''), rect.x+12, rect.y+35,
              MUTED, _font(20), rect.width-23)
    if not _visible():
        _line(s, 'No matching messages.' if _ui_state.query else 'No unread mail.' if _ui_state.unread_only else 'No messages.', LIST.x+12, LIST.y+17, CREAM)
    s.set_clip(old)
    _scrollbar(s, 'list')
    footer = pygame.Rect(LIST.x, LIST.bottom + 6, LIST_TRACK.right - LIST.x, 30)
    s.blit(_texture(footer.size, (26, 58, 65)), footer)
    message_count = _font(23).render(
        f'{len(_visible())} {"unread" if _ui_state.unread_only else "messages"}', True, CREAM)
    s.blit(message_count, message_count.get_rect(center=footer.center))

    m = _selected()
    delete_rect, close_rect = _footer_buttons(m)
    kind = m.get('kind', 'system') if m else 'system'
    if kind not in ('system','npc','notice','leaderboard','finance','spam','duel'):
        kind = 'system'
    art = None
    if m and m.get('artwork'):
        name = correspondence.copy.artwork_name(m['artwork'])
        if name:
            art = _art.load('assets/career/email/'+name, BODY.size)
    if art is None:
        art = _art.load('assets/career/email/message_'+kind+'.png', BODY.size)
    if art is None and kind == 'duel':
        art = _art.load('assets/career/email/message_system.png', BODY.size)
    if art is None:
        _skin(s, BODY, 'message', CREAM, (151, 161, 143))
    else:
        s.blit(art, BODY)
    if not m:
        _line(s, 'Select a message to read it.', BODY.x+18, BODY.y+22, INK, _font(26, True))
    else:
        _line(s, m['subject'], 578, 166, INK, _font(29, True), 605)
        _line(s, 'From: '+_sender(m), 578, 198, MUTED, _font(23), 610)
        if m.get('date'):
            _line(s, m['date'], 578, 218, MUTED, _font(19), 610)
        pygame.draw.line(s, (155, 165, 149), (578, 234), (1198, 234))
        font = _font()
        lines = _message_lines(m, font)
        step = font.get_linesize()+4
        offset = int(_ui_state.body_scroll)
        first = offset//step
        old = s.get_clip()
        s.set_clip(BODY_TEXT.clip(old))
        for i in range(first, min(len(lines), (offset+BODY_TEXT.height)//step+1)):
            _line(s, lines[i], BODY_TEXT.x, BODY_TEXT.y+i*step-offset, INK, font)
        s.set_clip(old)
        _scrollbar(s, 'body')
        _relationship(s, m)
        hover_label = None
        if m.get('kind') == 'duel':
            if m.get('duel_status') == 'pending':
                reason = _duel_unavailable(m)
                _button(s, REPLY[0], 'Accept duel', enabled=not reason)
                _button(s, REPLY[1], 'Decline')
                if reason:
                    _line(s, reason, REPLY[2].x, REPLY[2].y+8, _panel_ink(s, REPLY[2].x, REPLY[2].y+8), _font(19), REPLY[2].width)
            else:
                _line(s, 'Duel status: '+m.get('duel_status', 'Unavailable'), 560, 648, _panel_ink(s, 560, 648))
        elif m.get('replyable') and not m.get('reply'):
            for rect, (key, _, effect) in zip(REPLY, correspondence.REPLIES):
                label = correspondence.copy.reply_label(key, m)
                _button(s, rect, f'{label} ({effect:+d})')
                if state.game_mouse_pos and rect.collidepoint(state.game_mouse_pos):
                    hover_label = (rect, f'{label} | Relationship {effect:+d}')
        elif m.get('reply'):
            _line(s, 'Reply sent: '+correspondence.copy.reply_label(m['reply'], m), 560, 648, _panel_ink(s, 560, 648), width=650)
        _button(s, delete_rect, 'Delete', enabled=m.get('duel_status') != 'started')
        if hover_label:
            rect, label = hover_label
            font = _font(21)
            lines = wrap(label, font, 560)
            width = max(font.size(line)[0] for line in lines)+20
            height = len(lines)*font.get_linesize()+14
            box = pygame.Rect(max(BODY.left, min(rect.centerx-width//2, BODY.right-width)), rect.y-height-6, width, height)
            pygame.draw.rect(s, CREAM, box, border_radius=4)
            pygame.draw.rect(s, TEAL, box, 1, border_radius=4)
            for i, line in enumerate(lines):
                _line(s, line, box.x+10, box.y+7+i*font.get_linesize(), font=font)
    _button(s, close_rect, 'Close')
    if m and _ui_state.confirm == m['id']:
        _draw_confirmation(s, m)
    if _ui_state.subscriptions_open:
        _draw_subscriptions(s)


def _filter(unread_only, read_only=False):
    _ui_state.unread_only = unread_only
    _ui_state.read_only = read_only
    _ui_state.list_scroll = _ui_state.list_target = 0.
    _ui_state.drag = None


def _set_query(value):
    _ui_state.query = value[:200]
    _filter(_ui_state.unread_only, _ui_state.read_only)


def _mark_all_read():
    changed = False
    for message in inbox.visible(state):
        if not message['read']:
            message['read'] = True
            changed = True
    if changed:
        _invalidate()
        _filter(_ui_state.unread_only, _ui_state.read_only)
        _save()


def _wheel_area(pos):
    return 'list' if pos is not None and pos[0] < BODY.left else 'body'


def _subscription_rows():
    y = 152
    result = []
    for heading, items in mail_subscriptions.GROUPS:
        y += 37
        for key, label, tooltip in items:
            result.append((key, label, tooltip, pygame.Rect(365, y, 605, 32)))
            y += 37
        y += 8
    return result


def _draw_subscriptions(s):
    overlay = pygame.Surface(s.get_size(), pygame.SRCALPHA)
    overlay.fill((0, 0, 0, 195))
    s.blit(overlay, (0, 0))
    _skin(s, SUB_PANEL, 'panel', (23, 46, 52), GOLD)
    _line(s, "Subscriptions", 360, 85, GOLD, _font(35, True))
    _line(s, "Uncheck to hide emails. Email events will still occur, just in the background.",
          362, 125, CREAM, _font(19))
    prefs = mail_subscriptions.normalize(state.career_mail_subscriptions)
    mouse = state.game_mouse_pos
    hovered = None
    y = 152
    for heading, items in mail_subscriptions.GROUPS:
        _line(s, heading, 360, y, GOLD, _font(25, True))
        y += 37
        for key, label, tooltip in items:
            rect = pygame.Rect(365, y, 605, 32)
            check = pygame.Rect(rect.x, rect.y+5, 21, 21)
            pygame.draw.rect(s, CREAM, check, border_radius=3)
            if prefs[key]:
                pygame.draw.line(s, TEAL, (check.x+4, check.y+10), (check.x+9, check.y+16), 3)
                pygame.draw.line(s, TEAL, (check.x+9, check.y+16), (check.x+18, check.y+4), 3)
            _line(s, label, 398, y+2, CREAM, _font(21))
            info = pygame.Rect(946, y+5, 23, 23)
            pygame.draw.circle(s, GOLD, info.center, 10, 2)
            question_font = _font(19, True)
            question_surface = question_font.render('?', True, GOLD)
            visible = question_surface.get_bounding_rect()
            if visible.width and visible.height:
                s.blit(question_surface, (
                    info.centerx - visible.centerx,
                    info.centery - visible.centery,
                ))
            if mouse is not None and info.collidepoint(mouse):
                hovered = (tooltip, y)
            y += 37
        y += 8
    _button(s, SUB_ALL, "Select all")
    _button(s, SUB_NONE, "Clear all")
    _button(s, SUB_CLOSE, "Done")
    if hovered:
        tip, y = hovered
        font = _font(19)
        width = min(620, max(260, font.size(tip)[0]+24))
        rect = pygame.Rect(350, min(y+29, 600), width, 38)
        pygame.draw.rect(s, CREAM, rect, border_radius=5)
        pygame.draw.rect(s, GOLD, rect, 2, border_radius=5)
        _line(s, tip, rect.x+12, rect.y+9, INK, font, rect.width-24)


def _handle_subscriptions(event, pos):
    if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
        _ui_state.subscriptions_open = False
        return
    if event.type != pygame.MOUSEBUTTONDOWN or event.button != 1 or pos is None:
        return
    if SUB_CLOSE.collidepoint(pos):
        _ui_state.subscriptions_open = False
        return
    prefs = mail_subscriptions.normalize(state.career_mail_subscriptions)
    if SUB_ALL.collidepoint(pos):
        prefs = {key: True for key in prefs}
    elif SUB_NONE.collidepoint(pos):
        prefs = {key: False for key in prefs}
    else:
        for key, label, tooltip, rect in _subscription_rows():
            if rect.collidepoint(pos):
                prefs[key] = not prefs[key]
                break
        else:
            return
    state.career_mail_subscriptions = prefs
    if state.career_inbox_selected and not any(m['id'] == state.career_inbox_selected for m in inbox.visible(state)):
        state.career_inbox_selected = None
    _invalidate()
    _save()

def handle_event(event):
    pos = state.game_mouse_pos
    if _ui_state.subscriptions_open:
        _handle_subscriptions(event, pos)
        return
    m = _selected()
    delete_rect, close_rect = _footer_buttons(m)
    if _ui_state.confirm:
        if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
            _ui_state.confirm = None
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1 and pos is not None:
            if NO.collidepoint(pos):
                _ui_state.confirm = None
            elif YES.collidepoint(pos):
                if m and inbox.delete(state, m['id']):
                    state.career_inbox_selected = None
                    _invalidate()
                    _save()
                _ui_state.confirm = None
        return
    if event.type == pygame.KEYDOWN:
        if _ui_state.search_focus:
            if event.key in (pygame.K_ESCAPE, pygame.K_RETURN, pygame.K_KP_ENTER):
                _ui_state.search_focus = False
            elif event.key == pygame.K_BACKSPACE:
                _set_query(_ui_state.query[:-1])
            elif getattr(event, 'unicode', '').isprintable():
                _set_query(_ui_state.query + event.unicode)
            return
        if event.key == pygame.K_ESCAPE:
            state.career_inbox_open = False
        elif event.key in (pygame.K_UP, pygame.K_DOWN, pygame.K_PAGEUP, pygame.K_PAGEDOWN):
            area = _wheel_area(pos)
            step = ROW_STEP if area == 'list' else _font().get_linesize()+4
            distance = step*3 if event.key in (pygame.K_UP, pygame.K_DOWN) else (LIST.height if area=='list' else BODY_TEXT.height)
            _move(area, -distance if event.key in (pygame.K_UP, pygame.K_PAGEUP) else distance)
        return
    if event.type == pygame.MOUSEWHEEL:
        area = _wheel_area(pos)
        _move(area, -event.y*(ROW_STEP*2 if area=='list' else (_font().get_linesize()+4)*3))
        return
    if event.type == pygame.MOUSEBUTTONUP and event.button == 1:
        _ui_state.drag = None
        return
    if event.type in (pygame.WINDOWFOCUSLOST, pygame.WINDOWLEAVE):
        _ui_state.search_focus = False
        _ui_state.drag = None
        return
    if event.type == pygame.MOUSEMOTION and _ui_state.drag and pos is not None:
        area, offset = _ui_state.drag
        _drag_to(area, pos[1], offset)
        return
    if event.type != pygame.MOUSEBUTTONDOWN or pos is None:
        return
    if event.button in (4, 5):
        area = _wheel_area(pos)
        _move(area, (-1 if event.button==4 else 1)*(ROW_STEP*2 if area=='list' else (_font().get_linesize()+4)*3))
        return
    if event.button != 1:
        return
    _ui_state.search_focus = SEARCH.collidepoint(pos)
    if _ui_state.search_focus:
        return
    if SETTINGS.collidepoint(pos):
        _ui_state.subscriptions_open = True
        _ui_state.search_focus = False
        return
    if CLEAR.collidepoint(pos):
        _set_query('')
        return
    if MARK_ALL.collidepoint(pos):
        _mark_all_read()
        return
    if READ.collidepoint(pos):
        _filter(False, True)
        return
    for area, track in (('list', LIST_TRACK), ('body', BODY_TRACK)):
        if track.collidepoint(pos) and _max_scroll(area):
            thumb = _thumb(area)
            offset = pos[1]-thumb.y if thumb.collidepoint(pos) else thumb.height//2
            _ui_state.drag = (area, offset)
            _drag_to(area, pos[1], offset)
            return
    if close_rect.collidepoint(pos):
        state.career_inbox_open = False
    elif ALL.collidepoint(pos):
        _filter(False)
    elif UNREAD.collidepoint(pos):
        _filter(True)
    elif m and delete_rect.collidepoint(pos) and m.get('duel_status') != 'started':
        _ui_state.confirm = m['id']
    elif LIST.collidepoint(pos):
        for rect, row in _rows():
            if rect.collidepoint(pos):
                _select(row)
                break
    elif m and m.get('kind') == 'duel' and m.get('duel_status') == 'pending':
        if REPLY[0].collidepoint(pos) and not _duel_unavailable(m):
            _launch_duel(m)
        elif REPLY[1].collidepoint(pos) and duels.decline(state, m):
            _save()
    elif m and m.get('replyable') and not m.get('reply'):
        for rect, option in zip(REPLY, correspondence.REPLIES):
            if rect.collidepoint(pos):
                if correspondence.reply(state, m['id'], option[0]):
                    _invalidate()
                    sounds.audio.play_sound('button_click')
                    _save()
                return


def _launch_duel(m):
    from solitaireplus.npc.manager import NPCS
    from solitaireplus.games.cards import score_four_screen as sf
    from solitaireplus.app import state_names
    npc = next((n for n in NPCS if str(n.get('id')) == m.get('sender_id')),None)
    if npc is None or state.guest_mode or state.current_profile_slot is None or state.career_cash < m.get('wager',0):
        hub.career_hub_controls.show_message('Duel unavailable: check funds, opponent and save slot.',pygame.time.get_ticks()); return
    if duels.npc_balance(state,npc) < m.get('wager',0):
        hub.career_hub_controls.show_message('Opponent cannot afford this wager.',pygame.time.get_ticks()); return
    if m.get("duel_game") == "solitaire":
        _launch_solitaire_duel(m, npc); return
    if m.get("duel_game") in ('texas_holdem', 'five_card_draw', 'seven_card_stud'):
        _launch_poker_duel(m, npc); return
    previous = (state.career_cash,copy.deepcopy(state.career_mail_state),dict(m))
    if not duels.accept(state,m,npc): return
    try:
        sf.score_four_game.start_competitive_session(skill_tier=npc.get('skill_tier','mid'),rating=npc.get('career_ratings',{}).get('score_four'))
        if not career_saving.auto_save_career(accept_recovery=True): raise OSError('Save unavailable')
    except Exception:
        state.career_cash,state.career_mail_state,old = previous; m.clear(); m.update(old)
        hub.career_hub_controls.show_message('Duel could not start or save.',pygame.time.get_ticks()); return
    sf.score_four_game.duel_id=m['id']; sf.score_four_game.duel_wager=m['wager']
    state.score_four_opponent_npc=npc
    state.career_inbox_open=False; state.current_state=state_names.STATE_SCORE_FOUR


def _launch_solitaire_duel(m, npc):
    from solitaireplus.career.events import event_screen
    from solitaireplus.games.solitaire import head_to_head_screen
    from solitaireplus.app import state_names
    previous = (state.career_cash, copy.deepcopy(state.career_mail_state), dict(m))
    old_selection = (state.head_to_head_opponents, state.head_to_head_selected_index)
    if not duels.accept(state, m, npc): return
    try:
        state.head_to_head_opponents = [npc]
        state.head_to_head_selected_index = 0
        state.head_to_head_force_verified = True
        try:
            started = event_screen.begin_selected_head_to_head_race()
        finally:
            state.head_to_head_force_verified = False
        if not started:
            raise RuntimeError('Race unavailable')
        event_screen.head_to_head_race.duel_id = m['id']
        if not career_saving.auto_save_career(accept_recovery=True): raise OSError('Save unavailable')
    except Exception:
        state.career_cash, state.career_mail_state, old = previous
        m.clear(); m.update(old)
        head_to_head_screen.restore_head_to_head_game_settings()
        event_screen.head_to_head_race.reset()
        state.head_to_head_opponents, state.head_to_head_selected_index = old_selection
        state.current_game_mode = 'career'
        state.current_state = state_names.STATE_CAREER_HUB
        state.career_event_has_activity = False
        hub.career_hub_controls.show_message('Duel could not start or save.', pygame.time.get_ticks()); return
    state.career_event_entry = None
    state.career_inbox_open = False



def _launch_poker_duel(m, npc):
    from solitaireplus.games.poker import holdem_screen, five_card_draw_screen, seven_card_stud_screen
    from solitaireplus.app import state_names
    starters = {"texas_holdem": holdem_screen.start_texas_holdem_session,
                "five_card_draw": five_card_draw_screen.start_five_card_draw_session,
                "seven_card_stud": seven_card_stud_screen.start_seven_card_stud_session}
    previous = (state.career_cash, copy.deepcopy(state.career_mail_state), dict(m))
    if not duels.accept(state, m, npc): return
    try:
        if not starters[m['duel_game']](starting_stack=m['wager'], opponents=[npc], duel_id=m['id']):
            raise RuntimeError('Poker duel unavailable')
        if not career_saving.auto_save_career(accept_recovery=True): raise OSError('Save unavailable')
    except Exception:
        state.career_cash, state.career_mail_state, original = previous
        m.clear(); m.update(original)
        state.current_state = state_names.STATE_CAREER_HUB
        state.career_event_has_activity = False
        hub.career_hub_controls.show_message('Duel could not start or save.', pygame.time.get_ticks()); return
    state.career_event_entry = None
    state.career_event_has_activity = False
    state.career_inbox_open = False
