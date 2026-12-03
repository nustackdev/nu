"""nustd mp pool: processes on this machine as one fabric.

``mp`` is the fabric of the fleet: one ``pool(...)`` owns N carrier
processes, and the interactions address carriers and runs by handle. Every
handle is a child, never payload, so it can come from a Ref, a mem slot or
any query.

The toolkit, every verb on the facade (``mp.Pool``) and as a module op:

    launch / carriers             hold a carrier, list the live ones
    teleport / dispatch           start a run: request/reply, or a run handle
    revoke / interrupt / cancel   act on a run
    stop / kill                   end a run or a carrier, politely or now
    status / wait                 the record of a run or a carrier, alive or gone

A carrier runs one Nu at a time, and its ``ctx`` (here a ``Ticks`` frame) is
what every run on it shares, so state outlives a run. A run sent to a held
carrier while it is busy waits ``pending`` on it, in order. A run with no
carrier gets one of its own from the pool, and past ``limit`` such carriers
it waits ``pending`` in the pool queue. Concurrency inside one carrier is
nesting: give it a ``ctx`` that opens another pool (``tasks.pool``) and send
it short runs that dispatch into that one.

The one thing that IS payload is a Dispatch body, because a Flow does not
compose in an Interaction's slots. That means the body is not part of the
tree: no walker, rewrite, analysis or render reaches it. Apply whatever
passes a body needs to the body itself, before the Dispatch is built.

Run me: python examples/mp.py
"""

import nu
from nustd.pool import interrupted
from nustd.pool.pools import mp


POOL = mp.Pool()


class Ticks(nu.Shape):
    """What the runs count, in a frame every carrier comes up holding."""

    n = nu.IntRef.slot()


# Top-level so they survive the pickle into a spawned child.
RESET = Ticks.n.set(0)
TICK = Ticks.n.set(Ticks.n + 1)
# A run that ticks until it is interrupted.
TICKER = nu.WhileDo(nu.Not(interrupted()), nu.DelayedDo(0.05, TICK))


def demo() -> None:
    tree = mp.pool(
        name="cells",  # ps shows each carrier as nu:cells-{num}
        # Every carrier comes up holding its own Ticks frame, so every run
        # on one carrier sees the same one.
        ctx=nu.let(Ticks, None),
        limit=2,  # at most two carriers the pool places for runs of their own
        spares=1,  # one warm carrier kept on a shelf for launches
        grace=5.0,  # the whole budget for stopping a carrier, and for the close
        # Launch yields the carrier's handle; let holds it for the rest.
        body=nu.let(
            lambda c: nu.Sequential(
                nu.Print(nu.STDOUT, "carrier handle   :", c),
                POOL.teleport(RESET, c),
                # Dispatch yields the run handle once the carrier has the tree.
                nu.let(
                    lambda h, r: nu.Sequential(
                        nu.Print(nu.STDOUT, "run handle       :", h["run"]),
                        # The carrier is busy ticking: the read waits its turn.
                        nu.Print(nu.STDOUT, "queued read      :", POOL.status(r).state),
                        nu.Delay(0.3),
                        POOL.interrupt(h),
                        nu.Print(nu.STDOUT, "run exit         :", POOL.wait(h, 5).exit),
                        nu.Print(nu.STDOUT, "read exit        :", POOL.wait(r, 5).exit),
                    ),
                    h=POOL.dispatch(TICKER, c),
                    r=POOL.dispatch(Ticks.n, c),
                ),
                # The next run on the same carrier reads what the last one left.
                nu.Print(nu.STDOUT, "ticks kept       :", POOL.teleport(Ticks.n, c)),
                nu.Print(nu.STDOUT, "carrier status   :", POOL.status(c).state),
                # Stop: the ctx teardown runs, the carrier exits 0. SIGINT,
                # SIGTERM and SIGKILL would follow within grace if it did not.
                nu.Print(nu.STDOUT, "after stop       :", POOL.stop(c).cause),
                nu.Print(nu.STDOUT, "live carriers    :", nu.Collect(POOL.carriers())),
                # No carrier given: the pool places the run on one of its own.
                nu.Print(nu.STDOUT, "placed teleport  :", POOL.teleport(nu.Add(20, 22))),
            ),
            c=POOL.launch(),
        ),
    )
    nu.run(tree)


if __name__ == "__main__":
    demo()
