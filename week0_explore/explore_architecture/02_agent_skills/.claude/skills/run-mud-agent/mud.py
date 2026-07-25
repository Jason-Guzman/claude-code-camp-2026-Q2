#!/usr/bin/env python3
"""
mud.py — a persistent connection driver for tbaMUD / CircleMUD on localhost:4000.

Why a daemon: each `mud.py` invocation is a separate process, but a MUD needs a
single long-lived TCP socket (login state, room state, prompt). So `start` forks
a background daemon that owns the socket. The daemon:
  - reads everything the MUD sends and appends it (telnet control bytes stripped)
    to session.log
  - reads commands from a control FIFO and writes them to the socket

Thin client subcommands (start / send / read / expect / snapshot / stop) talk to
that daemon through the FIFO + log, so an agent can drive the game across many
separate shell calls.

IMPORTANT: the MUD idle-times-out the "By what name" prompt in a few seconds,
so never `start` and then log in from a second shell call — use `login`, which
connects and authenticates in one fast process.

Usage:
  mud.py login                 # connect + authenticate + enter game (one shot)
  mud.py start                 # connect only (you must send the name FAST)
  mud.py send "look"           # send a command, print the fresh output
  mud.py send "look" --wait 3  # wait up to 3s of quiescence for output
  mud.py send "north" --until "Bakery"   # send, then block until regex appears
  mud.py read                  # print output appended since your last read
  mud.py expect "gate" 120     # block (no send) until regex seen — e.g. an event
  mud.py snapshot [N]          # print last N lines of the whole session (default 60)
  mud.py checkpoint            # send score+look, write parsed vitals to data/player.md
  mud.py note "text"           # append a timestamped bullet to data/world.md's log
  mud.py stop                  # disconnect and kill the daemon
  mud.py status                # is the daemon alive?

checkpoint/note write to <unit-root>/data/{player.md,world.md}, resolved from this
script's own location (three dirs up from .claude/skills/run-mud-agent/mud.py) —
they work regardless of the shell's cwd.

Environment variables:
  MUD_HOST                     # MUD server host (default: localhost)
  MUD_PORT                     # MUD server port (default: 4000)
  MUD_USER                     # login username (default: dummy)
  MUD_PASS                     # login password (default: helloworld)
  MUD_SESSION                  # session ID for multi-agent isolation (default: default)
                               # Each session gets its own daemon, logs, and read offset.
                               # Use different session IDs for separate agent players.
  MUD_DATA_DIR                 # override data directory for player/world files
                               # If set, checkpoint/note use this instead of <unit-root>/data.
                               # Use different directories for separate agent players to avoid conflicts.
"""
import os
import re
import sys
import time
import socket
import signal
import tempfile
import datetime

HOST = os.environ.get("MUD_HOST", "localhost")
PORT = int(os.environ.get("MUD_PORT", "4000"))
SESSION = os.environ.get("MUD_SESSION", "default")

# Runtime state lives outside the (committed) skill dir, keyed by host:port:session
# so multiple MUDs and multiple agents don't collide.
STATE_DIR = os.path.join(tempfile.gettempdir(), f"mud-driver-{HOST}-{PORT}-{SESSION}")
LOG = os.path.join(STATE_DIR, "session.log")
CMD_FIFO = os.path.join(STATE_DIR, "cmd.fifo")
PIDFILE = os.path.join(STATE_DIR, "daemon.pid")
OFFSET = os.path.join(STATE_DIR, "read.offset")

# Memory files live in the *unit's* data dir (committed, not runtime state),
# resolved from this script's own path so it works from any cwd:
#   .../<unit>/.claude/skills/run-mud-agent/mud.py  ->  .../<unit>/data/
# Override with MUD_DATA_DIR for separate sessions to use different player/world files.
_SKILL_DIR = os.path.dirname(os.path.abspath(__file__))
UNIT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(_SKILL_DIR)))
DATA_DIR = os.environ.get("MUD_DATA_DIR") or os.path.join(UNIT_ROOT, "data")
PLAYER_MD = os.path.join(DATA_DIR, "player.md")
WORLD_MD = os.path.join(DATA_DIR, "world.md")

IAC = 255  # telnet "interpret as command"


def _ensure_dirs():
    os.makedirs(STATE_DIR, exist_ok=True)


def _pid_alive(pid):
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def _daemon_pid():
    try:
        with open(PIDFILE) as f:
            pid = int(f.read().strip())
        return pid if _pid_alive(pid) else None
    except (FileNotFoundError, ValueError):
        return None


def _strip_telnet(data: bytes) -> bytes:
    """Remove telnet IAC negotiation sequences so the log is clean text."""
    out = bytearray()
    i, n = 0, len(data)
    while i < n:
        b = data[i]
        if b == IAC:
            if i + 1 >= n:
                break
            cmd = data[i + 1]
            if cmd in (251, 252, 253, 254):  # WILL/WONT/DO/DONT + 1 option byte
                i += 3
                continue
            if cmd == 250:  # SB ... SE (subnegotiation)
                j = i + 2
                while j + 1 < n and not (data[j] == IAC and data[j + 1] == 240):
                    j += 1
                i = j + 2
                continue
            i += 2  # other 2-byte command (GA, NOP, etc.)
            continue
        out.append(b)
        i += 1
    return bytes(out)


def daemon():
    """Owns the socket. Log <- socket; socket <- FIFO. Runs until 'stop'."""
    _ensure_dirs()
    with open(PIDFILE, "w") as f:
        f.write(str(os.getpid()))

    sock = socket.create_connection((HOST, PORT), timeout=10)
    sock.setblocking(False)

    if not os.path.exists(CMD_FIFO):
        os.mkfifo(CMD_FIFO)
    # Open FIFO read end non-blocking; also open a write end so the reader never
    # sees EOF when a client's write end closes.
    fifo_r = os.open(CMD_FIFO, os.O_RDONLY | os.O_NONBLOCK)
    os.open(CMD_FIFO, os.O_WRONLY)  # held open for the daemon's lifetime

    logf = open(LOG, "ab", buffering=0)
    cmd_buf = b""
    running = True

    def _shutdown(*_):
        nonlocal running
        running = False

    signal.signal(signal.SIGTERM, _shutdown)

    while running:
        import select
        r, _, _ = select.select([sock, fifo_r], [], [], 0.2)
        if sock in r:
            try:
                data = sock.recv(8192)
            except BlockingIOError:
                data = b""
            if data == b"":
                logf.write(b"\n[** connection closed by server **]\n")
                break
            logf.write(_strip_telnet(data))
        if fifo_r in r:
            try:
                chunk = os.read(fifo_r, 4096)
            except BlockingIOError:
                chunk = b""
            if chunk:
                cmd_buf += chunk
                while b"\n" in cmd_buf:
                    line, cmd_buf = cmd_buf.split(b"\n", 1)
                    if line.strip() == b"__QUIT__":
                        running = False
                        break
                    try:
                        sock.sendall(line + b"\r\n")
                    except OSError:
                        running = False
                        break
    try:
        sock.close()
    finally:
        logf.close()
        try:
            os.remove(PIDFILE)
        except OSError:
            pass


def _spawn_daemon():
    """Fork a detached daemon that owns the socket. Returns when it's alive."""
    if _daemon_pid():
        return
    _ensure_dirs()
    open(LOG, "wb").close()  # fresh session: truncate so stale prompts don't match
    with open(OFFSET, "w") as f:
        f.write("0")
    pid = os.fork()
    if pid == 0:
        os.setsid()
        devnull = os.open(os.devnull, os.O_RDWR)
        os.dup2(devnull, 0)
        os.dup2(devnull, 1)
        os.dup2(devnull, 2)
        daemon()
        os._exit(0)
    for _ in range(50):
        if _daemon_pid():
            break
        time.sleep(0.1)


def start():
    if _daemon_pid():
        print("[mud] already connected")
        return
    _spawn_daemon()
    time.sleep(0.6)  # let the login banner arrive
    print(f"[mud] connected to {HOST}:{PORT} (daemon pid {_daemon_pid()})")
    _print_new()


def _expect_quiet(pattern, timeout):
    """Poll the log for `pattern`, advancing the read offset. True if seen."""
    rx = re.compile(pattern)
    deadline = time.time() + timeout
    while time.time() < deadline:
        off = _read_offset()
        size = _log_size()
        if size > off:
            with open(LOG, "rb") as f:
                f.seek(off)
                data = f.read().decode("utf-8", "replace")
            _set_offset(size)
            if rx.search(data):
                return True
        time.sleep(0.2)
    return False


def login():
    """Connect and authenticate in one fast process (beats the name-prompt idle
    timeout). Credentials come from MUD_USER / MUD_PASS or default to the
    project's dummy/helloworld player."""
    user = os.environ.get("MUD_USER", "dummy")
    pw = os.environ.get("MUD_PASS", "helloworld")
    if _daemon_pid():
        stop()
        time.sleep(0.3)
    _spawn_daemon()
    if not _expect_quiet(r"name", 10):
        print("[mud] never saw the name prompt", file=sys.stderr)
        sys.exit(1)
    _write_cmd(user)
    if not _expect_quiet(r"[Pp]assword", 8):
        print("[mud] never saw the password prompt", file=sys.stderr)
        sys.exit(1)
    _write_cmd(pw)
    # After the password: MOTD paging ("PRESS RETURN"), then a menu whose
    # "1) Enter the game" option drops us into the world. Nudge through both.
    time.sleep(1.0)
    for _ in range(6):
        _print_new()
        _write_cmd("")   # clear any "PRESS RETURN" pager
        time.sleep(0.5)
        _write_cmd("1")  # "Enter the game"
        if _expect_quiet(r"\d+H\s*\d+M|You are|Welcome|>", 4):
            break
    time.sleep(0.5)
    _print_new()
    print("\n[mud] logged in as", user)


def _log_size():
    try:
        return os.path.getsize(LOG)
    except OSError:
        return 0


def _read_offset():
    try:
        with open(OFFSET) as f:
            return int(f.read().strip())
    except (FileNotFoundError, ValueError):
        return 0


def _set_offset(v):
    with open(OFFSET, "w") as f:
        f.write(str(v))


def _print_new():
    off = _read_offset()
    size = _log_size()
    if size <= off:
        _set_offset(size)
        return
    with open(LOG, "rb") as f:
        f.seek(off)
        data = f.read()
    _set_offset(size)
    sys.stdout.write(data.decode("utf-8", "replace"))
    sys.stdout.flush()


def _write_cmd(text):
    with open(CMD_FIFO, "w") as f:
        f.write(text + "\n")


def _send_and_capture(text, wait=2.0):
    """Write `text`, wait for output to settle, return the new output as str
    WITHOUT printing it (used by checkpoint(), which parses it)."""
    _write_cmd(text)
    deadline = time.time() + wait
    last = _log_size()
    stable = 0
    time.sleep(0.4)
    while time.time() < deadline:
        cur = _log_size()
        if cur != last:
            last = cur
            stable = 0
        else:
            stable += 1
            if stable >= 3:  # ~0.6s with no new bytes
                break
        time.sleep(0.2)
    off = _read_offset()
    size = _log_size()
    with open(LOG, "rb") as f:
        f.seek(off)
        data = f.read()
    _set_offset(size)
    return data.decode("utf-8", "replace")


def send(text, wait=2.0, until=None):
    if not _daemon_pid():
        print("[mud] not connected — run: mud.py login", file=sys.stderr)
        sys.exit(1)
    _write_cmd(text)
    if until is not None:
        # Send, then block until `until` regex appears in the new output.
        ok = _print_until(until, wait if wait > 2.0 else 15.0)
        if not ok:
            print(f"\n[mud] '{text}' — never saw /{until}/", file=sys.stderr)
            sys.exit(2)
        return
    # Wait for output to arrive and then settle (quiescence), up to `wait`.
    deadline = time.time() + wait
    last = _log_size()
    stable = 0
    time.sleep(0.4)
    while time.time() < deadline:
        cur = _log_size()
        if cur != last:
            last = cur
            stable = 0
        else:
            stable += 1
            if stable >= 3:  # ~0.6s with no new bytes
                break
        time.sleep(0.2)
    _print_new()


def read():
    _print_new()


def _print_until(pattern, timeout):
    """Print new output as it streams in; return True once `pattern` is seen."""
    rx = re.compile(pattern)
    deadline = time.time() + float(timeout)
    while time.time() < deadline:
        off = _read_offset()
        size = _log_size()
        if size > off:
            with open(LOG, "rb") as f:
                f.seek(off)
                data = f.read().decode("utf-8", "replace")
            sys.stdout.write(data)
            sys.stdout.flush()
            _set_offset(size)
            if rx.search(data):
                return True
        time.sleep(0.3)
    return False


def expect(pattern, timeout=20.0):
    if not _print_until(pattern, timeout):
        print(f"\n[mud] expect timed out after {timeout}s waiting for /{pattern}/",
              file=sys.stderr)
        sys.exit(2)


# Room titles are the first `\x1b[0;33m...\x1b[0m` colored segment `look`/a
# move prints — verified against The Bakery, Main Street, Market Square,
# Temple Square, The Entrance Hall To The Guild Of Swordsmen, etc.
_ROOM_RE = re.compile(r"\x1b\[0;33m([^\x1b\r\n]+?)\x1b\[0m")
_HP_RE = re.compile(
    r"You have (\d+)\((\d+)\) hit, (\d+)\((\d+)\) mana and (\d+)\((\d+)\) movement")
_EXP_RE = re.compile(r"You have (\d+) exp, (\d+) gold coins")
_NEXTLVL_RE = re.compile(r"You need (\d+) exp to reach your next level")
_RANK_RE = re.compile(r"This ranks you as (.+?) \(level (\d+)\)")
_ALIGN_RE = re.compile(r"alignment is (-?\d+)")

_CKPT_START = "<!-- mud-checkpoint:start (auto-generated by `mud.py checkpoint` — edits above/below this block are preserved) -->"
_CKPT_END = "<!-- mud-checkpoint:end -->"


def checkpoint():
    """Send `score` + `look`, parse vitals/location, and write them into a
    machine-updated block in data/player.md — so a fresh agent invocation
    (new context, possibly a new session) can resume a long goal (e.g. "reach
    level 7") without re-deriving current state from scratch."""
    if not _daemon_pid():
        print("[mud] not connected — run: mud.py login", file=sys.stderr)
        sys.exit(1)
    score_text = _send_and_capture("score", 3.0)
    look_text = _send_and_capture("look", 3.0)
    sys.stdout.write(score_text)
    sys.stdout.write(look_text)

    hp = _HP_RE.search(score_text)
    exp = _EXP_RE.search(score_text)
    nextlvl = _NEXTLVL_RE.search(score_text)
    rank = _RANK_RE.search(score_text)
    align = _ALIGN_RE.search(score_text)
    room_match = _ROOM_RE.search(look_text)
    room = room_match.group(1).strip() if room_match else "(unknown — parse miss, check snapshot)"

    lines = [_CKPT_START,
             f"- Checked: {datetime.datetime.now().isoformat(timespec='seconds')}"]
    if rank:
        lines.append(f"- Name/level: {rank.group(1)} (level {rank.group(2)})")
    if hp:
        lines.append(f"- HP/Mana/Move: {hp.group(1)}({hp.group(2)})H "
                      f"{hp.group(3)}({hp.group(4)})M {hp.group(5)}({hp.group(6)})V")
    if exp:
        lines.append(f"- Exp/Gold: {exp.group(1)} exp, {exp.group(2)} gold")
    if nextlvl:
        lines.append(f"- Exp to next level: {nextlvl.group(1)}")
    if align:
        lines.append(f"- Alignment: {align.group(1)}")
    lines.append(f"- Location: {room}")
    lines.append(_CKPT_END)
    block = "\n".join(lines)

    os.makedirs(DATA_DIR, exist_ok=True)
    try:
        with open(PLAYER_MD) as f:
            content = f.read()
    except FileNotFoundError:
        content = "# Player State\n"
    if _CKPT_START in content and _CKPT_END in content:
        pre = content.split(_CKPT_START, 1)[0]
        post = content.split(_CKPT_END, 1)[1]
        content = pre + block + post
    else:
        sep = "\n\n" if not content.endswith("\n\n") else "\n"
        content = content.rstrip("\n") + "\n" + sep + block + "\n"
    with open(PLAYER_MD, "w") as f:
        f.write(content)
    print(f"\n[mud] checkpoint written to {os.path.relpath(PLAYER_MD)}")
    if not (hp and exp and rank and room_match):
        print("[mud] warning: some fields didn't parse — check the block and "
              "consider `mud.py snapshot` if the score/look format changed",
              file=sys.stderr)


def note(text):
    """Append a timestamped bullet to data/world.md's running Session Log —
    a cheap durable place for facts (monster intel, deaths, quest progress)
    an agent learns mid-grind, without rewriting the whole file via Edit."""
    heading = "## Session Log"
    os.makedirs(DATA_DIR, exist_ok=True)
    try:
        with open(WORLD_MD) as f:
            content = f.read()
    except FileNotFoundError:
        content = "# World Notes\n"
    if heading not in content:
        content = content.rstrip("\n") + f"\n\n{heading}\n"
    ts = datetime.datetime.now().isoformat(timespec="seconds")
    content = content.rstrip("\n") + f"\n- [{ts}] {text}\n"
    with open(WORLD_MD, "w") as f:
        f.write(content)
    print(f"[mud] note appended to {os.path.relpath(WORLD_MD)}")


def snapshot(n=60):
    try:
        with open(LOG, "rb") as f:
            data = f.read().decode("utf-8", "replace")
    except FileNotFoundError:
        print("[mud] no session log yet")
        return
    lines = data.splitlines()
    sys.stdout.write("\n".join(lines[-int(n):]) + "\n")


def stop():
    pid = _daemon_pid()
    if not pid:
        print("[mud] not connected")
        return
    try:
        _write_cmd("__QUIT__")
    except OSError:
        pass
    time.sleep(0.4)
    if _pid_alive(pid):
        try:
            os.kill(pid, signal.SIGTERM)
        except OSError:
            pass
    print("[mud] disconnected")


def status():
    pid = _daemon_pid()
    print(f"[mud] connected (daemon pid {pid})" if pid else "[mud] not connected")


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)
    cmd = sys.argv[1]
    if cmd == "__daemon__":
        daemon()
    elif cmd == "start":
        start()
    elif cmd == "login":
        login()
    elif cmd == "send":
        text = sys.argv[2] if len(sys.argv) > 2 else ""
        wait = 2.0
        until = None
        if "--wait" in sys.argv:
            wait = float(sys.argv[sys.argv.index("--wait") + 1])
        if "--until" in sys.argv:
            until = sys.argv[sys.argv.index("--until") + 1]
        send(text, wait, until)
    elif cmd == "read":
        read()
    elif cmd == "expect":
        pat = sys.argv[2]
        to = float(sys.argv[3]) if len(sys.argv) > 3 else 20.0
        expect(pat, to)
    elif cmd == "snapshot":
        snapshot(sys.argv[2] if len(sys.argv) > 2 else 60)
    elif cmd == "checkpoint":
        checkpoint()
    elif cmd == "note":
        if len(sys.argv) < 3:
            print("[mud] usage: mud.py note \"text\"", file=sys.stderr)
            sys.exit(1)
        note(sys.argv[2])
    elif cmd == "stop":
        stop()
    elif cmd == "status":
        status()
    else:
        print(f"[mud] unknown command: {cmd}\n{__doc__}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    try:
        main()
    except BrokenPipeError:
        # Output was piped into a consumer that closed early (e.g. `| head`).
        # Swallow it cleanly instead of dumping a traceback.
        try:
            devnull = os.open(os.devnull, os.O_WRONLY)
            os.dup2(devnull, sys.stdout.fileno())
        except OSError:
            pass
        sys.exit(0)
