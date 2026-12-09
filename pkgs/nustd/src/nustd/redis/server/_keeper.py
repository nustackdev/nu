"""The keeper: the process a private ``valkey-server`` runs under.

Run as a script by ``RedisServer``, never imported by it: ``python -I -S
_keeper.py OWNER GRACE WATCH SOCKET BINARY CONF``. Stdlib only, and few
imports: isolated mode, no ``site`` and no ``pathlib`` keep its start cheap.

The keeper spawns the server as its own child, prints the server's pid on
stdout, then waits. It stops the server, SIGTERM then SIGKILL after
``GRACE`` seconds, and exits once it has reaped it, when:

- the owner writes ``stop`` on stdin, a pipe only the owner holds the write
  end of (its cleanup);
- that pipe reads EOF, or the keeper's parent is no longer ``OWNER``: the
  owner died by any means, SIGKILL included, even with a forked child of the
  owner still holding the write end (``WATCH`` 0 ignores both);
- the keeper gets SIGTERM, SIGINT or SIGHUP.

Whatever signal mask the owner's thread had, the keeper clears its own and
starts the server with none blocked: a server spawned with SIGTERM blocked
ignores every stop request, which is how servers leaked from mp workers.

The server is the keeper's child, so the pid it signals cannot have been
reused: it is not reaped until the keeper waits on it. If the server dies
on its own (a crash, the OOM killer, a stray kill: a signal or a non-zero
code), the keeper starts it again on the same socket and config, after a short wait that doubles each
time: every client reconnects to the same address. Only a server that was
up is started again: the owner writes ``ready`` on stdin once it answered,
and before that its first exit ends the keeper with its code, so a server
that cannot start (a config it rejects) fails once. Past :data:`RESTARTS`
restarts within :data:`WINDOW` seconds the server is crash looping, and the
keeper exits with its code. A server that exits 0 was stopped on purpose
(a SIGTERM, a ``SHUTDOWN``): the keeper exits with it, as before. Each
restart is a line on stderr, the server's log. A unix socket nothing answers on any more is removed on the way out, so
``/tmp`` keeps no stale ``nu-redis-*``.
"""

from __future__ import annotations

import os
import select
import signal
import sys
import time


_STOP_SIGNALS = (signal.SIGTERM, signal.SIGINT, signal.SIGHUP)
# How often the keeper checks it still has its owner, between wakeups.
_WATCH_EVERY = 0.25

#: Restarts of a server that exits on its own, at most this many within WINDOW
#: seconds; one more and the keeper gives up.
RESTARTS = 5
WINDOW = 60.0
#: The wait before a restart: FIRST_WAIT seconds, doubled with each restart in
#: the window, at most MAX_WAIT.
FIRST_WAIT = 0.05
MAX_WAIT = 2.0


def _reaped(pid: int) -> int | None:
    """The server's exit code once reaped, else None while it runs."""
    try:
        done, status = os.waitpid(pid, os.WNOHANG)
    except ChildProcessError:
        return 0
    if not done:
        return None
    return os.waitstatus_to_exitcode(status)


def _stop(pid: int, grace: float) -> int:
    """SIGTERM the server, SIGKILL it after ``grace``, reap it. Returns its exit code."""
    code = _reaped(pid)
    if code is not None:
        return code
    os.kill(pid, signal.SIGTERM)
    deadline = time.monotonic() + grace
    while time.monotonic() < deadline:
        code = _reaped(pid)
        if code is not None:
            return code
        time.sleep(0.005)
    os.kill(pid, signal.SIGKILL)
    _, status = os.waitpid(pid, 0)
    return os.waitstatus_to_exitcode(status)


def _spawn(command: list[str], devnull: int) -> int:
    """Start the server with no signal blocked and default stop dispositions; its pid."""
    return os.posix_spawn(
        command[0],
        command,
        os.environ,
        file_actions=[
            (os.POSIX_SPAWN_DUP2, devnull, 0),
            (os.POSIX_SPAWN_DUP2, devnull, 1),
        ],
        # The server starts with no signal blocked and default dispositions,
        # whatever its owner's thread had, so a SIGTERM always stops it.
        setsigmask=(),
        setsigdef=(signal.SIGPIPE, signal.SIGXFSZ, signal.SIGTERM, signal.SIGINT, signal.SIGHUP),
    )


def _restart_wait(ended: list[float], now: float) -> float | None:
    """The wait before restarting a server that just exited, or None to give up.

    ``ended`` holds the times the server exited on its own; this exit is
    added, those older than the window dropped.
    """
    ended[:] = [t for t in ended if now - t < WINDOW]
    ended.append(now)
    if len(ended) > RESTARTS:
        return None
    return min(FIRST_WAIT * 2 ** (len(ended) - 1), MAX_WAIT)


def _drop_stale_socket(path: str) -> None:
    """Remove ``path`` if it is a socket nobody listens on any more."""
    import socket  # only on the way out: keeps the keeper's start cheap

    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as sock:
        sock.settimeout(0.2)
        try:
            sock.connect(path)
        except FileNotFoundError:
            return
        except OSError:
            try:
                os.unlink(path)  # noqa: PTH108 - pathlib costs the keeper's start
            except FileNotFoundError:
                pass


def main(argv: list[str]) -> int:
    owner, grace, watch, sock_path = int(argv[1]), float(argv[2]), argv[3] == "1", argv[4]
    command = argv[5:]

    stops: list[int] = []
    for sig in _STOP_SIGNALS:
        signal.signal(sig, lambda signum, _frame: stops.append(signum))
    # A wakeup fd turns every signal (SIGCHLD included) into a readable byte,
    # so the wait below never sleeps through a stop or the server's exit.
    wake_r, wake_w = os.pipe()
    os.set_blocking(wake_w, False)
    signal.set_wakeup_fd(wake_w)
    signal.signal(signal.SIGCHLD, lambda _signum, _frame: None)
    # A signal mask survives fork and exec. Spawned from a thread that blocks
    # SIGTERM and SIGINT (mp's quiet threads do), the keeper and the
    # server would both hold every stop request pending forever. Clear it,
    # handlers first so a pending stop lands on them.
    signal.pthread_sigmask(signal.SIG_SETMASK, ())

    devnull = os.open(os.devnull, os.O_RDWR)
    pid: int | None = _spawn(command, devnull)
    sys.stdout.write(f"{pid}\n")
    sys.stdout.flush()
    os.dup2(devnull, 1)  # let go of the owner's pipe

    watching = [0, wake_r]
    code: int | None = None
    ended: list[float] = []
    respawn_at = 0.0
    armed = False  # the owner saw the server answer: a death from now on is a crash
    while not stops:
        timeout = _WATCH_EVERY
        if pid is None:
            timeout = max(0.0, min(timeout, respawn_at - time.monotonic()))
        ready, _, _ = select.select(watching, [], [], timeout)
        if wake_r in ready:
            os.read(wake_r, 512)
        if 0 in ready:
            data = os.read(0, 512)
            if b"stop" in data:
                break
            if b"ready" in data:
                armed = True
            if not data:
                if watch:
                    break
                watching.remove(0)
        if watch and os.getppid() != owner:
            break
        if pid is None:
            if time.monotonic() >= respawn_at:
                try:
                    pid = _spawn(command, devnull)
                except OSError as e:
                    sys.stderr.write(f"nu keeper: valkey-server could not start again: {e}\n")
                    code = 1
                    break
                sys.stderr.write(f"nu keeper: valkey-server started again, pid {pid}\n")
                sys.stderr.flush()
            continue
        code = _reaped(pid)
        if code is None:
            continue
        if code == 0 or not armed:
            break  # stopped on purpose, or never came up: not ours to undo
        wait = _restart_wait(ended, time.monotonic())
        if wait is None:
            gave_up = f"exited ({code}) {len(ended)} times in {WINDOW:.0f} s, giving up"
            sys.stderr.write(f"nu keeper: valkey-server {gave_up}\n")
            sys.stderr.flush()
            break
        again = f"exited ({code}), starting it again in {wait:.2f} s"
        sys.stderr.write(f"nu keeper: valkey-server {again}\n")
        sys.stderr.flush()
        pid, code, respawn_at = None, None, time.monotonic() + wait
    if code is None and pid is not None:
        code = _stop(pid, grace)
    if code is None:
        code = 0
    _drop_stale_socket(sock_path)
    return code if code >= 0 else 128 - code


if __name__ == "__main__":
    sys.exit(main(sys.argv))
