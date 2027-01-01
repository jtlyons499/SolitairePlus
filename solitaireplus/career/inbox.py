"""Persistent career inbox. Message IDs provide idempotent system delivery."""
from solitaireplus.career import email_templates as copy
from solitaireplus.career import mail_subscriptions

PRESTIGE_ID = "prestige_1_unlocks"

def normalize(raw):
    result = []
    seen = set()
    if not isinstance(raw, list):
        return result
    for item in raw:
        if not isinstance(item, dict):
            continue
        key = item.get("id")
        if not isinstance(key, str) or not key or key in seen:
            continue
        seen.add(key)
        row = {"id": key, "sender": str(item.get("sender", "AceGames")),
               "subject": str(item.get("subject", "Message")),
               "body": str(item.get("body", "")), "read": bool(item.get("read", False))}
        for field in ("kind", "sender_id", "date"):
            if isinstance(item.get(field), str) and item[field]:
                row[field] = item[field]
        if item.get("replyable") and row.get("sender_id") and not (key.startswith("duel:") and key.endswith(":result")):
            row["replyable"] = True
        if item.get("reply") in ("friendly", "neutral", "taunt"):
            row["reply"] = item["reply"]
        if item.get("kind") == "duel" and row.get("sender_id"):
            wager = item.get("wager")
            status = item.get("duel_status", "pending")
            if type(wager) is int and 0 < wager <= 100000 and status in ("pending", "declined", "started", "won", "lost", "forfeit", "expired"):
                row.update(wager=wager, duel_status=status)
                if item.get("npc_escrow") is True: row["npc_escrow"] = True
                if item.get("duel_game") in ('score_four', 'solitaire', 'texas_holdem', 'five_card_draw', 'seven_card_stud'):
                    row["duel_game"] = item["duel_game"]
                if type(item.get("expires_month")) is int:
                    row["expires_month"] = item["expires_month"]
        labels = copy.valid_labels(item.get("reply_labels"))
        if labels and row.get("replyable"): row["reply_labels"] = labels
        artwork = copy.artwork_name(item.get("artwork"))
        if artwork: row["artwork"] = artwork
        if item.get("deleted") and row.get("duel_status") != "started":
            row["deleted"] = True
            row["read"] = True
            if row.get("duel_status") == "pending": row["duel_status"] = "declined"
        result.append(row)
    return result

def deliver(s, key, sender, subject, body, *, kind=None, sender_id=None, replyable=False, date=None, reply_labels=None, artwork=None):
    messages = getattr(s, "career_inbox", None)
    if not isinstance(messages, list):
        messages = []
    if any(isinstance(m, dict) and m.get("id") == key for m in messages):
        return False
    row = {"id": key, "sender": sender, "subject": subject, "body": body, "read": False,
           "kind": kind, "sender_id": sender_id, "replyable": replyable, "date": date, "reply_labels": reply_labels, "artwork": artwork}
    clean = normalize([row])
    if not clean:
        return False
    messages.insert(0, clean[0]); s.career_inbox = messages
    return True

def deliver_template(s, key, message, **kwargs):
    return deliver(s,key,**message,**kwargs)

def welcome(s):
    return deliver_template(s, "welcome_inbox", copy.render_message("welcome", "welcome_inbox"))

def prestige_unlocks(s):
    if not getattr(s, "career_prestige", 0):
        return False
    return deliver_template(s, PRESTIGE_ID, copy.render_message("prestige", PRESTIGE_ID))

def visible(s, unread_only=False):
    return [m for m in getattr(s, "career_inbox", []) if not m.get("deleted") and mail_subscriptions.visible(m, getattr(s, "career_mail_subscriptions", None)) and (not unread_only or not m["read"])]


def delete(s, key):
    """Retain delivery IDs and duel history while hiding the message."""
    for m in getattr(s, "career_inbox", []):
        if m["id"] != key or m.get("deleted") or m.get("duel_status") == "started":
            continue
        if m.get("duel_status") == "pending":
            m["duel_status"] = "declined"
        m["deleted"] = True
        m["read"] = True
        return True
    return False


def unread(s):
    return sum(not m["read"] for m in visible(s))
