"""One persisted, sponsor-specific outcome per contract."""
import json
import random
from solitaireplus.app import paths
from solitaireplus.career.fans import record_fan_trend


def schedule(s, row):
    if "incident" in row or not row.get("controversial"):
        return
    row["incident"] = None
    try:
        config = json.loads(paths.data("sponsor_controversy.json").read_text(encoding="utf-8-sig"))["sponsors"][row["sponsor"]]
        events = config["events"]
        weights = [float(e["chance"]) for e in events] + [float(config["no_incident_chance"])]
        if any(not 0 <= w <= 100 for w in weights) or abs(sum(weights)-100)>0.000001:
            return
        event = random.choices(events + [None], weights=weights, k=1)[0]
        if event is None:
            return
        lo, hi = float(event["fan_loss_min_percent"]), float(event["fan_loss_max_percent"])
        if not 0 <= lo <= hi <= 100:
            return
        remaining = max(1, (row["end"] - (s.career_year*12+s.career_month-1))*30 - s.career_day_of_month + 1)
        row["incident"] = dict(event=event, due=s.career_day+random.randint(1,remaining), percent=random.uniform(lo,hi), done=False, signed_day=s.career_day)
    except (OSError, ValueError, KeyError, TypeError, IndexError, AttributeError):
        return


def tick(s):
    from solitaireplus.career import sponsors, correspondence
    if not correspondence.active(s):
        return
    for row in sponsors.ledger(s):
        if row["status"] != "active" or not row.get("controversial"):
            continue
        schedule(s,row)
        incident = row.get("incident")
        if not incident or incident["done"] or s.career_day < incident["due"]:
            continue
        incident["done"] = True
        before = max(0,int(s.career_fans))
        loss = min(before,round(before*incident["percent"]/100))
        s.career_fans = before-loss
        if loss:
            s.career_fan_trend = record_fan_trend(s.career_fan_trend,-loss,"Sponsorship controversy",s.career_day)
            s.career_last_fan_change = -loss
            s.career_last_fan_reason = "Sponsorship controversy"
        row["controversies"] = row.get("controversies",0)+1
        row["fans_lost"] = row.get("fans_lost",0)+loss
        offer = next((o for o in sponsors.catalog() if o["id"]==row["sponsor"]),dict(name=row["name"],tier=0))
        values = sponsors._values(s,offer,row)
        values.update(loss=loss,loss_percent=round(incident["percent"],2),days_under_contract=s.career_day-incident["signed_day"])
        event = dict(incident["event"])
        event.setdefault("sender","Narci PR")
        sponsors._mail(s,f"sponsor-controversy:{row['id']}",event,values,dict(sender="Narci PR",subject="Sponsorship controversy",body="Fans lost: {loss:,}"))
