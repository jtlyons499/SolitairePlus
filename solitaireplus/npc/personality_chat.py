"""Table chatter sampled from the NPC's full trait mix, using public events."""
import random
from solitaireplus.npc.personality import get_npc_traits, TRAIT_NAMES, npc_identity
from solitaireplus.games.poker.strategy import strategy_chat_line

# Lines describe intent or visible events, never unseen opponent cards.
TRAIT_CHAT = {
    "caution": {
        "check": ("Let's keep this small.", "I'll wait.", "Staying neutral."),
        "fold": ("Too much risk.", "Keeping my chips.", "Nah not this time."),
        "call": ("Just a call.", "Carefully.", "I'll follow..."),
        "bet": ("A measured bet.", "Guess I can give it a try."), "raise": ("I've thought this through.", "here we gooooo"),
        "all_in": ("No chips left to hold back.",), "loss": ("That was costly.", "That wasn't worth it."),
    },
    "aggressiveness": {
        "check": ("Your move.", "Checks and Balances, Benny Franks."), "bet": ("Let's put some chips in.", "Keep up.", "keeping moving peeps"),
        "raise": ("Price is going up.", "I'm pushing back.", "My turn."), "call": ("You're on.", "if u dare me..."),
        "all_in": ("All of it. Let's go.",), "win": ("That's how you do it.",),
    },
    "unpredictability": {
        "check": ("I check, believe it or not.", "What would life be without checks?"), "bet": ("Feeling adventurous.", "The gods compel me."),
        "raise": ("Didn't expect that, did you?", "Surprise, raise time!"), "fold": ("Changed my mind.", "A bold fold."),
        "call": ("Let's see where this goes.", "Coming along in the wagon.", "Skitching along like a skater."), "split": ("Well...good for us I guess.", "Oh...neat."),
    },
    "escalation": {
        "raise": ("You push, I push back.", "Let's take it up a notch.", "Go ahead and test me..."),
        "call": ("I'm not backing off yet.",), "bet": ("Let's turn up the pressure.", "Time to cook with gas."),
        "player_raise": ("Oh, we're doing this?", "You think you can hang?"), "player_bet": ("Challenge accepted.",),
    },
    "selectivity": {
        "check": ("Waiting for my time...",), "fold": ("This isn't my spot.", "Not worth it."),
        "bet": ("Time to commit.",), "raise": ("I like this spot.", "Got some faith in this one."),
        "win": ("Patience pays.", "Careful play makes my day."), "call": ("Worth a look.",),
    },
    "tenacity": {
        "fold": ("I'm staying in this game.", "Live to play another hand.", "Die another day..."),
        "check": ("Still here.", "The dream is still alive."), "call": ("I'm not done yet.",),
        "all_in": ("This is my last stand.", "Here we go!"), "bust": ("I tried to hang on.", "Wasn't cautious enough..."),
        "loss": ("I've still got chips.", "Not dead yet."),
    },
    "pessimism": {
        "fold": ("I don't see this improving.", "Already feels like trouble.", "I give up on everything..."),
        "check": ("Not feeling hopeful.", "Ugh, let's see."), "call": ("This might end badly.",),
        "win": ("Huh. Better than I expected.",), "loss": ("Saw that coming.", "Of course I lose...", "Stupid game.", "Rigged."),
        "player_raise": ("Of course it gets worse.", "Couldn't help yourself?"),
    },
    "bitterness": {
        "loss": ("I'll remember that.", "We're not finished.", "You..."),
        "win": ("Alright that was nice.", "Pleasant."), "raise": ("Let's settle this.", "I'm feeling it."),
        "bust": ("I'll remember this table.", "This isn't the last you'll hear of me...", "Your names are all going in my book."),
    },
}
NEUTRAL_CHAT = {
    "check": ("Check.", "We check those."), "call": ("I'll call.", "Calling all cars."), "bet": ("Let's play.", "Let's have some fun."),
    "raise": ("A little more.", "Spicing it up."), "fold": ("Next hand.","Next time.", "We go again..."),
    "all_in": ("All in.", "Everything I've got."), "win": ("Nice.", "Slay.", "Sweet."), "loss": ("Good hand.", "Unfort."),
    "split": ("Fair enough.", "Good for all of us."), "bust": ("Good game.",),
    "player_bet": ("Interesting.", "I see you...", "Okey doke."), "player_raise": ("A raise, huh?", "Look at you."),
    "player_all_in": ("Everything on the line.",), "player_call": ("Let's see.",),
    "player_fold": ("Next one.", "Y'all'll be ok."), "player_check": ("Okay.", "Clean check."),
}


def trait_chat(npc, event, rng=None, grudge_target=None, grudge_intensity=0.0):
    rng = rng or random
    traits = get_npc_traits(npc)
    if (grudge_target and traits["bitterness"] >= 7 and grudge_intensity >= 0.30
            and event in ("raise", "call", "bet", "loss", "player_raise", "player_bet")
            and rng.random() < 0.65):
        target = str(grudge_target)
        if target.casefold() in ("you", "player"):
            return rng.choice(("I haven't forgotten that hand.", "I'm coming for your chips.", "I live for revenge."))
        if event == "loss":
            return f"I'll remember that, {target}."
        return rng.choice((f"Your turn, {target}.", f"I'm not done with you, {target}."))
    pools = [(NEUTRAL_CHAT.get(event, ("Let's play.",)), 5)]
    for key in TRAIT_NAMES:
        lines = TRAIT_CHAT[key].get(event)
        if lines:
            pools.append((lines, max(0, traits[key] - 2)**2))
    pool = rng.choices(pools, weights=[weight for _, weight in pools], k=1)[0][0]
    return rng.choice(pool)


def game_trait_chat(game, npc_index, event, rng=None, target_player=False):
    rng = rng or random
    context = game.get_npc_grudge_context(npc_index)
    if target_player:
        npc = game.npcs[npc_index]
        score = game.personality_memory.intensity(npc_identity(npc, npc_index + 1),
                                                  "player", game.hand_number,
                                                  get_npc_traits(npc)["bitterness"])
        context = {"grudge_target": "You", "grudge_intensity": score}
    # Existing specific grudges retain priority. Replies to a player's action
    # must not reuse a stale decision from the NPC's previous turn.
    decisions = getattr(game, "npc_ai_last_decisions", ())
    if (not target_player and context.get("grudge_intensity", 0) < .30
            and 0 <= npc_index < len(decisions)):
        line = strategy_chat_line(decisions[npc_index], event, rng)
        if line:
            return line
    return trait_chat(game.npcs[npc_index], event, rng,
                      grudge_target=context.get("grudge_target"),
                      grudge_intensity=context.get("grudge_intensity", 0.0))
