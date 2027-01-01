"""Non-destructive career mail category subscriptions."""

GROUPS = (
    ("General Updates", (
        ("bank", "Bank statements", "Monthly financial changes and bank balances."),
        ("ratings", "Monthly rating updates", "Top-ten leaderboard and rating changes."),
        ("competition", "Competition updates", "Recent matches, tournament results and activity logs."),
        ("jobs", "Job updates", "New job opportunities and employment news."),
        ("fans", "Fanbase updates", "Fan milestones, bonuses and popularity changes."),
        ("lifestyle", "Lifestyle updates", "Landlords, dry cleaners and other services."),
        ("contracts", "Contract updates", "Sponsorship offers, signings and completions."),
        ("system", "System & progression updates", "Welcome mail, Prestige unlocks and other notices."),
    )),
    ("NPC Interactions", (
        ("duel_invites", "NPC duel invitations", "Direct challenges that you can accept or decline."),
        ("duel_results", "NPC duel results", "Winnings, losses and duel summaries."),
        ("npc", "NPC conversations", "Messages that may influence NPC relationships."),
    )),
)
KEYS = frozenset(key for _, items in GROUPS for key, _, _ in items)


def normalize(raw):
    return {key: raw.get(key, True) is not False for key in KEYS} if isinstance(raw, dict) else {key: True for key in KEYS}


def category(message):
    key = str(message.get("id", "")).lower()
    kind = str(message.get("kind", "")).lower()
    if kind == "duel" or key.startswith("duel:") and not key.endswith(":result"):
        return "duel_invites"
    if key.startswith("duel:") and key.endswith(":result"):
        return "duel_results"
    if kind == "npc" or key.startswith("npc_"):
        return "npc"
    if kind == "finance" or key.startswith("bank:"):
        return "bank"
    if kind == "leaderboard" or key.startswith("courrier:"):
        return "ratings"
    if key.startswith("sponsor:") or "contract" in key or "sponsor" in key:
        return "contracts"
    if key.startswith("notice:"):
        topic = key.split(":", 2)[1]
        return {"ratings":"ratings", "fans":"fans", "job":"jobs", "residence":"lifestyle"}.get(topic, "competition")
    if kind == "spam" or key.startswith("random:"):
        return "lifestyle"
    if any(word in key for word in ("job", "employment")):
        return "jobs"
    if any(word in key for word in ("fan", "milestone")):
        return "fans"
    if any(word in key for word in ("landlord", "laundry", "dry_clean", "rent", "lifestyle")):
        return "lifestyle"
    if any(word in key for word in ("match", "competition", "tournament", "game_log")):
        return "competition"
    return "system"


def visible(message, preferences):
    return normalize(preferences)[category(message)]
