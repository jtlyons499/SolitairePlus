# Changelog

All notable changes to Solitaire+ are recorded here. The newest version is at the top.

## [Unreleased]

## [0.4.1] - 2027-01-01

### Fixed
- Resolved an updater connectivity issue affecting systems with outdated or expired certificate trust chains.
- Added a secure fallback certificate store while preserving native system certificate trust.
- Improved update connection error reporting and diagnostic logging.

### Security
- Prevented insecure HTTPS-to-HTTP redirects during update downloads.
- Preserved existing publisher signature verification, file integrity checks, and automatic rollback.

### Technical
- Updated SolitaireUpdater to v1.0.3.
- Added regression tests for HTTPS connectivity, certificate validation, and incremental and full update downloads.

## [0.4.0] - 2027-01-01

### Added — Wild West Hold'em

#### Table setup and dealing
- Introduced an independent single-player Hold'em experience with four NPC opponents at a saloon table with an elaborate web of player/NPC interactions.
- Added Realistic, Hybrid, and Automatic dealing modes, staged card distribution, deck and burn-card management, placement validation and correction/reset controls.
- Added dealing practice, configurable assistance, deck stacking, peeking, and burn-card swapping.
- Added dealer mistakes, cheating attempts and detection, distrust, accusations, escalating notoriety and disputes.
- Added default, randomized, and custom rosters, random previews and rerolling, and textured set-up controls.

#### Characters and social simulation
- Added 43 character definitions with unique combinations of ages, poker skills, aggression, dispositions, personality modifiers, and portrait support.
- Added directional relationships, friendships, alliances, rivalries, grudges, trust, and distrust.
- Added moods influenced by poker outcomes, with consequences for betting, social interactions, and confrontations.
- Added memory of betrayal, defense, apologies and truces, apology refusals, apology demands, reconciliation, and voluntary departure.
- Added spontaneous NPC conversations and independent multi-hand conflict escalation.
- Added direct and third-party social interactions: rumors, defense, praise, mockery, questions about honesty, apologies, truces, reconciliation, and taking sides.
- Added option to purchase whiskey for individual NPCs or buy rounds for the entire table, jokes, six selectable whistling tunes, table drumming, smoking permission requests, cigarettes, philosophical lectures, and frontier tales.
- Added chatty, neutral, and quiet social types, smoking preferences, song rankings, individual responses, social fatigue, and diminishing returns.

#### Drinking and confrontations
- Added individual willingness to drink, acceptance/refusal, payment for accepted drinks, a hidden inebriation meter from 0–100, and gradual sobering up between hands.
- Added intoxication-related poker assessment errors, dealing mistakes, chat messages, and graded confrontation penalties.
- Added personal duels and NPC standoffs, ammunition, intervention choices, apologies, recovery periods, and eliminations.
- Added individual reaction speed, restraint, resolve, and spatial shot windows. Age, mood, and intoxication levels affect duel performance.
- Added distinct bankrupt/deceased indicators and hover-over character inspection panels with relationships, status, grudge, and effective duel statistics.

#### Persistent progression
- Persistent, independent Wild West XP and leveling system: +10 for winning a hand, +25 for a player-caused gunfight elimination, and +125 for being the last outlaw standing. Dealing practice does not award XP.
- Added cumulative ten-level rewards, persistent cosmetic ownership across Solitaire+, XP recovery, and duplicate-award protection.
- Added progression display and rewards screen. Gameplay boosts earned from leveling up can be disabled independently of XP and cosmetics.

| Level | XP | Reward |
|---|---:|---|
| 1 | 0 | Standard gameplay |
| 2 | 100 | "Cowboy" menu background, +5% card-peeking stealth and rumor effectiveness |
| 3 | 200 | "The Good" menu title, +8% defense, reconciliation and praise effectiveness; slower opponent reactions (5% longer reaction time) |
| 4 | 300 | "Lasso" cursor, +10% deck-stacking and exposure stealth |
| 5 | 400 | +10% burn-card swapping stealth, protection against first actual missed personal-duel shot per run |
| 6 | 500 | "Cowpoke" menu background, +15% wider shot window in duels |
| 7 | 600 | "Western Stars" avatar top, +15% apology and truce effectiveness |
| 8 | 700 | "Gunslinger" avatar top, Hypnotize ability once per run |
| 9 | 850 | "Tombstone" avatar top, 25% reduced blunder consequences |
| 10 | 1000 | Rocket Launcher in lieu of revolver, 2.2× spatial shot window (stacks with Level 6) |

- Hypnotize ability clears active opponents' distrust towards user once per run, without erasing grudges or relationships.
- Rocket Launcher increases the spatial shot window and uses dedicated firing/elimination sounds. The standard revolver is retained without the applicable boost.

#### Dialogue and presentation
- Over 400 original lines of Wild West dialogue, including contextual conversations, accusations, social activities, intoxication and confrontations.
- Added rotating dialogue pools, contextual relationship/mood/phase selectors, and immediate-repeat avoidance.
- Added paced conversation, immediate urgent messages, duplicate suppression, bounded queues, and protection against stale dialogue from eliminated characters.
- Added expanded chat, scrollable Saloon History, unread glow, improved wager displays, payout details, dealing controls, and tooltips.
- Added dialogue validation, recovery snapshots, and fallback handling. Sound effects honor global SFX volume.

### Added — Career systems

#### Sponsorships and public relations
- Added ten sponsor definitions across six tiers, with Solitaire+ at the top in its own tier.
- Added eligibility requirements, payments, contract durations, descriptions, controversy warnings, and clickable sponsor details.
- Added personalized offers, signings, completions, and repeat-contract correspondence. 74 personalized sponsorship email entries.
- Added contract history, lifetime payments, duration variables, paragraph templates, and persistent contract state.
- Added seven sponsor-specific controversy event definitions across two sponsor configurations, with randomized scheduling, probability, fan-loss ranges, harmless outcomes, and no-incident chances. Reloads do not reroll scheduled incidents.
- Added PublicRelations.ug as the parent website for "Narci PR" and The Scandal Scribe, slotted in the career hub alongside the Job Finder and Real Estate website buttons.
- Added six PR employee profiles and five Scandal Scribe employee profiles, 10 regular tabloid articles, and one final article definition.
- Added randomized NPC appearances, explanatory disclaimers, unread article glow, yellow active-tab borders, and contract selection styling.
- Added milestone-driven press publication opportunities tied to achievements, fans, jobs, residences, levels, wins, cash, playtime, and cryptid discoveries.

#### Records, tracking, and correspondence
- Added per-profile Career records, observed rating/cash/fan/level peaks, milestone history, activity, and financial records.
- Added active Career playtime and per-game time tracking.
- Added Star Tracker ranking by fans, rating, and Public Appeal, with a search function.
- Added persistent NPC watchlists and rank-preserving leaderboard filtering.
- Added non-destructive inbox subscriptions by mail category.
- Added reputation rewards and duplicate-notification protection.

### Changed — Career activities and progression
- Integrated Wild West Hold'em as a Career Action Event, with a victory reward of $3,000 and defeat/abandonment penalty of $1,000, with the penalty limited so that Career funds do not fall below $1,000.
- New months schedule one Wild West and one existing Dead Man's Hand event, with at most two ordinary Solitaire challenges. Historical calendar entries are preserved.
- Added isolated Career attempt settlement, day advancement, duplicate-reward protection, and interrupted-attempt recovery. Standalone Wild West Hold'em cannot alter Career event state.
- Replaced signature tracing with personalized autograph interactions: 14 fan templates, 42 requester names, four message choices per template (56 total), individualized satisfaction and reactions, freehand multi-stroke signatures, and clear/submit controls.
- Each autograph event presents two fans.
- Improved Public Appeal persistence, positive fan momentum grace/decay, autograph rewards scaled to existing fans, and press interview fan gains/losses by approximately 20%.
- Added 180-day cooldown for repeated Public Appeal promotion emails.
- Improved calendar skip-ahead controls and hitboxes.

### Changed — Existing poker games

#### Shared intelligence
- Integrated persistent Career NPC wealth into betting risk tolerance, relative buy-in costs, opening bets, raises, calls, bluffing, and wager sizing across all five existing single-player variants.
- Preserved personality, skill, stack pressure, and hidden-information restrictions.
- Improved all-in legality, contested showdowns, wager caps, and betting validation.

#### Blind Man's Bluff
- Added configurable tables for one to five AI opponents, dedicated setup, delayed buy-in deduction, dynamic seating, chip animation, and stack displays.
- Added layered portrait support and initials fallback, setup sounds, readable chat, and opaque quick-chat menus for readability.
- Improved estimated equity/pot odds, restraint against strong visible cards, multiway bluffing, and decisions against all-in opponents.

#### Five-O Poker
- Changed final two cards in each column to remain hidden from opponents until showdown, the AI opponent accounts for unknown cards.
- Improved affordable opening-bet calls, restraint against repeated raises, and showdown descriptions.
- Removed overlapping result banner, improved chat scrolling and opaque quick-chat menus, fixed showdown crash after certain raise-call sequences.

#### Five Card Draw and Seven Card Stud
- Improved chat font sizing, wrapping, scrollable history, scrollbars, rendering efficiency, and opaque quick-chat backgrounds.

### Changed — Dead Man's Hand
- Added configurable gravity and jumping settings, allowing higher jumps and slower falls.
- Added configurable starting health for customized matches.
- Removed overhead enemy health bars for a cleaner and more immersive combat experience.
- Added color-coded bot outlines to distinguish shield damage (blue) from health damage (red).
- Improved visual combat feedback and the readability of enemy damage states.

### Changed — Solitaire and other games
- Added preverified randomized Classic/Klondike and variant deal infrastructure, including Yukon and Stalactites proof-backed deals.
- Improved Score-Four hints to prioritize positive integers, then nonnegative integer solutions, while retaining exact rational arithmetic and fractional intermediate solutions.
- Faro: improved rounded panels, wager spacing, click guidance, and static rendering caches.
- Roulette: improved wager highlighting, chip labels, and dozen/column descriptions.
- Horse Racing: improved betting previews, overflow indicators, chip labels, and panel caches, while preserving "Full Res" / "Crusty" rendering paths.

### New writing content
- Over 400 original lines of Wild West dialogue, covering character relationships, rivalries, accusations, drinking, social activities and confrontations.
- 43 Wild West characters with individual personalities, behavioral traits and social preferences.
- Ten fictional sponsors with personalized correspondence, company descriptions and potential controversies, including 74 sponsorship email entries.
- Eleven tabloid article definitions and eleven public relations and tabloid employee profiles.
- Fourteen personalized autograph encounter templates, featuring 42 requester names and 56 selectable messages.
- Selective re-writing of NPC bios

### Artwork, customization, and interface
- Updated splash artwork for v0.4.0 with a pulsing golden release announcement.
- Added seven unlockable cosmetics: two backgrounds, one title, one cursor, and three avatar tops.
- Added avatar-top category, layering, locked previews, and global ownership integration.
- Added 27 custom achievement icons compared with v0.3.0, all achievements should now have their own custom icon.
- Added five dedicated Wild West sound effects: fatal outcome, revolver firing, revolver elimination, rocket firing, and rocket elimination.
- Corrected rounded-panel overflow across Profile Editor, Career Event Selection, Career Events, Head-to-Head Solitaire, King Pong, Suit Snake, Battle Bosses, Arcade Hub, Arcade Machine Selection, and Ace Invaders.
- Improved typography, artwork handling, wrapping, scrollbars, hitboxes, selection indicators, and layout consistency.

### Performance, persistence, and stability
- Further optimized Career calendar history, leaderboard calculations, monthly rollover, display scaling, and NPC rating processing to reduce repeated work and improve responsiveness, particularly in long-running careers.
- Optimized save-data construction, encoding, backup interval checks, and redundant backup JSON validation. Retained atomic saves, rotating backups and recovery mechanisms.
- Improved chat rendering and cached repeated casino panel rendering.
- Corrected sponsorship formatting/template handling, Five-O evaluation, dealing resets, repeated notoriety warnings, invalid-action queue flooding, stale eliminated-character dialogue, overlapping payout controls, wager displays, and reaction-speed labels.
- Improved missing-resource handling, dialogue recovery, and roster previews.
- Corrected updater packaging classification to avoid stale dialogue reuse. Excluded known private/development paths and non-runtime authoring review data from packages.
- Synchronized release-facing game and Windows resource version to 0.4.0.

### Developer tools and validation
- Added F9 performance profiling, CSV reports and frame-stage/calendar/autosave/rollover diagnostics.
- Added F8 Wild West inspection/debug menu, drinking simulations, progression, and confrontation diagnostics.
- Added consolidated dialogue validation, asset/source inventories, and expanded regression tests for poker, Career, customization, persistence, and packaging.

## [0.3.0] - 2026-12-09

### Career, Correspondence & Prestige
- Added Yukon and Stalactites Solitaire alongside Classic, with hints, undo, restart and Free Play support.
- Rebalanced Strategy rating progression and expanded career levels to 50, with new cosmetic unlocks and uncapped fan growth.
- Added Prestige qualification at Level 50, 4,000 Global Rating and 1,000,000 fans, with a fresh career progression cycle, retained collectibles and new lifestyle unlocks.
- Added five Prestige jobs and residences, including job-specific calendar activities.
- Added a career inbox with monthly standings, financial statements, unlock notices, NPC correspondence and fictional company messages.
- Added NPC relationships, reply choices and private unrated duels in Score-Four, Head-to-Head Solitaire, Texas Hold'em, Five Card Draw and Seven Card Stud.
- Added persistent NPC duel wallets, monthly income, individual game preferences and more varied rival invitations.
- Added editable email templates, custom reply labels and optional message artwork.

### Improvements and fixes
- Improved career calendar and save performance, particularly in long-running careers.
- Cached repeated Solitaire move calculations and email rendering work.
- Improved recovery-save handling and interrupted duel settlement, including forfeit-appropriate correspondence.
- Corrected difficulty reward descriptions, Prestige qualification text, variant pause timing and card selection behavior.
- Improved customization previews, Solitaire victory presentation, email readability and currency formatting.
- Expanded regression coverage for career progression, correspondence, duel wallets and Solitaire variants.

## [0.2.0] - 2026-12-06
### Streamlined Multiplayer

A decent-sized overhaul of the Solitaire+ multiplayer experience, featuring unified card game sessions within one lobby (no need to start new lobbies for different games), improved Texas Hold'em, additional Score-Four challenges, unrestricted multiplayer customization and visual improvements to Dead Man's Hand.

#### Multiplayer Cards
- Introduced a unified multiplayer lobby for Texas Hold'em, Bluff, Roulette and Score-Four.
- Switch between games without creating a new room or reconnecting.
- Retain room codes, connected players and chat history between games.
- Improved lobby navigation, game selection and disconnect handling.

#### Texas Hold'em
- Redesigned the multiplayer table layout, player panels and betting controls.
- Added searchable NPC selection with character portraits, randomized selection and shuffle options.
- Improved card dealing, card flipping and chip payout animations.
- Introduced personality-based NPC dialogue and player Quick Chat.
- Added individually configurable speech bubbles.
- Improved showdown presentations and winning card highlights.
- Added clearer displays of individual profits and losses.
- Improved chat scrolling and general table readability.

#### Score-Four
- Added multiplayer support for Make 12, Make 36, Make 48 and Make 100.
- Hosts can select from five puzzle targets, including Classic Make 24.
- Added post-round puzzle solution reveals.
- Improved lobby indicators and solution validation.

#### Multiplayer Customization
- Removed level restrictions from multiplayer cosmetics.
- All available multiplayer backgrounds, table felts and card backs are unlocked immediately.
- New players can customize their experience without grinding for unlocks.
- Existing multiplayer XP and singleplayer cosmetic progression remain intact.

#### Dead Man's Hand
- Added an interactive multiplayer radar.
- Teammates appear as yellow markers, while enemy firing locations temporarily appear in red.
- Added King of the Hill objective markers.
- Added an individual radar visibility toggle using M.
- Increased standard wall height to improve arena appearance and reduce visual inconsistencies when jumping.
- Added shaded architectural wall trim.
- Preserved existing low cover and elevated terrain mechanics.

#### General Improvements
- Improved multiplayer stability and session management.
- Expanded automated regression testing.
- Optimized the Windows release pipeline to reduce redundant builds.
- Various interface improvements and bug fixes.

## [0.0.10] - 2026-12-05
### Fixed
- Fixed an issue preventing hosts from starting multiplayer Texas Hold'em tables with human or NPC opponents.

## [0.0.9] - 2026-12-05

### Beyond the Cards

Silver Spring RPG joins Solitaire+, alongside a new career game library, expanded Dead Man's Hand multiplayer, repeatable Poker Playoffs and new Score-Four challenges.

### Silver Spring RPG and AceGames
- Play a complete singleplayer role-playing adventure with five classes, quests, followers, equipment, abilities and boss encounters.
- Explore Silver Spring, liberate locations and challenge the Meter Lord.
- Launch the RPG from Free Play or the new AceGames library in Career Central, without spending career cash, days or arcade tokens.
- Share RPG character saves and preferences between both entry points, with independent storage for each profile and temporary guest saves.
- Added a dark interface, resizable display, health and resource HUDs, categorized inventory, interactive travel map, quest journal, character selection and adjustable audio and dialogue settings.
- Added enemy attack telegraphs, heavy attacks, defensive counterattacks, class-specific combat combinations, special resources, cooldowns and situational enemy AI.
- Improved follower support, added unique boss mechanics and a three-phase final boss encounter.
- Fixed damage scaling, healing, status effects, loot distribution, liberation checks, save/load progression and duplicate campaign rewards; restored the retro computer terminal.
- Solitaire+ music pauses while the RPG runs and resumes on return.
- Case Opening remains available in Career mode; its Free Play slot is now occupied by the RPG.

### Dead Man's Hand
- Added configurable multiplayer bots, difficulty settings, randomized appearances and names, tactical combat, team coordination and objective-aware behavior.
- Improved bot traversal of elevated terrain, stuck recovery, elimination search, respawn selection and grouped team starting positions.
- Expanded arena cover and furnishings, added skyboxes, sprite variants, medal sounds and configurable killfeed content.
- Improved multiplayer HUD, shield displays, teammate identification, weapon indicators, sensitivity controls, audio and lobby navigation.
- Improved rendering and navigation performance.
- Reduced multiplayer movement speed by 10% and weapon damage by approximately 17.5%; adjusted sniper and Thompson magazines and sniper firing cooldown.
- Added configurable shield capacities of 0, 100 or 200 HP.
- Multiplayer room protocol updated. All participants should update before playing together.

### Poker Playoffs and Score-Four
- Poker Playoffs now supports repeatable eight-round championship seasons with refreshed opponent rosters, championship history and continued career calendar participation.
- Added four solo Score-Four bonus targets: 12, 36, 48 and 100, with independent assisted and unassisted records. Classic Score-Four remains available.

### General and release improvements
- Updated career navigation with a compact Statistics panel and a dedicated Games section.
- Updated splash artwork for v0.0.9.
- Added regression coverage for multiplayer matches, RPG mechanics, profile compatibility and packaged RPG startup.
- Improved release checks for bundled RPG assets and startup compatibility.

## [0.0.8] - 2026-12-03

### Poker Playoffs
- Added a recurring eight-round career poker tournament with permanent opponent fields, reserve opponents, retry progression, and round-specific introductions.
- Added progressive stakes with equal 100-big-blind starting stacks, profit-only payouts, and fixed round-specific cash, fan, and rating rewards.
- Added top-three, top-two, and winner-only qualification, with completed-hand windows of 15-25, 20-35, and 35-50 hands across successive rounds.
- Added qualifying cash-out confirmation, natural-elimination qualification, and pre-hand stack tiebreaks.
- Added round-specific S+TV broadcast artwork, a live qualification tracker, full-screen tournament results, and newspaper standings.
- Added isolated F10 tournament practice and persistent career Hold'em table preferences.

### Poker AI
- Improved solo Hold'em opponents with Monte Carlo equity estimates, public wager-weighted hand ranges, pot-odds guardrails, and tournament-aware strategy.
- Added optional personality-based NPC table banter with editable response pools and speed-aware reply pacing.

### Dead Man's Hand
- Added single-player Free Play access and scheduled career challenges with difficulty-based cash rewards and penalties.
- Added Easy, Medium, Hard, and Nightmare difficulty presets with movement, enemy damage, and magazine capacity modifiers.
- Added single-player pause, abandon confirmation, visible sprint and head-bob controls, and disabled head bob by default.
- Added randomized single-player weather, including rain, snow, and fog.
- Improved enemy navigation across ramps, reachable platforms, and bridges, including jumping and elevation-aware combat and rendering.

### Career and Interface
- Added Event Warp for upcoming career events through normal calendar progression.
- Rebalanced upper-tier real estate prices.
- Improved career calendar challenge title wrapping.
- Added editable Help credits and moved Multiplayer above Quit.

### Other improvements

- Dead Man's Hand: traversable bridge decks and passages, slab-aware shots and sprite occlusion, overhead collision and footsteps on both layers; room protocol 12.

- DMH: optional distance-based footsteps, landing sounds, arena ambience, and weather audio.

- Dead Man's Hand: vertical mouse look, pitch-aware wall and billboard projection, elevated aiming, and additional multiplayer elevation checks.

- Dead Man's Hand: walkable raised cover, sloped ramps, gravity-driven drops and elevation-aware room poses.

- Dead Man's Hand: variable-height solid cover, layered wall rendering and height-aware shot obstruction; O.K. Corral now features low barricades.

- Dead Man's Hand multiplayer: host-selected clear, rain, snow and fog environments, optional weather-specific skyboxes, cached screen-space precipitation and room protocol 8.

- Dead Man's Hand multiplayer: optional team and weapon-specific PNG player sprites with idle, walking, firing, hurt and death poses; procedural fallback and cached artwork.

- Dead Man's Hand multiplayer: optional 100 HP shields, directional hit feedback, and an ESC match menu to prevent accidental exits; room protocol 7.

- Dead Man's Hand: depth-scaled jumping perspective, local B-key head bob toggle and optional host-controlled Shift sprint; room protocol 6.

- Score-Four: optional timed solo challenges with separate assisted and unassisted personal bests for all four difficulties.

- Career Hold'em: lifetime net profit, profitable-session winnings, losses, session count and best cash-out; legendary $30 million net-profit achievement.

- Hold'em: personality-sensitive opening-hand betting tempo, moderated wealth pressure, and completed-hand rating snapshot refresh on cash-out.

- Expanded singleplayer and multiplayer profile selection from three to five independent save slots, preserving existing profiles.

- Dead Man's Hand multiplayer: personal post-match statistics, medal collection, final scoreboard tab and explicit results navigation.

- Dead Man's Hand multiplayer: eight host-tracked medals, custom medal artwork, fading local award notifications and match-long medal totals.

- Dead Man's Hand multiplayer: host-tracked kills, assists, accuracy, damage, streaks, hill participation and objective scoring; expanded scoreboard and aligned killfeed.

- Dead Man's Hand multiplayer: mode dropdown, connection screen and optional UI art, configurable killfeed templates, and coalesced scroll-wheel input.

- Dead Man's Hand multiplayer: restore weapon hotbar using custom PNGs, sharpen opponent labels and clean up health/ammo HUD.

- Dead Man's Hand multiplayer: larger UI text, team-colored coats, spectator cycling, smoother interpolation and clearer hill/combat feedback.

- Dead Man's Hand multiplayer: redesigned room lobby, compact match HUD and hold-TAB scoreboard with match results.

- Dead Man's Hand: one-life FFA and team rounds, elimination spectating, and individual or team King of the Hill with rotating capture zones.

- Dead Man's Hand: configurable Free for All and Team Deathmatch, match timers, kill limits, weapon filters, host team assignments and friendly fire.

- Dead Man's Hand multiplayer: host-started rooms for 2–6 players, individual respawns and scores, multi-opponent rendering, a room scoreboard, and rematches.

- Dead Man's Hand PvP: improved opponent perspective and ADS scaling, plus host-selectable campaign arenas with overhead previews.

- Texas Hold'em: choose a custom buy-in and starting blinds, with optional blind increases every 5, 10 or 15 hands (1.25x, 1.5x or 2x), in singleplayer and online rooms. Online hosts set the table stakes; guests see the applied settings. Update both games before playing online together.

### Changes
- More generous Career Mode poker rating gains for profitable sessions, with additional rewards for clearing the table. Existing loss protections remain.
- Press interview fan gains and losses now scale with global leaderboard rank.
- The Solitaire difficulty screen supports custom artwork at `assets/ui/solitaire_difficulty.png`, falling back to the original green background when absent.

## [0.0.7] - 2026-11-30

### New
- **A real installer.** `SolitairePlus-Setup-<version>.exe` installs the game for your Windows account only (no administrator prompt), adds Start Menu shortcuts (and an optional desktop shortcut), can bring over saves from an old unzipped copy, and uninstalls cleanly from Windows Settings. Your saves are only deleted if you say so.
- Signed releases include a public publisher certificate for inspection. The updater checks publisher signatures without changing Windows certificate trust settings.
- **In-game updates.** The game checks for a new version when it starts and shows an "Update to …" button on the main menu. Click it and the game saves, closes, updates only the files that changed, and reopens. You can also check by hand (Options → Updates → Check now), or turn the automatic check off.
- Updates are checked for the developers' signature. If an update can't be verified, the updater warns you twice before it will install anything.
- An interrupted update (for example a power cut) is undone automatically the next time you start the game.
- Your Options choices (music, volume, sound effects, window size, fullscreen, double-click) are now remembered between launches.

### Changes
- The installer no longer offers to import a self-signed certificate into Windows trusted certificate stores.

### Fixes
- Fixed update signature verification when launched from a PowerShell 7 environment on Windows.
- **The game window now fits your screen.** The picture now fills the whole window at every size (before, it often sat in the middle with wide black borders). It opens at the largest size that fits comfortably (title bar and taskbar included), centred, and it stays fully on-screen when you leave fullscreen or pick a window size. Options only offers window sizes that fit; the others are greyed out. Fullscreen fills your monitor without stretching the picture (black bars where the shape differs). The game is sharp on screens with Windows display scaling (125% and up) instead of being blurry and oversized. A window size saved on a bigger monitor no longer breaks the game on a smaller one.
- Music no longer skips every other track, and changing the music mode no longer jumps past the first song.
- Buttons stay highlighted under the mouse after you press a key (before, nothing lit up until the mouse moved).
- Leaving Options while dragging a volume slider no longer leaves the slider stuck to the mouse when you come back.
- A save whose progression or career section is empty (null) no longer crashes the profile screen.
- A damaged save file no longer crashes the game on the profile screen. The game opens the previous good copy (a backup is now kept on every save). If no copy is readable, the slot says "Damaged save" and the damaged file is kept so it can be repaired.
- A save made by a newer version of the game is no longer opened (and silently damaged) by an older version; the slot says "Needs update".
- Level-up screens earned elsewhere (another game, a battle) are no longer lost when a Solitaire round ends.
- On the profile screen, a slot's level no longer sits underneath its Delete button.
- The profile screen no longer re-reads all three save files 60 times a second.
- A missing avatar picture no longer crashes the profile editor; that part is left out instead.
- If the profile can't be saved because the save is in use (another copy of the game is open), the Profile screen now says so instead of "Profile saved".
- You can no longer delete the profile you're playing; the screen asks you to load another profile first.
- The game no longer switches the music to Ambient after the splash screen when you chose another mode (or Off) in Options.
- The Customize screen no longer shows a leftover "DEBUG +100 XP" button.
- - Fixed Score-Four's Undo, Hint, Reset, Return, and Continue buttons not responding correctly to clicks.
- Solitaire's Auto-solve no longer stops halfway when it has to turn the waste pile over, and it no longer spins through the stock for a minute when the ending can't be finished.
- Restart after a Head-to-Head race deal now restores the race deal, not a different one.
- In Head-to-Head, the 3-2-1 countdown no longer counts against your time, and the opponent no longer keeps racing while you're in Options (both clocks pick up where they left off).
- Clicking the top row of the Career calendar no longer opens a free Solitaire round that paid career rewards without using a day.
- After a career Solitaire round, "Leave table? → No" now returns to the Career hub instead of dealing an extra round that paid full rewards.
- Leaving a career round from the pause menu, or backing out of the difficulty screen, no longer leaves the round's challenge rules on the next game.
- Removed the Solitaire F7/F8 debug keys (the instant win moves to the F10 debug menu later).
- The Career hub and leaderboards no longer rebuild the whole NPC roster several times a frame.
- Switching side jobs several times in one day now gives one news story (naming your latest job) instead of one per click.
- Damaged career activity data (a Bigfoot or Alien night) no longer crashes the game every frame; the night is skipped safely.
- After a locked save, the Career hub now says the progress went to a recovery file instead of "Profile saved".
- Roulette: spinning again with the same bets now pays out (it used to take the stake and pay nothing), a spin that doesn't start no longer takes your money, changing your chips after a spin clears the old result, and a $1,500 stake shows as "1.5k" instead of "1k".
- Blackjack: a round can no longer show the same card twice, a natural pays 3:2 rounded up to the dollar (a $5 bet wins $8, not $7), and the "Low Roller" achievement now needs a real Stand.
- The horse races no longer leave the music permanently quieter after you leave them.
- Faro: placing a bet, taking it back and cashing out no longer counts as a played session (no free rating, XP or fans).
- The blackjack table does much less work every frame (fonts and the background picture are made once).
- Hold'em: starting a new session after busting no longer ends it on the first frame, the table-clear bonus can be earned again in later sessions, and the hand recap's "Eligible:" line is no longer blank when everyone else folded.
- Seven-Card Stud: a player who is all-in from the ante no longer has to "post" the bring-in.
- Five-Card Draw: if the deck ever runs out during the draw, the discards are shuffled back in instead of silently keeping your old card.
- Removed the Hold'em F7/Space/B debug keys.
- The poker tables and the hand recap do less work every frame (fonts are made once).
- **The five poker tables now share one set of table rules** (Texas Hold'em, Five-Card Draw, Seven-Card Stud, Five-O, Blind Man's Bluff), each keeping its own structure. What changed at each table is listed in `docs/POKER_RULE_CHANGES.md`.
- Poker: chips nobody called now go back to the player who bet them instead of counting as a win ("Uncalled $980 returned to you."), also when everyone folds. Stacks end the same; only chips actually won count for the win, fans and achievements.
- Poker: chips paid into a pot that only folded players could win no longer disappear; they go back to whoever paid them.
- Poker: odd chips in a split pot go to the first winner left of the dealer (they used to go to you, or to the dealer first), and the hand history says who got them.
- Poker: NPCs no longer bet or raise when nobody left can answer, and when a short all-in blind or bring-in leaves only one player able to act, that player only has to match what was actually put in.
- Poker career fans are paid on what you won on the hand (like the casino games), not on the size of every pot.
- Hold'em: after you fold, the NPCs still in the hand play it out instead of the board being dealt at once.
- Hold'em: the big-pot achievements need a single pot of that size; returned chips no longer count.
- Seven-Card Stud: the pot shown after a hand is right (it could show $0 and side pots that didn't exist), and only full raises count toward the three-raise cap.
- Five-O: the NPC can now raise you, and it takes the same thinking time as at the other tables.
- Blind Man's Bluff: a player short of the ante plays all-in instead of sitting out (the session ends only at $0), and NPCs take thinking time instead of acting instantly.
- Poker NPCs now behave the same way at every table: cash on hand, grudges, career skill, table reads and career rival learning apply at Five-O and Blind Man's Bluff too.
- Poker game logs: lines too long to read are wrapped instead of being squashed or running out of the panel.
- F10 debug menu: jumping to the Career hub or a debug night during Free Play no longer saves the Free Play $5,000 into your career, debug nights no longer use up a career day, and leaving a debug session no longer leaves the game in debug mode (where real career nights weren't recorded).
- Crazy Eights: when nobody can draw any more, a player with no legal play now passes and the others keep playing. The game only ends as a blocked game (smallest hand wins) once every player has passed in a row, and the result is no longer hidden behind a "cannot draw" message.
- Crazy Eights: after drawing a card you can play, you can now keep it and pass (new Pass button); only the card you drew can be played that turn.
- Score Four: asking for a hint on a puzzle that can't make 24 now says "No hint" instead of freezing and then crashing the game.
- Removed the Score Four F6 debug key.
- King Pong, Battle Bosses and Ace Invaders no longer run in slow motion on a computer that can't keep up 60 frames a second. In King Pong and Ace Invaders the ball, paddles, ship, invaders and bullets now move at their real speed (some were up to 17% too slow or too fast).
- King Pong: after a point, the next serve now goes to the side that lost the point (it used to go back to the scorer), and pressing Enter during a match no longer forfeits it.
- Suit Snake: the snake no longer races across the board after a pause or a freeze, and your first-ever game no longer announces "NEW HIGH SCORE!".
- The arcade machines do less work every frame (fonts and the Ace Invaders background picture are made once).
- F10 debug menu: the Solitaire F8 instant win is back as a "Win this Solitaire round" button. It works when you open the menu from the Solitaire table and is greyed out everywhere else.
- F10 debug menu: pressing F10 while typing in a Profile field or in the Hold'em or Five-Card Draw bet box no longer opens the menu.
- F10 debug menu: closing the menu with its Close button during Dead Man's Hand now hands the mouse back to the game, as F10 already did. Before, mouse look stopped working.
- Cryptid Creatures: a deck with fewer than two creatures no longer crashes the game. It shows a message and the battle doesn't start. The included and career decks always have eight creatures.
- Dead Man's Hand: enemies can no longer be placed somewhere you can't walk to. None of the current levels has such a spot.
- On a small screen (a usable area below about 1366x800, such as a 1366x768 laptop), the game window now really opens at the smaller size that fits, and a smaller size you drag it to stays. Before, it was held at 1366x768 and did not fit.
- Score Four, the Bigfoot and Alien story nights, Head-to-Head (opponent choice and the race countdown) and the Solitaire "Restart this hand?" box no longer build new fonts on every frame, so these screens run a little smoother. They look exactly the same.
- The game now keeps only its 10 newest log files (in `%LOCALAPPDATA%\SimpleSolitaire\logs`) instead of adding one more at every start. Logs of a copy that is still running are left alone.

### Online play
- Room codes are now 6 letters/digits instead of 5 digits, and guessing other people's room codes is slowed down and then blocked. Old 5-digit codes still work with players who haven't updated.
- Online play can now use an encrypted connection (wss://) once the relay server is switched over. It needs no setup for players.
- Online Texas Hold'em now uses the same table rules as single-player Hold'em (listed in `docs/POKER_RULE_CHANGES.md`, "Online play"): chips nobody called go back to the player who bet them instead of counting as a win, also when everyone folds, and folded players' chips join the pot they were paid into instead of making extra side pots. Stacks end the same.
- Online Hold'em: when everyone else left in the hand is all-in, nobody can bet or raise any more, host or guest (before, both could).
- Online Hold'em: a player whose blind puts them all-in now plays the hand and can win the pots they paid into (before, they were treated as busted and lost the blind).
- Online Hold'em: odd chips in a split pot go to the first winner left of the dealer, as in single-player.
- Online Hold'em: the room's computer players now play like the single-player ones; a stubborn computer player with a short stack folds less often.
- Online Hold'em: a busted host who watches the table no longer gets an empty "You are dealt ." line in the game log.
- Online Hold'em: the Payout History lists uncalled chips that went back ("Returned (uncalled): ..."), and its footnote explains that the amounts include them.
- Online Hold'em: computer players' portraits now include the outline layer, as in single-player.
- The pause before the next hand (Hold'em) and the betting time (Roulette) no longer make a guest's action fail with "Table changed; try again" every second. Each screen now counts down on its own clock.
- Online Hold'em: a player who joins during a hand now gets a seat at the next hand, first in a knocked-out computer player's seat with a fresh buy-in. Before, joiners could be left waiting for a seat that never came.
- Online Hold'em: a player waiting for a seat no longer makes everyone else's actions fail.
- Online Hold'em: a player who takes over a computer player's seat no longer inherits what the table had learned about the previous player.
- Online Hold'em: XP is no longer given for chips that only came back to you, or for a pot split from only the winners' own chips.
- If the host's Solitaire+ is a different version, guests now see "The host's Solitaire+ is a different version. Update both games to play together." Play still goes on.
- Online Blind Man's Bluff uses the single-player pot rules: uncalled chips come back, a pot that only folded players paid into goes back to them, odd chips go round the table from the player who opened, and getting chips back is not a win (no win sound).
- Online Blind Man's Bluff: the Raise button is only offered when the host allows a raise (somebody still has chips to answer, or short all-ins add up to a full raise).
- Online Blind Man's Bluff: a raise from a stack too short for the minimum raise is recorded as the all-in it really is.
- Online Blind Man's Bluff: a player who disconnects no longer freezes the table. On their turn they check, or fold when they owe chips.
- Online Blind Man's Bluff: when fewer than two players can pay the ante, the table shows "Table finished" instead of trying to deal a hand every frame. A newcomer's buy-in starts it again.
- Party games: players who join during a game now get a seat: at the next hand (Blind Man's Bluff), the next spin (Roulette) or back in the room lobby (Score Four). An empty or broke seat buys in for the starting stack. Seats of players who left are freed for them.
- Score Four: seats of players who left no longer stay taken after the match returns to the room lobby.
- Score Four: the host now checks that a solve really makes 24 before it awards the round, and a solve that did not get through is sent again automatically.
- Roulette: a bet of $0, or anything that isn't a whole number of chips, is refused instead of becoming a $1 bet.
- Dead Man's Hand duels: when the other player leaves mid-match you win by forfeit, and a result screen shows the score ("CONNECTION LOST" if your own connection drops). Press Enter or click to go back to the duel lobby.
- Dead Man's Hand duels: the host ignores impossible or broken moves and shots from the guest (jumps across the map, bursts faster than the gun can fire, shots from far away, garbage data), so a broken or modified copy can no longer crash the duel or land impossible hits.
- Dead Man's Hand duels: mouse-look speed now scales with the window size, as in single-player.
- The Multiplayer window now follows the single-player window rules: it opens at a size that fits your screen, centred, it is sharp with Windows display scaling, F11 gives fullscreen without stretching the picture, and window sizes too large for your screen are greyed out in Options. The size and fullscreen choice handed over from the game are kept.
- Dead Man's Hand duels, the Multiplayer front page, the room lobby and the Roulette board no longer build new fonts on every frame, and opening the duel lobby again reuses its fonts. They look exactly the same.

### Behind the scenes
- The game's version number now comes from one place (`version.py`), so the in-game version always matches the GitHub release.
- The game program is now called `SolitairePlus.exe` (was `Simple Solitaire.exe`). Saves are not affected.
- Unit tests now run automatically before every release, both on the maintainer's PC (`tools/release.ps1`) and on GitHub.
- Online play now runs through a small separate program, `SolitaireNet.exe`, so connection fixes and new connection types can ship without changing the game itself.
- Online games now notice a dead connection (no reply for 45 seconds) instead of waiting forever, and a malformed server reply no longer leaves the game stuck on "Waiting for friend".
- The game no longer remembers the default server address as if you had chosen it, so moving the server to a new address won't strand anyone.
- The game folder is tidier: `SolitairePlus.exe` and `SolitaireNet.exe` sit next to one `SolitairePlus_Data` folder that holds everything else.
- Each release now lists every file with a checksum (`manifest.json`) and ships a small "changes only" download, so future in-game updates only fetch what actually changed.
- The game's code now lives in one `solitaireplus/` package, organised by area (app, menus, profile, career, NPCs, and one folder per game family) instead of 110 files in the top folder. Game files are found from the install folder, not the current folder. Nothing changes for players.
- New developer safety net for the upcoming code reorganisation: every screen is rendered headless and compared pixel by pixel between versions, and 18 scripted playthroughs check that money, XP and progress come out the same (`tools/screen_harness.py`, `tools/replay.py`).
- Menus and career screens do much less work every frame: fonts and scaled button art are made once and reused, and the drifting main-menu background is pre-scaled instead of shrinking a 4300x2500 picture 60 times a second. The picture is exactly the same.
- The code reorganisation is finished: the last leftover of the old 32,000-line `main.py` is gone, the biggest files (the Solitaire rules, the Hold'em engine and the Hold'em table) are split into smaller topic files, the tests are sorted into one folder per area, and the one-off reorganisation tools are removed. Nothing changes for players.

## [0.0.6b] - 2026-11-02

**MULTIPLAYER**
-  Added three more games to multiplayer
  - Score-Four (24), up to four users, optional NPCs of varying difficulty
    - Users/NPCs compete to solve each puzzle first, first to 3 wins
  - Blind Man's Bluff, up to four users, optional NPCs of varying difficulty
    - Everyone's playing card is visible except your own, whoever has the highest card wins
    - Players who go broke switch to spectators
  - Roulette, up to four users, optional NPCs of varying difficulty
    - Users and/or NPCs can play roulette together, host can change time available to bet before each spin
    - Players who go broke switch to spectators
- Re-worked the multiplayer hub UI, streamlined joining/hosting lobbies
  - Can now quickly select one of five available modes
  - Replaced custom PNG avatars with the singleplayer avatar builder 
  - Lobby/room codes are shorter and apply to whichever game the host selected
  - LAN and Practice options removed
  - Game defaults to using the server running on Railway, no need to know an IP
  - Blind Man's Bluff, Roulette, and Hold'em now have live chat for users to interact
- Updated multiplayer Texas Hold'em to be current with the singeplayer version
  - Copied over more polished UI, improvements in AI behavior 
  - Clearer animations and card details
    
**SINGLEPLAYER**
- Reworked how the poker rating is calculated in Career Mode
  - Increases/decreases are based more on the user's own change in money
  - More generous rating rewards for cash gains, less punishing for cash losses
- Rating decline caused by age in NPCs is now much stronger, 
- User now has a public appeal status based on recent trends in fan engagement
- News now addresses major milestones in user's rating progression, oddity stories re-written
- NPC decision making now accounts for having larger amounts of money in all poker games
  - NPCs may bet more, may raise instead of calling, call instead of backing down, etc.
  - Personality traits still control the degree to which this impacts NPCs
- Added a "Quick Chat" option in Texas Hold'em with ~180 possible replies
  - Depending on the context of the game, the user can select messages to send to NPCs
  - Responses are determined by the NPCs strongest personality traits with a mix of randomization
  - NPCs may shift their behavior based on the user's quick chats (e.g. bet more aggressively)
  - During a hand of poker...
    - How's it going?
    - I have a crush on...(select NPC)
    - I despise...(select NPC)
    - Favorite suits?
    - Where's everyone from?
    - Anything going on with y'all?
    - I'm bored
    - I've got a great hand
  - Between hands of poker...
    - Easy win (response pool will vary if used after a loss)
    - Nice hand
    - Well played

## [0.0.6]

- Added "Arcade Night" event with four unrated minigames in the style of retro Atari games
  - Win tickets, set high scores, cash in tickets for customization unlocks 
    - King Pong (Pong)
    - Ace Invaders (Space Invaders)
    - Battle Bosses (Warlords)
    - Suit Snake (Snake)
  - Added a very basic DOOM-inspired FPS minigame where you fight against playing card monsters through 10 levels
    - CURRENTLY CAN ONLY ACCESS THROUGH DEBUG MENU (F10)
    - Enemy health is based on the card number, one starting weapon and three bonus weapons to pick up
    - Handful of custom skyboxes and floors
  - Added a very basic PVP multiplayer version of the game, 1v1, first to five kills   
  - Added dozens of missing assets
