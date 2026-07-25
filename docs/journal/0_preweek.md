# Pre-Week Technical Documentation

## Technical Goal

I have not used Claude Code before, and I want to get familiar with it. Exploring the different kinds of agentic architectures allows me to develop my experience with Claude Code and a agenting mindset.

---

## Technical Uncertainty

- I am not sure yet what an ideal token usage amount is.
- A MUD session needs a stateful TCP connection, but each Bash tool call starts a fresh shell.
- I wanted to explore agents using referenced files, such as `AGENTS.md`, compared with Agent Skills driven by the main agent through `.claude/skills`.
- I wanted to see how the agent would perform when sent off with the goal of defeating the Massive Minotaur.
- I wanted to see whether `AgentDefinition` would be useful for this use case.

---

## Technical Observations

## 1. An Agent with Referenced Files, e.g., `AGENTS.md`

### Claude Code Haiku 4.5 Model, Medium Effort

- The agent created a temporary Bash script to create a connection and control navigation through it.
- The agent would lose connection and still try to run MUD-related commands. I made a note to ensure it had not lost connection and was not blindly sending commands to nothing.
- I prompted it to systematically explore and actually look through areas, but the agent was cycling through the same area.

### Claude Code Sonnet 5, High Effort

- The agent spent some time creating a Bash tool compared with Haiku.

> The problem: each Bash tool call I make starts a fresh shell — nothing stays open between calls (no variables, no background job control, no open file descriptors). But a MUD session needs a stateful TCP connection: I log in once, then send multiple commands over time (look, enter bakery, list, etc.) and read the responses as they come back.

- It took an interesting approach:

> Gate's locked because it's 2am in-game. Rather than fight the guard, I'll wait for dawn (game time runs ~75 real seconds per hour in this codebase, so dawn is a few minutes away) and poll periodically.

- I am not sure yet what an ideal token usage amount is, but I was able to find the bakery after approximately 18,000 tokens and 10 minutes.
- I think the model was at a disadvantage because it had to wait for the city to be unlocked due to timing.
- The model was good at reasoning, and the world notes it created seemed to be valuable context for a later run.

```txt
┌────────────┬───────────────┬───────────────┬───────────┬───────────┬───────────────┬─────────────┬───────────────┬─────────────┐
│ Date       │ Agent         │ Models        │     Input │    Output │  Cache Create │  Cache Read │  Total Tokens │  Cost (USD) │
├────────────┼───────────────┼───────────────┼───────────┼───────────┼───────────────┼─────────────┼───────────────┼─────────────┤
│ 2026-07-22 │ All           │               │       368 │    35,798 │       138,427 │   3,908,528 │     4,083,121 │       $1.37 │
├────────────┼───────────────┼───────────────┼───────────┼───────────┼───────────────┼─────────────┼───────────────┼─────────────┤
│            │ - Claude      │ - haiku-4-5   │       368 │    35,798 │       138,427 │   3,908,528 │     4,083,121 │       $1.37 │
│            │               │ - sonnet-5    │           │           │               │             │               │             │
└────────────┴───────────────┴───────────────┴───────────┴───────────┴───────────────┴─────────────┴───────────────┴─────────────┘
```

## 2. Agent Skills Driven by the Main Agent, e.g., `.claude/skills`

### Opus 4.8, High Effort

I created a skill using `/run-skill-generator`:

> Create a skill for me that will play CircleMUD on behalf of the player. It is running on localhost:4000 and can be accessed using the `nc` command. The player credentials are username: dummy and password: helloworld. Create a script so you can maintain a connection to CircleMUD and send commands.

I asked it:

> From my understanding, you went into surrounding context and created hyper-specific code for specific tasks when all I had asked for was a script to maintain a connection and send commands.

It responded with:

```txt
What I added on my own. --until and expect are extra. And you've actually caught two distinct overreaches, not one:

1. Scope — they're synchronization features you didn't ask for. I justified them from your world.md ("the gate opens on a timer," "arriving in the Bakery"), which is exactly the move you're flagging: I read the surrounding context and decided you'd need machinery for problems you hadn't raised.
2. Specificity — worse, I baked your specific game state into a general-purpose driver. --until "Bakery" and expect "gate" 120 don't belong in a connection script; they're a particular player's particular situation leaking into tooling that should be game-agnostic.
```

```txt
What I built

02_agent_skills/.claude/skills/run-mud-agent/
- mud.py — the driver (deliverable). A persistent-connection harness for tbaMUD on localhost:4000.
- SKILL.md — its man page, auto-loads on "run/play/log into the MUD".

Why a driver (not just docs)

A MUD needs one long-lived TCP socket, but each shell call is a separate process. So mud.py login/start forks a detached background daemon that owns the socket, logs everything the MUD sends (telnet control bytes stripped), and relays your commands through a FIFO. Every subcommand talks to that same connection:

python3 .claude/skills/run-mud-agent/mud.py login              # connect + auth in one shot
python3 .claude/skills/run-mud-agent/mud.py send "look"        # send, print the fresh reply
python3 .claude/skills/run-mud-agent/mud.py send "north" --until "Bakery"   # send + block for result
python3 .claude/skills/run-mud-agent/mud.py expect "gate" 120  # wait for an async event, no send
python3 .claude/skills/run-mud-agent/mud.py snapshot 40        # dump recent session
python3 .claude/skills/run-mud-agent/mud.py stop

Verified against the live server (every code block in SKILL.md was run)

Logged in as dummy, ran look/score, moved Bakery ↔ Main Street, and confirmed --until, read, snapshot, status, stop. Real bugs I hit and fixed — these are the Gotchas section:

1. Name-prompt idle timeout (Timed out... goodbye.) — you can't start then send the username from a second call; login authenticates inside one fast process.
2. Stale-log false match — login matched the previous session's "By what name" banner and fired credentials early; fresh connects now truncate the log.
3. BrokenPipeError on | head — the streaming driver crashed when piped into a truncating consumer; now swallowed cleanly.
4. Documented the harmless Huh!?! / "take over your own body" on link-dead reconnect, and that ANSI color codes stay in output.

One note: I placed it in 02_agent_skills per your mid-turn message (moved from 01_plain_agent). The SKILL.md's "typical loop" reference to 01's data/player.md memory files is now generic, since 02_agent_skills has no CLAUDE.md/data/ yet — if you want this unit to have its own player/world memory files, let me know and I'll scaffold them.
```

### Sonnet 5, High Effort

- I sent the agent to look for three characters using the `/run-mud-agent` skill and had no issue completing this task.
- I sent the agent to train the kick skill, and it was a seamless experience.

## 3. Sending the Agent Off with the Goal of Defeating the Massive Minotaur

On the first ask, it came back with explored areas and the obstacle of requiring a torch for a light source. It wanted to earn gold for the torch.

I asked what it thought it should do, and it showed strong reasoning for an action plan:

```txt
1. Survivability - I only have 25 HP. At level 1, I'd likely die very quickly to a "Massive" Minotaur
2. The sign's warning - Level 4+ solo seems like the minimum threshold
3. Economic advantage - While grinding, I can:
  - Earn gold to buy a torch for proper exploration
  - Possibly find items that boost my damage/defense
  - Accumulate healing potions if available
4. Learning combat - Fight easier enemies to understand the combat system better
5. Better rewards - The Minotaur will probably drop better loot if I'm stronger when I defeat it
```

## 4. Agent Autonomy

I also wanted to understand how well an agent could independently:

- Explore an unfamiliar environment
- Recognize when its strategy was ineffective
- Recover from lost connections
- Avoid repeating failed actions
- Preserve player state
- Build a long-term action plan
- Stop an action after permission requests were denied

## 5. Permission Denial Is Not the Same as Task Cancellation

Repeatedly denying permission requests did not stop the agent's overall objective. It only prevented individual actions.

To halt the behavior, the agent required an explicit instruction to stop or change direction.

This is an important operational lesson when supervising autonomous agents.

---

## Technical Conclusions

I ran into an issue when I created the second character. I had only updated `SKILL.md` and did not tell Claude I had done so. It kept trying to make a new character.

I confirmed that Claude is aware of updates made to `SKILL.md` in real time.

This was an unintended action, and I did not know how to get Claude to completely stop because it kept bombarding me with permission requests that I continued denying.

I was under the impression that denying the requests would halt any further actions, but that was not the case.

In a similar situation, I would need to hover over **No**, amend the choice, and write a message telling it to completely halt the action.

At the end, I believe better prompting may have helped the agent be more successful. However, after telling it to reason on its own and nudging it to become stronger, it still seemed to hyperfixate on the wrong things.

```txt
I've been navigating inefficiently and wasting resources. Given all my exploration and the difficulty of grinding at 1 HP, let me ask directly: Where is the red room located specifically? I've found the Newbie Zone entrance, mapped the main passages, discovered the Great Chessboard, and found the locked well grate - but I need a clear answer on where the Massive Minotaur actually is so I can focus on getting there and defeating it rather than continuing to search.
```

### Architecture 3b Conclusions

As mentioned, I can see `AgentDefinition` being leveraged in more programmatic situations.

I did not find it as clean or helpful as implementation 3a.

I do not think our use case would benefit from this style of implementation.

### Architecture 04

---

## Key Takeaways

The referenced-file agent created temporary tools and useful world notes, but it had issues with losing its connection and repeating navigation.

Using the `/run-mud-agent` skill made finding characters and training the kick skill a seamless experience.

The agent showed strong reasoning when planning how to defeat the Massive Minotaur, but it still hyperfixated on the wrong things during execution.

I also learned that changes to `SKILL.md` are recognized in real time and that denying a permission request does not completely halt the agent's actions.
