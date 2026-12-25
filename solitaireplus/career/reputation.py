"""Reputation rewards, deduplicated using persisted inbox IDs."""
from solitaireplus.career import inbox, email_templates
from solitaireplus.career.fans import get_player_public_appeal_trait, get_public_appeal_display_name


def react(s, old_trait, actual, publish):
    if getattr(s, "current_game_mode", None) not in ("career", "head_to_head"):
        return
    trait = get_player_public_appeal_trait(s.career_fan_trend, current_day=s.career_day)
    appeal = get_public_appeal_display_name(trait)
    prestige = getattr(s, "career_prestige", 0)
    if trait != old_trait:
        template = "reputation_" + trait
        key = f"reputation:p{prestige}:{s.career_day}:{trait}"
        message = email_templates.render_message(template, key, appeal=appeal)
        if inbox.deliver_template(s, key, message, kind="notice"):
            publish(message["subject"], message["body"], "reputation")
