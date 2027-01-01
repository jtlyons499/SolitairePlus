"""Career-only article authoring controls. Preview never mutates history."""
import json
from types import SimpleNamespace
from pathlib import Path
import pygame
from solitaireplus.app import state, state_names
from solitaireplus.app.lazy import lazy
from solitaireplus.career import tabloid, correspondence, press_triggers, career_saving
from solitaireplus.debug.menu import show_debug_message
window = lazy("solitaireplus.app.window")
_ui = SimpleNamespace(open=False, index=0, scroll=0, notice="", confirm=False, hits=[])

def is_open(): return _ui.open

def library():
    try:
        data = json.loads((Path(__file__).resolve().parents[2]/"data/tabloid_articles.json").read_text(encoding="utf-8-sig"))
        rows = data["articles"] + [data["final_article"]]
        if not all(isinstance(r,dict) and isinstance(r.get("id"),str) and isinstance(r.get("headline"),str) and (isinstance(r.get("body"),str) or isinstance(r.get("body"),list) and all(isinstance(p,str) for p in r["body"])) for r in rows): return []
        return rows
    except (OSError, ValueError, TypeError, KeyError): return []

def open_tools():
    if (state.debug_previous_state != state_names.STATE_CAREER_HUB or state.guest_mode or state.current_profile_slot is None or not correspondence.active(state)):
        show_debug_message("Open F10 from a saved career hub.")
        return
    _ui.open, _ui.index, _ui.scroll, _ui.notice, _ui.confirm = True, 0, 0, "", False

def apply(action):
    history = tabloid.archive(state)
    triggers = correspondence.data(state).setdefault("press_triggers",press_triggers.normalize(None))
    if action == "publish":
        article = tabloid.publish(state, [], force=True)
        if article is None:
            _ui.notice = "No publication: closed tabloid or invalid library."
            return
        triggers["pending"] = False
        _ui.notice = "Published: " + article["headline"]
    elif action == "cooldown":
        if history: history[0]["next_day"] = state.career_day
        _ui.notice = "Cooldown cleared; normal triggers still required."
    elif action == "reopen":
        history[:] = [r for r in history if r["template"] != "tabloid_shutdown"]
        _ui.notice = "Shutdown removed. Previously published issues retained."
    elif action == "reset":
        if not _ui.confirm:
            _ui.confirm = True
            _ui.notice = "Click Reset History again to erase all published issues."
            return
        history.clear()
        triggers["pending"] = False
        _ui.notice = "Archive cleared."
    _ui.confirm = False
    career_saving.auto_save_career()

def handle_event(event):
    if event.type == pygame.KEYDOWN and event.key in (pygame.K_ESCAPE,pygame.K_F10):
        _ui.open = False
    elif event.type == pygame.MOUSEWHEEL:
        _ui.scroll = max(0,_ui.scroll-event.y*3)
    elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1 and state.game_mouse_pos is not None:
        for rect, action in _ui.hits:
            if not rect.collidepoint(state.game_mouse_pos): continue
            if action != "reset": _ui.confirm = False
            if action == "close": _ui.open = False
            elif action == "prev": _ui.index=max(0,_ui.index-1); _ui.scroll=0
            elif action == "next": _ui.index=min(max(0,len(library())-1),_ui.index+1); _ui.scroll=0
            elif action == "up": _ui.scroll=max(0,_ui.scroll-5)
            elif action == "down": _ui.scroll+=5
            else: apply(action)
            break

def draw():
    if not _ui.open: return
    surface=window.game_surface
    surface.fill((28,34,43)); _ui.hits=[]
    font=pygame.font.Font(None,26); small=pygame.font.Font(None,22)
    def text(value,x,y,f=font): surface.blit(f.render(str(value),True,(235,235,235)),(x,y))
    def button(label,x,y,w,action):
        rect=pygame.Rect(x,y,w,38); pygame.draw.rect(surface,(65,83,105),rect,border_radius=5)
        text(label,x+8,y+8,small); _ui.hits.append((rect,action))
    text("PUBLIC RELATIONS | THE SCANDAL SCRIBE",55,30)
    rows=library(); history=tabloid.archive(state); seen={r["template"] for r in history}
    pending=correspondence.data(state).get("press_triggers",{}).get("pending",False)
    remaining=sum(r["id"] not in seen and r["id"]!="tabloid_shutdown" for r in rows)
    cooldown=max(0,history[0].get("next_day",state.career_day)-state.career_day) if history else 0
    text(f"Published: {len(history)}   Remaining: {remaining}   Unread: {sum(not r.get('read') for r in history)}   Cooldown: {cooldown} days   Pending: {pending}   Closed: {'tabloid_shutdown' in seen}",55,75,small)
    for i,(label,action) in enumerate((("Publish Next Article","publish"),("Reset Cooldown","cooldown"),("Reopen Tabloid","reopen"),("Reset History","reset"))): button(label,55+i*310,110,290,action)
    text("ARTICLE PREVIEW (does not publish)",55,175)
    if rows:
        r=rows[min(_ui.index,len(rows)-1)]
        text(f"{min(_ui.index+1,len(rows))}/{len(rows)} | {r['id']} | {'Published' if r['id'] in seen else 'Unpublished'}",55,210,small)
        panel=pygame.Rect(55,245,1250,340); pygame.draw.rect(surface,(45,52,62),panel)
        body=r['body'] if isinstance(r['body'],str) else '\n\n'.join(r['body'])
        lines=[]
        for para in (r['headline']+'\n'+str(r.get('author',''))+'\n\n'+body).split('\n'):
            line=''
            for word in para.split():
                candidate=(line+' '+word).strip()
                if line and font.size(candidate)[0]>1210: lines.append(line); line=word
                else: line=candidate
            lines.append(line)
        _ui.scroll=min(_ui.scroll,max(0,len(lines)-13))
        old=surface.get_clip(); surface.set_clip(panel)
        for i,line in enumerate(lines[_ui.scroll:_ui.scroll+14]): text(line,70,255+i*24)
        surface.set_clip(old)
    else: text("Invalid or missing article library.",55,245)
    for i,(label,action) in enumerate((("Previous","prev"),("Next","next"),("Scroll Up","up"),("Scroll Down","down"))): button(label,55+i*200,605,185,action)
    text(_ui.notice[:115],55,660,small)
    button("Close Tools",1050,700,255,"close")
