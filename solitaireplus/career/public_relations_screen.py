import json
import math
from pathlib import Path
import pygame
from solitaireplus.app import state, state_names
from solitaireplus.app.lazy import lazy
from solitaireplus.career import sponsors, fans, career_saving, web_pages
window = lazy("solitaireplus.app.window")
from types import SimpleNamespace as _RuntimeNamespace

_runtime_state = _RuntimeNamespace()
_runtime_state._tab = 0
_runtime_state._sub = "overview"
_runtime_state._disclaimer = False
_runtime_state._disclaimer_seen = False
_runtime_state._page = 0
_runtime_state._duration = 1
_runtime_state._actions = []
_runtime_state._notice = ""
_runtime_state._sponsor_profile = None
_runtime_state._sponsor_scroll = 0
_runtime_state._sponsor_max = 0
_runtime_state._star_sort = "fans"
_runtime_state._star_query = ""
_runtime_state._star_focus = False
_runtime_state._press_scroll = 0
_runtime_state._home_scroll = 0
_runtime_state._home_max = 0
_runtime_state._resume_star = False
_search_rect = pygame.Rect(570, 211, 540, 32)

def enter():
    _runtime_state._sponsor_profile = None
    _runtime_state._sponsor_scroll = 0
    _runtime_state._sub = "overview"
    _runtime_state._disclaimer = False
    _runtime_state._home_scroll = _runtime_state._home_max = 0
    _runtime_state._press_scroll = 0
    _runtime_state._star_focus = False
    if _runtime_state._resume_star:
        _runtime_state._resume_star = False
        _runtime_state._tab = 2
        return
    _runtime_state._tab, _runtime_state._page, _runtime_state._duration, _runtime_state._notice = 0, 0, 1, ""
    _runtime_state._star_sort, _runtime_state._star_query = "fans", ""

def resume_star():
    _runtime_state._resume_star = True

def draw():
    _runtime_state._actions = []
    surface = window.game_surface
    surface.fill((225,232,240))
    web_pages.draw_career_browser_header("PublicRelations.ug")
    from solitaireplus.ui.typefaces import make_ui_font
    font = pygame.font.SysFont("Arial", 22, bold=True)
    small = pygame.font.SysFont("Arial", 19, bold=True)
    heading = make_ui_font("clean", 30, True)
    body = pygame.font.SysFont("Arial", 21)
    name_font = make_ui_font("clean", 28, True)
    def text(value,x,y,f=font):
        surface.blit(f.render(str(value),True,(25,35,48)),(x,y))
    def button(label,x,y,w,h,action,enabled=True):
        rect=pygame.Rect(x,y,w,h)
        pygame.draw.rect(surface,(48,91,75) if enabled else (115,120,125),rect)
        surface.blit(small.render(label,True,(255,255,255)),small.render(label,True,(255,255,255)).get_rect(center=rect.center))
        if enabled: _runtime_state._actions.append((rect,action))
    def wrapped(value,x,y,width,f=None):
        f = f or body
        line=""
        for word in str(value).split():
            trial=(line+" "+word).strip()
            if f.size(trial)[0]>width and line:
                text(line,x,y,f); y+=f.get_linesize()+5; line=word
            else: line=trial
        if line: text(line,x,y,f)
        return y+f.get_linesize()+5
    trait=fans.get_player_public_appeal_trait(state.career_fan_trend,current_day=state.career_day)
    rows=sponsors.ledger(state)
    active=[r for r in rows if r["status"]=="active"]
    text("PublicRelations.ug",80,78,make_ui_font("clean",42,True))
    text(f"Public Appeal: {trait.replace('_',' ').title()}    Fans: {state.career_fans:,}    Fan gains: {dict(camera_shy='-15%',reserved='-5%',steady='0%',charming='+10%',magnetic='+20%')[trait]}    Monthly income: ${sum(r['pay'] for r in active):,}",80,125)
    from solitaireplus.career import tabloid
    def navigation_tab(label, x, y, w, h, action, selected, unread=False):
        rect = pygame.Rect(x, y, w, h)
        fill = (48, 91, 75)
        ink = (255, 255, 255)
        if unread:
            pulse = (1 + math.sin(pygame.time.get_ticks() * math.tau / 1800)) / 2
            strength = 0.35 + 0.65 * pulse
            fill = tuple(round(a + (b - a) * strength) for a, b in zip(fill, (255, 215, 45)))
            ink = (25, 35, 48)
        pygame.draw.rect(surface, fill, rect)
        if selected:
            pygame.draw.rect(surface, (255, 215, 45), rect, 3)
        rendered = small.render(label, True, ink)
        surface.blit(rendered, rendered.get_rect(center=rect.center))
        if not selected:
            _runtime_state._actions.append((rect, action))
    has_unread = tabloid.unread(state)
    for i, label in enumerate(("Narci PR", "The Scandal Scribe", "Star Tracker")):
        target = (0, 3, 2)[i]
        selected = target == _runtime_state._tab or (target == 0 and _runtime_state._tab == 1)
        navigation_tab(label, 80 + i * 400, 165, 385, 38, ("tab", target), selected, target == 3 and has_unread)
    if _runtime_state._tab in (0, 1, 3):
        choices = (("Overview", "overview"), ("Employees", "employees"), ("Contracts", "contracts")) if _runtime_state._tab in (0, 1) else (("Articles / Archive", "articles"), ("Employees", "employees"), ("Disclaimer", "disclaimer"))
        for i, (label, key) in enumerate(choices):
            navigation_tab(label, 80 + i * 245, 211, 235, 30, ("sub", key), key == _runtime_state._sub)
    if _runtime_state._tab==0 or (_runtime_state._tab==3 and _runtime_state._sub=="employees"):
        filename="public_relations.json" if _runtime_state._tab==0 else "scandal_scribe.json"
        try: content=json.loads((Path(__file__).resolve().parents[2]/"data"/filename).read_text(encoding="utf-8-sig"))
        except (OSError,ValueError): content={}
        panel=pygame.Rect(80,250,1190,410)
        def paragraphs(value):
            values=value if isinstance(value,list) else [value]
            return "\n\n".join(str(v) for v in values if isinstance(v,str)).split("\n")
        from solitaireplus.npc.game_portraits import get_npc_portrait_surface
        def layout(offset, render):
            y=260-offset
            def lines(value, f, width):
                result=[]
                for paragraph in paragraphs(value):
                    if not paragraph.strip():
                        result.append(None); continue
                    line=""
                    for word in paragraph.split():
                        trial=(line+" "+word).strip()
                        if f.size(trial)[0]>width and line:
                            result.append(line); line=word
                        else: line=trial
                    if line: result.append(line)
                return result
            def height(items,f):
                return sum(12 if line is None else f.get_linesize()+4 for line in items)
            def block(items,x,y,f,color,center=False):
                for line in items:
                    if line is None: y+=12; continue
                    if render:
                        image=f.render(line,True,color)
                        surface.blit(image,(x-image.get_width()//2 if center else x,y))
                    y+=f.get_linesize()+4
                return y
            if _runtime_state._sub=="overview":
                intro=lines(content.get("company_intro",[]),heading,1100)
            else: intro=[]
            if _runtime_state._sub=="overview":
                banner_h=height(intro,heading)+40
                if render: pygame.draw.rect(surface,(41,78,67),pygame.Rect(90,y,1150,banner_h),border_radius=8)
                block(intro,665,y+20,heading,(255,255,255),True)
                return y+banner_h+20
            if render: text("Meet Our Team",105,y,heading)
            y+=heading.get_linesize()+14
            for employee in content.get("employees",[]):
                if not isinstance(employee,dict): continue
                name=str(employee.get("name",""))
                items=lines(employee.get("bio",""),body,970)
                card_h=max(120,name_font.get_linesize()+12+height(items,body)+28)
                rect=pygame.Rect(90,y,1150,card_h)
                if render and rect.colliderect(panel):
                    pygame.draw.rect(surface,(250,252,253),rect,border_radius=6)
                    portrait_rect=pygame.Rect(105,y+12,96,96)
                    pygame.draw.rect(surface,(215,225,224),portrait_rect,border_radius=4)
                    npc={"id":("narci_pr:" if _runtime_state._tab==0 else "scandal_scribe:")+str(employee.get("id",name)),"name":name,"age":employee.get("age",35)}
                    if isinstance(employee.get("avatar"),dict): npc["avatar"]=employee["avatar"]
                    portrait=get_npc_portrait_surface(npc,96)
                    if portrait is not None: surface.blit(portrait,portrait_rect.topleft)
                    else:
                        initials="".join(part[0] for part in name.split()[:2])
                        image=heading.render(initials,True,(41,78,67))
                        surface.blit(image,image.get_rect(center=portrait_rect.center))
                    text(name,220,y+12,name_font)
                    block(items,220,y+24+name_font.get_linesize(),body,(25,35,48))
                y+=card_h+12
            return y
        _runtime_state._home_max=max(0,layout(0,False)-panel.bottom)
        _runtime_state._home_scroll=min(_runtime_state._home_max,max(0,_runtime_state._home_scroll))
        previous_clip=surface.get_clip()
        surface.set_clip(panel.clip(previous_clip))
        try: layout(_runtime_state._home_scroll,True)
        finally: surface.set_clip(previous_clip)
        if _runtime_state._home_max:
            button("Scroll up",900,675,150,30,("home_scroll",-100),_runtime_state._home_scroll>0)
            button("Scroll down",1060,675,180,30,("home_scroll",100),_runtime_state._home_scroll<_runtime_state._home_max)
            track=pygame.Rect(1255,255,8,400)
            pygame.draw.rect(surface,(180,190,200),track)
            thumb=max(24,int(track.height*panel.height/(panel.height+_runtime_state._home_max)))
            pygame.draw.rect(surface,(48,91,75),pygame.Rect(track.x,track.y+int((track.height-thumb)*_runtime_state._home_scroll/_runtime_state._home_max),track.width,thumb))
    elif _runtime_state._tab==1:
        text(f"Active contracts: {len(active)}/{sponsors.MAX_ACTIVE}",80,250)
        for i,r in enumerate(active):
            y = 280+i*25
            text(f"{r['name']} | ${r['pay']:,}/mo | {max(0,r['end']-sponsors.month(state))} months remaining | Paid ${r.get('total_paid',0):,}",80,y,small)
            _runtime_state._actions.append((pygame.Rect(80,y,small.size(r['name'])[0],25),("sponsor_profile",r['sponsor'])))
            pygame.draw.line(surface,(48,91,75),(80,y+small.get_height()),(80+small.size(r['name'])[0],y+small.get_height()))
        text("Available contracts",80,335)
        for i,d in enumerate(sponsors.DURATIONS): navigation_tab(f"{d} month(s)",560+i*130,325,120,30,("duration",d),d==_runtime_state._duration)
        text(f"Selected: {_runtime_state._duration} month(s)",960,335,small)
        offers=sponsors.offers(state)
        for i,r in enumerate(offers[_runtime_state._page*4:_runtime_state._page*4+4]):
            y=370+i*60
            label = r['name']
            text(label,80,y)
            name_width = min(980,font.size(r['name'])[0])
            pygame.draw.line(surface,(48,91,75),(80,y+font.get_height()),(80+name_width,y+font.get_height()))
            _runtime_state._actions.append((pygame.Rect(80,y,name_width,25),("sponsor_profile",r['id'])))
            terms=r['terms']; t=terms.get(trait)
            req=f"{t['fans']:,} fans required" if t else f"Charming: {terms['charming']['fans']:,} / Magnetic: {terms['magnetic']['fans']:,} fans"
            text(req+ (f" | ${r['pay']:,}/mo" if t else ""),80,y+25,small)
            button("Sign" if r['available'] else "Unavailable",1080,y,170,38,("sign",r['id']),r['available'])
        button("Previous",80,625,130,32,("page",-1),_runtime_state._page>0)
        button("Next",220,625,130,32,("page",1),(_runtime_state._page+1)*4<len(offers))
        text(f"Lifetime sponsorship payments: ${sum(r.get('total_paid',0) for r in rows):,}",400,630,small)
    elif _runtime_state._tab==2:
        from solitaireplus.career.leaderboard_engine import get_career_leaderboard
        from solitaireplus.career.star_tracker import ranked_rows
        all_rows, popularity = ranked_rows(get_career_leaderboard(), trait, _runtime_state._star_sort, _runtime_state._star_query)
        text(f"Your popularity rank: #{popularity}",80,220)
        pygame.draw.rect(surface,(255,255,255),_search_rect,border_radius=4)
        pygame.draw.rect(surface,(48,91,75) if _runtime_state._star_focus else (110,120,130),_search_rect,2,border_radius=4)
        shown=_runtime_state._star_query
        while shown and small.size(shown)[0]>_search_rect.width-24: shown=shown[1:]
        label=shown or ("" if _runtime_state._star_focus else "Search players...")
        surface.blit(small.render(label,True,(25,35,48) if shown else (110,120,130)),(_search_rect.x+10,_search_rect.y+7))
        if _runtime_state._star_focus and pygame.time.get_ticks()%1000<500:
            x=_search_rect.x+10+small.size(shown)[0]
            pygame.draw.line(surface,(25,35,48),(x,_search_rect.y+6),(x,_search_rect.bottom-6),2)
        _runtime_state._actions.append((_search_rect,("focus",None)))
        for i,(key,label) in enumerate((("fans","Fans"),("appeal","Public Appeal"),("rating","Global Rating"))):
            button(label,80+i*205,250,195,32,("sort",key),key!=_runtime_state._star_sort)
        button("Clear search",720,250,150,32,("clear",None),bool(_runtime_state._star_query))
        for label,x in (("Rank",85),("Name",165),("Fans",620),("Appeal",810),("Rating",1020)):
            text(label,x,295,small)
        for i,r in enumerate(all_rows[_runtime_state._page*8:_runtime_state._page*8+8]):
            y=325+i*35
            if r.get("is_player"): pygame.draw.rect(surface,(185,218,199),pygame.Rect(80,y-3,1190,32))
            text(r["rank"],85,y,small)
            name=str(r["name"])
            while small.size(name)[0]>435: name=name[:-1]
            text(name,165,y,small)
            text(f"{r['fans']:,}",620,y,small)
            text(r["public_appeal"].replace("_"," ").title(),810,y,small)
            text(f"{r['rating']:,}",1020,y,small)
            button("Bio",1145,y-3,110,32,("bio",r))
        button("Previous",80,625,130,32,("page",-1),_runtime_state._page>0)
        button("Next",220,625,130,32,("page",1),(_runtime_state._page+1)*8<len(all_rows))
        text(f"Page {_runtime_state._page+1} / {max(1,(len(all_rows)+7)//8)} | {len(all_rows)} results",400,630,small)
    else:
        from solitaireplus.career import tabloid
        articles=tabloid.archive(state)
        text("The Scandal Scribe | Archive",80,250)
        if not articles:
            text("No issues published yet.",80,285)
        else:
            article=articles[min(_runtime_state._page,len(articles)-1)]
            tabloid.resolve_article(state, article)
            if not _runtime_state._disclaimer: article["read"]=True
            text(f"{article['date']} | {'Latest issue' if _runtime_state._page==0 else 'Archive'}",80,280,small)
            panel=pygame.Rect(80,310,1190,300)
            pygame.draw.rect(surface,(250,250,250),panel)
            previous_clip=surface.get_clip()
            surface.set_clip(panel)
            y=wrapped(article["headline"],95,320-_runtime_state._press_scroll*23,1150,heading)+12
            if article.get("author"): y=wrapped(article["author"],95,y,1150)+8
            for paragraph in article["body"].split("\n"):
                y=wrapped(paragraph,95,y,1150) if paragraph else y+12
            surface.set_clip(previous_clip)
            button("Newer",80,625,130,32,("page",-1),_runtime_state._page>0)
            button("Older",220,625,130,32,("page",1),_runtime_state._page+1<len(articles))
            text(f"Issue {_runtime_state._page+1} of {len(articles)}",380,630,small)
            button("Scroll up",900,625,150,32,("press_scroll",-5),_runtime_state._press_scroll>0)
            button("Scroll down",1060,625,180,32,("press_scroll",5),y>610)
    text(_runtime_state._notice,80,675,small)
    button("Back to Career",533,715,300,45,("back",None))
    if _runtime_state._sponsor_profile is not None:
        _runtime_state._actions.clear()
        shade=pygame.Surface(surface.get_size(),pygame.SRCALPHA)
        shade.fill((0,0,0,150)); surface.blit(shade,(0,0))
        pygame.draw.rect(surface,(250,252,253),pygame.Rect(230,150,890,530),border_radius=10)
        row=next((r for r in sponsors.catalog() if r['id']==_runtime_state._sponsor_profile),None)
        text("Sponsor profile",260,170,heading)
        panel=pygame.Rect(260,225,830,375)
        entries=[]
        if row is None:
            entries.append(("Sponsor details unavailable.",body))
        else:
            entries.extend([(row['name'],name_font),(f"Tier {row['tier']}",font)])
            for appeal in ("charming","magnetic"):
                term=row['terms'][appeal]
                entries.append((f"{appeal.title()}: {term['fans']:,} fans | ${term['pay']:,}/month",small))
            description=row.get('description','')
            entries.append(("",body))
            for paragraph in (description if isinstance(description,list) else str(description).splitlines()):
                entries.append((str(paragraph),body))
        lines=[]
        for value,f in entries:
            line=""
            for word in value.split():
                trial=(line+" "+word).strip()
                if line and f.size(trial)[0]>panel.width-20:
                    lines.append((line,f)); line=word
                else: line=trial
                while line and f.size(line)[0]>panel.width-20:
                    cut=1
                    while cut<len(line) and f.size(line[:cut+1])[0]<=panel.width-20: cut+=1
                    lines.append((line[:cut],f)); line=line[cut:]
            lines.append((line,f))
        _runtime_state._sponsor_max=max(0,sum(f.get_linesize()+6 for _,f in lines)-panel.height)
        _runtime_state._sponsor_scroll=max(0,min(_runtime_state._sponsor_scroll,_runtime_state._sponsor_max))
        clip=surface.get_clip(); surface.set_clip(panel.clip(clip))
        try:
            y=panel.y-_runtime_state._sponsor_scroll
            for line,f in lines:
                if line: text(line,panel.x,y,f)
                y+=f.get_linesize()+6
        finally: surface.set_clip(clip)
        button("Scroll up",260,620,145,35,("sponsor_scroll",-90),_runtime_state._sponsor_scroll>0)
        button("Scroll down",415,620,155,35,("sponsor_scroll",90),_runtime_state._sponsor_scroll<_runtime_state._sponsor_max)
        button("Close",900,620,190,35,("sponsor_close",None))
    if _runtime_state._disclaimer:
        _runtime_state._actions.clear()
        shade=pygame.Surface(surface.get_size(),pygame.SRCALPHA)
        shade.fill((0,0,0,150)); surface.blit(shade,(0,0))
        pygame.draw.rect(surface,(250,252,253),pygame.Rect(280,220,790,320),border_radius=10)
        text("SCANDAL SCRIBE ARTICLE DISCLAIMER",310,245,heading)
        wrapped("Any names that appear in articles are pulled randomly from the game's database of NPCs, and in no way reflect intentional trash talking or slandering of real people.",310,305,730)
        button("Continue",555,475,240,40,("dismiss",None))

def handle_event(event):
    if _runtime_state._sponsor_profile is not None:
        if event.type==pygame.KEYDOWN and event.key in (pygame.K_ESCAPE,pygame.K_RETURN):
            _runtime_state._sponsor_profile=None; _runtime_state._actions.clear()
        elif event.type==pygame.MOUSEWHEEL:
            _runtime_state._sponsor_scroll=max(0,min(_runtime_state._sponsor_max,_runtime_state._sponsor_scroll-event.y*69))
        elif event.type==pygame.MOUSEBUTTONDOWN:
            if event.button in (4,5):
                _runtime_state._sponsor_scroll=max(0,min(_runtime_state._sponsor_max,_runtime_state._sponsor_scroll+(69 if event.button==5 else -69)))
            elif event.button==1 and state.game_mouse_pos is not None:
                for rect,(action,value) in _runtime_state._actions:
                    if not rect.collidepoint(state.game_mouse_pos): continue
                    if action=="sponsor_close": _runtime_state._sponsor_profile=None; _runtime_state._actions.clear()
                    elif action=="sponsor_scroll": _runtime_state._sponsor_scroll=max(0,min(_runtime_state._sponsor_max,_runtime_state._sponsor_scroll+value))
                    break
        return
    if _runtime_state._disclaimer and event.type==pygame.KEYDOWN:
        if event.key in (pygame.K_ESCAPE,pygame.K_RETURN):
            _runtime_state._disclaimer=False; _runtime_state._disclaimer_seen=True
        return
    if event.type==pygame.KEYDOWN and event.key==pygame.K_ESCAPE:
        if _runtime_state._star_focus:
            _runtime_state._star_focus=False; return
        state.current_state=state_names.STATE_CAREER_HUB; return
    if _runtime_state._tab==2 and _runtime_state._star_focus and event.type==pygame.KEYDOWN:
        if event.key in (pygame.K_RETURN,pygame.K_KP_ENTER):
            _runtime_state._star_focus=False; return
        if event.key==pygame.K_BACKSPACE: _runtime_state._star_query=_runtime_state._star_query[:-1]; _runtime_state._page=0
        elif getattr(event,"unicode", "").isprintable() and len(_runtime_state._star_query)<60:
            _runtime_state._star_query+=event.unicode; _runtime_state._page=0
        return
    if (_runtime_state._tab==0 or (_runtime_state._tab==3 and _runtime_state._sub=="employees")) and not _runtime_state._disclaimer and event.type==pygame.MOUSEWHEEL:
        _runtime_state._home_scroll=max(0,min(_runtime_state._home_max,_runtime_state._home_scroll-event.y*69)); return
    if (_runtime_state._tab==0 or (_runtime_state._tab==3 and _runtime_state._sub=="employees")) and not _runtime_state._disclaimer and event.type==pygame.MOUSEBUTTONDOWN and event.button in (4,5):
        _runtime_state._home_scroll=max(0,min(_runtime_state._home_max,_runtime_state._home_scroll+(69 if event.button==5 else -69))); return
    if event.type!=pygame.MOUSEBUTTONDOWN or event.button!=1 or state.game_mouse_pos is None: return
    _runtime_state._star_focus=False
    for rect,(action,value) in _runtime_state._actions:
        if not rect.collidepoint(state.game_mouse_pos): continue
        if action=="focus": _runtime_state._star_focus=True
        elif action=="back": state.current_state=state_names.STATE_CAREER_HUB
        elif action=="dismiss": _runtime_state._disclaimer=False; _runtime_state._disclaimer_seen=True
        elif action=="tab":
            _runtime_state._tab=value; _runtime_state._page=0; _runtime_state._notice=""; _runtime_state._press_scroll=0; _runtime_state._home_scroll=0
            _runtime_state._sub="articles" if value==3 else "overview"
            if value==3 and not _runtime_state._disclaimer_seen: _runtime_state._disclaimer=True
        elif action=="sub":
            if value=="disclaimer": _runtime_state._disclaimer=True
            else:
                _runtime_state._sub=value; _runtime_state._page=0; _runtime_state._press_scroll=0; _runtime_state._home_scroll=0; _runtime_state._notice=""
                if _runtime_state._tab in (0,1): _runtime_state._tab=1 if value=="contracts" else 0
        elif action=="page": _runtime_state._page+=value; _runtime_state._press_scroll=0
        elif action=="home_scroll": _runtime_state._home_scroll=max(0,min(_runtime_state._home_max,_runtime_state._home_scroll+value))
        elif action=="press_scroll": _runtime_state._press_scroll=max(0,_runtime_state._press_scroll+value)
        elif action=="sort": _runtime_state._star_sort=value; _runtime_state._page=0
        elif action=="clear": _runtime_state._star_query=""; _runtime_state._page=0
        elif action=="bio":
            from solitaireplus.career import leaderboard_bio_screen
            leaderboard_bio_screen.set_return_to_pr(True)
            state.selected_leaderboard_entry=value
            state.current_state=state_names.STATE_CAREER_LEADERBOARD_BIO
        elif action=="sponsor_profile":
            _runtime_state._sponsor_profile=value; _runtime_state._sponsor_scroll=0; _runtime_state._actions.clear()
        elif action=="duration": _runtime_state._duration=value
        elif action=="sign":
            row=sponsors.sign(state,value,_runtime_state._duration)
            if row:
                try: saved=career_saving.auto_save_career(accept_recovery=True)
                except OSError: saved=False
                _runtime_state._notice="Contract signed." if saved else "Contract signed in memory. Save before quitting."
            else: _runtime_state._notice="Contract no longer available."
        break
