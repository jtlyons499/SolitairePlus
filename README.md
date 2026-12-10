# Solitaire+

A game about card games. Dynamic career progression, streamlined multiplayer, intelligent NPCs, minigames, and aliens. Now featuring a complete role-playing adventure and an expanded multiplayer action game.

![](https://i.imgur.com/jR7gUMW.png)

## Play the Game

**[Download Solitaire+ for Windows](https://github.com/jtlyons499/SolitairePlus/releases/latest)**

Available as a Windows installer or a portable ZIP. No Python installation required.

- Automatic in-game updates
- Singleplayer and online multiplayer
- Existing save files can be carried over
- No administrator privileges required for the standard installation

See the [installation guide](docs/INSTALLING.md) for help with installing, updating, transferring saves, and verifying downloads.

This application has been verified Stuxnet free since September 2026.

## What's New

- [Latest release](https://github.com/jtlyons499/SolitairePlus/releases/latest)
- [Full changelog](CHANGELOG.md)

### Career, Correspondence & Prestige (next release)

- **Solitaire:** Classic, Yukon and Stalactites, available in Career and Free Play.
- **Prestige:** Reach Level 50, 4,000 Global Rating and 1,000,000 fans simultaneously to permanently qualify for a new progression cycle with additional lifestyle and cosmetic unlocks.
- **Career inbox:** Read monthly standings, financial statements, NPC messages and private duel invitations.
- **Private duels:** Challenge NPCs in five supported games for cash stakes without affecting rated progression. Leaving an accepted duel forfeits the stake.
- **NPC economy:** Rivals have individual game preferences, persistent duel wallets and recurring income.
- **Customization:** New progression cosmetics and editable correspondence via `data/email_templates.json` (source or packaged data folder). See [email customization](docs/EMAIL_TEMPLATES.md).

### Beyond the Cards

- **Silver Spring RPG:** A standalone role-playing adventure with five character classes, quests, followers and tactical combat. Available in Free Play and through AceGames in Career mode.
- **AceGames:** A career gaming library with profile-specific RPG saves shared with Free Play.
- **Dead Man's Hand:** Singleplayer and online multiplayer action, configurable AI opponents, team and objective modes, expanded arenas and improved performance.
- **Poker Playoffs:** Repeatable eight-round career championships.
- **Score-Four:** Classic puzzles and four additional solo bonus targets.

For online multiplayer, all participants should use the same game version.

## Instant Play / Debug / Bypass Progression

Press **F10** to open the debug menu, which allows you to:

- Trigger Career Mode event nights.
- Simulate time and modify the career roster.
- Access Solitaire challenge modes and minigames.
- Award cash, XP, ratings, levels, and customization unlocks.
- Instantly win a Solitaire round using the Solitaire Challenges section.

## Development Roadmap

### Dead Man's Hand
- Expand and overhaul singleplayer gameplay.
- Improve and expand multiplayer PvP.

### Cryptid Creatures
- Reduce stagnation and repetition.
- Increase the speed of battles.
- Improve gameplay flow and clarity.

### Customization
- Continue adding missing achievement, creature, and case opening assets.

### Career Mode
- Additional choose-your-own-adventure story events.

## Running from Source

The files in this repository are the development source code. If you only want to play the game, download the Windows installer or portable ZIP instead of GitHub's automatically generated source code archives.

The project targets Python 3.14 (3.12 also works) and uses pygame-ce.

```bash
python -m pip install -r requirements.txt
python main.py
```

## Building a Windows Package Locally

```powershell
py -3.14 -m venv .venv
.\build_release.ps1
```

The build script installs the required dependencies, runs tests and asset checks, and creates a playable build at `dist/SolitairePlus/`.

A portable test ZIP is generated at `release/Solitaire-Windows.zip`.

Local builds are unsigned. Official releases are built and signed through GitHub Actions.

**Publisher certificate thumbprint:**

`22992BE8AB60E6FD6AB9BDAAA8914A492CE22810`

Official releases use a self-signed publisher certificate. The installer does not modify Windows certificate trust settings, and the updater verifies publisher signatures independently.
