"""The cluster pool's verbs on an old run handle (tier A): they act on that run only.

A held carrier outlives its runs, so a handle of a run that ended (or was
revoked before it started) still names a live carrier, now busy with
another run. ``revoke``, ``interrupt``, ``cancel``, ``stop`` and ``kill``
of such a handle are no-ops, as on mp and threads: the carrier and the
run now on it go on, and the old run's status stays what it was.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest
from _support.pool_bodies import cooperative, ok_body
from _support.pool_cases.case_cluster import ensure_ray

import nu
from nustd.pool.pools import cluster


if TYPE_CHECKING:
    from collections.abc import Callable


pytestmark = [pytest.mark.ray, pytest.mark.timeout(120)]


@pytest.fixture(autouse=True)
def _ray() -> None:
    ok, why = ensure_ray()
    if not ok:
        pytest.skip(why)


facade = cluster.Pool()

VERBS: dict[str, Callable[[object], nu.Nu]] = {
    "revoke": facade.revoke,
    "interrupt": facade.interrupt,
    "cancel": facade.cancel,
    "stop": lambda run: facade.stop(run, 1.0),
    "kill": facade.kill,
}


def keeper() -> tuple[list, Callable]:
    """A list and a host action that appends what it is given to it."""
    seen: list = []

    @nu.host(base=nu.lang.ScalarAction, mutates=frozenset({0}))
    def keep(value: object) -> None:
        seen.append(value)

    return seen, keep


async def arun(body: nu.Nu) -> None:
    await nu.arun(cluster.pool(name="old", grace=2.0, body=body))  # type: ignore[arg-type]


def after(verb: str, old: object, w: object, now: object, keep: Callable) -> nu.Nu:
    """``verb`` on the old run, then what the pool says of the carrier, the run on it, and the old run."""
    return nu.Sequential(
        nu.Delay(0.3),
        VERBS[verb](old),
        nu.Delay(0.3),
        keep(facade.status(w)),
        keep(facade.status(now)),
        keep(facade.status(old)),
        keep(facade.wait(old, 1.0)),
    )


def check(seen: list, verb: str, old_exit: str) -> None:
    carrier, now, old, waited = seen[-4:]
    assert carrier.state == "running", f"{verb} of an old run ended its carrier: {carrier}"
    assert now.state == "running", f"{verb} of an old run ended the run now on its carrier: {now}"
    assert now.interrupted_at is None, f"{verb} of an old run interrupted the run now on it: {now}"
    assert (old.state, old.exit) == ("ended", old_exit), old
    assert (waited.state, waited.exit) == ("ended", old_exit), waited


@pytest.mark.parametrize("verb", list(VERBS))
async def test_a_verb_on_an_ended_run_leaves_its_carrier_and_the_run_now_on_it(verb):
    seen, keep = keeper()
    await arun(
        nu.let(
            lambda w: nu.let(
                lambda old: nu.Sequential(
                    keep(facade.wait(old, 20)),
                    nu.let(
                        lambda now: after(verb, old, w, now, keep),
                        now=facade.dispatch(cooperative(), w),
                    ),
                ),
                old=facade.dispatch(ok_body(), w),
            ),
            w=facade.launch(),
        )
    )
    assert seen[0].exit == "ok", seen[0]
    check(seen, verb, "ok")


@pytest.mark.parametrize("verb", list(VERBS))
async def test_a_verb_on_a_run_revoked_before_it_started_leaves_its_carrier_alone(verb):
    seen, keep = keeper()
    await arun(
        nu.let(
            lambda w: nu.let(
                lambda now: nu.let(
                    lambda old: nu.Sequential(
                        nu.Delay(0.3),
                        keep(facade.revoke(old)),
                        after(verb, old, w, now, keep),
                    ),
                    old=facade.dispatch(ok_body(), w),
                ),
                now=facade.dispatch(cooperative(), w),
            ),
            w=facade.launch(),
        )
    )
    assert seen[0] is True, seen
    check(seen, verb, "revoked")
