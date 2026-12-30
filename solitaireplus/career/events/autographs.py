from solitaireplus.app import paths, state
import copy
import re
import json
import math
import random
import pygame

AUTOGRAPH_CANVAS_RECT = pygame.Rect(333, 444, 700, 132)
AUTOGRAPH_CLEAR_RECT = pygame.Rect(390, 590, 210, 46)
AUTOGRAPH_SUBMIT_RECT = pygame.Rect(766, 590, 210, 46)
MESSAGE_RECTS = [pygame.Rect(333, 225 + i * 47, 700, 42) for i in range(4)]
DATA_PATH = paths.data("autograph_events.json")

DEFAULT_REQUESTER_NAMES = ("Alex", "Sophie", "James", "Olivia", "Morgan", "Charlie", "Max", "Emily", "Jordan", "Taylor", "Sam", "Riley")


def resolve_fan_text(text, variables):
    return re.sub(r"\{(fan_name|player|fan_type)\}", lambda match: variables[match.group(1)], str(text))


class AutographEvent:
    def __init__(self):
        self.templates = []
        self.index = 0
        self.scores = []
        self.complete = False
        self.feedback = ""
        self.awaiting_reaction = False
        self.selected = None
        self.strokes = []
        self.drawing = False

    def start(self):
        self.__init__()
        with DATA_PATH.open("r", encoding="utf-8") as file:
            data = json.load(file)
            fans = data["fans"]
        valid = [f for f in fans if isinstance(f, dict) and isinstance(f.get("messages"), list) and len(f["messages"]) == 4 and all(isinstance(m, dict) and isinstance(m.get("text"), str) and isinstance(m.get("score"), (int, float)) for m in f["messages"])]
        if not valid:
            raise ValueError("autograph_events.json requires at least one fan with four messages")
        selected = random.sample(valid, min(len(valid), 2))
        raw_names = data.get("requester_names", [])
        names = list(dict.fromkeys(n.strip() for n in raw_names if isinstance(n, str) and n.strip())) if isinstance(raw_names, list) else []
        if len(names) < len(selected):
            names = list(dict.fromkeys(names + list(DEFAULT_REQUESTER_NAMES)))
        for template, name in zip(selected, random.sample(names, len(selected))):
            fan = copy.deepcopy(template)
            variables = {"fan_name": name, "player": str(state.player_name or "Carder"), "fan_type": str(fan.get("name", "Fan"))}
            fan["name"] = f"{variables['fan_type']} {name}"
            fan["request"] = resolve_fan_text(fan.get("request", ""), variables)
            for message in fan["messages"]:
                for field in ("text", "reaction"):
                    message[field] = resolve_fan_text(message.get(field, ""), variables)
            self.templates.append(fan)
        self.feedback = "Choose a message and sign below."

    @property
    def current_template(self):
        return self.templates[self.index] if self.index < len(self.templates) else None

    def choose_message(self, index):
        if not self.complete and not self.awaiting_reaction and 0 <= index < 4:
            self.selected = index

    def begin_trace(self, position):
        if self.complete or self.awaiting_reaction or not AUTOGRAPH_CANVAS_RECT.inflate(-8,-8).collidepoint(position):
            return False
        self.strokes.append([position])
        self.drawing = True
        return True

    def add_trace_point(self, position):
        if not self.drawing:
            return False
        if not AUTOGRAPH_CANVAS_RECT.inflate(-8,-8).collidepoint(position):
            self.end_trace()
            return False
        if math.dist(self.strokes[-1][-1], position) >= 2:
            self.strokes[-1].append(position)
        return True

    def end_trace(self):
        self.drawing = False

    def clear_trace(self):
        self.strokes = []
        self.drawing = False

    def has_signature(self):
        points = [p for stroke in self.strokes for p in stroke]
        return len(points) >= 2 and (max(p[0] for p in points)-min(p[0] for p in points) >= 25 or max(p[1] for p in points)-min(p[1] for p in points) >= 25) and sum(math.dist(a,b) for stroke in self.strokes for a,b in zip(stroke,stroke[1:])) >= 35

    def submit_current(self):
        if self.complete or self.awaiting_reaction or self.current_template is None:
            return None
        if self.selected is None or not self.has_signature():
            self.feedback = "Select a message and draw a signature before submitting."
            return None
        message = self.current_template["messages"][self.selected]
        score = max(0, min(100, float(message["score"])))
        self.scores.append(score)
        self.feedback = str(message.get("reaction", ""))
        self.awaiting_reaction = True
        self.drawing = False
        return score

    def acknowledge_reaction(self):
        if not self.awaiting_reaction:
            return False
        self.awaiting_reaction = False
        self.index += 1
        self.complete = self.index >= len(self.templates)
        self.selected = None
        self.clear_trace()
        self.feedback = "Choose a message and sign below."
        return True

    def average_accuracy(self):
        return sum(self.scores) / len(self.scores) if self.scores else 0.0
