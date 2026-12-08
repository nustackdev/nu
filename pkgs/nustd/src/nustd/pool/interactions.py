"""The pool interactions: one atom per verb, shared by every pool.

Slot 0 is always the pool's ref, passed explicitly (``MyPoolRef()``,
``MyPoolRef("gpu")``), never defaulted: the Context picks the binding
it reads (exact tags, then fewer, then untagged), so nothing here defaults
or selects a pool. A pool module's facade and ops hold their ref and build
these atoms; no pool subclasses them. Slot 0 also satisfies the
``ref_slots`` law for the VOID mutators. Every caller value is a child, so a
handle, a grace or a timeout can come from a Ref or any query.

==================  ============================  ============  =======  ==============
atom                slots                         sort          mutates  takes / gate
==================  ============================  ============  =======  ==============
Launch              (pool, ctx)                   ScalarAction  {0}      -
Carriers            (pool,)                       StreamQuery   -        -
Teleport            (body, pool, carrier, *args)  Policy        -        -
Dispatch            (pool, carrier, body, *args)  ScalarAction  {0}      -
Revoke              (pool, run)                   ScalarAction  {0}      run, cap revoke
Interrupt           (pool, run)                   Command       {0}      run, cap interrupt
Cancel              (pool, run)                   Command       {0}      run, cap cancel
Stop                (pool, target, grace)         ScalarAction  {0}      either, cap stop
Kill                (pool, target)                Command       {0}      either, cap kill
Status              (pool, target)                ScalarQuery   -        either
Wait                (pool, target, timeout)       ScalarQuery   -        either
IsInterrupted       ()                            ScalarQuery   -        in a run
UntilInterrupted    ()                            Control       -        in a run
==================  ============================  ============  =======  ==============

A missing verb fails loudly, never by degrading: at build when slot 0 is a
pool ref (its fabric is known: ``Unsupported`` from the constructor), at
run in the thunk before any effect when the pool is computed. A run verb
given a carrier handle, or ``carrier=`` given a run handle, is refused when
the verb runs, before any effect, whether the handle was written in code
or computed. A handle value is typed once where it enters, by ``as_handle``,
so a handle read back as plain data (a stored record, JSON) works too.

``Status`` and ``Kill`` work by handle from a process that never opened the
pool: when the ref in slot 0 yields NULL (nothing bound), the ref's fabric
class answers through its classmethods ``probe`` and ``reap`` (``kill``
needs cap ``reap``). A handle of another kind raises ``UnknownHandle``. A
bound pool that did not issue the handle hands it to the same classmethods.

``Dispatch`` keeps its body as a ``Literal`` (a resident body is usually a
Flow, which does not compose in an Interaction's slots), so no pass over the
enclosing tree reaches it; ``Teleport`` keeps its body in slot 0 (Span
transparency). Both ship lambda args with ``Binding.of_named``.
"""

from __future__ import annotations

import asyncio
import threading
from typing import TYPE_CHECKING

from nu.engine.structure import Declared
from nu.lang import (
    Arg,
    Attr,
    Bracket,
    Cardinality,
    Command,
    Control,
    FloatArg,
    Literal,
    NoneArg,
    Nu,
    Policy,
    ScalarAction,
    ScalarQuery,
    StreamQuery,
)
from nu.lang._stream import aiter_any, sync_iter
from nu.lang.binding import Binding
from nu.lang.null import is_null
from nu.lang.sentinels import UNSET, Unset
from nustd._shipped import shipped

from .fabric import (
    CarrierHandle,
    Handle,
    PoolFabric,
    RunHandle,
    UnknownHandle,
    Unsupported,
    as_handle,
    has,
    require,
    signal_of,
)
from .refs import PoolRef


if TYPE_CHECKING:
    from collections.abc import Callable

    from nu.lang.runtime import Runtime


__all__ = [
    "Cancel",
    "Carriers",
    "Dispatch",
    "Interrupt",
    "IsInterrupted",
    "Kill",
    "Launch",
    "Revoke",
    "Status",
    "Stop",
    "Teleport",
    "UntilInterrupted",
    "Wait",
]


# --- helpers -----------------------------------------------------------------

HandleArg = Arg[dict]
"""A run or carrier handle: a ``Handle``, plain data read back, or a term yielding either."""


def fabric_of(pool: object) -> type[PoolFabric] | None:
    """The fabric class slot 0 names at build: its ref's, when it is a pool ref."""
    return type(pool).fabric if isinstance(pool, PoolRef) else None


def _gate(pool: object, verb: str) -> None:
    """Build-time gate on structure: slot 0 is given, and the verb's cap when its fabric is known.

    Handle values are never looked at here: a literal handle and a computed
    one are both checked by ``_shape`` in the thunk, when the verb runs.
    """
    if pool is None:
        msg = f"{verb}: slot 0 names no pool; pass the pool's ref, e.g. <module>.Pool().{verb}(...)"
        raise TypeError(msg)
    fabric = fabric_of(pool)
    if fabric is not None:
        require(fabric, verb)


def _shape(kind: str, verb: str, *, run: object = None, carrier: object = None) -> None:
    """Run-time check: a run verb refuses a carrier handle; ``carrier=`` refuses a run handle."""
    if isinstance(run, CarrierHandle):
        raise Unsupported(kind, verb, f"{verb} takes a run handle, not a carrier handle")
    if isinstance(carrier, RunHandle):
        raise Unsupported(kind, verb, "carrier= takes a carrier handle, not a run handle")


def quoted(ctx: object) -> object:
    """A ctx child: a bracket is code the carrier opens, so it is quoted; anything else is a value slot.

    The one structural branch on a ctx: a bracket in a value slot would be
    run here, so it is held as data. A term yielding a bracket (a Ref, a
    ``Literal(factory=...)``) stays a child and is read when its slot is.
    """
    return Literal(ctx) if isinstance(ctx, Bracket) else ctx


def _unbound(verb: str) -> RuntimeError:
    return RuntimeError(f"{verb}: no pool is bound on the Context; wrap the tree in its preset")


def _bound(value: object, verb: str, *, sync: bool = False) -> PoolFabric:
    """Slot 0's value as the pool that answers ``verb``, gated before any effect."""
    if value is None or is_null(value):
        raise _unbound(verb)
    if not isinstance(value, PoolFabric):
        msg = f"{verb}: the pool slot yielded {type(value).__name__}, not a pool"
        raise TypeError(msg)
    require(value, verb)
    if sync and not has(value, "sync"):
        raise Unsupported(value.kind, "sync", f"{verb} under the sync runner")
    return value


def _handle(value: object) -> Handle | None:
    """A handle child's value, typed where it enters (``as_handle``); None and NULL stay None."""
    return None if value is None or is_null(value) else as_handle(value)


def _by_handle(
    fabric: type[PoolFabric] | None, verb: str, handle: Handle | None
) -> type[PoolFabric]:
    """Nothing bound: the fabric class slot 0 names answers ``verb`` for a handle of its kind."""
    if fabric is None or handle is None:
        raise _unbound(verb)
    if handle.kind != fabric.kind:
        msg = f"{verb}: a {handle.kind!r} handle given to the {fabric.kind!r} pool"
        raise UnknownHandle(msg)
    require(fabric, "reap" if verb == "kill" else verb)
    return fabric


# --- carriers -------------------------------------------------------------------


class Launch(ScalarAction):
    """Provisions one carrier, holds it, and yields its carrier handle.

    Args:
        pool: the pool's ref (or a node yielding the pool).
        ctx: the bracket this carrier keeps open for its whole life,
            overriding the pool's. A bracket written here is quoted (the
            carrier opens it, this tree does not run it); any other term is
            a value yielding the bracket, read when the launch runs, so a
            Ref works too. Omit it, or let the term yield None, for the
            pool's.

    Yields:
        A ``CarrierHandle``.
    """

    _mutates = Declared(value=frozenset({0}), name="mutates")

    def __init__(self, pool: Nu, ctx: Bracket | Nu | Unset = UNSET) -> None:
        _gate(pool, "launch")
        super().__init__(pool, quoted(None if ctx is UNSET else ctx))

    def _compile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        def thunk(rt: Runtime) -> object:
            return _bound(children[0](rt), "launch", sync=True).launch(children[1](rt))

        return thunk

    def _acompile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        async def athunk(rt: Runtime) -> object:
            return await _bound(await children[0](rt), "launch").alaunch(await children[1](rt))

        return athunk


class Carriers(StreamQuery):
    """The pool's live held carriers, as handles.

    Args:
        pool: the pool's ref.

    Yields:
        ``CarrierHandle`` s; a snapshot taken before the stream starts.
    """

    def __init__(self, pool: Nu) -> None:
        _gate(pool, "carriers")
        super().__init__(pool)

    def _compile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        def thunk(rt: Runtime) -> object:
            return sync_iter(_bound(children[0](rt), "carriers").carriers())

        return thunk

    def _acompile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        async def athunk(rt: Runtime) -> object:
            return aiter_any(_bound(await children[0](rt), "carriers").carriers())

        return athunk


# --- runs -------------------------------------------------------------------------


class Teleport(Policy):
    """Starts a run of the body and yields what it produced there.

    Request/reply, for work that finishes. A policy over where, not what.

    Args:
        pool: the pool's ref.
        body: the Nu to run, or a lambda over ``args``.
        carrier: the node yielding a held carrier's handle, or None for a
            carrier the pool picks. A busy held carrier runs it after the
            runs queued before it.
        **args: values for the body lambda, by parameter name, evaluated
            here and shipped with the body.

    Notes:
        - The body is ``children[0]`` (Span transparency); the constructor
          still takes ``pool`` first.
        - The body sees the provide site's Context plus its carrier's ctx
          plus the shipped args, never the caller's.
        - Cancelling the Teleport cancels the run where it runs. A run ended
          by someone else's ``Cancel`` raises ``Cancelled``; a carrier gone
          raises ``CarrierGone`` with its cause.

    Yields:
        The body's value.

    Raises:
        Unsupported: when it runs, before the body ships, if ``carrier``
            yields a run handle.
    """

    def __init__(
        self, pool: Nu, body: object, carrier: HandleArg | NoneArg = None, /, **args: object
    ) -> None:
        _gate(pool, "teleport")
        tree, self._ship, terms = Binding.of_named("Teleport", body, args)
        super().__init__(tree, pool, carrier, *terms)

    def _compile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        body_term, binding = self._children[0], self._ship
        args = children[3:]

        def thunk(rt: Runtime) -> object:
            pool = _bound(children[1](rt), "teleport", sync=True)
            carrier = _handle(children[2](rt))
            _shape(pool.kind, "teleport", carrier=carrier)
            values = [arg(rt) for arg in args]
            result = pool.teleport(shipped(binding, values, body_term), carrier)
            if rt.program.attrs[Attr.CHILD_CARDINALITY][nid] is Cardinality.STREAM:
                return sync_iter(result)
            return result

        return thunk

    def _acompile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        body_term, binding = self._children[0], self._ship
        args = children[3:]

        async def athunk(rt: Runtime) -> object:
            pool = _bound(await children[1](rt), "teleport")
            carrier = _handle(await children[2](rt))
            _shape(pool.kind, "teleport", carrier=carrier)
            values = [await arg(rt) for arg in args]
            result = await pool.ateleport(shipped(binding, values, body_term), carrier)
            if rt.program.attrs[Attr.CHILD_CARDINALITY][nid] is Cardinality.STREAM:
                return aiter_any(result)
            return result

        return athunk


class Dispatch(ScalarAction):
    """Starts a run of the body, fire and supervise, and yields its run handle.

    Yields once the pool accepted the run: after its carrier's ack where the
    carrier is elsewhere (mp, cluster), at once in this process. The run may
    still be pending, in the pool queue or on a busy held carrier. The
    body's value is dropped; values come back through ``Teleport`` or state.

    Args:
        pool: the pool's ref.
        body: the tree to run, or a lambda over ``args``. Kept as
            ``Literal(body)``, never evaluated in the caller.
        carrier: a held carrier's handle to run it on, or None for a
            carrier the pool picks (it waits in the pool queue while the
            pool is at its ``limit``).
        **args: values for the body lambda, by parameter name.

    Notes:
        - The body is data, not part of the tree: no walker, rewrite or
          analysis reaches it. Apply any pass it needs to the body before
          building the Dispatch.
        - An error the body raises never raises here. It is kept on the
          run's status and logged.

    Yields:
        A ``RunHandle``.

    Raises:
        TypeError: at build, when ``body`` is not a Nu.
        Unsupported: when it runs, before the body ships, if ``carrier``
            yields a run handle.
    """

    _mutates = Declared(value=frozenset({0}), name="mutates")

    def __init__(
        self, pool: Nu, body: object, carrier: HandleArg | NoneArg = None, /, **args: object
    ) -> None:
        _gate(pool, "dispatch")
        tree, self._ship, terms = Binding.of_named("Dispatch", body, args)
        if not isinstance(tree, Nu):
            msg = f"Dispatch needs a Nu body, got {type(tree).__name__}"
            raise TypeError(msg)
        super().__init__(pool, carrier, Literal(tree), *terms)

    def _compile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        binding = self._ship
        args = children[3:]

        def thunk(rt: Runtime) -> object:
            pool = _bound(children[0](rt), "dispatch", sync=True)
            carrier = _handle(children[1](rt))
            _shape(pool.kind, "dispatch", carrier=carrier)
            body_term = children[2](rt)
            values = [arg(rt) for arg in args]
            return pool.dispatch(shipped(binding, values, body_term), carrier)

        return thunk

    def _acompile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        binding = self._ship
        args = children[3:]

        async def athunk(rt: Runtime) -> object:
            pool = _bound(await children[0](rt), "dispatch")
            carrier = _handle(await children[1](rt))
            _shape(pool.kind, "dispatch", carrier=carrier)
            body_term = await children[2](rt)
            values = [await arg(rt) for arg in args]
            return await pool.adispatch(shipped(binding, values, body_term), carrier)

        return athunk


class Revoke(ScalarAction):
    """Drops a pending run so it never starts; whether it did.

    Pending (in the pool queue or on a held carrier): dropped, exit
    ``revoked``, True. Started or ended: no effect, False.

    Args:
        pool: the pool's ref.
        run: the node yielding the run handle.

    Yields:
        A bool.

    Raises:
        Unsupported: when it runs, before any effect, if ``run`` yields a
            carrier handle.
    """

    _mutates = Declared(value=frozenset({0}), name="mutates")

    def __init__(self, pool: Nu, run: HandleArg) -> None:
        _gate(pool, "revoke")
        super().__init__(pool, run)

    def _compile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        def thunk(rt: Runtime) -> object:
            run = _handle(children[1](rt))
            pool = _bound(children[0](rt), "revoke", sync=True)
            _shape(pool.kind, "revoke", run=run)
            return pool.revoke(run)

        return thunk

    def _acompile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        async def athunk(rt: Runtime) -> object:
            run = _handle(await children[1](rt))
            pool = _bound(await children[0](rt), "revoke")
            _shape(pool.kind, "revoke", run=run)
            return await pool.arevoke(run)

        return athunk


class _RunCommand(Command):
    """A VOID verb on a run, ``(pool, run)``: ``Interrupt``, ``Cancel``. ``_verb`` names the fabric method."""

    _mutates = Declared(value=frozenset({0}), name="mutates")
    _verb = ""

    def __init__(self, pool: Nu, run: HandleArg) -> None:
        _gate(pool, self._verb)
        super().__init__(pool, run)

    def _compile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        verb = self._verb

        def thunk(rt: Runtime) -> None:
            run = _handle(children[1](rt))
            pool = _bound(children[0](rt), verb, sync=True)
            _shape(pool.kind, verb, run=run)
            getattr(pool, verb)(run)

        return thunk

    def _acompile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        verb = self._verb

        async def athunk(rt: Runtime) -> None:
            run = _handle(await children[1](rt))
            pool = _bound(await children[0](rt), verb)
            _shape(pool.kind, verb, run=run)
            await getattr(pool, f"a{verb}")(run)

        return athunk


class Interrupt(_RunCommand):
    """Asks a run to end, cooperatively.

    Sets the run's ``RunSignal`` and records ``interrupted_at``. Returns at
    once; the body decides, reading ``interrupted()`` or waiting in
    ``until_interrupted()``. A run that ends after it exits ``interrupted``.

    Args:
        pool: the pool's ref.
        run: the node yielding a run handle.

    Raises:
        Unsupported: when it runs, before any effect, if ``run`` yields a
            carrier handle.
    """

    _verb = "interrupt"


class Cancel(_RunCommand):
    """Raises into a run's body: a cancel at its next await (or a signal where the pool has one).

    The run exits ``cancelled``; one that has not started ends ``revoked``.

    Args:
        pool: the pool's ref.
        run: the node yielding a run handle.

    Raises:
        Unsupported: when it runs, before any effect, if ``run`` yields a
            carrier handle.
    """

    _verb = "cancel"


class Stop(ScalarAction):
    """Ends a run or a carrier gracefully within ``grace`` and yields the status after.

    A run: interrupt, then cancel at 60% of ``grace`` where the pool can,
    wait the rest; one that has not started ends ``revoked``. A carrier: the
    pool's ladder; its run ends ``stopped``, runs queued on it ``revoked``,
    its ctx is torn down.

    Args:
        pool: the pool's ref.
        target: the node yielding a run or carrier handle.
        grace: the budget in seconds; None means the pool's.

    Yields:
        A ``RunStatus`` or a ``CarrierStatus``.
    """

    _mutates = Declared(value=frozenset({0}), name="mutates")

    def __init__(self, pool: Nu, target: HandleArg, grace: FloatArg | NoneArg = None) -> None:
        _gate(pool, "stop")
        super().__init__(pool, target, grace)

    def _compile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        def thunk(rt: Runtime) -> object:
            target = _handle(children[1](rt))
            return _bound(children[0](rt), "stop", sync=True).stop(target, children[2](rt))

        return thunk

    def _acompile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        async def athunk(rt: Runtime) -> object:
            target = _handle(await children[1](rt))
            pool = _bound(await children[0](rt), "stop")
            return await pool.astop(target, await children[2](rt))

        return athunk


class Kill(Command):
    """Ends a carrier by force, now; given a run, its carrier.

    No teardown runs. The run on it ends ``killed``, runs queued on it end
    ``revoked``; a run that has not started ends ``revoked`` and its carrier
    is left alone. Idempotent. With nothing bound, a handle of slot 0's kind
    is ended from this process by the fabric class's ``reap`` (cap
    ``reap``).

    Args:
        pool: the pool's ref.
        target: the node yielding a run or carrier handle.
    """

    _mutates = Declared(value=frozenset({0}), name="mutates")

    def __init__(self, pool: Nu, target: HandleArg) -> None:
        _gate(pool, "kill")
        super().__init__(pool, target)

    def _compile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        fabric = fabric_of(self._children[0])

        def thunk(rt: Runtime) -> None:
            target = _handle(children[1](rt))
            value = children[0](rt)
            if is_null(value):
                _by_handle(fabric, "kill", target).reap(target)  # type: ignore[arg-type]
                return
            _bound(value, "kill", sync=True).kill(target)  # type: ignore[arg-type]

        return thunk

    def _acompile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        fabric = fabric_of(self._children[0])

        async def athunk(rt: Runtime) -> None:
            target = _handle(await children[1](rt))
            value = await children[0](rt)
            if is_null(value):
                await asyncio.to_thread(_by_handle(fabric, "kill", target).reap, target)  # type: ignore[arg-type]
                return
            await _bound(value, "kill").akill(target)  # type: ignore[arg-type]

        return athunk


# --- inspect ---------------------------------------------------------------------


class Status(ScalarQuery):
    """Everything the pool knows about a run or a carrier, alive or ended.

    A read of the pool's books: never blocks, never contacts a carrier. With
    nothing bound, a handle of slot 0's kind is answered by the fabric
    class's ``probe``, from any process.

    Args:
        pool: the pool's ref.
        target: the node yielding a run or carrier handle.

    Yields:
        A ``RunStatus`` or a ``CarrierStatus``.
    """

    def __init__(self, pool: Nu, target: HandleArg) -> None:
        _gate(pool, "status")
        super().__init__(pool, target)

    def _compile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        fabric = fabric_of(self._children[0])

        def thunk(rt: Runtime) -> object:
            target = _handle(children[1](rt))
            value = children[0](rt)
            if is_null(value):
                return _by_handle(fabric, "status", target).probe(target)  # type: ignore[arg-type]
            return _bound(value, "status").status(target)  # type: ignore[arg-type]

        return thunk

    def _acompile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        fabric = fabric_of(self._children[0])

        async def athunk(rt: Runtime) -> object:
            target = _handle(await children[1](rt))
            value = await children[0](rt)
            if is_null(value):
                return await asyncio.to_thread(_by_handle(fabric, "status", target).probe, target)  # type: ignore[arg-type]
            return _bound(value, "status").status(target)  # type: ignore[arg-type]

        return athunk


class Wait(ScalarQuery):
    """Waits until a run or a carrier has ended, at most ``timeout``, and yields its status.

    Never raises on a timeout: the status comes back as it stands.

    Args:
        pool: the pool's ref.
        target: the node yielding a run or carrier handle.
        timeout: the longest wait in seconds; None waits as long as it takes.

    Yields:
        A ``RunStatus`` or a ``CarrierStatus``.
    """

    def __init__(self, pool: Nu, target: HandleArg, timeout: FloatArg | NoneArg = None) -> None:
        _gate(pool, "wait")
        super().__init__(pool, target, timeout)

    def _compile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        def thunk(rt: Runtime) -> object:
            target = _handle(children[1](rt))
            return _bound(children[0](rt), "wait", sync=True).wait(target, children[2](rt))  # type: ignore[arg-type]

        return thunk

    def _acompile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        async def athunk(rt: Runtime) -> object:
            target = _handle(await children[1](rt))
            pool = _bound(await children[0](rt), "wait")
            return await pool.await_exit(target, await children[2](rt))  # type: ignore[arg-type]

        return athunk


# --- in a run ---------------------------------------------------------------------


class IsInterrupted(ScalarQuery):
    """Whether the running run was asked to end (``interrupt``). False outside any run.

    Reads the nearest ``RunSignal`` bound on the Context, so inside a nested
    pool it reads that run's own flag.

    Yields:
        A bool.
    """

    def __init__(self) -> None:
        super().__init__()

    def _compile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        def thunk(rt: Runtime) -> object:
            sig = signal_of(rt.ctx)
            return sig is not None and sig.is_set()

        return thunk

    def _acompile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        async def athunk(rt: Runtime) -> object:
            sig = signal_of(rt.ctx)
            return sig is not None and sig.is_set()

        return athunk


class UntilInterrupted(Control):
    """Completes once the running run is asked to end; never outside any run.

    Suspends on the async path, blocks the thread on the sync path. Put it
    in a ``Race`` to end a body on interrupt. A control flow with no body,
    like ``Delay``.

    Yields:
        None.
    """

    _mutates = Declared(value=frozenset(), name="mutates")

    def __init__(self) -> None:
        super().__init__()

    def _compile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        def thunk(rt: Runtime) -> None:
            sig = signal_of(rt.ctx)
            if sig is None:
                threading.Event().wait()
            else:
                sig.wait()

        return thunk

    def _acompile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        async def athunk(rt: Runtime) -> None:
            sig = signal_of(rt.ctx)
            if sig is None:
                await asyncio.get_running_loop().create_future()
            else:
                await sig.await_()

        return athunk
