"""One-time career Prestige transition and persistent qualification."""
from copy import deepcopy
from solitaireplus.career.ratings import make_player_rating_bundle

FANS_REQUIRED = 1_000_000
RATING_REQUIRED = 4_000
LEVEL_REQUIRED = 50
ELIGIBILITY_VERSION = 2
JOBS = {
    "influencer": ("Influencer", 1500, 300),
    "fashion_model": ("Fashion Model", 2000, 900),
    "socialite": ("Socialite", 2400, 1500),
    "dictator": ("Dictator", 2900, 2500),
    "shadow_elite": ("Shadow Elite", 3500, 5000),
}
RESIDENCES = {
    "city_highrise": ("City Highrise", 25000),
    "dutton_ranch": ("Dutton Ranch", 75000),
    "palais_de_versailles": ("Palais de Versailles", 150000),
    "domus_aurea": ("Domus Aurea", 500000),
    "moonbase": ("Moonbase", 1000000),
}
COSMETICS = (("unlocked_menu_backgrounds", "bg_fresh_start"),
             ("unlocked_felts", "f_next_life"),
             ("unlocked_titles", "title_the_prestige"))

def refresh(s):
    if not getattr(s, "career_prestige", 0) and s.player_level >= LEVEL_REQUIRED and s.career_fans >= FANS_REQUIRED and s.career_rating >= RATING_REQUIRED:
        s.career_prestige_eligible = True
    return bool(getattr(s, "career_prestige_eligible", False)) and not getattr(s, "career_prestige", 0)

def grant_cosmetics(s):
    if getattr(s, "career_prestige", 0):
        for attr, item in COSMETICS:
            getattr(s, attr).add(item)

def transition(s):
    """Mutate only career progression; return snapshot for rollback."""
    if not refresh(s):
        raise ValueError("Prestige is unavailable or already completed")
    fields = ("career_prestige", "career_prestige_eligible", "career_rating", "career_ratings", "career_cash", "career_fans", "career_owned_residences", "career_last_fan_change", "career_last_fan_reason", "career_fan_trend", "career_fan_rewarded_jobs", "career_fan_news_milestones", "career_rating_news_flags", "career_news_items", "player_level", "player_xp", "player_xp_to_next", "level_up_queue", "current_level_up_data") + tuple(a for a, _ in COSMETICS)
    snapshot = {key: deepcopy(getattr(s, key)) for key in fields}
    s.career_prestige = 1
    s.career_prestige_eligible = False
    s.career_ratings = make_player_rating_bundle()
    s.career_rating = s.career_ratings["overall"]
    s.career_cash = s.career_fans = 0
    from solitaireplus.app.settings import LEVEL_XP_THRESHOLDS
    s.player_level = 1
    s.player_xp = 0
    s.player_xp_to_next = LEVEL_XP_THRESHOLDS[2]
    s.level_up_queue = []
    s.current_level_up_data = None
    s.career_owned_residences = list(dict.fromkeys(("dingy_apartment", s.career_residence)))
    s.career_last_fan_change = 0
    s.career_last_fan_reason = "Prestige"
    s.career_fan_trend = []
    s.career_fan_rewarded_jobs = {s.career_job}
    s.career_fan_news_milestones = set()
    s.career_rating_news_flags = set()
    grant_cosmetics(s)
    return snapshot

def rollback(s, snapshot):
    for key, value in snapshot.items():
        setattr(s, key, value)
