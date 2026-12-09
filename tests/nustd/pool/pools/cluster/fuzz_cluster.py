"""Seeded random-op fuzzer for the cluster pool (kind ``"cluster"``). Not a pytest file.

The port of the thread pool's fuzzer to ``ActorPool`` on a private local Ray.
A round is one pool lifetime: drivers (asyncio tasks, and threads that send
their calls to the pool's loop) fire random verbs (launch, dispatch,
teleport, revoke, interrupt, cancel, stop, kill, status, wait, carriers) at
held and placed carriers, some calls cut short by the caller; then the pool
closes (racing the ops, after them, or after a drain) and the invariants are
checked. Bodies and ctxs note what really ran to files (``_support.
cluster_fuzz_bodies``), so the records are checked against it.

One Ray instance per process serves every round (Ray start is slow). Always
through the guard::

    ssh blue '/grid/red_ssd/gor/task199-cluster/_guard/rayjob <tree>/.venv/bin/python \\
        <tree>/tests/nustd/pool/pools/cluster/fuzz_cluster.py --seed 1 --rounds 40'
    ... --seed 1 --only 17 --repeat 5 -v      # one round again

A round is named by ``(seed, round index)``: its plan is drawn from an rng
seeded with both. Timing is not seeded, so a failing round may need a few
tries. Exit code 1 when any round broke an invariant. Failures tagged with a
known hole's name (see ``KNOWN``) are counted, not failed, unless ``--strict``.
"""

from __future__ import annotations

import argparse
import asyncio
import contextlib
import faulthandler
import logging
import os
import random
import sys
import tempfile
import threading
import time
from pathlib import Path


_LIB = Path(__file__).resolve().parents[4] / "_lib"
if str(_LIB) not in sys.path:
    sys.path.insert(0, str(_LIB))

from _support.cluster_fuzz_bodies import (  # noqa: E402
    Boom,
    Ev,
    Exit,
    FuzzBoom,
    Probe,
    Ret,
    Unpicklable,
)
from _support.pool_carriers import Spin  # noqa: E402

import nu  # noqa: E402
from nustd.pool import (  # noqa: E402
    Cancelled as PoolCancelled,
)
from nustd.pool import (  # noqa: E402
    CarrierGone,
    CarrierHandle,
    PoolClosed,
    PoolError,
    carrier_of,
    ops,
)
from nustd.pool.pools.cluster import ActorPool  # noqa: E402


SLACK = float(os.environ.get("FUZZ_SLACK", "3.0"))
EXITS = ("ok", "failed", "revoked", "interrupted", "cancelled", "stopped", "killed", "lost")
CAUSES = ("stopped", "killed", "crashed", "init_failed", "parent_died")
READY = 20.0
ACK = float(os.environ.get("FUZZ_ACK", "1.5"))

# Known holes (task-199 index, being fixed elsewhere): a failure message that
# starts with one of these tags is counted, not failed.
KNOWN = {
    "K1": "carrier recorded ended while its actor lives",
    "K2": "kill of an ended run hits the innocent run on its carrier",
    "K3": "teleport wedge on a non-actor error (unpicklable value)",
    "K4": "lost limit slot",
    "K6": "wrong cause (init_failed vs stopped, PoolClosed, SystemExit, killed vs stopped)",
}


class Cut(Exception):  # noqa: N818
    """The caller cut the call short (its await was cancelled)."""


class Hang(Exception):  # noqa: N818
    """The call did not return within its bound (it was then cancelled)."""


# --- bodies ------------------------------------------------------------------------


BODY_KINDS = (
    "instant",
    "sleep",
    "polling",
    "until",
    "stubborn",
    "spin",
    "raising",
    "exit",
    "unpick",
)
BOUNDED = ("instant", "sleep", "spin", "raising", "exit", "unpick")
ENDLESS = ("polling", "until", "stubborn")


def make_body(kind: str, path: str, rng: random.Random) -> object:
    if kind == "instant":
        return Ret(path)
    if kind == "sleep":
        return nu.Sequential(
            Ev(path, "enter"), nu.Delay(rng.choice([0.01, 0.05, 0.2])), Ev(path, "leave")
        )
    if kind == "polling":
        return nu.Sequential(
            Ev(path, "enter"),
            nu.WhileDo(nu.Not(ops.interrupted()), nu.Delay(0.01)),
            Ev(path, "leave"),
        )
    if kind == "until":
        return nu.Sequential(Ev(path, "enter"), ops.until_interrupted(), Ev(path, "leave"))
    if kind == "stubborn":
        return nu.Sequential(Ev(path, "enter"), nu.ForeverDo(nu.Delay(0.01)), Ev(path, "leave"))
    if kind == "spin":
        return nu.Sequential(
            Ev(path, "enter"), Spin(rng.choice([0.1, 0.4, 1.0])), Ev(path, "leave")
        )
    if kind == "raising":
        return nu.Sequential(Ev(path, "enter"), Boom(path))
    if kind == "exit":
        return nu.Sequential(Ev(path, "enter"), Exit(path))
    if kind == "unpick":
        return nu.Sequential(Ev(path, "enter"), Unpicklable(path))
    raise AssertionError(kind)


def read_events(path: Path) -> list[tuple[str, int, float]]:
    try:
        lines = path.read_text().splitlines()
    except FileNotFoundError:
        return []
    out = []
    for line in lines:
        parts = line.split()
        if len(parts) == 3:
            out.append((parts[0], int(parts[1]), float(parts[2])))
    return out


def pid_alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


# --- the model ---------------------------------------------------------------------


class Run:
    def __init__(self, handle, tag, kind, car) -> None:
        self.handle = handle
        self.tag = tag
        self.kind = kind
        self.car = car  # Car or None (placed)
        self.asked: set[str] = set()
        self.revoked_true = False
        self.born = time.monotonic()
        self.seen_end: str | None = None
        self.reap = 0

    @property
    def cid(self) -> str:
        return str(self.handle["carrier"])


class Car:
    def __init__(self, handle, path) -> None:
        self.handle = handle
        self.path = path  # ctx probe file, None without a ctx
        self.stop_at: float | None = None
        self.kill_at: float | None = None
        self.ended_seen: str | None = None  # cause the caller saw it end with


class Round:
    """One pool lifetime: the plan drawn from the rng, the model, the violations."""

    def __init__(self, seed: int, index: int, root: Path, args) -> None:
        self.rng = rng = random.Random(f"{seed}:{index}")  # noqa: S311
        self.id = f"s{seed}r{index}"
        self.dir = Path(tempfile.mkdtemp(prefix=f"{self.id}-", dir=root))
        self.verbose = args.v
        self.limit = rng.choice([1, 1, 2, 3, None])
        self.grace = rng.choice([0.0, 0.2, 0.5, 1.5])
        self.close = args.close or rng.choice(["race", "race", "drain", "after"])
        self.tasks = rng.choice([1, 2, 3, 4])
        self.threads = rng.choice([0, 0, 1, 2])
        self.n_ops = rng.choice([4, 8, 12, 20])
        self.pool_ctx = rng.choice([None, None, None, "ok", "slow", "fails"])
        self.race_after = rng.uniform(0.0, 2.0)
        self.name = f"fz{self.id}"
        self.runs: list[Run] = []
        self.cars: list[Car] = []
        self.teleports: list[dict] = []
        self.launches: list[tuple[str, bool]] = []  # (probe path, should come up)
        self.car_asked: dict[str, set[str]] = {}
        # Carriers a sys.exit body went to: they may end ``crashed`` (the actor exits).
        self.crashable: set[str] = set()
        self.bad: list[str] = []
        self.known: list[str] = []
        self.close_at: float | None = None
        self.counter = 0
        self.oplog: list[str] = []
        self.lock = threading.Lock()
        ctx = None
        if self.pool_ctx:
            ctx = nu.Provide(
                Probe,
                kwargs={
                    "path": str(self.dir / "pool-ctx"),
                    "up_delay": 0.3 if self.pool_ctx == "slow" else 0.0,
                    "up_fail": self.pool_ctx == "fails",
                },
            )
        self.pool = ActorPool(
            name=self.name,
            limit=self.limit,
            grace=self.grace,
            ctx=ctx,
            ready_timeout=READY,
            ack_timeout=ACK,
            num_cpus=0.01,
        )

    def describe(self) -> str:
        return (
            f"{self.id} limit={self.limit} grace={self.grace} close={self.close} "
            f"tasks={self.tasks} threads={self.threads} ops={self.n_ops} pool_ctx={self.pool_ctx} "
            f"race_after={self.race_after:.2f}"
        )

    def fail(self, msg: str) -> None:
        with self.lock:
            if msg[:2] in KNOWN and not STRICT:
                self.known.append(msg)
            else:
                self.bad.append(msg)

    def log(self, msg: str) -> None:
        with self.lock:
            self.oplog.append(f"{time.monotonic() % 1000:8.3f} {msg}")

    def tag(self) -> str:
        with self.lock:
            self.counter += 1
            return f"b{self.counter}"

    def path(self, tag: str) -> str:
        return str(self.dir / tag)

    def closing(self) -> bool:
        return self.close_at is not None

    def ask_car(self, cid: str, verb: str) -> None:
        with self.lock:
            self.car_asked.setdefault(cid, set()).add(verb)

    def body(self, tag: str) -> dict:
        ev = read_events(self.dir / tag)
        enters = [e for e in ev if e[0] == "enter"]
        ends = [e for e in ev if e[0] in ("leave", "raise")]
        return {
            "enters": len(enters),
            "how": ends[-1][0] if ends else None,
            "done_at": ends[-1][2] if ends else None,
            "pids": {e[1] for e in ev},
        }

    # --- checks ------------------------------------------------------------------

    def see_run(self, run: Run, status, where: str) -> None:
        if status.state not in ("pending", "running", "stopping", "ended"):
            self.fail(f"{where}: {run.tag} unknown state {status.state}")
        if status.state != "ended":
            if status.exit is not None:
                self.fail(f"{where}: {run.tag} alive with exit {status.exit}")
            if run.seen_end is not None:
                self.fail(f"{where}: {run.tag} was ended {run.seen_end}, now {status.state}")
            return
        if status.exit not in EXITS:
            self.fail(f"{where}: {run.tag} ended with exit {status.exit!r}")
        if status.exit == "revoked" and status.started_at is not None:
            self.fail(f"{where}: {run.tag} revoked with started_at")
        with self.lock:
            first, run.seen_end = run.seen_end, run.seen_end or status.exit
        if first is not None and first != status.exit:
            self.fail(f"{where}: {run.tag} exit changed {first} -> {status.exit}")

    def see_car(self, car: Car | None, status, where: str) -> None:
        if status.state == "ended":
            if status.cause not in CAUSES:
                self.fail(f"{where}: ended with cause {status.cause!r}")
            if status.run is not None or status.queued:
                self.fail(f"{where}: ended but shows run={status.run} queued={status.queued}")
            if car is not None:
                if car.ended_seen is not None and car.ended_seen != status.cause:
                    self.fail(f"{where}: carrier cause changed {car.ended_seen} -> {status.cause}")
                car.ended_seen = car.ended_seen or status.cause
                if (
                    status.cause in ("crashed", "parent_died")
                    and car.handle.id not in self.crashable
                ):
                    self.fail(
                        f"{where}: held carrier ended {status.cause} with nothing crashing it"
                    )
                if status.cause == "init_failed":
                    self.fail(f"K6 {where}: a held carrier that was up ended init_failed")
                crash = status.cause == "crashed" and car.handle.id in self.crashable
                if car.stop_at is None and car.kill_at is None and not self.closing() and not crash:
                    self.fail(
                        f"{where}: held carrier ended {status.cause} with no stop, kill or close"
                    )
        else:
            if status.cause is not None:
                self.fail(f"{where}: alive with cause {status.cause}")
            if car is not None and car.ended_seen is not None:
                self.fail(f"{where}: carrier seen ended {car.ended_seen}, now {status.state}")

    def refusal(self, exc: BaseException, where: str, car: Car | None) -> None:
        """A launch, dispatch or teleport raised a pool error: was it a truthful one?"""
        if type(exc) is PoolClosed:
            if not self.closing():
                self.fail(f"{where}: PoolClosed before any close")
        elif type(exc) is CarrierGone:
            asked = car is not None and (car.stop_at is not None or car.kill_at is not None)
            if exc.cause is None:
                self.fail(f"{where}: CarrierGone with no cause: {exc}")
            elif exc.cause == "init_failed":
                if self.closing():
                    self.fail(f"K6 {where}: CarrierGone(init_failed) from a close, not PoolClosed")
                elif not (self.pool_ctx == "fails" and car is None):
                    self.fail(f"{where}: CarrierGone(init_failed) but no ctx fails: {exc}")
            elif exc.cause == "crashed" and (
                where.endswith(" exit") or (car and car.handle.id in self.crashable)
            ):
                pass  # a sys.exit body ends its actor
            elif not (self.closing() or asked):
                self.fail(f"{where}: CarrierGone({exc.cause}) with no stop, kill or close: {exc}")
        elif type(exc) is PoolError and "placed by the pool" in str(exc):
            pass
        else:
            self.fail(f"{where}: undocumented error {type(exc).__name__}: {exc}")

    # --- ops: generators yielding (verb, *args), resumed with the result --------

    def pick_run(self, rng) -> Run | None:
        with self.lock:
            if not self.runs:
                return None
            return rng.choice(self.runs[-5:]) if rng.random() < 0.7 else rng.choice(self.runs)

    def pick_car(self, rng) -> Car | None:
        with self.lock:
            return rng.choice(self.cars) if self.cars else None

    def op_launch(self, rng):
        kind = rng.choice(["none", "none", "ok", "slow", "fail"])
        tag = self.tag()
        path = self.path(f"c{tag}")
        ctx = None
        fails = kind == "fail" or (kind == "none" and self.pool_ctx == "fails")
        if kind != "none":
            ctx = nu.Provide(
                Probe,
                kwargs={"path": path, "up_delay": 0.3 if kind == "slow" else 0.0, "up_fail": fails},
            )
            with self.lock:
                self.launches.append((path, not fails))
        try:
            handle = yield ("launch", ctx)
        except Cut:
            return
        except PoolError as exc:
            if type(exc) is CarrierGone and exc.cause == "init_failed" and fails:
                return
            self.refusal(exc, f"launch {kind}", None)
            return
        if fails:
            self.fail(f"launch {kind}: returned a handle though its ctx fails")
        if not isinstance(handle, CarrierHandle):
            self.fail(f"launch: not a carrier handle: {handle!r}")
            return
        with self.lock:
            self.cars.append(Car(handle, path if kind != "none" else None))

    def target(self, rng) -> Car | None:
        return self.pick_car(rng) if rng.random() < 0.5 else None

    def op_dispatch(self, rng):
        kind = rng.choice(BODY_KINDS)
        tag = self.tag()
        car = self.target(rng)
        if kind == "exit" and car is not None:
            self.crashable.add(car.handle.id)
        try:
            handle = yield (
                "dispatch",
                make_body(kind, self.path(tag), rng),
                car.handle if car else None,
            )
        except Cut:
            return
        except PoolError as exc:
            self.refusal(exc, f"dispatch {kind}", car)
            if self.body(tag)["enters"]:
                self.fail(f"dispatch {kind}: refused but its body ran")
            return
        run = Run(handle, tag, kind, car)
        if kind == "exit":
            self.crashable.add(run.cid)
        with self.lock:
            self.runs.append(run)

    def op_teleport(self, rng):
        endless = self.close == "race" and rng.random() < 0.3
        kind = rng.choice(BOUNDED + (ENDLESS if endless else ()))
        tag = self.tag()
        car = self.target(rng)
        rec = {"tag": tag, "kind": kind, "car": car, "out": "pending"}
        if kind == "exit" and car is not None:
            self.crashable.add(car.handle.id)
        with self.lock:
            self.teleports.append(rec)
        try:
            value = yield (
                "teleport",
                make_body(kind, self.path(tag), rng),
                car.handle if car else None,
            )
        except Cut:
            rec["out"] = "cut"
            return
        except Hang:
            rec["out"] = "hang"
            return
        except FuzzBoom:
            rec["out"] = "raised"
            if kind != "raising":
                self.fail(f"teleport {kind}: raised FuzzBoom")
            return
        except BodyExitError:
            rec["out"] = "SystemExit"
            self.fail(f"K6 teleport {kind}: SystemExit raised in the driver")
            return
        except PoolCancelled:
            rec["out"] = "Cancelled"
            if not self.closing() and car is None:
                self.fail(f"teleport {kind}: Cancelled with no cancel asked (placed, no close)")
            return
        except PoolError as exc:
            rec["out"] = type(exc).__name__
            self.refusal(exc, f"teleport {kind}", car)
            body = self.body(tag)
            if type(exc) is PoolClosed and body["enters"] and car is None:
                self.fail(f"K6 teleport {kind}: PoolClosed but its body ran")
            return
        except Exception as exc:  # a body's own error that is not FuzzBoom
            rec["out"] = type(exc).__name__
            if kind == "unpick":
                return  # the value cannot come back: some error is fair
            self.fail(f"teleport {kind}: raised {type(exc).__name__}: {exc}")
            return
        rec["out"] = "value"
        body = self.body(tag)
        if kind in ("raising", "exit"):
            self.fail(f"teleport {kind}: returned a value {value!r}")
        elif kind == "instant" and value != tag:
            self.fail(f"teleport instant: value {value!r}, want {tag!r}")
        elif kind != "unpick" and (body["how"] != "leave" or body["enters"] != 1):
            self.fail(f"teleport {kind}: returned but body {body}")

    def op_revoke(self, rng):
        run = self.pick_run(rng)
        if run is None:
            return
        ok = yield ("revoke", run.handle)
        if ok is True:
            run.revoked_true = True
            run.asked.add("revoked")
        elif ok is not False:
            self.fail(f"revoke returned {ok!r}")

    def op_interrupt(self, rng):
        run = self.pick_run(rng)
        if run is None:
            return
        run.asked.add("interrupted")
        out = yield ("interrupt", run.handle)
        if out is not None:
            self.fail(f"interrupt returned {out!r}")

    def op_cancel(self, rng):
        run = self.pick_run(rng)
        if run is None:
            return
        run.asked.add("cancelled")
        out = yield ("cancel", run.handle)
        if out is not None:
            self.fail(f"cancel returned {out!r}")

    def op_stop(self, rng):
        grace = rng.choice([0, 0.05, 0.3, 1.0, None])
        r = rng.random()
        if r < 0.5:
            run = self.pick_run(rng)
            if run is None:
                return
            run.asked.add("stopped")
            was = yield ("status", run.handle)
            if was.state != "ended":
                # A run still going at the grace's end escalates onto its carrier: killed.
                self.ask_car(run.cid, "stopped")
                if run.car is not None:
                    run.car.stop_at = run.car.stop_at or time.monotonic()
            try:
                status = yield ("stop", run.handle, grace)
            except Cut:
                return
            if status.state != "ended":
                self.fail(f"stop(run {run.tag}) returned it {status.state}")
            self.see_run(run, status, "stop(run)")
            return
        if r < 0.65:
            run = self.pick_run(rng)
            if run is None or run.car is not None:
                return
            self.ask_car(run.cid, "stopped")
            try:
                status = yield ("stop", carrier_of(run.handle), grace)
            except Cut:
                return
            self.see_car(None, status, "stop(own carrier)")
            return
        car = self.pick_car(rng)
        if car is None:
            return
        car.stop_at = car.stop_at or time.monotonic()
        self.ask_car(car.handle.id, "stopped")
        try:
            status = yield ("stop", car.handle, grace)
        except Cut:
            return
        if status.state != "ended":
            self.fail(f"stop(held carrier) returned it {status.state}")
        self.see_car(car, status, "stop(held carrier)")

    def op_kill(self, rng):
        if rng.random() < 0.5:
            run = self.pick_run(rng)
            if run is None:
                return
            was = yield ("status", run.handle)
            car_was = yield ("status", carrier_of(run.handle))
            run.asked.add("killed")
            if was.state != "ended":
                self.ask_car(run.cid, "killed")
                if run.car is not None:
                    run.car.kill_at = run.car.kill_at or time.monotonic()
            try:
                yield ("kill", run.handle)
            except Cut:
                return
            st = yield ("status", run.handle)
            if st.state != "ended":
                self.fail(f"kill(run {run.tag}) returned, run still {st.state}")
            self.see_run(run, st, "status after kill(run)")
            if was.state == "ended" and car_was.state != "ended":
                car = yield ("status", carrier_of(run.handle))
                if car.state == "ended" and car.cause == "killed":
                    self.fail(f"K2 kill of ended run {run.tag} killed its live carrier")
            return
        car = self.pick_car(rng)
        if car is None:
            return
        car.kill_at = car.kill_at or time.monotonic()
        self.ask_car(car.handle.id, "killed")
        try:
            yield ("kill", car.handle)
        except Cut:
            return
        st = yield ("status", car.handle)
        if st.state != "ended":
            self.fail(f"kill(carrier) returned, carrier still {st.state}")
        self.see_car(car, st, "status after kill(carrier)")

    def op_wait(self, rng):
        timeout = rng.choice([0, 0.05, 0.3, 1.0])
        if rng.random() < 0.7:
            run = self.pick_run(rng)
            if run is None:
                return
            try:
                status = yield ("wait", run.handle, timeout)
            except Cut:
                return
            self.see_run(run, status, "wait(run)")
        else:
            car = self.pick_car(rng)
            if car is None:
                return
            try:
                status = yield ("wait", car.handle, timeout)
            except Cut:
                return
            self.see_car(car, status, "wait(carrier)")

    def op_status(self, rng):
        r = rng.random()
        if r < 0.6:
            run = self.pick_run(rng)
            if run is not None:
                self.see_run(run, (yield ("status", run.handle)), "status(run)")
        elif r < 0.8:
            run = self.pick_run(rng)
            if run is not None and run.car is None:
                self.see_car(
                    None, (yield ("status", carrier_of(run.handle))), "status(own carrier)"
                )
        else:
            car = self.pick_car(rng)
            if car is not None:
                self.see_car(car, (yield ("status", car.handle)), "status(carrier)")

    def op_carriers(self, rng):
        listed = yield ("carriers",)
        ids = [h.id for h in listed]
        if len(set(ids)) != len(ids):
            self.fail(f"carriers() lists one twice: {ids}")
        with self.lock:
            for car in self.cars:
                if car.ended_seen is not None and car.handle.id in ids:
                    self.fail(f"carriers() lists {car.handle.id}, seen ended {car.ended_seen}")

    OPS = (
        (op_launch, 8),
        (op_dispatch, 25),
        (op_teleport, 10),
        (op_revoke, 5),
        (op_interrupt, 6),
        (op_cancel, 6),
        (op_stop, 8),
        (op_kill, 5),
        (op_wait, 8),
        (op_status, 8),
        (op_carriers, 3),
    )

    def plan(self, rng):
        return rng.choices([f for f, _ in self.OPS], [w for _, w in self.OPS])[0]

    # --- calling the pool ----------------------------------------------------------

    def bound(self, verb: str, args: tuple) -> float:
        if verb == "launch":
            return READY + SLACK
        if verb == "dispatch":
            return READY + ACK + SLACK
        if verb == "teleport":
            return 30.0
        if verb == "stop":
            grace = self.grace if args[1] is None else args[1]
            return grace + 0.5 + self.grace + SLACK  # its own budget, plus a min stop
        if verb == "kill":
            return self.grace + 0.5 + SLACK
        if verb == "wait":
            return args[1] + SLACK
        return SLACK

    async def acall(self, verb: str, args: tuple, cut: float | None) -> object:
        pool = self.pool
        if verb == "status":
            return pool.status(*args)
        if verb == "carriers":
            return pool.carriers()
        name = {"wait": "await_exit"}.get(verb, "a" + verb)
        coro = _no_exit(getattr(pool, name)(*args))
        bound = self.bound(verb, args)
        t0 = time.monotonic()
        if cut is not None and cut < bound:
            try:
                return await asyncio.wait_for(coro, cut)
            except asyncio.TimeoutError:
                raise Cut from None
        try:
            return await asyncio.wait_for(coro, bound)
        except asyncio.TimeoutError:
            took = time.monotonic() - t0
            self.fail(
                f"HANG {verb}{_short(args)} did not return in {took:.1f}s (bound {bound:.1f})"
            )
            raise Hang from None

    def step(self, gen, rng, send):
        """Drive one op generator to its end; ``send(verb, args, cut)`` makes each call."""
        try:
            req = next(gen)
            while True:
                verb, args = req[0], req[1:]
                cut = None
                if (
                    verb in ("launch", "dispatch", "teleport", "stop", "wait", "kill")
                    and rng.random() < 0.12
                ):
                    cut = rng.choice([0, 0.01, 0.1, 0.5])
                self.log(f"{verb} {_short(args)}{f' cut={cut}' if cut is not None else ''}")
                try:
                    out = yield (verb, args, cut)
                except (PoolError, FuzzBoom, Cut, Hang, BodyExitError) as exc:
                    self.log(f"  {verb} -> {type(exc).__name__}: {str(exc)[:80]}")
                    req = gen.throw(exc)
                except Exception as exc:
                    self.log(f"  {verb} -> {type(exc).__name__}: {str(exc)[:80]}")
                    if verb == "dispatch" and isinstance(exc, TimeoutError):
                        self.fail(
                            f"N1 dispatch{_short(args)}: TimeoutError, no ack (a cut teleport's body still holds the actor?)"
                        )
                        return
                    if verb != "teleport":
                        self.fail(f"{verb}: undocumented {type(exc).__name__}: {exc}")
                        return
                    req = gen.throw(exc)
                else:
                    self.log(f"  {verb} -> {_short((out,))}")
                    req = gen.send(out)
        except StopIteration:
            pass
        except (Cut, Hang):
            pass  # an op that does not care: already logged
        except PoolError as exc:
            if type(exc) is PoolClosed and self.closing():
                return
            self.fail(f"{gen.__name__}: unexpected {type(exc).__name__}: {exc}")
        except BaseException as exc:
            self.fail(f"{gen.__name__}: undocumented {type(exc).__name__}: {exc}")

    async def drive_task(self, n: int) -> None:
        rng = random.Random(f"{self.id}:t{n}")  # noqa: S311
        for _ in range(self.n_ops):
            op = self.plan(rng)
            drv = self.step(op(self, rng), rng, None)
            try:
                req = next(drv)
                while True:
                    verb, args, cut = req
                    try:
                        out = await self.acall(verb, args, cut)
                    except BaseException as exc:
                        if isinstance(exc, asyncio.CancelledError):
                            raise
                        req = drv.throw(exc)
                    else:
                        req = drv.send(out)
            except StopIteration:
                pass
            await asyncio.sleep(rng.choice([0, 0, 0.01, 0.1]))

    def drive_thread(self, n: int, loop) -> None:
        rng = random.Random(f"{self.id}:h{n}")  # noqa: S311
        for _ in range(self.n_ops):
            op = self.plan(rng)
            drv = self.step(op(self, rng), rng, None)
            try:
                req = next(drv)
                while True:
                    verb, args, cut = req
                    fut = asyncio.run_coroutine_threadsafe(self.acall(verb, args, cut), loop)
                    try:
                        out = fut.result(120)
                    except BaseException as exc:
                        req = drv.throw(exc)
                    else:
                        req = drv.send(out)
            except StopIteration:
                pass
            except Exception as exc:
                self.fail(f"thread driver: {type(exc).__name__}: {exc}")
            time.sleep(rng.choice([0, 0, 0.01, 0.1]))

    # --- the round ---------------------------------------------------------------------

    async def reaper(self) -> None:
        """Nothing but a racing close ends an endless body: interrupt, then cancel, then stop old runs."""
        while True:
            await asyncio.sleep(0.25)
            now = time.monotonic()
            for run in list(self.runs):
                age = now - run.born
                if self.pool.status(run.handle).state == "ended":
                    continue
                with contextlib.suppress(PoolError):
                    if age > 2 and run.reap == 0:
                        run.reap = 1
                        run.asked.add("interrupted")
                        await self.pool.ainterrupt(run.handle)
                    elif age > 4 and run.reap == 1:
                        run.reap = 2
                        run.asked.add("cancelled")
                        await self.pool.acancel(run.handle)
                    elif age > 7 and run.reap == 2:
                        run.reap = 3
                        run.asked.add("stopped")
                        self.log(f"reaper stop {run.tag}")
                        await asyncio.wait_for(self.pool.astop(run.handle, 0.5), 10)

    async def run(self) -> None:
        loop = asyncio.get_running_loop()
        await self.pool.asetup(nu.lang.runtime.Context())
        reaper = asyncio.ensure_future(self.reaper())
        tasks = [asyncio.ensure_future(self.drive_task(n)) for n in range(self.tasks)]
        threads = [
            threading.Thread(
                target=self.drive_thread, args=(n, loop), name=f"fzdrv{n}", daemon=True
            )
            for n in range(self.threads)
        ]
        for t in threads:
            t.start()

        async def drivers_done(timeout: float) -> bool:
            deadline = time.monotonic() + timeout
            while time.monotonic() < deadline:
                if all(t.done() for t in tasks) and not any(t.is_alive() for t in threads):
                    return True
                await asyncio.sleep(0.05)
            return False

        if self.close == "race":
            await asyncio.sleep(self.race_after)
        else:
            if not await drivers_done(150):
                self.fail("HANG drivers not done before the close")
                return self.hang()
        if self.close == "drain":
            await self.drain()
        reaper.cancel()
        self.close_at = time.monotonic()
        self.log("close")
        try:
            await asyncio.wait_for(self.pool.acleanup(), self.grace + 30)
        except asyncio.TimeoutError:
            self.fail("HANG close did not return 30s past its grace")
            return self.hang()
        took = time.monotonic() - self.close_at
        self.log(f"closed in {took:.2f}s")
        if took > self.grace + SLACK:
            self.fail(f"close took {took:.2f}s with grace {self.grace}")
        if not await drivers_done(90):
            self.fail("HANG drivers not done 90s after the close")
            return self.hang()
        for t in tasks:
            if t.exception() is not None:
                self.fail(f"driver task died: {t.exception()!r}")
        await self.final()

    async def drain(self) -> None:
        """Before a ``drain`` close: end every run, then prove a fresh placed run still gets a slot."""
        for run in list(self.runs):
            if self.pool.status(run.handle).state != "ended":
                run.asked.update({"interrupted", "cancelled", "stopped"})
                with contextlib.suppress(PoolError):
                    await asyncio.wait_for(self.pool.astop(run.handle, 0.5), 15)
        for run in list(self.runs):
            st = self.pool.status(run.handle)
            if st.state != "ended":
                self.fail(f"drain: {run.tag} ({run.kind}) still {st.state} after stop(run)")
        tag = self.tag()
        try:
            await asyncio.wait_for(self.pool.ateleport(Ret(self.path(tag))), READY + 10)
        except asyncio.TimeoutError:
            used = self.pool._used
            self.fail(
                f"K4 drain: a placed teleport on an idle pool got no slot (used {used}/{self.limit})"
            )
        except CarrierGone as exc:
            if not (self.pool_ctx == "fails" and exc.cause == "init_failed"):
                self.fail(f"drain: a placed teleport on an idle pool raised {exc!r}")
        except Exception as exc:
            self.fail(
                f"drain: a placed teleport on an idle pool raised {type(exc).__name__}: {exc}"
            )

    def hang(self) -> None:
        print(f"HANG {self.describe()}", flush=True)
        for msg in self.bad:
            print(f"  BAD {msg}", flush=True)
        faulthandler.dump_traceback(file=sys.stdout, all_threads=True)
        self.dump()
        sys.stdout.flush()
        os._exit(3)

    def allowed_exits(self, run: Run) -> set[str]:
        asked = set(run.asked) | self.car_asked.get(run.cid, set())
        ok = {"ok", "failed", "revoked", "lost"} | (
            asked & {"interrupted", "cancelled", "stopped", "killed"}
        )
        if self.closing():
            ok.add("stopped")
        if "stopped" in asked:
            ok.add("cancelled")  # a stop cancels at 60% of its grace; the actor says cancelled
        return ok

    async def final(self) -> None:
        pool = self.pool
        ray = _ray()
        await asyncio.sleep(0.2)
        for run in self.runs:
            try:
                st = pool.status(run.handle)
            except PoolError as exc:
                self.fail(f"final status({run.tag}): {type(exc).__name__}: {exc}")
                continue
            body = self.body(run.tag)
            what = (
                f"final {run.tag} ({run.kind}, {'held' if run.car else 'placed'}, exit {st.exit})"
            )
            if st.state != "ended":
                self.fail(f"{what}: still {st.state} after the close")
                continue
            self.see_run(run, st, "final")
            if st.exit not in self.allowed_exits(run):
                asked = sorted(run.asked | self.car_asked.get(run.cid, set()))
                msg = f"{what}: exit not allowed; asked {asked}"
                if st.exit == "killed" and "killed" not in asked:
                    msg = "(K6?) " + msg
                self.fail(msg)
            if body["enters"] > 1:
                self.fail(f"{what}: its body ran {body['enters']} times")
            if st.exit == "revoked" and body["enters"]:
                self.fail(f"{what}: revoked but its body ran")
            if run.revoked_true and st.exit != "revoked":
                self.fail(f"{what}: revoke said True")
            if body["enters"] == 0 and st.exit in ("ok", "failed"):
                self.fail(f"{what}: its body never ran")
            if st.exit == "ok" and body["how"] != "leave" and run.kind != "unpick":
                self.fail(f"{what}: ok but body {body}")
            if st.exit == "failed" and body["how"] != "raise":
                self.fail(f"{what}: failed but body {body} error {st.error!r}")
            if st.exit == "failed" and run.kind == "raising" and not isinstance(st.error, FuzzBoom):
                self.fail(f"{what}: failed with error {st.error!r}")
            if st.exit == "lost" and self.pool_ctx != "fails" and run.cid not in self.crashable:
                self.fail(f"{what}: lost with nothing crashing")
            if (
                body["done_at"] is not None
                and st.ended_at is not None
                and st.exit not in ("ok", "failed")
            ):
                late = body["done_at"] - st.ended_at
                if late > 0.5:
                    self.fail(f"K1 {what}: its body ended {late:.2f}s after its record did")
        for rec in self.teleports:
            body = self.body(rec["tag"])
            if body["enters"] > 1:
                self.fail(f"final teleport {rec['tag']}: body ran {body['enters']} times")
            if rec["out"] == "pending":
                self.fail(f"final teleport {rec['tag']} ({rec['kind']}): never returned")
        for car in self.cars:
            try:
                st = pool.status(car.handle)
            except PoolError as exc:
                self.fail(f"final status(carrier): {type(exc).__name__}: {exc}")
                continue
            if st.state != "ended":
                self.fail(f"final carrier {car.handle.id}: still {st.state} after the close")
            self.see_car(car, st, "final carrier")
        if pool.carriers():
            self.fail(f"carriers() after the close: {[h.id for h in pool.carriers()]}")
        live = [r.id for r in pool._book.live()]
        if live:
            self.fail(f"live run records after the close: {live}")
        if pool._carriers.live():
            self.fail(
                f"live carrier records after the close: {[c.id for c in pool._carriers.live()]}"
            )
        if pool._used or pool._slot_waiters:
            self.fail(
                f"K4 slots after the close: used {pool._used}, waiters {len(pool._slot_waiters)}"
            )
        # Nothing outlives the bracket: no actor of this pool by name, no process that ran a body or a ctx.
        deadline = time.monotonic() + 8
        while True:
            names = [
                a["name"] if isinstance(a, dict) else a
                for a in ray.util.list_named_actors(all_namespaces=True)
            ]
            mine = [n for n in names if n.startswith(f"nu-{self.name}-")]
            pids = set()
            for f in self.dir.iterdir():
                pids |= {e[1] for e in read_events(f)}
            alive = sorted(p for p in pids if pid_alive(p))
            if (not mine and not alive) or time.monotonic() > deadline:
                break
            await asyncio.sleep(0.2)
        if mine:
            self.fail(f"K1 actors left after the close: {mine}")
        if alive:
            self.fail(f"K1 processes left after the close: {alive}")
        for path, up in self.launches:
            ev = [e[0] for e in read_events(Path(path))]
            if not ev:
                continue  # refused or cut before its actor began
            returned = any(c.path == path for c in self.cars)
            if (returned and ev.count("up") != 1) or (not up and "up" in ev):
                self.fail(f"final ctx {Path(path).name}: events {ev}")
            if ev.count("down") > 1 or ev.count("try") > 1:
                self.fail(f"final ctx {Path(path).name}: events {ev}")
        for verb, call in (
            ("dispatch", lambda: pool.adispatch(Ret(self.path("late")))),
            ("launch", pool.alaunch),
        ):
            try:
                await asyncio.wait_for(call(), 5)
            except PoolClosed:
                pass
            except Exception as exc:
                self.fail(f"{verb} after the close: {type(exc).__name__}: {exc}")
            else:
                self.fail(f"{verb} after the close was accepted")

    def dump(self) -> None:
        for line in self.oplog[-300:]:
            print("   ", line)


STRICT = False


class BodyExitError(Exception):
    """A ``SystemExit`` a verb raised in the driver, caught before it leaves the loop's task."""


async def _no_exit(coro):
    # A SystemExit out of a task stops the whole asyncio loop (known hole K6):
    # turn it into an ordinary error inside the task so the round goes on.
    try:
        return await coro
    except SystemExit as exc:
        raise BodyExitError(repr(exc)) from None


def _ray():
    import ray

    return ray


def _short(args: tuple) -> str:
    out = []
    for a in args:
        if isinstance(a, dict) and "carrier" in a:
            out.append(str(a.get("run") or a["carrier"]).rsplit(":", 2)[-1])
        elif hasattr(a, "state"):
            out.append(f"{a.state}/{getattr(a, 'exit', None) or getattr(a, 'cause', None)}")
        elif isinstance(a, (int, float, str, bool, type(None))):
            out.append(repr(a))
        else:
            out.append(type(a).__name__)
    return "(" + " ".join(out) + ")"


def main() -> int:
    global STRICT
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--rounds", type=int, default=20)
    ap.add_argument("--first", type=int, default=0)
    ap.add_argument("--only", type=int, default=None)
    ap.add_argument("--repeat", type=int, default=1)
    ap.add_argument("--close", choices=["race", "drain", "after"], default=None)
    ap.add_argument("--strict", action="store_true", help="fail on known holes too")
    ap.add_argument("-v", action="store_true")
    args = ap.parse_args()
    STRICT = args.strict
    logging.getLogger("nustd.pool.pools.cluster").setLevel(logging.ERROR)
    ray = _ray()
    root = Path(
        tempfile.mkdtemp(prefix=os.environ.get("RAYGUARD_PREFIX", "/tmp/nuray-fz-") + "reg-")
    )
    paths = [p for p in sys.path if p and Path(p).is_dir()]
    ray.init(
        address="local",
        include_dashboard=False,
        num_cpus=4,
        logging_level=logging.WARNING,
        log_to_driver=False,
        runtime_env={
            "env_vars": {"PYTHONPATH": os.pathsep.join(paths), "PYTHONDONTWRITEBYTECODE": "1"}
        },
    )
    indexes = (
        [args.only] * args.repeat
        if args.only is not None
        else range(args.first, args.first + args.rounds)
    )
    failed = 0
    known: dict[str, int] = {}
    t0 = time.monotonic()
    for index in indexes:
        rnd = Round(args.seed, index, root, args)
        r0 = time.monotonic()
        try:
            asyncio.run(rnd.run())
        except BaseException as exc:
            import traceback

            rnd.bad.append(f"the round died: {type(exc).__name__}: {exc}")
            traceback.print_exc(file=sys.stdout)
        for msg in rnd.known:
            known[msg[:2]] = known.get(msg[:2], 0) + 1
        took = time.monotonic() - r0
        if rnd.bad:
            failed += 1
            print(f"FAIL {rnd.describe()} ({took:.0f}s)", flush=True)
            for msg in dict.fromkeys(rnd.bad):
                print(f"  BAD {msg}", flush=True)
            for msg in dict.fromkeys(rnd.known):
                print(f"  KNOWN {msg}", flush=True)
            rnd.dump()
        else:
            print(
                f"ok   {rnd.describe()} ({took:.0f}s) known {sorted({m[:2] for m in rnd.known})}",
                flush=True,
            )
            if args.v:
                for msg in dict.fromkeys(rnd.known):
                    print(f"  KNOWN {msg}", flush=True)
                rnd.dump()
    print(
        f"seed {args.seed}: {len(indexes)} rounds, {failed} failed, {time.monotonic() - t0:.0f}s, known {known}",
        flush=True,
    )
    ray.shutdown()
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
