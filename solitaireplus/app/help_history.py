"""Editable Help -> History page data.

Write or paste each game's history into the ``lines`` list below. Long lines are
wrapped automatically by the Help screen. Blank strings create paragraph gaps.

Images are optional. If the file does not exist, the Help page simply uses the
full text area. Any image aspect ratio is accepted and preserved.
"""

HISTORY_HELP_PAGES = {
    "solitaire_history": {
        "category": "solitaire",
        "after": "solitaire_variants",
        "button": "History",
        "title": "Solitaire: History",
        "image": "assets/help/history/solitaire.png",
        "caption": "",
        "lines": [
            "Likely of German origin, the game emerged in the late 18th or early 19th century.",
            "Frequently called Patience in England, people have argued for decades over its name.",
            "Some state that the term Solitaire is simply any card game played alone.",
            "Some state that the term Patience refers exclusively to similar, two-player games.",
            "This random British woman, Mary Whitmore Jones, wrote like eight books about the game."
        ],
    },
    "holdem_history": {
        "category": "poker",
        "after": "holdem_controls",
        "button": "Hold'em History",
        "title": "Texas Hold'em: History",
        "image": "assets/help/history/texas_holdem.png",
        "caption": "",
        "lines": [
            "Born in Texas in the early 20th century, raised in Vegas in the 60s.",
            "The World Series of Poker was established in 1970, and one year later hold'em was selected as the main event.",
            "A 1988 court ruling in California declared hold'em a game of skill, cementing its uniqueness (and marketability)."
        ],
    },
    "draw_history": {
        "category": "poker",
        "after": "draw_controls",
        "button": "Draw History",
        "title": "Five-Card Draw: History",
        "image": "assets/help/history/five_card_draw.png",
        "caption": "",
        "lines": [
            "The basis for video poker, or VLTs.",
            "Way she goes."
        ],
    },
    "stud_history": {
        "category": "poker",
        "after": "stud_controls",
        "button": "Stud History",
        "title": "Seven-Card Stud: History",
        "image": "assets/help/history/seven_card_stud.png",
        "caption": "",
        "lines": [
            "Used to be really popular until hold'em came along.",
            "Now it exists primarily in online poker environments, not casinos."
        ],
    },
    "blackjack_history": {
        "category": "blackjack",
        "after": "blackjack_controls",
        "button": "History",
        "title": "Blackjack: History",
        "image": "assets/help/history/blackjack.png",
        "caption": "",
        "lines": [
            "Vingt-un! Veintiuno!",
            "May have existed as early as the 16th century, popular in France and Spain.",
            "The British assisted its spread, and it then was introduced to the US.",
            "Its growth in the U.S. began, depending on the account, anywhere from the early 1800s to the 1930s.",
            "A ten-to-one payout was guaranteed if the player\'s hand was an ace of spades and a black jack.",
            "That\'s not a thing anymore, but that\'s how we got the name."
        ],
    },
    "crazy_eights_history": {
        "category": "casual_cards",
        "after": "crazy_eights_controls",
        "button": "Eights History",
        "title": "Crazy Eights: History",
        "image": "assets/help/history/crazy_eights.png",
        "caption": "",
        "lines": [
            "According to Wikipedia, the game originated in the 1930s.",
            "The name comes from U.S. service members designated \'Section 8.\'",
            "A.k.a., you know, crazy."
        ],
    },
    "bango_history": {
        "category": "casual_cards",
        "after": "bango_controls",
        "button": "Bango History",
        "title": "Bango: History",
        "image": "assets/help/history/bango.png",
        "caption": "",
        "lines": [
            "It\'s like bingo but with playing cards, so whatever bingo\'s history is.",
        ],
    },
    "faro_history": {
        "category": "niche_games",
        "after": "faro_controls",
        "button": "Faro History",
        "title": "Faro: History",
        "image": "assets/help/history/faro.png",
        "caption": "",
        "lines": [
            "Another French contribution, written references to faro began during the reign of Louis XIV.",
            "In the early 19th century, in part due to its simplicity, it grew massively in German and America.",
            "Several US states declared it illegal to run faro tables, likely out of loserdom."
        ],
    },
    "five_o_history": {
        "category": "niche_games",
        "after": "five_o_controls",
        "button": "Five-O History",
        "title": "Five-O Poker: History",
        "image": "assets/help/history/five_o_poker.png",
        "caption": "",
        "lines": [
            "Five-O is a poker variant made for social networks.",
            "Not much more anyone needs to know."
        ],
    },
    "bluff_history": {
        "category": "niche_games",
        "after": "bluff_controls",
        "button": "Bluff History",
        "title": "Blind Man's Bluff: History",
        "image": "assets/help/history/blind_mans_bluff.png",
        "caption": "",
        "lines": [
            "A fun game to play in real life where the player sees every card but their own.",
            "The game has had at least one world championship, hosted in Dublin in 2010.",
            "Blind Man\'s Bluff is the only term for this game that isn\'t a slur against Native Americans.",
        ],
    },
    "horse_races_history": {
        "category": "horse_races",
        "after": "horse_races_betting",
        "button": "History",
        "title": "Horse Racing: History",
        "image": "assets/help/history/horse_races.png",
        "caption": "",
        "lines": [
            "I mean this one is fairly obvious.",
            "Romans probably. The hippodrome?",
            "Hippopotamus by the way means \'river horse\' which is cool."
        ],
    },
}
