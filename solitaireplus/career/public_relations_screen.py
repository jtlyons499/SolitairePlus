import json
from pathlib import Path
import pygame
from solitaireplus.app import state, state_names
from solitaireplus.app.lazy import lazy
from solitaireplus.career import sponsors, fans, career_saving, web_pages
window = lazy("solitaireplus.app.window")
_tab = 0
_page = 0
_duration = 1
_actions = []
_notice = ""
_star_sort = "fans"
_star_query = ""
_star_focus = False
_press_scroll = 0
_home_scroll = 0
_home_max = 0
_resume_star = False
_search_rect = pygame.Rect(570, 211, 540, 32)

def enter():
    global _tab, _page, _duration, _notice, _star_sort, _star_query
    global _resume_star, _star_focus, _press_scroll, _home_scroll, _home_max
    _home_scroll = _home_max = 0
    _press_scroll = 0
    _star_focus = False
    if _resume_star:
        _resume_star = False
        _tab = 2
        return
    _tab, _page, _duration, _notice = 0, 0, 1, ""
    _star_sort, _star_query = "fans", ""

def resume_star():
    global _resume_star
    _resume_star = True

def draw():
    global _actions, _home_scroll, _home_max
    _actions = []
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
        if enabled: _actions.append((rect,action))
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
    text("Narci PR",80,78,make_ui_font("clean",42,True))
    text(f"Public Appeal: {trait.replace('_',' ').title()}    Fans: {state.career_fans:,}    Fan gains: {dict(camera_shy='-15%',reserved='-5%',steady='0%',charming='+10%',magnetic='+20%')[trait]}    Monthly income: ${sum(r['pay'] for r in active):,}",80,125)
    from solitaireplus.career import tabloid
    for i,label in enumerate(("Home","Contracts","Star Tracker","The Scandal Scribe")):
        if i==3 and tabloid.unread(state):
            glow=pygame.Rect(80+i*300,165,285,38)
            for spread,color in ((12,(220,205,150)),(8,(235,196,90)),(4,(255,215,70))):
                pygame.draw.rect(surface,color,glow.inflate(spread,spread),border_radius=5)
            label += " *"
        button(label,80+i*300,165,285,38,("tab",i),i!=_tab)
    if _tab==0:
        try: content=json.loads((Path(__file__).resolve().parents[2]/"data/public_relations.json").read_text(encoding="utf-8-sig"))
        except (OSError,ValueError): content={}
        panel=pygame.Rect(80,215,1190,445)
        def paragraphs(value):
            values=value if isinstance(value,list) else [value]
            return "\n\n".join(str(v) for v in values if isinstance(v,str)).split("\n")
        from solitaireplus.npc.game_portraits import get_npc_portrait_surface
        def layout(offset, render):
            y=225-offset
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
            intro=lines(content.get("company_intro",[]),heading,1100)
            banner_h=height(intro,heading)+40
            if render: pygame.draw.rect(surface,(41,78,67),pygame.Rect(90,y,1150,banner_h),border_radius=8)
            block(intro,665,y+20,heading,(255,255,255),True)
            y+=banner_h+20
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
                    npc={"id":"narci_pr:"+str(employee.get("id",name)),"name":name,"age":employee.get("age",35)}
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
        _home_max=max(0,layout(0,False)-panel.bottom)
        _home_scroll=min(_home_max,max(0,_home_scroll))
        previous_clip=surface.get_clip()
        surface.set_clip(panel.clip(previous_clip))
        try: layout(_home_scroll,True)
        finally: surface.set_clip(previous_clip)
        if _home_max:
            button("Scroll up",900,675,150,30,("home_scroll",-100),_home_scroll>0)
            button("Scroll down",1060,675,180,30,("home_scroll",100),_home_scroll<_home_max)
            track=pygame.Rect(1255,220,8,435)
            pygame.draw.rect(surface,(180,190,200),track)
            thumb=max(24,int(track.height*panel.height/(panel.height+_home_max)))
            pygame.draw.rect(surface,(48,91,75),pygame.Rect(track.x,track.y+int((track.height-thumb)*_home_scroll/_home_max),track.width,thumb))
    elif _tab==1:
        text(f"Active contracts: {len(active)}/{sponsors.MAX_ACTIVE}",80,220)
        for i,r in enumerate(active):
            text(f"{r['name']} | ${r['pay']:,}/mo | {max(0,r['end']-sponsors.month(state))} months remaining | Paid ${r.get('total_paid',0):,}",80,250+i*30,small)
        text("Available contracts",80,320)
        for i,d in enumerate(sponsors.DURATIONS): button(f"{d} month(s)",560+i*130,310,120,30,("duration",d),d!=_duration)
        text(f"Selected: {_duration} month(s)",960,320,small)
        offers=sponsors.offers(state)
        for i,r in enumerate(offers[_page*4:_page*4+4]):
            y=355+i*65
            text(r['name']+(' [Controversial]' if r['controversial'] else ''),80,y)
            terms=r['terms']; t=terms.get(trait)
            req=f"{t['fans']:,} fans required" if t else f"Charming: {terms['charming']['fans']:,} / Magnetic: {terms['magnetic']['fans']:,} fans"
            text(req+ (f" | ${r['pay']:,}/mo" if t else ""),80,y+25,small)
            button("Sign" if r['available'] else "Unavailable",1080,y,170,38,("sign",r['id']),r['available'])
        button("Previous",80,625,130,32,("page",-1),_page>0)
        button("Next",220,625,130,32,("page",1),(_page+1)*4<len(offers))
        text(f"Lifetime sponsorship payments: ${sum(r.get('total_paid',0) for r in rows):,}",400,630,small)
    elif _tab==2:
        from solitaireplus.career.leaderboard_engine import get_career_leaderboard
        from solitaireplus.career.star_tracker import ranked_rows
        all_rows, popularity = ranked_rows(get_career_leaderboard(), trait, _star_sort, _star_query)
        text(f"Your popularity rank: #{popularity}",80,220)
        pygame.draw.rect(surface,(255,255,255),_search_rect,border_radius=4)
        pygame.draw.rect(surface,(48,91,75) if _star_focus else (110,120,130),_search_rect,2,border_radius=4)
        shown=_star_query
        while shown and small.size(shown)[0]>_search_rect.width-24: shown=shown[1:]
        label=shown or ("" if _star_focus else "Search players...")
        surface.blit(small.render(label,True,(25,35,48) if shown else (110,120,130)),(_search_rect.x+10,_search_rect.y+7))
        if _star_focus and pygame.time.get_ticks()%1000<500:
            x=_search_rect.x+10+small.size(shown)[0]
            pygame.draw.line(surface,(25,35,48),(x,_search_rect.y+6),(x,_search_rect.bottom-6),2)
        _actions.append((_search_rect,("focus",None)))
        for i,(key,label) in enumerate((("fans","Fans"),("appeal","Public Appeal"),("rating","Global Rating"))):
            button(label,80+i*205,250,195,32,("sort",key),key!=_star_sort)
        button("Clear search",720,250,150,32,("clear",None),bool(_star_query))
        for label,x in (("Rank",85),("Name",165),("Fans",620),("Appeal",810),("Rating",1020)):
            text(label,x,295,small)
        for i,r in enumerate(all_rows[_page*8:_page*8+8]):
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
        button("Previous",80,625,130,32,("page",-1),_page>0)
        button("Next",220,625,130,32,("page",1),(_page+1)*8<len(all_rows))
        text(f"Page {_page+1} / {max(1,(len(all_rows)+7)//8)} | {len(all_rows)} results",400,630,small)
    else:
        from solitaireplus.career import tabloid
        articles=tabloid.archive(state)
        text("The Scandal Scribe | Archive",80,220)
        if not articles:
            text("No issues published yet.",80,265)
        else:
            article=articles[min(_page,len(articles)-1)]
            tabloid.resolve_article(state, article)
            article["read"]=True
            text(f"{article['date']} | {'Latest issue' if _page==0 else 'Archive'}",80,255,small)
            panel=pygame.Rect(80,285,1190,325)
            pygame.draw.rect(surface,(250,250,250),panel)
            previous_clip=surface.get_clip()
            surface.set_clip(panel)
            y=wrapped(article["headline"],95,295-_press_scroll*23,1150,heading)+12
            if article.get("author"): y=wrapped(article["author"],95,y,1150)+8
            for paragraph in article["body"].split("\n"):
                y=wrapped(paragraph,95,y,1150) if paragraph else y+12
            surface.set_clip(previous_clip)
            button("Newer",80,625,130,32,("page",-1),_page>0)
            button("Older",220,625,130,32,("page",1),_page+1<len(articles))
            text(f"Issue {_page+1} of {len(articles)}",380,630,small)
            button("Scroll up",900,625,150,32,("press_scroll",-5),_press_scroll>0)
            button("Scroll down",1060,625,180,32,("press_scroll",5),y>610)
    text(_notice,80,675,small)
    button("Back to Career",533,715,300,45,("back",None))

def handle_event(event):
    global _tab,_page,_duration,_notice,_star_sort,_star_query,_star_focus,_press_scroll,_home_scroll
    if event.type==pygame.KEYDOWN and event.key==pygame.K_ESCAPE:
        if _star_focus:
            _star_focus=False; return
        state.current_state=state_names.STATE_CAREER_HUB; return
    if _tab==2 and _star_focus and event.type==pygame.KEYDOWN:
        if event.key in (pygame.K_RETURN,pygame.K_KP_ENTER):
            _star_focus=False; return
        if event.key==pygame.K_BACKSPACE: _star_query=_star_query[:-1]; _page=0
        elif getattr(event,"unicode", "").isprintable() and len(_star_query)<60:
            _star_query+=event.unicode; _page=0
        return
    if _tab==0 and event.type==pygame.MOUSEWHEEL:
        _home_scroll=max(0,min(_home_max,_home_scroll-event.y*69)); return
    if _tab==0 and event.type==pygame.MOUSEBUTTONDOWN and event.button in (4,5):
        _home_scroll=max(0,min(_home_max,_home_scroll+(69 if event.button==5 else -69))); return
    if event.type!=pygame.MOUSEBUTTONDOWN or event.button!=1 or state.game_mouse_pos is None: return
    _star_focus=False
    for rect,(action,value) in _actions:
        if not rect.collidepoint(state.game_mouse_pos): continue
        if action=="focus": _star_focus=True
        elif action=="back": state.current_state=state_names.STATE_CAREER_HUB
        elif action=="tab": _tab=value; _page=0; _notice=""; _press_scroll=0
        elif action=="page": _page+=value; _press_scroll=0
        elif action=="home_scroll": _home_scroll=max(0,min(_home_max,_home_scroll+value))
        elif action=="press_scroll": _press_scroll=max(0,_press_scroll+value)
        elif action=="sort": _star_sort=value; _page=0
        elif action=="clear": _star_query=""; _page=0
        elif action=="bio":
            from solitaireplus.career import leaderboard_bio_screen
            leaderboard_bio_screen.return_to_pr=True
            state.selected_leaderboard_entry=value
            state.current_state=state_names.STATE_CAREER_LEADERBOARD_BIO
        elif action=="duration": _duration=value
        elif action=="sign":
            row=sponsors.sign(state,value,_duration)
            if row:
                try: saved=career_saving.auto_save_career(accept_recovery=True)
                except OSError: saved=False
                _notice="Contract signed." if saved else "Contract signed in memory. Save before quitting."
            else: _notice="Contract no longer available."
        break
