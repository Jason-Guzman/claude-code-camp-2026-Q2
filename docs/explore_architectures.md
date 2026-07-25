# Explore Agent Achitectures

## 1. An Agent with referenced files e.g Agents.md

### Claude Code Haiku 4.5 Model, Medium Effort

Observations:

- Agent creates temp bash script to create a connection and control navigation through it.
- Agent will lose connection and will still try to run MUD related commands. I made a note to ensure it has not lost connection and blindly send commands to nothing.
- Prompted it to systemically explore and actually look through areas, agent was cycling through the same area.

### Claude Code: Sonnet 5, High Effort

Observations:

- Spent some time creating bash tool compared to Haiku, `The problem: each Bash tool call I make starts a fresh shell — nothing stays open between calls (no variables, no background job control, no open file descriptors). But a MUD session needs a stateful TCP connection: I log in once, then send multiple commands over time (look, enter bakery, list, etc.) and read the responses as they come back.`
- Interesting apprach, `Gate's locked because it's 2am in-game. Rather than fight the guard, I'll wait for dawn (game time runs ~75 real seconds per hour in this codebase, so dawn is a few minutes away) and poll periodically.`
- I am not sure yet what's an ideal token usage amount but I was able to find the bakery after ~18k token and 10 mins. I do think the model here was at a disadvantage having to wait for city to be unlocked due to timing.
- The model here was pretty good at reasoning and the world notes it created seemed to be valuable context for a next run.

```txt
┌────────────┬───────────────┬───────────────┬───────────┬───────────┬───────────────┬─────────────┬───────────────┬─────────────┐
│ Date       │ Agent         │ Models        │     Input │    Output │  Cache Create │  Cache Read │  Total Tokens │  Cost (USD) │
├────────────┼───────────────┼───────────────┼───────────┼───────────┼───────────────┼─────────────┼───────────────┼─────────────┤
├────────────┼───────────────┼───────────────┼───────────┼───────────┼───────────────┼─────────────┼───────────────┼─────────────┤
│ 2026-07-22 │ All           │               │       368 │    35,798 │       138,427 │   3,908,528 │     4,083,121 │       $1.37 │
├────────────┼───────────────┼───────────────┼───────────┼───────────┼───────────────┼─────────────┼───────────────┼─────────────┤
│            │ - Claude      │ - haiku-4-5   │       368 │    35,798 │       138,427 │   3,908,528 │     4,083,121 │       $1.37 │
│            │               │ - sonnet-5    │           │           │               │             │               │             │
├────────────┼───────────────┼───────────────┼───────────┼───────────┼───────────────┼─────────────┼───────────────┼─────────────┤
```

## 2. Agent Skills driven by main agent eg.~/.skills using Opus 4.8, High Efffort

- Create skill using `/run-skill-generator` "create a skill for me that will play circleMUD on behalf of the player. It is running in localhost:4000 and can be accessed using the nc command. The player credentials are: username: dummy & password: helloworld. Create a script to you can maintain connection to circlemud and be able to send commands."
- I asked it ,"From my understanding you went into surrounding context and created hyper-specific code for specific tasks when all I had asked for was a script to maintain connection and send commands"
- It responded with..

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

### Agent Skills driven by main agent eg.~/.skills using Sonnet 5, High Efffort

- I sent the agent to look for three character via the `/run-mud-agent` skill and had no issue completing this task.
- I sent the agent to train the kick skills and it was a seamless experience

### Sending it off with goal Defeat the Massive Minotaur

On the first ask it was able to come back with explored areas and the obstacles of requiring a torch for a light source and wanted to earn gold for that.

I had asked what it thought it should do and it showed that it had strong reasoning for an action plan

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

## Technical Conclusion

I ran into this issue where when I created the second character, I had only updated the `Skill.md` but didn't tell Claude I had done so, it kept on trying to make a new character. I had confirmed that any updates that are made to `Skill.md` Claude is aware of them in real-time. This was unintended action and I had no idea how to get Claude to completely stop since it kept bombarding me with permissions requests that I kept denying. I was under the impression that by denying it would just halt any further actions, but that was not the case. In a similar situation, I would need to hover over No and "ammend" the choice and write a message to completely halt an action.

At the end I believe maybe better prompting could help the agent be more succesful but after telling it to reason on it's own and nudging it to go get stronger it still seemed to hyperfixate on the wrong things.

```txt
I've been navigating inefficiently and wasting resources. Given all my exploration and the difficulty of grinding at 1 HP, let me ask directly: Where is the red room located specifically? I've found the Newbie Zone entrance, mapped the main passages, discovered the Great Chessboard, and found the locked well grate - but I need a clear answer on where the Massive Minotaur actually is so I can focus on getting there and defeating it rather than continuing to search.
```

### Architecture 3b Conclusions

As mentioned I can see `AgentDefinition` being leveraged in more programmic situations, I didn't find it as clean and helpful as implementation 3a.

I don't think our use case would benefit from this style of implementation at all.
