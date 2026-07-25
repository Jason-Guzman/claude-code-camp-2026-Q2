---
name: run-mud-agent
description: Connect to and play the tbaMUD/CircleMUD game on localhost:4000 as the player. Use when asked to run, start, log into, play, or drive the MUD, send game commands, grind levels, fight/hunt a monster, or execute any player goal — including long-horizon goals like "reach level 7" or "defeat <monster>" that span many separate turns or sessions. Maintains a persistent connection via the mud.py driver, and persists player/world state to data/player.md and data/world.md so progress survives a context reset.
---

# Run: MUD player agent (tbaMUD / CircleMUD)

This unit is a "player journey agent": you connect to a running tbaMUD
(CircleMUD descendant) on `localhost:4000` over a raw TCP/telnet socket and play
on the player's behalf toward a goal they give you.

A MUD needs **one long-lived socket** (login state, room state, the `>` prompt),
but each shell call is a separate process. So you drive it through
**`mud.py`** — a driver that forks a background daemon owning the socket, logs
everything the MUD sends, and relays your commands to it. Every subcommand below
is one shell call; they all talk to the same persistent connection.

Paths below are relative to this unit dir (`02_agent_skills/`). The driver lives
at `.claude/skills/run-mud-agent/mud.py`.

## Players

Main Player: dummy / helloworld
Secondary Player: smarty / goodbyemoon

## Prerequisites

- `python3` (3.8+; tested on 3.14). No third-party packages — stdlib only.
- The MUD must be listening on `localhost:4000`. Check:
  ```
  nc -z -w 3 localhost 4000 && echo OPEN || echo CLOSED
  ```

## Memory: data/player.md and data/world.md — required for long goals

A goal like **"reach level 7"** or **"defeat <monster>"** takes far longer than
one context window: grinding from level 1 to 2 alone needs ~2000 exp, and a
single low-level mob nets ~30-65 exp per kill (verified — see Gotchas). You
will not finish this in one turn, and you may not even finish it in one
_session_ — a future invocation of this skill (fresh context, no memory of
this conversation) needs to pick up where you left off. `data/player.md` and
`data/world.md` (paths relative to this unit's root, i.e. `02_agent_skills/`)
are that handoff.

**At the start of any goal-driven run:**

1. Read `data/player.md` and `data/world.md` first — level, HP, gold,
   location, known skills, monster intel, and any prior "Session Log" notes
   about what's already been tried.
2. **Don't trust them blindly.** Verify against reality with `send "score"`
   and `send "look"` right after `login`. State drifts: e.g. dying sends you
   back to the Temple of Midgaard regardless of where the notes last placed
   you, and a session that ended mid-task may not have checkpointed.

**While working the goal, checkpoint often** — after a kill, a level-up, a
death, a retreat, or before you expect the session to end:

```
python3 .claude/skills/run-mud-agent/mud.py checkpoint
```

This sends `score` + `look`, parses level/HP/mana/move/exp/gold/alignment/
location, and writes them into an auto-generated block in `data/player.md`
(delimited by `<!-- mud-checkpoint:start/end -->`). Re-running it **updates
that block in place** — your own prose notes above and below it are left
alone. Treat frequent checkpointing as part of the goal loop, not an
afterthought: an agent that grinds for 40 turns and checkpoints once at the
end has thrown away 39 turns of resumability if it gets cut off.

For facts that aren't in `score`/`look` — a monster's difficulty, a death and
its cause, a route, a quest step completed — log them narratively:

```
python3 .claude/skills/run-mud-agent/mud.py note "Fido (Main Street by the weapon shop) is an even ('perfect') match at level 1, ~33-65 exp/kill, never landed a hit — safe grind target."
```

This appends a timestamped bullet under `## Session Log` in `data/world.md`.
It's additive and cheap — prefer it over re-writing the whole file with Edit
for small facts; use Edit/Write directly when you need to restructure a
section (e.g. consolidating routes, updating a stale danger rating).

## Run (agent path) — this is the one you use

Log in first (this connects **and** authenticates in one shot):

```
python3 .claude/skills/run-mud-agent/mud.py login
```

`login` reads credentials from `MUD_USER`/`MUD_PASS`, defaulting to this
project's player (`dummy` / `helloworld`). It drives the name → password → menu
sequence and drops you into the game at the `NN H NN M NN V >` prompt.

Then send game commands and read the response:

```
python3 .claude/skills/run-mud-agent/mud.py send "look"
python3 .claude/skills/run-mud-agent/mud.py send "score"
python3 .claude/skills/run-mud-agent/mud.py send "south"
```

`send` writes the command, waits for the MUD's reply to arrive and settle, and
prints exactly the new output. Useful variants:

```
# Give a slow command more time (quiescence window, seconds):
python3 .claude/skills/run-mud-agent/mud.py send "list" --wait 4

# Send, then BLOCK until a pattern appears in the reply (best for movement/combat):
python3 .claude/skills/run-mud-agent/mud.py send "north" --until "The Bakery"

# Block WITHOUT sending — wait for an async event (e.g. a gate opening):
python3 .claude/skills/run-mud-agent/mud.py expect "gate" 120

# Re-print anything you haven't read yet (e.g. after being attacked):
python3 .claude/skills/run-mud-agent/mud.py read

# Dump the last N lines of the whole session (default 60), no offset change:
python3 .claude/skills/run-mud-agent/mud.py snapshot 40

# Is the connection alive?
python3 .claude/skills/run-mud-agent/mud.py status

# Write parsed score+look into data/player.md (see Memory section above):
python3 .claude/skills/run-mud-agent/mud.py checkpoint

# Append a timestamped fact to data/world.md's Session Log:
python3 .claude/skills/run-mud-agent/mud.py note "some fact worth remembering"

# Disconnect and kill the daemon:
python3 .claude/skills/run-mud-agent/mud.py stop
```

Typical loop when executing a player goal: `login` once, then repeatedly `send`
a command and read its output, `checkpoint`/`note`-ing memory as you go (see
Memory section above — for a multi-turn goal this isn't optional).

### Combat / grinding loop (verified against a live `beastly fido`)

1. `send "consider <target>"` — gauges difficulty in words ("the perfect
   match" = even fight; there's a standard ladder of harder/easier phrases,
   but only "perfect match" has been verified live).
2. `send "kill <target>"` starts the fight. **Combat then runs automatically
   every server pulse (a few seconds) without resending `kill`** — both sides
   swing each round. Just `send ""` / `read` / `expect` to advance and observe;
   resending `kill` mid-fight is unnecessary.
3. Block until it resolves instead of polling manually:
   `expect "slain|dead" 30` — on a kill you'll see `<mob> is dead!  R.I.P.` and
   `You receive N experience points.` in the same burst.
4. `send "rest"` between fights to regen HP/mana/move faster while sitting.
   **You cannot move while resting** (`send "north"` → `Nah... You feel too
relaxed to do that..`) — `send "stand"` first.
5. `checkpoint` after the kill to persist the new exp/level.

## How it works (so you can debug it)

- `mud.py login`/`start` forks a detached daemon (`setsid`, stdio → /dev/null)
  that `create_connection`s to `localhost:4000`. It outlives the shell call.
- Daemon loop: `select` on the socket and a control FIFO. Socket bytes →
  appended to a session log (telnet IAC negotiation stripped). FIFO lines →
  written to the socket with `\r\n`.
- Runtime state lives in `$TMPDIR/mud-driver-localhost-4000/`
  (`session.log`, `cmd.fifo`, `daemon.pid`, `read.offset`) — **outside** this
  committed skill dir. `login`/`start` truncate the log for a fresh session.
- `send`/`read`/`expect` track a read offset into the log, so each call prints
  only output you haven't seen.

Override the target or player with env vars:
`MUD_HOST`, `MUD_PORT`, `MUD_USER`, `MUD_PASS`.

## Gotchas (learned the hard way against the live server)

- **The name prompt idle-times-out in a few seconds.** Do NOT `start` and then
  send the username from a second shell call — the MUD prints
  `Timed out... goodbye.` and drops you. Always use `login`, which authenticates
  inside one fast process. `start` alone is only for poking the raw login screen.
- **`login` truncates the session log.** Stale text from a previous session
  would otherwise let `login`'s prompt-matching fire on the _old_ "By what name"
  banner and send the username before the new connection is ready. A fresh
  connect starts the log empty.
- **`Huh!?!` / `You take over your own body` right after login is normal.**
  `login` sends a `1` ("Enter the game" menu pick); if the character is already
  in-world (link-dead reconnect), that `1` lands as an in-game command and the
  MUD says `Huh!?!`. Harmless — you're in.
- **Output keeps ANSI color codes** (e.g. `[0;33m` before room names). That's
  SGR color, not telnet control, so it's left intact. Read past it; it reliably
  brackets room titles and exit lists.
- **The MUD pushes unprompted lines** (a mob spits at you, someone leaves).
  These land in the log mid-command. If a `send` looks like it's missing a
  reply, run `read` or `snapshot` — the text is there, it just arrived
  interleaved with an event.
- **Don't mix `send` and a following `expect` for the same reply.** `send`
  already consumes and prints the response and advances the read offset, so a
  later `expect` for that same text sees nothing and times out. Use
  `send --until PATTERN` instead when you need to send _and_ wait for a result.
- **`recall` is not a free command at level 1.** It printed `Huh!?!` (unknown
  command) — there's no starting recall spell/skill, so getting back to the
  Temple of Midgaard after a death or a deep excursion means walking the
  route by hand. Keep the route notes in `data/world.md` current for exactly
  this reason.
- **Login can drop you somewhere `data/player.md` doesn't expect.** One
  session logged back in at "The Temple Of Midgaard" even though the last
  checkpoint said the character was in the Guild of Swordsmen's practice
  yard — almost certainly a prior death (tbaMUD respawns at the temple).
  Always re-verify location with `look`/`checkpoint` after `login` instead of
  trusting the file.
- **Leveling is slow — plan checkpoints accordingly.** A level-1 character
  needs ~2000 exp for level 2; a single weak mob (`beastly fido`) nets
  ~33-65 exp per kill. "Reach level 7" is a many-kill, many-session grind —
  this is the whole reason the Memory section above exists.
- **`practice`/training sessions are limited.** `send "practice"` alone lists
  known skills and remaining sessions; at level 1 there may be 0 left after
  one `practice <skill>`, so don't loop retrying it — check the remaining
  count first.

## Troubleshooting

| Symptom                                           | Fix                                                                                                                                                                                                                                  |
| ------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `[mud] not connected — run: mud.py login`         | Daemon isn't alive. Run `login`.                                                                                                                                                                                                     |
| `Timed out... goodbye.` in the log                | You logged in too slowly. Use `login`, not `start`+`send`.                                                                                                                                                                           |
| `send`/`expect` times out but you expected output | The event may have arrived as an unprompted line before your call; check `snapshot`. Or the connection dropped — `status`, then `login` to reconnect.                                                                                |
| `[** connection closed by server **]` in log      | Server dropped the link (idle/kick). `login` to reconnect.                                                                                                                                                                           |
| Port check says CLOSED                            | The MUD isn't running on 4000. Start the server first.                                                                                                                                                                               |
| `checkpoint` prints "some fields didn't parse"    | The `score`/`look` text didn't match the expected regexes (e.g. mid-combat noise interleaved, or the format differs). The block still writes whatever it _did_ parse; run `snapshot` to see the raw text and fix manually if needed. |
