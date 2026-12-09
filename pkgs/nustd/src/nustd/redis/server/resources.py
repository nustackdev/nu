"""``RedisServer``: the fabric that owns one private Redis-protocol server process.

The server is the bundled ``valkey-server`` binary from the ``valkeylite``
wheel, spawned directly rather than through ``valkeylite.ValkeyServer``. That
class is fine for a test fixture and wrong for a host that has to come back
after a crash, so the parts that matter are done here instead:

- **One data dir, one server.** The dir holds ``redis.conf``, ``redis.pid``
  (the server's pid), ``redis.owner`` (the pid of the process that owns it)
  and ``redis.log``.
- **A known address before start.** The unix socket path is derived from the
  data dir's absolute path by hash, ``/tmp/nu-redis-<hash>.sock``, so every
  process can build the URL on its own and it stays under macOS's 104 byte
  socket path limit however deep the dir is. The tree builds it as a term
  (``nustd.redis.server.url_for``); this module holds the plain function under it.
- **Kept up.** A server that dies on its own (a crash, the OOM killer, a
  stray kill) is started again by its keeper on the same socket, so every
  client reconnects to the address it knows. Only a crash loop ends it. It
  comes back empty: no persistence, so a client keeping data in it (not
  just notifications) must set it again.
- **No orphans.** The server runs under a keeper (``_keeper.py``), a small
  stdlib only Python process that is the server's parent. The keeper holds
  the read end of a pipe whose write end only the owner has. When the owner
  dies by any means, even SIGKILL, the pipe closes (or the keeper's parent
  changes, if a forked child kept the write end) and the keeper stops the
  server and reaps it. Cleanup is one message on that pipe, so an interrupted
  cleanup can never leave a server without its keeper. Only a SIGKILL of the
  keeper itself leaves the server behind; the next start in the same dir
  reaps it from its pid file.
- **Fast start.** Readiness is a raw RESP ``PING`` polled every millisecond
  or so, not every 100ms, so the bracket opens as soon as the server answers.
- **Own session.** Keeper and server run in their own session and process
  group, so a Ctrl-C
  on the terminal reaches the host, whose bracket then stops the server in
  order, instead of killing the server under whatever still talks to it.

``valkeylite`` is imported only to find the binary, at setup, so importing
this module (and building a URL in a worker) needs nothing installed.
"""

from __future__ import annotations

import asyncio
import contextlib
import glob
import hashlib
import os
import signal
import socket
import subprocess
import sys
import time
from pathlib import Path
from typing import TYPE_CHECKING

from nu.context import Fabric


if TYPE_CHECKING:
    from nu.lang.runtime import Context


__all__ = [
    "RedisInUse",
    "RedisServer",
    "RedisStartupError",
    "socket_path_at",
]


_PID_FILE = "redis.pid"
_OWNER_FILE = "redis.owner"
_CONF_FILE = "redis.conf"
_PING = b"*1\r\n$4\r\nPING\r\n"
_SHUTDOWN = b"*2\r\n$8\r\nSHUTDOWN\r\n$6\r\nNOSAVE\r\n"
# The keeper script the server runs under, see its docstring.
_KEEPER = str(Path(__file__).with_name("_keeper.py"))
# How long cleanup waits on the keeper beyond its own SIGTERM grace.
_KEEPER_SLACK = 2.0


class RedisStartupError(RuntimeError):
    """Raised when the server process died or never answered during startup."""


class RedisInUse(RuntimeError):  # noqa: N818 - a state, not an error kind
    """Raised when another live process already owns the server for this dir."""


# --- addressing -------------------------------------------------------------


def socket_path_at(data_dir: str | os.PathLike[str]) -> str:
    """The unix socket path the server for ``data_dir`` listens on: plain, host side.

    For a fabric or a host holding a plain path. The tree builds the same
    string as a term with ``nustd.redis.server.socket_path_for``, which makes the
    dir absolute against the process the tree runs in first.

    Deterministic: the same dir always maps to the same path, so any
    process can compute it without asking the owner, before the server is up.
    The key is the dir made absolute and normalized, never resolved: a
    relative dir is taken against this process's working directory, and a
    symlinked spelling of a dir is a different key. Short: ``/tmp`` plus a
    hash, well under the 104 byte limit macOS puts on a socket path, however
    long ``data_dir`` is.
    """
    key = os.path.abspath(data_dir)  # noqa: PTH100 - normalizes too, never resolves
    digest = hashlib.sha1(key.encode(), usedforsecurity=False).hexdigest()[:16]
    return f"/tmp/nu-redis-{digest}.sock"  # noqa: S108 - short on purpose, see above


# --- process helpers --------------------------------------------------------


def _pid_alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def _read_pid(path: Path) -> int | None:
    try:
        return int(path.read_text().strip())
    except (OSError, ValueError):
        return None


def _is_valkey(pid: int) -> bool:
    """Whether ``pid`` is a ``valkey-server`` process, checked before killing it."""
    try:
        out = subprocess.run(  # noqa: S603 - fixed argv, no shell
            ["ps", "-p", str(pid), "-o", "command="],  # noqa: S607 - ps is on every PATH
            capture_output=True,
            text=True,
            timeout=5.0,
            check=False,
        ).stdout
    except (OSError, subprocess.SubprocessError):
        return False
    return "valkey-server" in out


def _wait_pid_gone(pid: int, timeout: float) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if not _pid_alive(pid):
            return True
        time.sleep(0.005)
    return not _pid_alive(pid)


def _kill_pid(pid: int, grace: float) -> None:
    """SIGTERM a process that is not our child, then SIGKILL if it lingers."""
    with contextlib.suppress(ProcessLookupError):
        os.kill(pid, signal.SIGTERM)
    if not _wait_pid_gone(pid, grace):
        with contextlib.suppress(ProcessLookupError):
            os.kill(pid, signal.SIGKILL)
        _wait_pid_gone(pid, grace)


def _send(path: str, payload: bytes, timeout: float) -> bytes:
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as sock:
        sock.settimeout(timeout)
        sock.connect(path)
        sock.sendall(payload)
        return sock.recv(64)


def ping(path: str, timeout: float = 1.0) -> bool:
    """Whether a server on the unix socket ``path`` answers ``PING`` with ``PONG``."""
    try:
        return _send(path, _PING, timeout).startswith(b"+PONG")
    except OSError:
        return False


async def aping(path: str, timeout: float = 1.0) -> bool:
    """Async ``ping``: the same RESP exchange without blocking the loop."""

    async def exchange() -> bytes:
        reader, writer = await asyncio.open_unix_connection(path)
        try:
            writer.write(_PING)
            await writer.drain()
            return await reader.read(64)
        finally:
            writer.close()
            with contextlib.suppress(OSError):
                await writer.wait_closed()

    # Not ``wait_for``: before 3.12 it hands the reply back, and drops the
    # cancel, when the two land in the same moment.
    task = asyncio.ensure_future(exchange())
    try:
        done, _ = await asyncio.wait({task}, timeout=timeout)
    except BaseException:
        task.cancel()
        raise
    if not done:
        task.cancel()
        await asyncio.wait({task})
        return False
    try:
        reply = task.result()
    except OSError:
        return False
    return reply.startswith(b"+PONG")


def _conf_value(value: object) -> str:
    if value == "" or value is None:
        return '""'
    if isinstance(value, bool):
        return "yes" if value else "no"
    if isinstance(value, (list, tuple)):
        return " ".join(str(v) for v in value)
    return str(value)


def _quoted(path: object) -> str:
    """One config argument whatever ``path`` holds: the server splits a bare value on spaces and quotes."""
    escapes = {"\\": "\\\\", '"': '\\"', "\n": "\\n", "\r": "\\r"}
    return '"' + "".join(escapes.get(c, c) for c in str(path)) + '"'


# --- the fabric -------------------------------------------------------------


class RedisServer(Fabric):
    """A private Redis-protocol server for one data dir, owned by one bracket.

    Provided once near the top of a tree, around whatever talks to it::

        With(
            Provide(RedisServer, kwargs={"data_dir": d}),
            sqlite_navigator_redis(db, redis_url=nustd.redis.server.url_for(d)),
            body=program,
        )

    Setup reaps a server a crashed owner left behind in the same dir, starts a
    fresh one on the dir's unix socket and returns once it answers ``PING``.
    Cleanup stops it and removes its pid, owner and socket files.

    Args:
        data_dir: the directory the server owns. Created if missing. Holds the
            config, pid file, owner file and log.
        socket_path: an explicit unix socket path, overriding the one derived
            from ``data_dir``. Every client has to be told the same path.
        logfile: where the server logs, relative to ``data_dir`` unless
            absolute. None discards the log.
        config: extra server config directives, name to value, applied over
            the defaults (no RDB, no AOF, no TCP port).
        ready_timeout: how long setup waits for the first ``PONG``.
        grace: how long a SIGTERM is given before SIGKILL, on stop and on reap.
        watchdog: have the keeper stop the server when this process dies.
            Off, the server outlives its owner until the next start in the
            same dir reaps it.

    Notes:
        - No persistence by default: ``save ""`` and ``appendonly no``. The
          server is a notification bus, its keyspace is disposable.
        - ``port 0``: unix socket only, nothing listens on TCP.
        - A live server whose owner is also alive is not reaped; setup raises
          ``RedisInUse`` instead, so two hosts on one dir do not keep killing
          each other's server.
        - Both lifecycles are supported. ``asetup`` polls readiness with
          ``asyncio.sleep``; ``acleanup`` runs inline with no await points, so
          a cancellation cannot abandon a half-stopped server.
    """

    def __init__(
        self,
        *,
        data_dir: str | os.PathLike[str],
        socket_path: str | None = None,
        logfile: str | None = "redis.log",
        config: dict[str, object] | None = None,
        ready_timeout: float = 10.0,
        grace: float = 2.0,
        watchdog: bool = True,
    ) -> None:
        self.data_dir = Path(os.path.abspath(data_dir))  # noqa: PTH100 - the socket's key, see socket_path_at
        self.socket_path = socket_path or socket_path_at(self.data_dir)
        self.logfile = logfile
        self.config = dict(config or {})
        self.ready_timeout = ready_timeout
        self.grace = grace
        self.watchdog = watchdog
        self._keeper: subprocess.Popen | None = None
        self._keeper_fd: int | None = None
        self._server_pid: int | None = None
        self._owner_pid: int | None = None

    # --- identity ----------------------------------------------------------

    @property
    def url(self) -> str:
        """The ``unix://`` URL a Redis client connects with."""
        return f"unix://{self.socket_path}"

    @property
    def pid(self) -> int | None:
        """The server's pid while it runs, else None: the latest one, when its keeper started it again."""
        keeper = self._keeper
        if keeper is None or keeper.poll() is not None:
            return None
        for pid in (_read_pid(self.data_dir / _PID_FILE), self._server_pid):
            if pid is not None and _pid_alive(pid):
                return pid
        return None  # between a crash and its restart

    def ping(self, timeout: float = 1.0) -> bool:
        """Whether the server answers ``PING`` right now."""
        return ping(self.socket_path, timeout)

    async def aping(self, timeout: float = 1.0) -> bool:
        """Async ``ping``."""
        return await aping(self.socket_path, timeout)

    # --- lifecycle -------------------------------------------------------

    def setup(self, ctx: Context | None) -> None:
        """Reap what a dead owner left behind, start the server, wait for PONG."""
        try:
            self._spawn()
            deadline = time.monotonic() + self.ready_timeout
            delay = 0.001
            while not self._ready_step(deadline):
                time.sleep(delay)
                delay = min(delay * 1.5, 0.005)
            self._arm_keeper()
        except BaseException:
            self.cleanup()
            raise

    def cleanup(self) -> None:
        """Tell the keeper to stop the server, wait for it, remove the dir's run files.

        The stop is one write and close on the keeper's pipe, done first, so
        from then on the server goes down even if this process is interrupted
        or killed while it waits. A keeper that does not finish in time is
        killed with its whole process group, server included. A forked copy
        of the owner does nothing: the server is not its to stop.
        """
        if self._owner_pid is not None and self._owner_pid != os.getpid():
            fd, self._keeper_fd = self._keeper_fd, None
            if fd is not None:
                with contextlib.suppress(OSError):
                    os.close(fd)  # our inherited copy only: the owner's stays open
            self._keeper = self._server_pid = None
            return
        fd, self._keeper_fd = self._keeper_fd, None
        if fd is not None:
            with contextlib.suppress(OSError):
                os.write(fd, b"stop\n")
            with contextlib.suppress(OSError):
                os.close(fd)
        keeper, self._keeper = self._keeper, None
        server_pid, self._server_pid = self._server_pid, None
        if keeper is None:
            return
        try:
            keeper.wait(timeout=self.grace + _KEEPER_SLACK)
        except subprocess.TimeoutExpired:
            with contextlib.suppress(ProcessLookupError, PermissionError):
                os.killpg(keeper.pid, signal.SIGKILL)
            keeper.wait()
        if server_pid is not None:
            self._remove_run_files(server_pid)

    async def asetup(self, ctx: Context | None) -> None:
        """Async lifecycle: spawn inline, poll readiness without holding the loop."""
        try:
            self._spawn()
            deadline = time.monotonic() + self.ready_timeout
            delay = 0.001
            while not self._ready_step(deadline):
                await asyncio.sleep(delay)
                delay = min(delay * 1.5, 0.005)
            self._arm_keeper()
        except BaseException:
            self.cleanup()
            raise

    # --- internals -------------------------------------------------------

    def _spawn(self) -> None:
        try:
            from valkeylite._binary import get_binary_path
        except ImportError as exc:
            msg = "nustd.redis needs the server binary: pip install nustd[redis]"
            raise ImportError(msg) from exc

        binary = get_binary_path()
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self._reap()
        conf = self.data_dir / _CONF_FILE
        conf.write_text(self._render_config())
        log_path = self._log_path()
        stderr = open(log_path, "ab") if log_path is not None else subprocess.DEVNULL  # noqa: PTH123
        read_fd, write_fd = os.pipe()  # both non-inheritable by default
        self._owner_pid = os.getpid()
        try:
            self._keeper = subprocess.Popen(  # noqa: S603 - our own script, binary and config
                [
                    sys.executable,
                    "-I",
                    "-S",
                    _KEEPER,
                    str(self._owner_pid),
                    str(self.grace),
                    "1" if self.watchdog else "0",
                    self.socket_path,
                    str(binary),
                    glob.escape(str(conf)),  # the server globs a config path that holds a * ? or [
                ],
                stdin=read_fd,
                stdout=subprocess.PIPE,
                stderr=stderr,
                cwd=str(self.data_dir),
                start_new_session=True,
            )
        except BaseException:
            os.close(write_fd)
            raise
        finally:
            os.close(read_fd)
            if stderr is not subprocess.DEVNULL:
                stderr.close()
        self._keeper_fd = write_fd
        out = self._keeper.stdout
        try:
            line = out.readline() if out is not None else b""
        finally:
            if out is not None:
                out.close()
        if not line.strip():
            code = self._keeper.wait()
            msg = f"redis keeper exited before starting the server (code {code}){self._log_tail()}"
            raise RedisStartupError(msg)
        self._server_pid = int(line)
        # The server writes its own pid file once it is up; writing it here as
        # well closes the window where a crash would leave no record at all.
        (self.data_dir / _PID_FILE).write_text(f"{self._server_pid}\n")
        (self.data_dir / _OWNER_FILE).write_text(f"{self._owner_pid}\n")

    def _arm_keeper(self) -> None:
        """Tell the keeper the server answered: from now on it restarts one that dies.

        A server that never answered is not restarted, its first exit is the
        startup error. A keeper that misses this keeps it that way, the safe side.
        """
        if self._keeper_fd is not None:
            with contextlib.suppress(OSError):
                os.write(self._keeper_fd, b"ready\n")

    def _ready_step(self, deadline: float) -> bool:
        """One readiness probe: True once PONG, raise if dead or out of time."""
        keeper = self._keeper
        if keeper is None or keeper.poll() is not None:
            code = None if keeper is None else keeper.returncode
            msg = f"valkey-server exited during startup (code {code}){self._log_tail()}"
            raise RedisStartupError(msg)
        if ping(self.socket_path, timeout=0.5):
            return True
        if time.monotonic() > deadline:
            msg = f"valkey-server did not answer within {self.ready_timeout}s{self._log_tail()}"
            raise RedisStartupError(msg)
        return False

    def _render_config(self) -> str:
        directives: dict[str, object] = {
            "port": 0,
            "bind": "127.0.0.1",
            "protected-mode": "yes",
            "daemonize": "no",
            "save": "",
            "appendonly": "no",
            "loglevel": "notice",
        }
        directives.update(self.config)
        log_path = self._log_path()
        directives.update(
            {
                "dir": _quoted(self.data_dir),
                "unixsocket": _quoted(self.socket_path),
                "unixsocketperm": "700",
                "pidfile": _quoted(self.data_dir / _PID_FILE),
                "logfile": _quoted(log_path if log_path is not None else "/dev/null"),
            },
        )
        lines = ["# written by nustd.redis; rewritten on every start"]
        lines += [f"{key} {_conf_value(value)}" for key, value in directives.items()]
        return "\n".join(lines) + "\n"

    def _log_path(self) -> Path | None:
        if self.logfile is None:
            return None
        path = Path(self.logfile)
        return path if path.is_absolute() else self.data_dir / path

    def _log_tail(self) -> str:
        path = self._log_path()
        if path is None:
            return ""
        try:
            tail = path.read_bytes()[-2000:].decode(errors="replace")
        except OSError:
            return ""
        return f"\n--- {path} ---\n{tail}"

    def _reap(self) -> None:
        """Clear the dir for a fresh start: stop a leftover server, drop stale files.

        A server is only left behind when its keeper was SIGKILLed, or the
        watchdog was turned off. The pid
        file names it; it is killed only if it really is a ``valkey-server``.
        A server still answering on the socket with no usable pid file is shut
        down over the socket. Either way, if the recorded owner is a live
        process other than this one, the server is someone else's and setup
        refuses rather than pulling it out from under them.
        """
        pid_file = self.data_dir / _PID_FILE
        owner = _read_pid(self.data_dir / _OWNER_FILE)
        pid = _read_pid(pid_file)
        live_server = pid is not None and _pid_alive(pid) and _is_valkey(pid)
        answering = ping(self.socket_path, 0.5)
        if (live_server or answering) and owner not in (None, os.getpid()) and _pid_alive(owner):
            msg = (
                f"a valkey-server for {self.data_dir} is already owned by live pid {owner}; "
                f"stop that process or use another data dir"
            )
            raise RedisInUse(msg)
        if live_server:
            _kill_pid(pid, self.grace)  # type: ignore[arg-type]
        if ping(self.socket_path, 0.5):
            with contextlib.suppress(OSError):
                _send(self.socket_path, _SHUTDOWN, 1.0)
            deadline = time.monotonic() + self.grace
            while time.monotonic() < deadline and ping(self.socket_path, 0.1):
                time.sleep(0.005)
        for stale in (Path(self.socket_path), pid_file, self.data_dir / _OWNER_FILE):
            with contextlib.suppress(FileNotFoundError):
                stale.unlink()

    def _remove_run_files(self, pid: int) -> None:
        """Drop the pid, owner and socket files, if they are still ours.

        The pid file is ours when it names ``pid``, or a server no longer
        alive: one the keeper started again after ``pid`` and stopped since.
        """
        pid_file = self.data_dir / _PID_FILE
        named = _read_pid(pid_file)
        if named == pid or (named is not None and not _pid_alive(named)):
            with contextlib.suppress(FileNotFoundError):
                pid_file.unlink()
        owner_file = self.data_dir / _OWNER_FILE
        if _read_pid(owner_file) == os.getpid():
            with contextlib.suppress(FileNotFoundError):
                owner_file.unlink()
        if not ping(self.socket_path, 0.1):
            with contextlib.suppress(FileNotFoundError):
                Path(self.socket_path).unlink()
