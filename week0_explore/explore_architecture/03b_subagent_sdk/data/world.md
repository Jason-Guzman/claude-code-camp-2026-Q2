# World Notes — Midgaard

## Getting into the city
- Character spawns "Outside The East Gate Of Midgaard" (east of the city wall).
- The east gate door is closed/locked at night; it opens on its own after enough
  in-game time passes (observed locked at 2am and 7am, open by ~7am-ish after
  waiting — in-game clock advances roughly 1 hour per 40-90 real seconds).
- Going `east` from the gate room leads away from the city (City Entrance ->
  The Laneway -> Path To The Dwarven Village, all "above your recommended
  level" zones) — this is a dead end loop back toward the gate, not a shortcut
  into Midgaard. Just wait for the gate to open and go `west`.
- Route once gate is open: west (Inside The East Gate) -> west (Main Street,
  weapon shop N / Guild of Swordsmen S) -> west (Main Street, general store N /
  Pet Shop S) -> west (Market Square, center of Midgaard) -> west (Main Street,
  Armory S / **Bakery N**) -> north into The Bakery.

## The Bakery
- Location: north off the Main Street segment that has the Armory to the south,
  one block west of Market Square.
- Shopkeeper: "the baker", calm, wipes flour from his face.
- Only exit is `s` back to Main Street.
- Menu (via `list`):
  1) A danish pastry — 7 coins
  2) A bread — 15 coins
  3) A waybread — 76 coins

## Other landmarks seen
- Market Square: center of Midgaard, statue in the middle; roads N (Temple
  Square), S (Common Square), E/W (Main Street).
- Temple Square: temple gate N, Clerics' Guild W, Grunting Boar Inn E, fountain.
- Common Square: poor alley W, dark alley E, nasty smell from S.

## Characters encountered
- **The baker** (The Bakery) — fat, nice-looking, but covered in scars;
  wielding a long sword despite running a bakery. In excellent condition.
- **The Peacekeeper** (The Bakery) — very strong and wise, "doesn't answer to
  ANYONE." Hostile/rude toward the player (spits in your face on sight/on
  interaction) but did not attack. In excellent condition.
- **A knight** (Entrance Hall To The Guild Of Swordsmen) — stationary, guarding
  the entrance. Not hostile on sight; difficulty unknown (never considered).
- **An oozing green gelatinous blob** (seen in the Guild Entrance Hall) —
  wandering mob, "sucking in bits of debris." Arrived on its own mid-session
  and did not attack. Difficulty unknown.
- **The cityguard** (Market Square) — big, strong, helpful, trustworthy;
  wielding a long sword. In excellent condition. A janitor also passed through
  this room while investigating.

## Session Log
- [2026-07-23T20:45:38] Fido (Main Street, near weapon shop) is 'the perfect match' at level 1, ~33 exp on kill, never landed a hit on me — safe level-1 grind target.
- [2026-07-23T20:45:43] Recall command not available at level 1 (returns Huh!?!) — no free teleport to temple; must walk back via known route.
- [2026-07-23T20:46:48] verification pass: checkpoint+note both confirmed working post-SKILL.md rewrite
- [2026-07-23T23:39:54] Explored deep sewer system through Dump -> Quadruple Junction path. Found watery sewers, spiders, bats. Character became exhausted in 'The Watery Sewer' location and stuck - exhaustion timer appears very long or permanent. Needs alternative exploration route from Midgaard proper (Temple, Guild, alleys) to find Newbie Zone with Massive Minotaur.
- [2026-07-23T23:45:04] Found General Store in Midgaard - torch costs 16 gold coins, lantern costs 82 coins. Currently have 0 gold. Need to find gold or equipment. Exploring Newbie Zone but haven't found Massive Minotaur yet in light areas. Dark areas require torch/light source.
- [2026-07-23T23:49:34] Extensive exploration of Newbie Zone completed: Entrance passage, Dirty Hallway, Nexus, dark stairway areas, Alchemist's Room. Found: newbie monsters, zombiefied newbies, crawling things, pet dragon. Massive Minotaur location still unknown. Possible solutions: (1) Minotaur is in unexplored dark areas, (2) Requires light source to access properly, (3) Requires certain level/quest completion, (4) May be in a different zone.
- [2026-07-24T00:44:15] CRITICAL DISCOVERY: Found the Great Chessboard of Midgaard! It has black and white squares with chess pieces (Black Queen, pawns, etc). The red room appears to be on this chessboard, likely associated with a Red Queen or Red King. Attempted to open a door below Black Queen and got attacked fatally. Character died at -4 HP. Need to find the Red side of the chessboard or approach more carefully. Chessboard accessible from Great Field via west path.
- [2026-07-24T21:17:12] Observation-only session: logged in (link-dead reconnect, 'Huh!?!' on menu pick) and found character still in The Entrance Hall To The Guild Of Swordsmen, matching the prior checkpoint — no death since last session. Room contents: an automatic teller machine installed in the wall, and a knight guarding the entrance. Exits: n (Main Street) and e (Bar of Swordsmen). No other players present. Still level 1, 1 exp, 0 gold, hungry and thirsty.
- [2026-07-24T21:18:22] Observation-only look: still in The Entrance Hall To The Guild Of Swordsmen (unchanged from prior session, no death). Exits n (Main Street) and e (Bar of Swordsmen). Room contents: automatic teller machine in the wall, a knight guarding the entrance, and NEW arrival — an oozing green gelatinous blob (wandering mob, arrived on its own; did not attack). Still level 1, 1 exp, 0 gold, hungry and thirsty, standing, AC 90/10.
- [2026-07-24T21:22:53] smarty (password goodbyemoon; 'helloworld' is dummy's and gets 'Wrong password.' + disconnect) logged in at The Mages' Bar, level 1, 14H/100M/84V, 1 exp, 0 gold. score reports 'You are hungry.' and 'You are thirsty.' — hunger/thirst show as plain lines at the end of score output.
- [2026-07-24T21:23:10] Hunger check (observation-only): 'score' reports 'You are hungry.' AND 'You are thirsty.' — confirmed on two separate logins. Character has 0 gold, so cannot buy bread (15c) / danish (7c) at the Bakery to fix it. tbaMUD shows hunger/thirst as trailing lines of 'score', not a separate command.
- [2026-07-24T21:23:10] Driver gotcha: a stale orphaned daemon from a DIFFERENT mud.py copy (.claude/skills/run-mud-agent/mud.py, PPID 1, 50min old) held a competing connection as 'dummy'. Symptoms: login prints 'Reconnecting.', link dies mid-command, session log shows 'Wrong password' and 'never saw the name/password prompt' on retries. Fix: pgrep -fl mud.py, kill the stale daemon, then re-login.
