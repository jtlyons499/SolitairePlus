# Solitaire+ v0.4.0 — Batch 9.0 NPC audit

Static source review of SolitairePlus_Batch_9_Source.zip. No runtime tests or game changes. Archive is flattened, so references below use basenames.

## Roster
82 base records (25 marked playoff_reserve), 160 prospect templates. Base tiers: low 18, mid 13, strong 29, elite 22. All records contain eight explicit traits. Three base records specify public appeal.

## Attribute reference
| Field | Function | Source | Recommendation |
|---|---|---|---|
| skill_tier | Starting rating range, fallback game ability | leaderboard_engine.py, npc_world.py, ai.py | Keep for base NPCs; hide for prospects |
| game_personality | Legacy trait defaults and banter style | personality.py, npc_banter.py, ai.py | Use as preset, retain compatibility field |
| caution | Exposure control | personality.py, ai.py | Keep |
| aggressiveness | Initiating pressure, bluffing, bet size | personality.py, ai.py, duels.py | Keep |
| unpredictability | Decision variability and bluffing | personality.py | Keep |
| escalation | Responses to betting pressure | personality.py | Keep |
| selectivity | Stronger opportunity selection | personality.py | Keep |
| tenacity | Session survival; duel game weighting | ai.py, duels.py | Keep; explain survival rather than stubbornness |
| pessimism | Early weak-hand abandonment | ai.py | Keep |
| bitterness | Grudge buildup/decay, relationship effects | personality.py, ai.py, correspondence.py | Keep |
| public_appeal | Fan multiplier | fans.py | Keep; add Automatic |
| age, birthday_month | Age progression and ability curve | npc_development.py | Keep |
| arrival_age | Overrides generated prospect entry age | npc_world.py | Set from prospect age |
| force_prodigy | Guarantees prodigy band at arrival | npc_world.py, npc_development.py | Category option |
| timeless | Keeps ability target at initial rating; does not stop birthdays or all form changes | npc_development.py | Advanced or hidden |
| initial_ratings | Starting category overrides | npc_editor_model.py, leaderboard_engine.py, npc_world.py | Advanced |
| playoff_reserve | Tournament roster priority | poker_playoffs.py | Internal |
| id | Stable identity and save linkage | npc_world.py, personality.py, duels.py | Automatic, immutable |
| name, bio, country, hometown, favorite_suit | Display and flavor; suit used in chat | leaderboard_engine.py, quick_chat.py | Keep |
| portrait, avatar | Appearance | npc_editor_model.py | Keep, validate assets |

## Numeric reference
Base rating seed ranges: low 750–1300; mid 1150–1750; strong 1650–2200; elite 2150–2800. Actual ratings can differ due to category spread, authored overrides and superstar initialization. Global = 55% strategy + 35% poker + 10% casino. Individual game keys mirror category ratings (ratings.py, schema 3).

Traits: integer 1–10. Preset vectors in trait order listed above: balanced 5,5,3,4,5,5,4,3; timid 9,2,2,2,6,8,6,3; aggressive 2,9,4,6,3,3,2,5; unpredictable 5,6,10,6,4,4,4,6; escalator 3,6,3,10,4,4,3,7; opportunist 6,5,3,5,10,5,5,4. Legacy migration adds seeded variation; presets proposed for explicit user editing need not reproduce migration.

Fans: min(1000000, round((350 + 920000 * clamp((rating-650)/2500,0,1)^3) * multiplier)). Camera Shy .72; Reserved .88; Steady 1; Charming 1.16; Magnetic 1.30. Existing saved appeal takes precedence.

Prospects arrive every 3–5 months; default age 5–10; entry seed rating 350–650. Natural bands: club 69%, competitive 22.5%, strong 8.1%, prodigy .4%. Base ceiling ranges respectively 980–1280, 1450–2000, 2050–2450, 2650–3050. Specialty and adult bonuses can exceed these. Established peak age depends on entry age and decline start; decline start 35–43. No retirement found in inspected development code.

Duel wallets: initial overall*10 bounded 1000–1000000; monthly income rating//5 bounded 100–2000 for initialized wallets. Preferred game uses stable identity signature, rating and traits. Poker table wealth is separate; pressure starts above 1.15x starting stack, full at 2.5x. Relationship affinity persists; poker grudges are session-local.

## Batch 10 recommendations
Separate custom roster from official data; stable IDs; validate duplicate IDs, names, trait ranges, country codes, assets and ratings; warn for unusually high ratings; preserve saved development and relationship records. Use presets as convenience, not extra independent behavior sliders. Hide prospect tier. Show three category ratings and derived global preview. Provide automatic appeal and birthday options. Keep official NPCs read-only in player interface. Define deletion/disable behavior before implementation, especially for existing career references. Do not change gameplay or migrate existing data in this audit.

## Limitations
Static review of supplied flattened archive, not a complete dynamic call-graph or gameplay test. No claim that every indirect effect has been exhausted. No source modifications, commits or pushes.
