"""Persistent sponsorship contracts. UI callers must save after signing or cancellation."""
import json
from pathlib import Path
from solitaireplus.career.fans import get_player_public_appeal_trait

DURATIONS = (1, 3, 6)
MAX_ACTIVE = 2

def normalize(raw):
    raw = raw if isinstance(raw, dict) else {}
    rows = raw.get("contracts", [])
    return {"contracts": [dict(r) for r in rows if isinstance(r, dict) and all(k in r for k in ("id", "sponsor", "pay", "start", "end", "last_paid", "status"))] if isinstance(rows, list) else []}

def ledger(s):
    from solitaireplus.career import correspondence
    return correspondence.data(s).setdefault("sponsors", normalize(None))["contracts"]

def month(s):
    return s.career_year * 12 + s.career_month - 1

def catalog():
    path = Path(__file__).resolve().parents[2] / "data" / "sponsors.json"
    return json.loads(path.read_text(encoding="utf-8-sig"))["sponsors"]

def offers(s):
    trait = get_player_public_appeal_trait(s.career_fan_trend, current_day=s.career_day)
    active = [r for r in ledger(s) if r["status"] == "active"]
    result = []
    for row in catalog():
        terms = row["terms"].get(trait)
        eligible = bool(terms and s.career_fans >= terms["fans"])
        result.append(dict(row, eligible=eligible, available=eligible and len(active)<MAX_ACTIVE and not any(r["sponsor"]==row["id"] for r in active), pay=terms["pay"] if terms else 0))
    return result

def sign(s, sponsor_id, duration):
    from solitaireplus.career import correspondence
    if not correspondence.active(s) or duration not in DURATIONS: return None
    offer = next((r for r in offers(s) if r["id"]==sponsor_id and r["available"]), None)
    if not offer: return None
    rows = ledger(s); now = month(s)
    row = dict(id=f"contract-{len(rows)+1}", sponsor=sponsor_id, name=offer["name"], controversial=offer["controversial"], pay=offer["pay"], start=now, end=now+duration, last_paid=now, status="active", total_paid=0)
    rows.append(row)
    return row

def cancel(s, contract_id):
    from solitaireplus.career import correspondence
    if not correspondence.active(s): return False
    row = next((r for r in ledger(s) if r["id"]==contract_id and r["status"]=="active"), None)
    if row is None: return False
    row["status"]="cancelled"
    return True

def settle_month(s):
    from solitaireplus.career import correspondence
    if not correspondence.active(s): return 0
    now=month(s); total=0
    correspondence.observe_cash(s)
    for row in ledger(s):
        if row["status"]!="active": continue
        # Pay at the next month boundary, once per completed contract month.
        due=max(0,min(now,row["end"])-max(row["start"],row["last_paid"]))
        amount=due*row["pay"]
        if amount:
            from solitaireplus.career import sponsor_controversy
            first_paid = max(row["start"], row["last_paid"]) + 1
            row["last_paid"]=min(now,row["end"])
            row["total_paid"]=row.get("total_paid",0)+amount
            s.career_cash+=amount; total+=amount
            for paid_month in range(first_paid, row["last_paid"] + 1):
                sponsor_controversy.apply(s, row, paid_month)
        if now>=row["end"]: row["status"]="completed"
    correspondence.observe_cash(s,"Sponsorships")
    return total
