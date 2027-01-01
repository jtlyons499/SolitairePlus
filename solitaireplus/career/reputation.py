"""Reputation rewards, deduplicated using persisted inbox IDs."""
from solitaireplus.career import inbox, email_templates
from solitaireplus.career.fans import get_player_public_appeal_trait, get_public_appeal_display_name


REPUTATION_MAIL_COOLDOWN_DAYS = 180


def recently_notified(s, prestige, trait):
    prefix = f"reputation:p{prestige}:"
    for message in getattr(s, "career_inbox", []) or []:
        if not isinstance(message, dict):
            continue
        key = message.get("id", "")
        if not isinstance(key, str) or not key.startswith(prefix):
            continue
        day, sep, previous_trait = key[len(prefix):].partition(":")
        if not sep or previous_trait != trait:
            continue
        try:
            elapsed = s.career_day - int(day)
        except ValueError:
            continue
        if 0 <= elapsed < REPUTATION_MAIL_COOLDOWN_DAYS:
            return True
    return False


def react(s, old_trait, actual, publish):
    if getattr(s, "current_game_mode", None) not in ("career", "head_to_head"):
        return
    trait = get_player_public_appeal_trait(s.career_fan_trend, current_day=s.career_day)
    appeal = get_public_appeal_display_name(trait)
    prestige = getattr(s, "career_prestige", 0)
    if trait != old_trait and not recently_notified(s, prestige, trait):
        template = "reputation_" + trait
        key = f"reputation:p{prestige}:{s.career_day}:{trait}"
        message = email_templates.render_message(template, key, appeal=appeal)
        if inbox.deliver_template(s, key, message, kind="notice"):
            publish(message["subject"], message["body"], "reputation")
