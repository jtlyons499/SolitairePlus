"""Profile-local single-player Hold'em preferences. No timers or game state in saves."""
from solitaireplus.app import state


def normalize(raw=None):
    raw = raw if isinstance(raw, dict) else {}
    speed = raw.get('speed')
    return {'speed': speed if speed in ('slow', 'normal', 'fast') else 'normal',
            **{key: raw[key] if type(raw.get(key)) is bool else True
               for key in ('auto_deal', 'table_chat', 'popups')}}


def capture():
    state.career_holdem_preferences = normalize({
        'speed': state.holdem_table_speed,
        'auto_deal': state.holdem_auto_deal_enabled,
        'table_chat': state.holdem_table_chat_enabled,
        'popups': state.poker_chat_popups_enabled})


def restore():
    values = normalize(state.career_holdem_preferences)
    state.holdem_table_speed = values['speed']
    state.holdem_auto_deal_enabled = values['auto_deal']
    state.holdem_table_chat_enabled = values['table_chat']
    state.poker_chat_popups_enabled = values['popups']
