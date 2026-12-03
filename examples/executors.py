"""nustd executors: one protocol, four places to run a body.

Every executor module (``nustd.mp``, ``nustd.cluster``, ``nustd.tasks``,
``nustd.threads``) implements ``nustd.executor`` and exports an ``Executor``
facade with the same verbs. The tour below is written once and run against
each of them unchanged:

    dispatch   hand the body over, get a task handle back
    status     read the task's Status while it runs
    interrupt  ask it to end (a cooperative flag the body reads)
    wait       until it ended; the Status says how (exit ``interrupted``)

Where they differ is what they can do, declared as capabilities: mp and
cluster have workers (a process, an actor) and every verb up to ``kill``;
tasks run on this loop and stop at ``cancel`` / ``stop``; threads only
``revoke`` and ``interrupt``. A verb an executor lacks fails with
``Unsupported`` when the term is built, before anything runs.

Executors nest: an mp worker that comes up holding a task group gives every
body sent to it that group, so the last part teleports a body to an mp
worker which dispatches to tasks inside that process.

Run me:

    python examples/executors.py            # mp, tasks, threads
    python examples/executors.py --cluster  # plus a private local Ray (needs ray)
"""

import asyncio
import sys

import nu
import nustd
from nustd import cluster, mp, tasks, threads
from nustd.cluster.fabric import ActorPool
from nustd.mp.resources import WorkerPool
from nustd.tasks.fabric import TaskGroup
from nustd.threads.fabric import ThreadPool


MP = mp.Executor()
TASKS = tasks.Executor()
THREADS = threads.Executor()
CLUSTER = cluster.Executor()


# The body every executor runs: tick until interrupted. Top-level, so it
# survives the pickle into an mp worker or a Ray actor. A sync-compilable
# body, so threads take it too (they refuse async-only ones).
BODY = nu.WhileDo(nu.Not(nustd.executor.interrupted()), nu.Delay(0.02))


def tour(name: str, ex: object) -> nu.Nu:
    """The same four verbs against any executor."""
    return nu.let(
        lambda h: nu.Sequential(
            nu.Print(nu.STDOUT, f"{name:8} dispatched :", h["id"]),
            nu.Delay(0.2),
            nu.Print(nu.STDOUT, f"{name:8} state      :", ex.status(h).state),
            ex.interrupt(h),
            nu.Print(nu.STDOUT, f"{name:8} exit       :", ex.wait(h, 10).exit),
        ),
        h=ex.dispatch(BODY),
    )


def nested() -> nu.Nu:
    """A body teleported to an mp worker, dispatching to the task group in that worker."""
    # Runs in the worker process; its prints share this terminal.
    inside = nu.let(
        lambda h: nu.Sequential(
            nu.Print(nu.STDOUT, "nested   dispatched :", h["id"], "in pid", h["owner_pid"]),
            nu.Delay(0.2),
            TASKS.interrupt(h),
            nu.Print(nu.STDOUT, "nested   exit       :", TASKS.wait(h, 10).exit),
        ),
        h=TASKS.dispatch(BODY),
    )
    return nu.let(
        lambda w: nu.Sequential(
            MP.teleport(inside, w),
            MP.stop(w),
        ),
        w=MP.launch(init=tasks.group(name="inner")),
    )


def show_capabilities() -> None:
    for name, fabric in [
        ("mp", WorkerPool),
        ("cluster", ActorPool),
        ("tasks", TaskGroup),
        ("threads", ThreadPool),
    ]:
        print(f"{name:8} caps       : {sorted(fabric.capabilities)}")
    try:
        THREADS.kill({"kind": "threads"})
    except nustd.executor.Unsupported as e:
        print(f"threads  kill       : Unsupported, {e}")
    print()


def demo(with_cluster: bool) -> None:
    show_capabilities()
    steps = [tour("mp", MP), tour("tasks", TASKS), tour("threads", THREADS), nested()]
    if with_cluster:
        steps.append(
            nu.Provide(
                cluster.RayCluster,
                kwargs={"address": "local", "include_dashboard": False},
                body=cluster.pool(name="tour", body=tour("cluster", CLUSTER)),
            )
        )
    # Brackets nest: each executor is open for the whole tree inside it.
    tree = mp.pool(
        name="tour",
        body=tasks.group(
            name="tour",
            body=threads.pool(name="tour", body=nu.Sequential(*steps)),
        ),
    )
    # tasks and cluster are async only, so the tree runs under the async runner.
    asyncio.run(nu.arun(tree))


if __name__ == "__main__":
    demo("--cluster" in sys.argv)
