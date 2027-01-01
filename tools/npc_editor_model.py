"""Roster editing and validation, independent of the GUI."""
from copy import deepcopy
from datetime import datetime
import json
from pathlib import Path
import random
import re
import tempfile
import unicodedata

from solitaireplus.career.fans import PUBLIC_APPEAL_TRAITS
from solitaireplus.career.ratings import CATEGORY_KEYS
from solitaireplus.npc.avatars import AVATAR_PARTS, OPTIONAL_PARTS, get_avatar_choices, valid_part_id
from solitaireplus.npc.personality import TRAIT_NAMES, LEGACY_TRAITS, get_npc_traits

CATEGORIES = ("Base game", "Prospect", "Prodigy")
ROSTER_FILES = ("npcs.json", "npc_prospects.json")
SUITS = ("Clubs", "Diamonds", "Hearts", "Spades")
TIERS = ("low", "mid", "strong", "elite")


def category(record, filename):
    if filename == ROSTER_FILES[0]:
        return CATEGORIES[0]
    return CATEGORIES[2] if record.get("force_prodigy") else CATEGORIES[1]


def filename_for(kind):
    return ROSTER_FILES[0 if kind == CATEGORIES[0] else 1]


def new_record(kind):
    return {"id": "", "name": "", "bio": "", "country": "", "hometown": "",
            "age": 25 if kind == CATEGORIES[0] else 8, "birthday_month": 1,
            "favorite_suit": "Spades", "skill_tier": "mid" if kind == CATEGORIES[0] else "low",
            "game_personality": "balanced", "public_appeal": "steady",
            "personality_traits": dict.fromkeys(TRAIT_NAMES, 5), "portrait": "",
            "avatar": {}, "initial_ratings": {}}


def new_id(name, kind, used_ids):
    stem = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower()
    stem = re.sub(r"[^a-z0-9]+", "_", stem).strip("_") or "npc"
    if kind != CATEGORIES[0]:
        stem = "prospect_" + stem
    candidate, count = stem, 2
    while candidate in used_ids:
        candidate = f"{stem}_{count}"
        count += 1
    return candidate


def random_avatar(rng=random):
    result = {"version": 1, "seed": rng.getrandbits(63)}
    for part, (_, prefix) in AVATAR_PARTS.items():
        result[part] = f"{prefix}_{rng.randint(1, 10):02d}"
    result["background"] = None
    if rng.random() < .75:
        result["glasses"] = None
    return result


def locations(rosters):
    result = {}
    for record in rosters:
        country, town = record.get("country"), record.get("hometown")
        if isinstance(country, str) and isinstance(town, str) and country and town:
            result.setdefault(country, set()).add(town)
    return {key: sorted(values) for key, values in sorted(result.items())}


def randomize(record, field, kind, places, rng=random):
    """Only change requested fields, preserving name, bio and ID."""
    if field == "country":
        if places:
            record["country"] = rng.choice(list(places))
            record["hometown"] = rng.choice(places[record["country"]])
    elif field == "hometown":
        towns = places.get(record.get("country"), [])
        if towns:
            record["hometown"] = rng.choice(towns)
    elif field == "age":
        record["age"] = rng.randint(5, 10) if kind != CATEGORIES[0] else rng.randint(18, 75)
    elif field == "birthday_month":
        record[field] = rng.randint(1, 12)
    elif field == "favorite_suit":
        record[field] = rng.choice(SUITS)
    elif field == "skill_tier":
        record[field] = rng.choice(TIERS) if kind == CATEGORIES[0] else "low"
    elif field == "public_appeal":
        record[field] = rng.choice(list(PUBLIC_APPEAL_TRAITS))
    elif field == "game_personality":
        record[field] = rng.choice(list(LEGACY_TRAITS))
        record["personality_traits"] = {k: rng.randint(1, 10) for k in TRAIT_NAMES}
    elif field in TRAIT_NAMES:
        record.setdefault("personality_traits", {})[field] = rng.randint(1, 10)
    elif field == "avatar":
        record["avatar"] = random_avatar(rng)
        record["portrait"] = ""
    elif field == "all":
        for key in ("country", "age", "birthday_month", "favorite_suit", "skill_tier",
                    "public_appeal", "game_personality", "avatar"):
            randomize(record, key, kind, places, rng)


def integer(value, label, low, high=None):
    try:
        n = int(value)
    except (TypeError, ValueError, OverflowError):
        raise ValueError(f"{label} must be a whole number.") from None
    if n < low or (high is not None and n > high):
        raise ValueError(f"{label} must be {low} or higher." if high is None
                         else f"{label} must be between {low} and {high}.")
    return n


def validate(record, kind, used_ids, existing=None):
    """Return a safe edited copy. Keep unknown metadata and stable IDs."""
    if kind not in CATEGORIES:
        raise ValueError("Select a roster category.")
    result = deepcopy(record)
    for key in ("name", "bio", "country", "hometown", "portrait"):
        result[key] = str(result.get(key) or "").strip()
    if not result["name"]:
        raise ValueError("Enter a name before saving.")
    if not result["country"] or not result["hometown"]:
        raise ValueError("Country and hometown are required.")
    result["id"] = existing["id"] if existing else new_id(result["name"], kind, used_ids)
    result["age"] = integer(result.get("age"), "Age", 0)
    birthday = result.get("birthday_month")
    if birthday in ("", None):
        result.pop("birthday_month", None)
    else:
        result["birthday_month"] = integer(birthday, "Birthday month", 1, 12)
    for key, options in (("favorite_suit", SUITS), ("skill_tier", TIERS),
                         ("game_personality", LEGACY_TRAITS), ("public_appeal", PUBLIC_APPEAL_TRAITS)):
        value = result.get(key)
        if value in ("", None) and key == "public_appeal":
            result.pop(key, None)  # preserve implicit appeal
        elif value not in options:
            if not existing or value != existing.get(key):
                raise ValueError(f"Invalid {key.replace('_', ' ')}.")
    traits = dict(result.get("personality_traits") or {})
    for key in TRAIT_NAMES:
        traits[key] = integer(traits.get(key), key, 1, 10)
    result["personality_traits"] = traits
    ratings = {key: integer(value, key + " rating", 100)
               for key, value in result.get("initial_ratings", {}).items()
               if key in CATEGORY_KEYS and value not in ("", None)}
    if ratings:
        result["initial_ratings"] = ratings
    else:
        result.pop("initial_ratings", None)
    avatar = result.get("avatar") or {}
    if avatar:
        for part in AVATAR_PARTS:
            choice = avatar.get(part)
            if not valid_part_id(part, choice) and not (part in OPTIONAL_PARTS and choice is None):
                raise ValueError(f"Invalid avatar choice: {part}.")
    if kind != CATEGORIES[0]:
        result["is_prospect"] = True
        # Old templates' ages were ignored at arrival. Opt in on new NPCs or
        # when explicitly changing an existing template's age.
        if existing is None or "arrival_age" in existing or result["age"] != existing.get("age"):
            result["arrival_age"] = result["age"]
        if kind == CATEGORIES[2]:
            result["force_prodigy"] = True
        else:
            result.pop("force_prodigy", None)
    if not avatar:
        result.pop("avatar", None)
    return result


class RosterStore:
    def __init__(self, root):
        self.root = Path(root)
        self.data = self.root / "data"
        self.originals = {}
        self.rosters = {}
        for filename in ROSTER_FILES:
            raw = (self.data / filename).read_bytes()
            roster = json.loads(raw.decode("utf-8-sig"))
            if not isinstance(roster, list) or any(not isinstance(row, dict) or not row.get("id") for row in roster):
                raise ValueError(f"Invalid roster: {filename}")
            self.originals[filename], self.rosters[filename] = raw, roster
        ids = [r["id"] for r in self.all_records()]
        if len(ids) != len(set(ids)):
            raise ValueError("Duplicate NPC IDs in the source rosters. Resolve before editing.")

    def all_records(self):
        return [row for roster in self.rosters.values() for row in roster]

    def save_roster(self, filename, updated):
        # Detect external edits to either roster before writing.
        for name, raw in self.originals.items():
            if (self.data / name).read_bytes() != raw:
                raise ValueError("Roster changed on disk. Close and reopen the editor before saving.")
        ids = [r["id"] for name, roster in self.rosters.items()
               for r in (updated if name == filename else roster)]
        if len(ids) != len(set(ids)):
            raise ValueError("Duplicate NPC ID.")
        path = self.data / filename
        backup_dir = (self.root / ".git" / "npc-editor-backups"
                      if (self.root / ".git").is_dir() else self.data / ".npc_editor_backups")
        backup_dir.mkdir(parents=True, exist_ok=True)
        backup = backup_dir / (datetime.now().strftime("%Y%m%d_%H%M%S_%f") + "_" + filename)
        backup.write_bytes(self.originals[filename])
        raw = (json.dumps(updated, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
        temp = None
        try:
            with tempfile.NamedTemporaryFile(dir=self.data, delete=False) as handle:
                temp = Path(handle.name)
                handle.write(raw)
            temp.replace(path)
        finally:
            if temp and temp.exists():
                temp.unlink()
        self.rosters[filename], self.originals[filename] = updated, raw
        return backup

    def save(self, record, kind, existing_id=None):
        filename = filename_for(kind)
        roster = self.rosters[filename]
        existing = next((r for r in roster if r["id"] == existing_id), None)
        if existing_id and existing is None:
            raise ValueError("Existing NPCs cannot be moved between roster files.")
        result = validate(record, kind, {r["id"] for r in self.all_records()}, existing)
        updated = [result if r["id"] == existing_id else r for r in roster]
        if existing is None:
            updated.append(result)
        return result, self.save_roster(filename, updated)

    def delete(self, filename, npc_id):
        roster = self.rosters[filename]
        updated = [r for r in roster if r["id"] != npc_id]
        if len(updated) == len(roster):
            raise ValueError("NPC not found.")
        if not updated:
            raise ValueError("Cannot delete the last NPC from a roster.")
        return self.save_roster(filename, updated)
