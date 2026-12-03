"""nustd pools: one protocol, four places to run a Nu body.

Every pool module (``mp``, ``cluster``, ``threads``, ``tasks`` in
``nustd.pool.pools``) implements ``nustd.pool`` and exports a ``Pool``
facade with the same verbs. The tour below is written once and run against
each of them unchanged:

    dispatch   hand the body over, get a run handle back
    status     read the run's status while it runs
    interrupt  ask it to end (a cooperative flag the body reads)
    wait       until it ended; the status says how (exit ``interrupted``)

A carrier runs one Nu at a time. Each pool then holds a carrier
(``launch``), keeps it busy with one run and sends it a second: the second
waits ``pending`` on that carrier until the first ends, and the carrier's
status shows both. Stopping the carrier ends it with cause ``stopped``;
a pool without ``stop`` (threads) keeps it until the pool closes.

Every pool has the same structure, pool -> carrier -> run, and differs only
in what it can do, declared as capabilities: mp and cluster have every verb
up to ``kill``; tasks run on this loop and stop at ``cancel`` / ``stop``;
threads only ``revoke`` and ``interrupt``. A verb a pool lacks fails with
``Unsupported`` when the term is built, before anything runs.

Pools nest through a carrier's ctx: an mp carrier that holds a task pool
gives the short runs sent to it a pool of their own, so the last part
dispatches into tasks inside an mp process and controls that run by sending
more short runs to the same carrier.

Run me:

    python examples/pools.py            # mp, tasks, threads
    python examples/pools.py --cluster  # plus a private local Ray (needs ray)
"""

import asyncio
import sys

import nu
from nustd import pool
from nustd.pool.pools import cluster, mp, tasks, threads


MP = mp.Pool()
TASKS = tasks.Pool()
THREADS = threads.Pool()
CLUSTER = cluster.Pool()


# The body every pool runs: tick until interrupted. Top-level, so it
# survives the pickle into an mp process or a Ray actor. A sync-compilable
# body, so threads take it too (they refuse async-only ones).
BODY = nu.WhileDo(nu.Not(pool.interrupted()), nu.Delay(0.02))
# A short run, queued behind BODY on a held carrier.
SHORT = nu.Delay(0.05)


def tour(name: str, p: object) -> nu.Nu:
    """The same four verbs against any pool."""
    return nu.let(
        lambda h: nu.Sequential(
            nu.Print(nu.STDOUT, f"{name:8} dispatched :", h["run"], "on", h["carrier"]),
            nu.Delay(0.2),
            nu.Print(nu.STDOUT, f"{name:8} state      :", p.status(h).state),
            p.interrupt(h),
            nu.Print(nu.STDOUT, f"{name:8} exit       :", p.wait(h, 10).exit),
        ),
        h=p.dispatch(BODY),
    )


def held(name: str, p: object) -> nu.Nu:
    """Hold a carrier, keep it busy with one run, and queue a second behind it."""
    return nu.let(
        lambda c: nu.let(
            lambda first: nu.let(
                lambda second: nu.Sequential(
                    nu.Delay(0.2),
                    nu.Print(
                        nu.STDOUT,
                        f"{name:8} held       :",
                        c["carrier"],
                        "first",
                        p.status(first).state,
                        "second",
                        p.status(second).state,
                        "queued on it",
                        nu.Len(nu.Object(p.status(c)).queued),
                    ),
                    p.interrupt(first),
                    nu.Print(
                        nu.STDOUT,
                        f"{name:8} queued run :",
                        p.wait(second, 10).exit,
                        "after the first ended",
                        p.wait(first, 10).exit,
                    ),
                    # A pool without ``stop`` (threads) keeps its carrier until the pool closes.
                    nu.Print(nu.STDOUT, f"{name:8} carrier    :", p.stop(c).cause)
                    if "stop" in p.capabilities
                    else nu.Print(nu.STDOUT, f"{name:8} carrier    : held until the pool closes"),
                ),
                second=p.dispatch(SHORT, c),
            ),
            first=p.dispatch(BODY, c),
        ),
        c=p.launch(),
    )


def nested() -> nu.Nu:
    """An mp carrier holding a task pool: short runs dispatch into it and control that run.

    The inner run's handle is a value here; each short run ships it as an arg.
    """
    return nu.let(
        lambda c: nu.let(
            lambda h: nu.Sequential(
                nu.Print(nu.STDOUT, "nested   dispatched :", h["run"], "in pid", h["owner_pid"]),
                nu.Delay(0.2),
                nu.Print(
                    nu.STDOUT,
                    "nested   state      :",
                    nu.Object(MP.teleport(lambda r: TASKS.status(r), c, r=h)).state,
                ),
                MP.teleport(lambda r: TASKS.interrupt(r), c, r=h),
                nu.Print(
                    nu.STDOUT,
                    "nested   exit       :",
                    nu.Object(MP.teleport(lambda r: TASKS.wait(r, 10), c, r=h)).exit,
                ),
                MP.stop(c),
            ),
            # A short run on the carrier: it dispatches into the carrier's task pool.
            h=nu.Dict(MP.teleport(TASKS.dispatch(BODY), c)),
        ),
        c=MP.launch(ctx=tasks.pool(name="inner")),
    )


def show_capabilities() -> None:
    for name, p in [("mp", MP), ("cluster", CLUSTER), ("threads", THREADS), ("tasks", TASKS)]:
        print(f"{name:8} caps       : {sorted(p.capabilities)}")
    try:
        THREADS.kill({"kind": "threads", "run": "x"})
    except pool.Unsupported as e:
        print(f"threads  kill       : Unsupported, {e}")
    print()


def demo(with_cluster: bool) -> None:
    show_capabilities()
    steps = [
        *(
            step
            for name, p in [("mp", MP), ("tasks", TASKS), ("threads", THREADS)]
            for step in (tour(name, p), held(name, p))
        ),
        nested(),
    ]
    if with_cluster:
        steps.append(
            nu.Provide(
                cluster.RayCluster,
                kwargs={"address": "local", "include_dashboard": False},
                body=cluster.pool(
                    name="tour",
                    body=nu.Sequential(tour("cluster", CLUSTER), held("cluster", CLUSTER)),
                ),
            )
        )
    # Brackets nest: each pool is open for the whole tree inside it.
    tree = mp.pool(
        name="tour",
        body=tasks.pool(
            name="tour",
            body=threads.pool(name="tour", body=nu.Sequential(*steps)),
        ),
    )
    # tasks and cluster are async only, so the tree runs under the async runner.
    asyncio.run(nu.arun(tree))


if __name__ == "__main__":
    demo("--cluster" in sys.argv)
