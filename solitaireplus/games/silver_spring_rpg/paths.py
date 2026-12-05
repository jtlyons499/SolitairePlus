"""Independent RPG paths; no working-directory dependence."""
import os
from pathlib import Path
from solitaireplus.app.paths import asset

ASSETS = asset("silver_spring_rpg")

def save_directory():
    base = Path(os.environ.get("LOCALAPPDATA") or Path.home() / ".local" / "share")
    shared = base / "SimpleSolitaire" / "SilverSpringRPG"
    scope = os.environ.get("SOLITAIRE_RPG_SAVE_SCOPE", "shared")
    if scope == "shared":
        return shared / "saves"
    if scope in {f"profile_{i}" for i in range(1, 6)}:
        return shared / "profiles" / scope / "saves"
    if scope == "guest":
        path = Path(os.environ["SOLITAIRE_RPG_GUEST_DIR"])
        if not path.is_absolute():
            raise ValueError("Guest save directory must be absolute")
        return path / "saves"
    raise ValueError("Invalid RPG save scope")

def resolve_asset(path):
    path = Path(path)
    if path.is_absolute():
        return path
    parts = path.parts
    if parts and parts[0] == "assets":
        parts = parts[1:]
    return ASSETS.joinpath(*parts)
