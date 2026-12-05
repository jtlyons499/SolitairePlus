"""Silver Spring's shared interface palette and dialogue classification."""
BACKGROUND = (15, 19, 24)
FEED = (26, 32, 39)
PANEL = (32, 40, 48)
BORDER = (78, 92, 105)
TEXT = (230, 234, 237)
MUTED = (172, 187, 198)
ACCENT = (229, 194, 130)
BUTTON = (44, 55, 65)
HOVER = (65, 79, 91)
DIALOGUE = (156, 209, 222)
REWARD = (157, 216, 163)
WARNING = (246, 161, 145)

import re
_SPEAKER = re.compile(r"^[\w][\w .’'\-]{0,39}:\s+")

def message_color(text):
    """Conservative visual classification; explicit caller colors take precedence."""
    line = text.strip()
    low = line.lower()
    if low.startswith(("warning:", "error:", "you died", "you were defeated")):
        return WARNING
    if low.startswith(("you gained ", "you received ", "you earned ", "reward:", "quest complete")):
        return REWARD
    if _SPEAKER.match(line):
        return DIALOGUE
    return TEXT
