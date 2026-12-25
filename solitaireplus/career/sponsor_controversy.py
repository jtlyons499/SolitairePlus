"""Deterministic monthly controversy checks, independent of the article library."""
import json
from hashlib import sha256
from pathlib import Path
from random import Random
from solitaireplus.career.fans import record_fan_trend


def apply(s, row, paid_month):
    if not row.get("controversial"):
        return 0
    from solitaireplus.career import correspondence
    key = f"sponsor-controversy:{row['id']}:{paid_month}"
    rng = Random(int.from_bytes(sha256(f"{s.player_name}:{key}".encode()).digest()[:8], "big"))
    if rng.random() >= .20:
        return 0
    before = max(0, int(s.career_fans))
    loss = min(before, max(1, round(before * rng.uniform(.02, .05))))
    s.career_fans = before - loss
    if loss:
        s.career_fan_trend = record_fan_trend(s.career_fan_trend, -loss, "Sponsorship controversy", s.career_day)
        s.career_last_fan_change = -loss
        s.career_last_fan_reason = "Sponsorship controversy"
    row["controversies"] = row.get("controversies", 0) + 1
    row["fans_lost"] = row.get("fans_lost", 0) + loss
    try:
        cfg = json.loads((Path(__file__).resolve().parents[2] / "data/sponsor_controversy.json").read_text(encoding="utf-8-sig"))
        choices = cfg.get("events", [])
        event = rng.choice(choices)
        values = {"sponsor": row.get("name", row["sponsor"]), "loss": loss, "player": s.player_name}
        subject = event["subject"].format(**values)
        body = event["body"]
        if isinstance(body, list): body = "\n\n".join(body)
        body = body.format(**values)
    except (OSError, ValueError, KeyError, TypeError, IndexError, AttributeError):
        subject = "Sponsorship controversy"
        body = f"Fans lost: {loss:,}"
    correspondence.send(s, key, "Narci PR", subject, body, kind="notice")
    return loss
