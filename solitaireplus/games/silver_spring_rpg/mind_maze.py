import random
import json
from .paths import resolve_asset


def make_room(row, col):
    return {
        "row": row,
        "col": col,
        "doors": {"up": False, "down": False, "left": False, "right": False},
        "visited": False,
        "revealed": False,
        "unlocked": False,
    }

def load_mind_maze_questions(path="assets/data/mind_maze_questions.json"):
    with open(resolve_asset(path), "r", encoding="utf-8") as f:
        return json.load(f)

def make_test_maze(rows=5, cols=5):
    grid = [[make_room(r, c) for c in range(cols)] for r in range(rows)]

    # simple path for testing
    grid[0][0]["doors"]["right"] = True
    grid[0][1]["doors"]["left"] = True

    grid[0][1]["doors"]["down"] = True
    grid[1][1]["doors"]["up"] = True

    grid[1][1]["doors"]["right"] = True
    grid[1][2]["doors"]["left"] = True

    start_row, start_col = 0, 0
    exit_row, exit_col = 1, 2

    grid[start_row][start_col]["visited"] = True
    grid[start_row][start_col]["revealed"] = True
    grid[start_row][start_col]["unlocked"] = True

    return {
        "rows": rows,
        "cols": cols,
        "grid": grid,
        "player_row": start_row,
        "player_col": start_col,
        "exit_row": exit_row,
        "exit_col": exit_col,
        "pending_move": None,
        "question": None,
        "question_options": [],
        "correct_answer": None,
        "status": "Find the exit.",
        "difficulty": 1,
        "question_type": None,
    }

def get_room(mm, row, col):
    if 0 <= row < mm["rows"] and 0 <= col < mm["cols"]:
        return mm["grid"][row][col]
    return None


def direction_to_delta(direction):
    return {
        "up": (-1, 0),
        "down": (1, 0),
        "left": (0, -1),
        "right": (0, 1),
    }.get(direction, (0, 0))


def move_player_to(mm, row, col):
    mm["player_row"] = row
    mm["player_col"] = col

    room = get_room(mm, row, col)
    if room:
        room["visited"] = True
        room["revealed"] = True
        room["unlocked"] = True

    if row == mm["exit_row"] and col == mm["exit_col"]:
        mm["status"] = "You found the exit!"
    else:
        mm["status"] = "Moved."


def set_question_for_room(mm, target_row, target_col, questions):
    if not questions:
        mm["status"] = "No questions loaded."
        return

    difficulty = int(mm.get("difficulty", 1))
    eligible = [q for q in questions if int(q.get("difficulty", 1)) == difficulty]

    if not eligible:
        eligible = questions

    q = random.choice(eligible)
    mm["pending_move"] = (target_row, target_col)
    mm["question"] = q["question"]
    mm["question_options"] = q["options"][:]
    mm["correct_answer"] = q["answer"]
    mm["question_type"] = q.get("type", "trivia")
    mm["status"] = "Answer correctly to enter the room."


def try_move(mm, direction, questions):
    cur_row = mm["player_row"]
    cur_col = mm["player_col"]
    current_room = get_room(mm, cur_row, cur_col)

    if not current_room:
        mm["status"] = "Current room is invalid."
        return

    if not current_room["doors"].get(direction, False):
        mm["status"] = "Dead end."
        return

    dr, dc = direction_to_delta(direction)
    target_row = cur_row + dr
    target_col = cur_col + dc
    target_room = get_room(mm, target_row, target_col)

    if not target_room:
        mm["status"] = "You cannot go that way."
        return

    if target_room["unlocked"]:
        move_player_to(mm, target_row, target_col)
        return

    set_question_for_room(mm, target_row, target_col, questions)

def room_art_key(room):
    dirs = []
    for d in ("up", "down", "left", "right"):
        if room["doors"].get(d):
            dirs.append(d)
    return "_".join(dirs) if dirs else "dead_end"

def answer_question(mm, chosen_answer):
    if not mm.get("question") or mm.get("pending_move") is None:
        mm["status"] = "No question is active."
        return

    target_row, target_col = mm["pending_move"]

    if chosen_answer == mm["correct_answer"]:
        target_room = get_room(mm, target_row, target_col)
        if target_room:
            target_room["unlocked"] = True
            target_room["revealed"] = True
        move_player_to(mm, target_row, target_col)
    else:
        mm["status"] = "Wrong answer. The room stays locked."

    mm["pending_move"] = None
    mm["question"] = None
    mm["question_options"] = []
    mm["correct_answer"] = None
    mm["question_type"] = None

def start_mind_maze():
    mm = make_test_maze()
    mm["questions"] = load_mind_maze_questions()
    return mm