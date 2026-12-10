"""Unrated Score-Four and Solitaire invitations, with a persisted upfront stake."""
from hashlib import sha256
from solitaireplus.career import inbox, correspondence as mail, email_templates as copy
from solitaireplus.npc.personality import get_npc_traits


def month_index(s):
    return 12*s.career_year+s.career_month-1


def expire(s):
    if not mail.active(s): return False
    changed=False
    for m in s.career_inbox:
        if m.get('duel_status') != 'pending': continue
        deadline=m.get('expires_month')
        if type(deadline) is not int:
            try:
                year,month=map(int,m.get('date','').split('-'))
                deadline=12*year+month+1
            except (ValueError,TypeError):
                deadline=month_index(s)+2
            m['expires_month']=deadline; changed=True
        if month_index(s)>=deadline:
            m['duel_status']='expired'; changed=True
    return changed


GAMES = ('score_four', 'solitaire', 'texas_holdem', 'five_card_draw', 'seven_card_stud')


def npc_balance(s, npc):
    """Profile-local duel wallet, seeded once from NPC rating; never replenished on reload."""
    wallets = mail.data(s).setdefault('duel_wallets', {})
    key = str(npc['id'])
    ratings = npc.get('career_ratings', {}) or {}
    initial = max(1000, min(1000000, mail.integer(ratings.get('overall'), 1000) * 10))
    return wallets.setdefault(key, initial)


def set_npc_balance(s, npc_id, amount):
    mail.data(s).setdefault('duel_wallets', {})[str(npc_id)] = max(0, amount)


def signature_game(npc):
    """Stable individual preference, independent of changing category ratings."""
    identity = str(npc.get('id') or npc.get('name') or 'Rival')
    return GAMES[int.from_bytes(sha256(('duel-game:'+identity).encode()).digest()[:8], 'big') % len(GAMES)]


def credit_monthly_income(s, npcs):
    """Credit active, previously initialized duel wallets once per new month."""
    if not mail.active(s): return False
    d = mail.data(s)
    month = month_index(s)
    if mail.integer(d.get('duel_income_month'), -1) >= month: return False
    wallets = d.setdefault('duel_wallets', {})
    seen = set()
    for npc in npcs:
        key = str(npc['id'])
        if key in seen or key not in wallets: continue
        seen.add(key)
        rating = max(0, mail.integer((npc.get('career_ratings') or {}).get('overall'), 1000))
        income = max(100, min(2000, rating // 5))
        balance = npc_balance(s, npc)
        # Never reduce a wallet already above the income ceiling.
        set_npc_balance(s, key, balance + min(income, max(0, 1000000-balance)))
    d['duel_income_month'] = month
    return True


def choose_rival(s, candidates, rng):
    """Favor rivals without letting one opponent dominate every invitation."""
    pending = set()
    last = {}
    now = month_index(s)
    for m in s.career_inbox:
        if m.get('kind') != 'duel': continue
        key = m.get('sender_id')
        if m.get('duel_status') in ('pending', 'started'): pending.add(key)
        try:
            year, month = map(int, m.get('date', '').split('-'))
            last[key] = max(last.get(key, -1), 12*year+month-1)
        except (ValueError, TypeError): pass
    eligible, weights = [], []
    for npc in candidates:
        key = str(npc['id'])
        rel = mail.relation(s, key)
        if key in pending or not (rel['played'] or rel['affinity'] < 0): continue
        if wager_for(s, npc) < 100: continue
        hostility = 1 + max(0, -rel['affinity']) / 25
        history = 1 + min(10, rel['played']) / 10
        recency = 1 if key not in last else min(1, max(0.1, (now-last[key])/4))
        rating = mail.integer((npc.get('career_ratings') or {}).get('overall'), 1000)
        proximity = 1 / (1 + abs(rating-mail.integer(getattr(s, 'career_rating', 1000), 1000))/2000)
        eligible.append(npc)
        weights.append(hostility * history * recency * proximity)
    return rng.choices(eligible, weights=weights, k=1)[0] if eligible else None


def preferred_game(npc, rng):
    ratings = npc.get('career_ratings', {}) or {}
    traits = get_npc_traits(npc)
    weights = []
    favorite = signature_game(npc)
    for game in GAMES:
        poker = game in GAMES[2:]
        rating = mail.integer(ratings.get(game, ratings.get('poker' if poker else 'strategy')), 1000)
        style = traits['aggressiveness'] if poker else traits['tenacity']
        weights.append(max(0.1, rating / 1000) ** 2 * (0.5 + style / 10) * (2.5 if game == favorite else 1))
    return rng.choices(GAMES, weights=weights, k=1)[0]


def wager_for(s,npc):
    cash=max(0,mail.integer(s.career_cash))
    wealth=npc_balance(s,npc)
    traits=get_npc_traits(npc)
    r=mail.relation(s,str(npc['id']))
    percent=max(2,min(15,5+(traits['aggressiveness']-5)//2+min(3,max(0,-r['streak']))+max(0,-r['affinity'])//25))
    wealth_bonus = max(0, min(5, wealth // 25000))
    proposed=max(100,cash*(percent+wealth_bonus)//100)
    return min(10000,cash,wealth,proposed,max(100,wealth//4)) if min(cash,wealth)>=100 else 0


def debug_invite(s,npcs,game="score_four"):
    if not mail.active(s): return False
    expire(s)
    pending={m.get('sender_id') for m in s.career_inbox if m.get('duel_status')=='pending'}
    candidates=[n for n in npcs if isinstance(n,dict) and n.get('id') is not None and str(n['id']) not in pending and wager_for(s,n)>0]
    if not candidates: return False
    npc=min(candidates,key=lambda n:mail.relation(s,str(n['id']))['affinity'])
    serial=len(s.career_inbox)
    return invite(s,npc,f'duel:debug:{mail.date(s)}:{serial}:{npc["id"]}',game=game)


def invite(s, npc, key, game="score_four"):
    if game not in ('score_four', 'solitaire', 'texas_holdem', 'five_card_draw', 'seven_card_stud'): return False
    label = mail.GAME_NAMES[game]
    if not mail.active(s) or not isinstance(npc, dict) or npc.get("id") is None:
        return False
    expire(s)
    npc_id = str(npc["id"])
    if any(m.get("kind") == "duel" and m.get("sender_id") == npc_id and m.get("duel_status") == "pending" for m in s.career_inbox):
        return False
    cash = mail.integer(s.career_cash)
    wager = wager_for(s,npc)
    if wager < 100 or cash < wager: return False
    template="duel_invite_poker" if game in GAMES[2:] else "duel_invite"
    if not mail.send_template(s,key,copy.render_message(template,key,npc=str(npc.get("name","Rival")),game=label,wager=wager,payout=2*wager),"duel",npc_id):
        return False
    s.career_inbox[0].update(wager=wager, duel_status="pending", expires_month=month_index(s)+2, duel_game=game)
    return True


def accept(s, m, npc=None):
    expire(s)
    if not mail.active(s) or m.get("duel_status") != "pending" or m not in s.career_inbox: return False
    wager = m.get("wager", 0)
    if type(wager) is not int or not 0 < wager <= min(s.career_cash, 100000): return False
    if any(row.get('duel_status') == 'started' for row in s.career_inbox): return False
    npc = npc if npc is not None else {'id': m['sender_id']}
    if str(npc.get('id')) != m.get('sender_id'): return False
    balance = npc_balance(s, npc)
    if balance < wager: return False
    mail.observe_cash(s)
    set_npc_balance(s, m['sender_id'], balance-wager)
    m['npc_escrow'] = True
    s.career_cash -= wager
    m["duel_status"] = "started"; m["read"] = True
    mail.observe_cash(s, "NPC duels")
    return True


def decline(s, m):
    if not mail.active(s) or m not in s.career_inbox or m.get("duel_status") != "pending": return False
    m["duel_status"] = "declined"; m["read"] = True
    return True


def settle(s, key, npc, result, *, recovering=False):
    if (not recovering and not mail.active(s)) or result not in ("won", "lost", "forfeit"): return False
    if recovering and result != "forfeit": return False
    m = next((m for m in s.career_inbox if m["id"] == key and m.get("duel_status") == "started"), None)
    if not m: return False
    mail.observe_cash(s)
    if result == "won": s.career_cash += 2*m["wager"]
    if m.get('npc_escrow') and result != 'won':
        wallets = mail.data(s).setdefault('duel_wallets', {})
        wallets[m['sender_id']] = wallets.get(m['sender_id'], 0) + 2*m['wager']
    m["duel_status"] = result
    mail.observe_cash(s, "NPC duels")
    game=m.get("duel_game","score_four")
    mail.match(s,npc,game,1.0 if result=="won" else 0.0,forfeit=result=="forfeit",recovering=recovering)
    receipt=copy.render_message("duel_result_"+result,key,npc=str(npc.get("name","Rival")),game=mail.GAME_NAMES[game],net=m['wager'] if result=="won" else -m['wager'])
    inbox.deliver_template(s,key+":result",receipt,kind="npc",sender_id=m["sender_id"],replyable=False,date=mail.date(s))
    return True


def recover(s):
    # Matches themselves are not serialized; an interrupted match cannot be replayed.
    # Loading can happen outside career mode; use saved opponent identity, not the previous slot roster.
    for m in list(s.career_inbox):
        if m.get("duel_status") == "started":
            npc={"id":m["sender_id"], "name":m.get("sender", "Rival")}
            settle(s,m["id"],npc,"forfeit",recovering=True)


def unavailable_reason(s, m, npcs):
    npc=next((n for n in npcs if str(n.get("id")) == m.get("sender_id")),None)
    if npc is None: return "Opponent unavailable"
    if getattr(s,"guest_mode",False) or getattr(s,"current_profile_slot",None) is None: return "Save slot required"
    if s.career_cash < m.get("wager",0): return "Insufficient funds"
    # Invitations seed wallets on delivery; for legacy mail use the same initial balance.
    if npc_balance(s,npc) < m.get("wager",0): return "Opponent lacks funds"
    return None


def debug_game(mods, shift, ctrl, alt):
    if mods & ctrl and mods & shift: return "seven_card_stud"
    if mods & ctrl: return "texas_holdem"
    if mods & alt: return "five_card_draw"
    if mods & shift: return "solitaire"
    return "score_four"
