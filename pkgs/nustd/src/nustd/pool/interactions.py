"""The generic pool interactions: the atoms every pool shares.

Each pool module subclasses these in one line, naming its ref as the default
for slot 0, so a module's ``Launch`` is ``nustd.pool.Launch`` over its ref
(here ``MyPoolRef``)::

    class Launch(pool.Launch):
        default_ref = MyPoolRef

Slot 0 is always the pool ref, which satisfies the ``ref_slots`` law for the
VOID mutators. Every caller value is a child, so a handle, a grace or a
timeout can come from a Ref or any query.

==================  ===========================  ============  =======  ==============
atom                slots                        sort          mutates  takes / gate
==================  ===========================  ============  =======  ==============
Launch              (pool, ctx)                  ScalarAction  {0}      -
Carriers            (pool,)                      StreamQuery   -        -
Teleport            (body, pool, carrier, *args) Policy        -        -
Dispatch            (pool, carrier, body, *args) ScalarAction  {0}      -
Revoke              (pool, run)                  ScalarAction  {0}      run, cap revoke
Interrupt           (pool, run)                  Command       {0}      run, cap interrupt
Cancel              (pool, run)                  Command       {0}      run, cap cancel
Stop                (pool, target, grace)        ScalarAction  {0}      either, cap stop
Kill                (pool, target)               Command       {0}      either, cap kill
Status              (pool, target)               ScalarQuery   -        either
Wait                (pool, target, timeout)      ScalarQuery   -        either
IsInterrupted       ()                           ScalarQuery   -        in a run
UntilInterrupted    ()                           Control       -        in a run
==================  ===========================  ============  =======  ==============

A missing verb fails loudly, never by degrading: at build when slot 0 is a
ref whose fabric is known (``Unsupported`` from the constructor), at run in
the thunk before any effect when the pool is computed. A run verb given a
carrier handle (or ``carrier=`` given a run handle) is refused the same way.

The generic atoms here are bases: their default ref, the bare ``PoolRef()``,
names no pool and refuses to build. Use a pool module's atom or op
(``<module>.status(handle)``).

``Status`` and ``Kill`` work by handle from a process that never opened the
pool: when the typed ref in slot 0 yields NULL (nothing bound) and the
target is a handle, the ref's fabric class answers through its classmethods
``probe`` and ``reap`` (``kill`` needs cap ``reap``). A handle of another
kind raises ``UnknownHandle``. A bound pool that did not issue the handle
falls back to the same classmethods itself.

``Dispatch`` keeps its body as a ``Literal`` (a resident body is usually a
Flow, which does not compose in an Interaction's slots), so no pass over the
enclosing tree reaches it; ``Teleport`` keeps its body in slot 0 (Span
transparency). Both ship lambda args with ``Binding.of_named``.
"""

from __future__ import annotations

import asyncio
import threading
from typing import TYPE_CHECKING, ClassVar

from nu.engine.structure import Declared
from nu.lang import (
    Attr,
    Bracket,
    Cardinality,
    Command,
    Control,
    Literal,
    Nu,
    Policy,
    ScalarAction,
    ScalarQuery,
    StreamQuery,
)
from nu.lang.binding import Binding
from nu.lang.null import is_null
from nustd._shipped import shipped
from nustd.pool.fabric import PoolFabric, has, require
from nustd.pool.fabric.errors import UnknownHandle, Unsupported
from nustd.pool.fabric.handle import CarrierHandle, Handle, RunHandle, as_handle
from nustd.pool.fabric.signal import signal_of

from .refs import PoolRef


if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Callable, Iterator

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


# Verbs the fabric class answers by handle when nothing is bound (``probe`` / ``reap``).
_BY_HANDLE_VERBS = frozenset({"status", "kill"})


# The generic atoms by name, and each pool module's subclass per (ref class, name),
# so a generic op given a module.s ref builds that module.s ``Launch``.
_GENERIC: dict[str, type] = {}
_BY_REF: dict[tuple[type, str], type] = {}


class _Atom:
    """Registers every subclass under its default ref, so ``atom_for`` can find it."""

    default_ref: ClassVar[type[PoolRef]] = PoolRef

    def __init_subclass__(cls, **kwargs: object) -> None:
        super().__init_subclass__(**kwargs)
        if cls.__module__ == __name__:
            if not cls.__name__.startswith("_"):
                _GENERIC[cls.__name__] = cls
            return
        for base in cls.__mro__[1:]:
            if _GENERIC.get(base.__name__) is base:
                _BY_REF[(cls.default_ref, base.__name__)] = cls
                break


def atom_for(name: str, ex: object) -> type:
    """The atom ``name`` for slot 0 ``ex``: the pool module's subclass for its ref, else the generic one."""
    if ex is not None:
        for ref_cls in type(ex).__mro__:
            found = _BY_REF.get((ref_cls, name))
            if found is not None:
                return found
    return _GENERIC[name]


# --- helpers -----------------------------------------------------------------


def _ex_node(cls: type, ex: Nu | None) -> Nu:
    """Slot 0: whatever was passed, else the class's default ref."""
    return cls.default_ref() if ex is None else ex  # type: ignore[attr-defined]


def static_fabric(ex: object) -> type[PoolFabric] | None:
    """The fabric class slot 0 names statically, when it is a typed pool ref."""
    if isinstance(ex, PoolRef):
        fabric = type(ex).fabric
        if isinstance(fabric, type) and fabric is not PoolFabric:
            return fabric
    return None


def check_static(ex: object, verb: str) -> None:
    """Build-time gate: ``Unsupported`` when slot 0's fabric is known and lacks ``verb``."""
    fabric = static_fabric(ex)
    if fabric is not None:
        require(fabric, verb)


def _static_kind(ex: object) -> str:
    fabric = static_fabric(ex)
    return fabric.kind if fabric is not None else "pool"


def _ctx_node(ctx: object) -> object:
    """The ctx slot: a bracket carried as a value (a Literal), or a term yielding one as is."""
    if isinstance(ctx, Bracket):
        return Literal(ctx)
    return ctx


def _optional(value: object) -> object:
    """A child that may be left out: NULL reads as None."""
    return None if is_null(value) else value


def _handle(value: object) -> Handle | None:
    """A handle child's value, typed at this boundary (``as_handle``); NULL and None read as None."""
    return None if value is None or is_null(value) else as_handle(value)


def _pool(
    value: object, verb: str, target: object = None, fabric: type[PoolFabric] | None = None
) -> object:
    """Slot 0's value as the pool that answers ``verb``, gated before any effect.

    Returns a ``PoolFabric`` instance, or, for ``status`` and ``kill`` on a
    handle with nothing bound, slot 0's fabric class (``fabric``).
    """
    if is_null(value) or value is None:
        if fabric is not None and verb in _BY_HANDLE_VERBS and isinstance(target, Handle):
            return _by_handle(fabric, verb, target)  # type: ignore[arg-type]
        msg = f"{verb}: no pool is bound on the Context; wrap the tree in its preset"
        raise RuntimeError(msg)
    if not isinstance(value, PoolFabric):
        msg = f"{verb}: the pool slot yielded {type(value).__name__}, not a pool"
        raise TypeError(msg)
    require(value, verb)
    return value


def _by_handle(fabric: type[PoolFabric], verb: str, handle: dict) -> type[PoolFabric]:
    """The fabric class answering ``verb`` for ``handle`` with no pool bound."""
    kind = handle.get("kind")
    if kind != fabric.kind:
        msg = f"{verb}: a {kind!r} handle given to the {fabric.kind!r} pool"
        raise UnknownHandle(msg)
    require(fabric, "reap" if verb == "kill" else verb)
    return fabric


def _slot_fabric(atom: Nu) -> type[PoolFabric] | None:
    """The fabric class slot 0 of ``atom`` names statically, for the by-handle fallback."""
    return static_fabric(atom._children[0])


def _run_only(kind: str, verb: str, target: object) -> None:
    """A run verb refuses a carrier handle."""
    if isinstance(target, CarrierHandle):
        raise Unsupported(kind, verb, f"{verb} takes a run handle, not a carrier handle")


def _carrier_only(kind: str, verb: str, carrier: object) -> None:
    """``carrier=`` refuses a run handle."""
    if isinstance(carrier, RunHandle):
        raise Unsupported(kind, verb, "carrier= takes a carrier handle, not a run handle")


def _one_sync(value: object) -> Iterator:
    if value is not None:
        yield value


async def _one_async(value: object) -> AsyncIterator:
    if value is not None:
        yield value


def _sync(pool: object, verb: str) -> None:
    """The sync runner needs cap ``sync`` (a class answering by handle needs none)."""
    if isinstance(pool, PoolFabric) and not has(pool, "sync"):
        raise Unsupported(pool.kind, "sync", f"{verb} under the sync runner")


# --- carriers -------------------------------------------------------------------


class Launch(_Atom, ScalarAction):
    """Provisions one carrier, holds it, and yields its carrier handle.

    Args:
        ex: the node yielding the pool. Defaults to the class's ref.
        ctx: the bracket this carrier keeps open for its whole life,
            overriding the pool's; carried as a value, so a Ref works too.

    Yields:
        The carrier handle, a dict.
    """

    _mutates = Declared(value=frozenset({0}), name="mutates")

    def __init__(self, ex: Nu | None = None, ctx: Bracket | Nu | None = None) -> None:
        node = _ex_node(type(self), ex)
        check_static(node, "launch")
        super().__init__(node, _ctx_node(ctx))

    def _compile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        def thunk(rt: Runtime) -> object:
            pool = _pool(children[0](rt), "launch")
            _sync(pool, "launch")
            return pool.launch(_optional(children[1](rt)))  # type: ignore[union-attr]

        return thunk

    def _acompile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        async def athunk(rt: Runtime) -> object:
            pool = _pool(await children[0](rt), "launch")
            return await pool.alaunch(_optional(await children[1](rt)))  # type: ignore[union-attr]

        return athunk


class Carriers(_Atom, StreamQuery):
    """Every live carrier of the pool, as handles.

    Args:
        ex: the node yielding the pool.

    Yields:
        Carrier handles; a snapshot taken before the stream starts.
    """

    def __init__(self, ex: Nu | None = None) -> None:
        node = _ex_node(type(self), ex)
        check_static(node, "carriers")
        super().__init__(node)

    def _compile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        def thunk(rt: Runtime) -> object:
            return iter(_pool(children[0](rt), "carriers").carriers())  # type: ignore[union-attr]

        return thunk

    def _acompile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        async def athunk(rt: Runtime) -> object:
            handles = _pool(await children[0](rt), "carriers").carriers()  # type: ignore[union-attr]

            async def gen() -> AsyncIterator:
                for handle in handles:
                    yield handle

            return gen()

        return athunk


# --- runs -------------------------------------------------------------------------


class Teleport(_Atom, Policy):
    """Starts a run of the body and yields what it produced there.

    Request/reply, for work that finishes. A policy over where, not what.

    Args:
        ex: the node yielding the pool.
        body: the Nu to run, or a lambda over ``args``.
        carrier: the node yielding a held carrier's handle, or None for a
            carrier the pool picks. A busy held carrier runs it after the
            runs queued before it.
        **args: values for the body lambda, by parameter name, evaluated
            here and shipped with the body.

    Notes:
        - The body is ``children[0]`` (Span transparency); the constructor
          still takes ``ex`` first.
        - The body sees the provide site's Context plus its carrier's ctx
          plus the shipped args, never the caller's.
        - Cancelling the Teleport cancels the run where it runs. A run ended
          by someone else's ``Cancel`` raises ``Cancelled``; a carrier gone
          raises ``CarrierGone`` with its cause.

    Yields:
        The body's value.
    """

    def __init__(
        self,
        ex: Nu | None = None,
        body: object = None,
        carrier: object = None,
        /,
        **args: object,
    ) -> None:
        node = _ex_node(type(self), ex)
        check_static(node, "teleport")
        _carrier_only(_static_kind(node), "teleport", carrier)
        tree, self._ship, terms = Binding.of_named("Teleport", body, args)
        super().__init__(tree, node, carrier, *terms)

    def _compile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        body_term, binding = self._children[0], self._ship
        args = children[3:]

        def thunk(rt: Runtime) -> object:
            pool = _pool(children[1](rt), "teleport")
            _sync(pool, "teleport")
            carrier = _handle(children[2](rt))
            _carrier_only(pool.kind, "teleport", carrier)  # type: ignore[union-attr]
            values = [arg(rt) for arg in args]
            result = pool.teleport(shipped(binding, values, body_term), carrier)  # type: ignore[union-attr]
            if rt.program.attrs[Attr.CHILD_CARDINALITY][nid] is Cardinality.STREAM:
                return _one_sync(result)
            return result

        return thunk

    def _acompile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        body_term, binding = self._children[0], self._ship
        args = children[3:]

        async def athunk(rt: Runtime) -> object:
            pool = _pool(await children[1](rt), "teleport")
            carrier = _handle(await children[2](rt))
            _carrier_only(pool.kind, "teleport", carrier)  # type: ignore[union-attr]
            values = [await arg(rt) for arg in args]
            result = await pool.ateleport(shipped(binding, values, body_term), carrier)  # type: ignore[union-attr]
            if rt.program.attrs[Attr.CHILD_CARDINALITY][nid] is Cardinality.STREAM:
                return _one_async(result)
            return result

        return athunk


def _dispatch_body(body: object) -> Nu:
    if not isinstance(body, Nu):
        msg = f"Dispatch needs a Nu body, got {type(body).__name__}"
        raise TypeError(msg)
    return body


class Dispatch(_Atom, ScalarAction):
    """Starts a run of the body, fire and supervise, and yields its run handle.

    Yields once the pool accepted the run: after its carrier's ack where the
    carrier is elsewhere (mp, cluster), at once in this process. The run may
    still be pending, in the pool queue or on a busy held carrier. The
    body's value is dropped; values come back through ``Teleport`` or state.

    Args:
        ex: the node yielding the pool.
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
        The run handle, a dict.
    """

    _mutates = Declared(value=frozenset({0}), name="mutates")

    def __init__(
        self,
        ex: Nu | None = None,
        body: object = None,
        carrier: object = None,
        /,
        **args: object,
    ) -> None:
        node = _ex_node(type(self), ex)
        check_static(node, "dispatch")
        _carrier_only(_static_kind(node), "dispatch", carrier)
        tree, self._ship, terms = Binding.of_named("Dispatch", body, args)
        super().__init__(node, carrier, Literal(_dispatch_body(tree)), *terms)

    def _compile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        binding = self._ship
        args = children[3:]

        def thunk(rt: Runtime) -> object:
            pool = _pool(children[0](rt), "dispatch")
            _sync(pool, "dispatch")
            carrier = _handle(children[1](rt))
            _carrier_only(pool.kind, "dispatch", carrier)  # type: ignore[union-attr]
            body_term = children[2](rt)
            values = [arg(rt) for arg in args]
            return pool.dispatch(shipped(binding, values, body_term), carrier)  # type: ignore[union-attr]

        return thunk

    def _acompile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        binding = self._ship
        args = children[3:]

        async def athunk(rt: Runtime) -> object:
            pool = _pool(await children[0](rt), "dispatch")
            carrier = _handle(await children[1](rt))
            _carrier_only(pool.kind, "dispatch", carrier)  # type: ignore[union-attr]
            body_term = await children[2](rt)
            values = [await arg(rt) for arg in args]
            return await pool.adispatch(shipped(binding, values, body_term), carrier)  # type: ignore[union-attr]

        return athunk


class Revoke(_Atom, ScalarAction):
    """Drops a pending run so it never starts; whether it did.

    Pending (in the pool queue or on a held carrier): dropped, exit
    ``revoked``, True. Started or ended: no effect, False.

    Args:
        ex: the node yielding the pool.
        run: the node yielding the run handle.

    Yields:
        A bool.
    """

    _mutates = Declared(value=frozenset({0}), name="mutates")

    def __init__(self, ex: Nu | None = None, run: object = None) -> None:
        node = _ex_node(type(self), ex)
        check_static(node, "revoke")
        _run_only(_static_kind(node), "revoke", run)
        super().__init__(node, run)

    def _compile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        def thunk(rt: Runtime) -> object:
            run = _handle(children[1](rt))
            pool = _pool(children[0](rt), "revoke", run)
            _sync(pool, "revoke")
            _run_only(pool.kind, "revoke", run)  # type: ignore[union-attr]
            return pool.revoke(run)  # type: ignore[union-attr]

        return thunk

    def _acompile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        async def athunk(rt: Runtime) -> object:
            run = _handle(await children[1](rt))
            pool = _pool(await children[0](rt), "revoke", run)
            _run_only(pool.kind, "revoke", run)  # type: ignore[union-attr]
            return await pool.arevoke(run)  # type: ignore[union-attr]

        return athunk


class _TargetCommand(_Atom, Command):
    """A VOID verb over ``(ex, target)``: ``Interrupt``, ``Cancel``, ``Kill``."""

    _mutates = Declared(value=frozenset({0}), name="mutates")
    _verb: ClassVar[str] = ""
    _sync_method: ClassVar[str] = ""
    _async_method: ClassVar[str] = ""
    _runs_only: ClassVar[bool] = True

    def __init__(self, ex: Nu | None = None, target: object = None) -> None:
        node = _ex_node(type(self), ex)
        check_static(node, self._verb)
        if self._runs_only:
            _run_only(_static_kind(node), self._verb, target)
        super().__init__(node, target)

    def _compile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        verb, method, fabric = self._verb, self._sync_method, _slot_fabric(self)
        runs_only = self._runs_only

        def thunk(rt: Runtime) -> None:
            target = _handle(children[1](rt))
            pool = _pool(children[0](rt), verb, target, fabric)
            if isinstance(pool, type):
                pool.reap(target)  # type: ignore[union-attr]
                return
            _sync(pool, verb)
            if runs_only:
                _run_only(pool.kind, verb, target)  # type: ignore[union-attr]
            getattr(pool, method)(target)

        return thunk

    def _acompile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        verb, method, fabric = self._verb, self._async_method, _slot_fabric(self)
        runs_only = self._runs_only

        async def athunk(rt: Runtime) -> None:
            target = _handle(await children[1](rt))
            pool = _pool(await children[0](rt), verb, target, fabric)
            if isinstance(pool, type):
                await asyncio.to_thread(pool.reap, target)  # type: ignore[union-attr]
                return
            if runs_only:
                _run_only(pool.kind, verb, target)  # type: ignore[union-attr]
            await getattr(pool, method)(target)

        return athunk


class Interrupt(_TargetCommand):
    """Asks a run to end, cooperatively.

    Sets the run's ``RunSignal`` and records ``interrupted_at``. Returns at
    once; the body decides, reading ``interrupted()`` or waiting in
    ``until_interrupted()``. A run that ends after it exits ``interrupted``.

    Args:
        ex: the node yielding the pool.
        target: the node yielding a run handle.
    """

    _verb = "interrupt"
    _sync_method = "interrupt"
    _async_method = "ainterrupt"


class Cancel(_TargetCommand):
    """Raises into a run's body: a cancel at its next await (or a signal where the pool has one).

    The run exits ``cancelled``.

    Args:
        ex: the node yielding the pool.
        target: the node yielding a run handle.
    """

    _verb = "cancel"
    _sync_method = "cancel"
    _async_method = "acancel"


class Kill(_TargetCommand):
    """Ends a carrier by force, now; given a run, its carrier.

    No teardown runs. The run on it ends ``killed``, runs queued on it end
    ``revoked``. Idempotent. With nothing bound, a handle of slot 0's kind
    is ended from this process by the fabric class's ``reap`` (cap
    ``reap``).

    Args:
        ex: the node yielding the pool.
        target: the node yielding a run or carrier handle.
    """

    _verb = "kill"
    _sync_method = "kill"
    _async_method = "akill"
    _runs_only = False


class Stop(_Atom, ScalarAction):
    """Ends a run or a carrier gracefully within ``grace`` and yields the status after.

    A run: interrupt, then cancel at 60% of ``grace``, wait the rest. A
    carrier: the pool's ladder; its run ends ``stopped``, runs queued on it
    ``revoked``, its ctx is torn down.

    Args:
        ex: the node yielding the pool.
        target: the node yielding a run or carrier handle.
        grace: the budget in seconds; None means the pool's.

    Yields:
        A ``RunStatus`` or a ``CarrierStatus``.
    """

    _mutates = Declared(value=frozenset({0}), name="mutates")

    def __init__(self, ex: Nu | None = None, target: object = None, grace: object = None) -> None:
        node = _ex_node(type(self), ex)
        check_static(node, "stop")
        super().__init__(node, target, grace)

    def _compile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        def thunk(rt: Runtime) -> object:
            target = _handle(children[1](rt))
            pool = _pool(children[0](rt), "stop", target)
            _sync(pool, "stop")
            return pool.stop(target, _optional(children[2](rt)))  # type: ignore[union-attr]

        return thunk

    def _acompile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        async def athunk(rt: Runtime) -> object:
            target = _handle(await children[1](rt))
            pool = _pool(await children[0](rt), "stop", target)
            return await pool.astop(target, _optional(await children[2](rt)))  # type: ignore[union-attr]

        return athunk


# --- inspect ---------------------------------------------------------------------


class Status(_Atom, ScalarQuery):
    """Everything the pool knows about a run or a carrier, alive or ended.

    A read of the pool's books: never blocks, never contacts a carrier. With
    nothing bound, a handle of slot 0's kind is answered by the fabric
    class's ``probe``, from any process.

    Args:
        ex: the node yielding the pool.
        target: the node yielding a run or carrier handle.

    Yields:
        A ``RunStatus`` or a ``CarrierStatus``.
    """

    def __init__(self, ex: Nu | None = None, target: object = None) -> None:
        super().__init__(_ex_node(type(self), ex), target)

    def _compile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        fabric = _slot_fabric(self)

        def thunk(rt: Runtime) -> object:
            target = _handle(children[1](rt))
            return _status(_pool(children[0](rt), "status", target, fabric), target)

        return thunk

    def _acompile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        fabric = _slot_fabric(self)

        async def athunk(rt: Runtime) -> object:
            target = _handle(await children[1](rt))
            pool = _pool(await children[0](rt), "status", target, fabric)
            if isinstance(pool, type):
                return await asyncio.to_thread(pool.probe, target)  # type: ignore[union-attr]
            return pool.status(target)  # type: ignore[union-attr]

        return athunk


def _status(pool: object, target: object) -> object:
    if isinstance(pool, type):
        return pool.probe(target)  # type: ignore[attr-defined]
    return pool.status(target)  # type: ignore[attr-defined]


class Wait(_Atom, ScalarQuery):
    """Waits until a run or a carrier has ended, at most ``timeout``, and yields its status.

    Never raises on a timeout: the status comes back as it stands.

    Args:
        ex: the node yielding the pool.
        target: the node yielding a run or carrier handle.
        timeout: the longest wait in seconds; None waits as long as it takes.

    Yields:
        A ``RunStatus`` or a ``CarrierStatus``.
    """

    def __init__(self, ex: Nu | None = None, target: object = None, timeout: object = None) -> None:
        super().__init__(_ex_node(type(self), ex), target, timeout)

    def _compile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        def thunk(rt: Runtime) -> object:
            target = _handle(children[1](rt))
            pool = _pool(children[0](rt), "wait", target)
            _sync(pool, "wait")
            return pool.wait(target, _optional(children[2](rt)))  # type: ignore[union-attr]

        return thunk

    def _acompile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        async def athunk(rt: Runtime) -> object:
            target = _handle(await children[1](rt))
            pool = _pool(await children[0](rt), "wait", target)
            return await pool.await_exit(target, _optional(await children[2](rt)))  # type: ignore[union-attr]

        return athunk


# --- in a run ---------------------------------------------------------------------


class IsInterrupted(_Atom, ScalarQuery):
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


class UntilInterrupted(_Atom, Control):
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
