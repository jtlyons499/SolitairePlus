# Career email customization

Edit `data/email_templates.json` in the source tree, or `SolitairePlus_Data/data/email_templates.json` beside the packaged game. Back up customized files before updating the game; official updates may replace bundled data.

Each template identifier contains an array of variants. A variant has a sender, subject and body. Example:

```json
{
  "sender": "{npc}",
  "subject": "Checking in",
  "body": "Hope things are going well!",
  "replies": {
    "friendly": "Great to hear from you!",
    "neutral": "Thanks.",
    "taunt": "Keep practicing."
  },
  "artwork": "message_npc.png"
}
```

- Preserve existing template identifiers and their supported placeholders. Use `\n` for line breaks in JSON strings.
- Add variants inside an array, separated by commas. Blank or invalid variants are skipped; built-in defaults are available when no usable variant exists.
- Additional `spam_` identifiers are discovered automatically. They do not accept arbitrary format placeholders.
- Reply labels can be set per variant, per template via `reply_defaults`, or globally via `replies`. The relationship effects remain +8, +1 and -12 respectively. Non-replyable messages do not gain reply buttons.
- Optional artwork must be a PNG basename in `assets/career/email/` (650 by 455 pixels recommended). Missing artwork falls back to the normal category panel.
- Catalog edits are picked up for newly generated messages; already delivered messages retain their text and saved reply labels.

Keep a separate backup of personalized artwork and JSON. Do not edit profile saves to customize correspondence.
