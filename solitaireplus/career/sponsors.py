"""Persistent sponsorship contracts. UI callers must save after signing or cancellation."""
import json
from solitaireplus.app import paths
from string import Formatter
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
    path = paths.data("sponsors.json")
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
    from solitaireplus.career import sponsor_controversy
    sponsor_controversy.schedule(s, row)
    notify_eligibility(s)
    notify_contract(s, row, "signed")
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
    from solitaireplus.career import sponsor_controversy
    sponsor_controversy.tick(s)
    now=month(s); total=0
    correspondence.observe_cash(s)
    for row in ledger(s):
        if row["status"]!="active": continue
        # Pay at the next month boundary, once per completed contract month.
        due=max(0,min(now,row["end"])-max(row["start"],row["last_paid"]))
        amount=due*row["pay"]
        if amount:
            row["last_paid"]=min(now,row["end"])
            row["total_paid"]=row.get("total_paid",0)+amount
            s.career_cash+=amount; total+=amount
        if now>=row["end"]:
            row["status"]="completed"
            notify_contract(s, row, "completed")
    notify_eligibility(s)
    correspondence.observe_cash(s,"Sponsorships")
    return total


def _mail(s, key, template, values, fallback):
    from solitaireplus.career import correspondence
    from solitaireplus.career.email_templates import _template_text
    if any(m.get("id") == key for m in getattr(s, "career_inbox", []) if isinstance(m, dict)):
        return False
    for candidate in (template, fallback):
        try:
            texts = []
            for field in ("sender", "subject", "body"):
                text = ("\n\n".join(candidate[field]) if field == "body" and isinstance(candidate[field], list) else _template_text(candidate, field))
                if "[PLACEHOLDER" in text: raise ValueError("Unwritten template")
                if not isinstance(text, str) or not text.strip(): raise ValueError("Empty template")
                for _, name, spec, conversion in Formatter().parse(text):
                    if name is not None and (name not in values or conversion or "{" in spec or "}" in spec):
                        raise ValueError("Invalid field")
                texts.append(text.format(**values))
        except (KeyError, TypeError, ValueError, AttributeError, IndexError):
            continue
        return correspondence.send(s, key, *texts, kind="notice")
    return False


def _values(s, offer, row=None):
    from solitaireplus.career.fans import get_public_appeal_display_name
    trait = get_player_public_appeal_trait(s.career_fan_trend, current_day=s.career_day)
    duration = row["end"] - row["start"] if row else 0
    pay = row["pay"] if row else offer["pay"]
    history = [r for r in ledger(s) if r["sponsor"] == offer.get("id", row["sponsor"] if row else None)]
    number = next((i for i, r in enumerate(history, 1) if row and r["id"] == row["id"]), len(history))
    ordinal = str(number) + ("th" if 11 <= number % 100 <= 13 else {1:"st",2:"nd",3:"rd"}.get(number % 10,"th"))
    return dict(contract_number=number, contract_ordinal=ordinal, contracts_signed=len(history),
                contracts_completed=sum(r["status"] == "completed" for r in history),
                lifetime_paid=sum(r.get("total_paid",0) for r in history),
                months_sponsored=sum(max(0,r["last_paid"]-r["start"]) for r in history), player=s.player_name, sponsor=offer["name"], appeal=get_public_appeal_display_name(trait),
                monthly_pay=pay, duration=duration, total_pay=pay*duration,
                paid=row.get("total_paid", 0) if row else 0, fans=s.career_fans, tier=offer["tier"])


def _fallback(event):
    return dict(sender="Narci PR" if event in ("intro", "tier", "offer") else "{sponsor}",
                subject={"intro":"Sponsorship eligibility", "tier":"Sponsorship tier {tier}", "offer":"{sponsor} opportunity", "signed":"Contract signed", "completed":"Contract completed"}[event],
                body="[PLACEHOLDER: Sponsorship " + event + " email body]")


def notify_eligibility(s):
    from solitaireplus.career import correspondence
    if not correspondence.active(s): return
    eligible = [o for o in offers(s) if o["eligible"]]
    if not eligible: return
    config = json.loads(paths.data("sponsors.json").read_text(encoding="utf-8-sig")).get("agency_emails", {})
    if not isinstance(config, dict): config = {}
    _mail(s, "sponsor:intro", config.get("intro"), _values(s, eligible[0]), _fallback("intro"))
    for tier in sorted({o["tier"] for o in eligible} - {1}):
        offer = next(o for o in eligible if o["tier"] == tier)
        _mail(s, f"sponsor:tier:{tier}", config.get("tier"), _values(s, offer), _fallback("tier"))
    for offer in eligible:
        templates = offer.get("emails", {})
        _mail(s, "sponsor:offer:" + offer["id"], templates.get("offer") if isinstance(templates, dict) else None, _values(s, offer), _fallback("offer"))


def notify_contract(s, row, event):
    offer = next((o for o in catalog() if o["id"] == row["sponsor"]), None)
    if offer is None: offer = dict(name=row["name"], tier=0)
    templates = offer.get("emails", {})
    values = _values(s, offer, row)
    number = values["contract_number"] if event == "signed" else values["contracts_completed"]
    suffixes = (["_repeat"] if number >= 4 else []) + (["_third"] if number >= 3 else []) + (["_second"] if number >= 2 else []) + [""]
    key = f"sponsor:{row['id']}:{event}"
    for suffix in suffixes:
        if _mail(s, key, templates.get(event + suffix) if isinstance(templates, dict) else None, values, None):
            return

