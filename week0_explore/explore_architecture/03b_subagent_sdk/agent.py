#!/usr/bin/env python3
"""
agent.py — the MUD player agent, defined in code via the Claude Agent SDK.

This is unit 03b: the programmatic counterpart to 03a. Same driver (scripts/mud.py),
same memory files (data/*.md), same agent instructions — but where 03a puts the agent
in `.claude/agents/play-mud.md` and lets Claude Code discover it by scanning the
filesystem, this unit builds an `AgentDefinition` object and hands it to `query()`
through `ClaudeAgentOptions(agents=...)`. There is no `.claude/` directory here.

What that buys you: the agent's tool allowlist, model, and system prompt are ordinary
Python values, so they can be computed at runtime (see `create_mud_agent`) instead of
being frozen in markdown frontmatter.

Usage:
  python3 agent.py            # interactive; type goals at the `goal>` prompt
  python3 agent.py --quiet    # hide the progress stream, print only final answers

Each goal continues the same session as the last one, so the agent keeps its transcript
(and the MUD's live TCP connection) across goals instead of logging in from scratch.
Type `quit`, `exit`, or press Ctrl-D to leave.

Progress is streamed as it happens (elapsed seconds + each tool call, tagged `[mud]`
when it came from the subagent). A long grind and a wedged run otherwise look
identical from the outside, so the elapsed counter is how you tell them apart.
"""
import asyncio
import sys
import time
from pathlib import Path

from claude_agent_sdk import (
    AgentDefinition,
    ClaudeAgentOptions,
    TextBlock,
    ToolUseBlock,
    query,
)

UNIT_ROOT = Path(__file__).resolve().parent

# The subagent starts with a fresh context — it does NOT inherit this conversation,
# our system prompt, or any tool results. The only things it knows are this prompt and
# the one-line task string we pass at invocation. So every path it needs (the driver,
# the memory files) has to be spelled out here.
MUD_AGENT_PROMPT = """\
# Run: MUD player agent (tbaMUD / CircleMUD)

This unit is a "player journey agent": you connect to a running tbaMUD
(CircleMUD descendant) on `localhost:4000` over a raw TCP/telnet socket and play
on the player's behalf toward a goal they give you.

A MUD needs **one long-lived socket** (login state, room state, the `>` prompt),
but each shell call is a separate process. So you drive it through
**`mud.py`** — a driver that forks a background daemon owning the socket, logs
everything the MUD sends, and relays your commands to it. Every subcommand below
is one shell call; they all talk to the same persistent connection.

Paths below are relative to this unit dir (`03b_subagent_sdk/`), which is already
your working directory. The driver lives at `scripts/mud.py`.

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
_session_ — a future invocation of this agent (fresh context, no memory of
this conversation) needs to pick up where you left off. `data/player.md` and
`data/world.md` are that handoff.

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
python3 scripts/mud.py checkpoint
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
python3 scripts/mud.py note "Fido (Main Street by the weapon shop) is an even ('perfect') match at level 1, ~33-65 exp/kill, never landed a hit — safe grind target."
```

This appends a timestamped bullet under `## Session Log` in `data/world.md`.
It's additive and cheap — prefer it over re-writing the whole file with Edit
for small facts; use Edit/Write directly when you need to restructure a
section (e.g. consolidating routes, updating a stale danger rating).

## Run (agent path) — this is the one you use

Log in first (this connects **and** authenticates in one shot):

```
python3 scripts/mud.py login
```

`login` reads credentials from `MUD_USER`/`MUD_PASS`, defaulting to this
project's player (`dummy` / `helloworld`). It drives the name → password → menu
sequence and drops you into the game at the `NN H NN M NN V >` prompt.

**If you are continuing an earlier goal in this same session, you are probably
already logged in — run `python3 scripts/mud.py status` first and skip `login`
if the daemon is alive.** Re-running `login` drops the existing connection and
starts over.

Then send game commands and read the response:

```
python3 scripts/mud.py send "look"
python3 scripts/mud.py send "score"
python3 scripts/mud.py send "south"
```

`send` writes the command, waits for the MUD's reply to arrive and settle, and
prints exactly the new output. Useful variants:

```
# Give a slow command more time (quiescence window, seconds):
python3 scripts/mud.py send "list" --wait 4

# Send, then BLOCK until a pattern appears in the reply (best for movement/combat):
python3 scripts/mud.py send "north" --until "The Bakery"

# Block WITHOUT sending — wait for an async event (e.g. a gate opening):
python3 scripts/mud.py expect "gate" 120

# Re-print anything you haven't read yet (e.g. after being attacked):
python3 scripts/mud.py read

# Dump the last N lines of the whole session (default 60), no offset change:
python3 scripts/mud.py snapshot 40

# Is the connection alive?
python3 scripts/mud.py status

# Write parsed score+look into data/player.md (see Memory section above):
python3 scripts/mud.py checkpoint

# Append a timestamped fact to data/world.md's Session Log:
python3 scripts/mud.py note "some fact worth remembering"

# Disconnect and kill the daemon:
python3 scripts/mud.py stop
```

Typical loop when executing a player goal: `login` once, then repeatedly `send`
a command and read its output, `checkpoint`/`note`-ing memory as you go (see
Memory section above — for a multi-turn goal this isn't optional).

**Do not `stop` at the end of a goal unless the user asked you to.** The user
may give you a follow-up goal that expects the connection to still be alive.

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
  written to the socket with `\\r\\n`.
- Runtime state lives in `$TMPDIR/mud-driver-localhost-4000/`
  (`session.log`, `cmd.fifo`, `daemon.pid`, `read.offset`) — **outside** this
  committed unit dir. `login`/`start` truncate the log for a fresh session.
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

| Symptom                                           | Fix                                                                                                                                        |
| ------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------ |
| `[mud] not connected — run: mud.py login`         | Daemon isn't alive. Run `login`.                                                                                                           |
| `Timed out... goodbye.` in the log                | You logged in too slowly. Use `login`, not `start`+`send`.                                                                                 |
| `send`/`expect` times out but you expected output | The event may have arrived as an unprompted line before your call; check `snapshot`. Or the connection dropped — `status`, then `login`.   |
| `[** connection closed by server **]` in log      | Server dropped the link (idle/kick). `login` to reconnect.                                                                                 |
| Port check says CLOSED                            | The MUD isn't running on 4000. Start the server first.                                                                                     |
| `checkpoint` prints "some fields didn't parse"    | The `score`/`look` text didn't match the expected regexes. The block still writes whatever it _did_ parse; run `snapshot` to see the raw text. |
"""

# The description is what Claude matches against to decide whether to delegate, so it
# reads as a "use this when..." trigger rather than a summary of what the agent is.
MUD_AGENT_DESCRIPTION = (
    "Connect to and play the tbaMUD/CircleMUD game on localhost:4000 as the player. "
    "Use when asked to run, start, log into, play, or drive the MUD, send game commands, "
    "grind levels, fight/hunt a monster, or execute any player goal — including "
    'long-horizon goals like "reach level 7" or "defeat <monster>" that span many '
    "separate turns or sessions. Maintains a persistent connection via the mud.py "
    "driver, and persists player/world state to data/player.md and data/world.md so "
    "progress survives a context reset."
)

# Bash drives mud.py; Read/Write/Edit maintain the data/*.md memory files; Grep/Glob
# let it search world notes. Deliberately no WebFetch/WebSearch — this agent plays a
# game on localhost and has no reason to reach the network.
MUD_AGENT_TOOLS = ["Bash", "Read", "Write", "Edit", "Grep", "Glob"]

# `Agent` is what the parent uses to invoke the subagent at all. Without it here the
# invocation is denied and Claude quietly answers the goal itself instead of delegating.
PARENT_TOOLS = [*MUD_AGENT_TOOLS, "Agent"]

AGENT_NAME = "run-mud-agent"


def create_mud_agent(model: str | None = None) -> AgentDefinition:
    """Build the agent definition.

    This being a function rather than a literal is the point of the whole unit: the
    filesystem version in 03a can only be edited by hand, whereas here the model,
    tool allowlist, and prompt are runtime values you could vary per goal, per
    experiment, or per cost budget.
    """
    return AgentDefinition(
        description=MUD_AGENT_DESCRIPTION,
        prompt=MUD_AGENT_PROMPT,
        tools=MUD_AGENT_TOOLS,
        model=model,
    )


def build_options(session_id: str | None, model: str | None = None) -> ClaudeAgentOptions:
    return ClaudeAgentOptions(
        allowed_tools=PARENT_TOOLS,
        agents={AGENT_NAME: create_mud_agent(model)},
        # Relative paths in the agent prompt (scripts/mud.py, data/*.md) resolve
        # against this, so the script works from any directory.
        cwd=str(UNIT_ROOT),
        # None on the first turn (starts a session), the captured id afterwards.
        # Without this every goal would be a fresh agent that re-runs `login`.
        resume=session_id,
    )


def _describe(block: ToolUseBlock) -> str:
    """One-line summary of a tool call, so progress output stays scannable."""
    args = block.input or {}
    detail = (
        args.get("command")            # Bash
        or args.get("file_path")       # Read / Write / Edit
        or args.get("pattern")         # Grep / Glob
        or args.get("description")     # Agent
        or ""
    )
    detail = " ".join(str(detail).split())
    if len(detail) > 90:
        detail = detail[:89] + "…"
    return f"{block.name}: {detail}" if detail else block.name


async def run_goal(goal: str, session_id: str | None, quiet: bool = False) -> str | None:
    """Run one goal to completion. Returns the session id to resume next time.

    Streams tool activity as it happens. Without this the script prints nothing until
    the goal finishes, so a long grind and a wedged run look identical from the outside.
    """
    prompt = f"Use the {AGENT_NAME} agent to: {goal}"
    started = time.monotonic()

    def note(line: str) -> None:
        if not quiet:
            print(f"  {time.monotonic() - started:6.1f}s {line}", flush=True)

    async for message in query(prompt=prompt, options=build_options(session_id)):
        found = getattr(message, "session_id", None)
        if found:
            session_id = found

        # parent_tool_use_id is set on anything happening inside the subagent, which
        # is how you tell delegated work apart from the parent's own tool calls.
        where = "mud" if getattr(message, "parent_tool_use_id", None) else "···"
        for block in getattr(message, "content", None) or []:
            if isinstance(block, ToolUseBlock):
                note(f"[{where}] {_describe(block)}")
            elif isinstance(block, TextBlock):
                text = " ".join(block.text.split())
                if text:
                    note(f"[{where}] {text[:110]}{'…' if len(text) > 110 else ''}")

        result = getattr(message, "result", None)
        if result:
            print(f"\n{result}", flush=True)

    return session_id


async def main() -> None:
    quiet = "--quiet" in sys.argv or "-q" in sys.argv
    print(f"MUD agent ready (cwd={UNIT_ROOT}). Type a goal, or 'quit' to exit.")
    if quiet:
        print("(--quiet: progress hidden, only final answers shown)")
    session_id: str | None = None

    while True:
        try:
            goal = input("\ngoal> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break

        if not goal:
            continue
        if goal.lower() in {"quit", "exit"}:
            break

        try:
            session_id = await run_goal(goal, session_id, quiet=quiet)
        except KeyboardInterrupt:
            # Abandon this goal, keep the session (and the MUD login) for the next one.
            print("\n[interrupted — session kept, enter another goal]")
        except Exception as exc:
            # A single-shot query() raises after yielding an error result (rate limits,
            # transient API failures). Losing the whole session — and the live MUD
            # connection with it — to one blip would make this loop useless.
            print(f"\n[error: {exc}]")
            if session_id:
                print("[session kept — enter another goal to continue]")

    print("bye")


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        sys.exit(130)
