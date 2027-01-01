"""Wild West-only durable preference; never changes profile save schema."""
import json
import os
import tempfile
from solitaireplus.app.runtime_support import user_data_dir
from solitaireplus.games.poker.wild_west_dealing import STYLES


def preference_path():
    return user_data_dir() / 'wild_west_dealing.json'


def load_style(path=None):
    try:
        value = json.loads((path or preference_path()).read_text(encoding='utf-8'))
        style = value.get('style') if isinstance(value, dict) else None
        return style if style in STYLES else 'realistic'
    except (OSError, ValueError, UnicodeError):
        return 'realistic'


def save_style(style, path=None):
    if style not in STYLES:
        raise ValueError('Invalid deal style')
    path = path or preference_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=path.parent, delete=False) as handle:
            temporary = handle.name
            json.dump({'style': style}, handle)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    finally:
        if temporary and os.path.exists(temporary):
            os.unlink(temporary)
