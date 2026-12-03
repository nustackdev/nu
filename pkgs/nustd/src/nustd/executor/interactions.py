"""The generic executor interactions: the atoms every executor shares.

Each executor module subclasses these in one line, naming its ref as the
default for slot 0, so ``nustd.mp.Launch`` is ``executor.Launch`` over
``PoolRef``::

    class Launch(executor.Launch):
        default_ref = PoolRef

Slot 0 is always the executor ref, which satisfies the ``ref_slots`` law for
the VOID mutators. Every caller value is a child, so a target, a grace or a
timeout can come from a Ref or any query.

==================  ===========================  ============  =======  ==============
atom                slots                        sort          mutates  gate
==================  ===========================  ============  =======  ==============
Launch              (ex, init)                   ScalarAction  {0}      cap workers
Workers             (ex,)                        StreamQuery   -        cap workers
Teleport            (body, ex, worker, *args)    Policy        -        cap workers
Dispatch            (ex, worker, body, *args)    ScalarAction  {0}      required
Revoke              (ex, task)                   ScalarAction  {0}      cap revoke
Interrupt           (ex, target)                 Command       {0}      cap interrupt
Cancel              (ex, target)                 Command       {0}      cap cancel
Stop                (ex, target, grace)          ScalarAction  {0}      cap stop
Kill                (ex, target)                 Command       {0}      cap kill
Status              (ex, target)                 ScalarQuery   -        required
Wait                (ex, target, timeout)        ScalarQuery   -        required
IsInterrupted       ()                           ScalarQuery   -        in-body
UntilInterrupted    ()                           Control       -        in-body
==================  ===========================  ============  =======  ==============

A missing verb fails loudly, never by degrading: at build when slot 0 is a
ref whose fabric is known (``Unsupported`` from the constructor), at run in
the thunk before any effect when the executor is computed.

The generic atoms here are bases: their default ref, the bare
``ExecutorRef()``, names no executor and refuses to build. Use an executor
module's atom or op (``nustd.mp.status(handle)``).

``Status`` and ``Kill`` work by handle from a process that never opened the
executor: when the typed ref in slot 0 yields NULL (nothing bound) and the
target is a handle, the ref's fabric class answers through its classmethods
``probe`` and ``reap`` (``kill`` needs cap ``reap``). A handle of another
kind raises ``UnknownHandle``. A bound executor that did not issue the
handle falls back to the same classmethods itself.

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

from .errors import UnknownHandle, Unsupported
from .fabric import ExecutorFabric, has, require
from .handle import is_handle, is_task
from .refs import ExecutorRef
from .signal import signal_of


if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Callable, Iterator

    from nu.lang.runtime import Runtime


__all__ = [
    "Cancel",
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
    "Workers",
]


# Verbs the fabric class answers by handle when nothing is bound (``probe`` / ``reap``).
_BY_HANDLE_VERBS = frozenset({"status", "kill"})


# The generic atoms by name, and each executor module's subclass per (ref class, name),
# so a generic op given ``PoolRef()`` builds ``nustd.mp.Launch``, not the base.
_GENERIC: dict[str, type] = {}
_BY_REF: dict[tuple[type, str], type] = {}


class _Atom:
    """Registers every subclass under its default ref, so ``atom_for`` can find it."""

    default_ref: ClassVar[type[ExecutorRef]] = ExecutorRef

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
    """The atom ``name`` for slot 0 ``ex``: the executor module's subclass for its ref, else the generic one."""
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


def static_fabric(ex: object) -> type[ExecutorFabric] | None:
    """The fabric class slot 0 names statically, when it is a typed executor ref."""
    if isinstance(ex, ExecutorRef):
        fabric = type(ex).fabric
        if isinstance(fabric, type) and fabric is not ExecutorFabric:
            return fabric
    return None


def check_static(ex: object, verb: str) -> None:
    """Build-time gate: ``Unsupported`` when slot 0's fabric is known and lacks ``verb``."""
    fabric = static_fabric(ex)
    if fabric is not None:
        require(fabric, verb)


def _init_node(init: object) -> object:
    """The init slot: a bracket carried as a value (a Literal), or a carrier term as is."""
    if isinstance(init, Bracket):
        return Literal(init)
    return init


def _optional(value: object) -> object:
    """A child that may be left out: NULL reads as None."""
    return None if is_null(value) else value


def _executor(
    value: object, verb: str, target: object = None, fabric: type[ExecutorFabric] | None = None
) -> object:
    """Slot 0's value as the executor that answers ``verb``, gated before any effect.

    Returns an ``ExecutorFabric`` instance, or, for ``status`` and ``kill``
    on a handle with nothing bound, slot 0's fabric class (``fabric``).
    """
    if is_null(value) or value is None:
        if fabric is not None and verb in _BY_HANDLE_VERBS and is_handle(target):
            return _by_handle(fabric, verb, target)  # type: ignore[arg-type]
        msg = f"{verb}: no executor is bound on the Context; wrap the tree in its preset"
        raise RuntimeError(msg)
    if not isinstance(value, ExecutorFabric):
        msg = f"{verb}: the executor slot yielded {type(value).__name__}, not an executor"
        raise TypeError(msg)
    require(value, verb)
    return value


def _by_handle(fabric: type[ExecutorFabric], verb: str, handle: dict) -> type[ExecutorFabric]:
    """The fabric class answering ``verb`` for ``handle`` with no executor bound."""
    kind = handle.get("kind")
    if kind != fabric.kind:
        msg = f"{verb}: a {kind!r} handle given to the {fabric.kind!r} executor"
        raise UnknownHandle(msg)
    require(fabric, "reap" if verb == "kill" else verb)
    return fabric


def _slot_fabric(atom: Nu) -> type[ExecutorFabric] | None:
    """The fabric class slot 0 of ``atom`` names statically, for the by-handle fallback."""
    return static_fabric(atom._children[0])


def _check_dispatch(ex: ExecutorFabric, worker: object) -> None:
    if worker is not None and not has(ex, "workers"):
        raise Unsupported(ex.kind, "dispatch", "worker= needs cap 'workers'")


def _check_revoke(ex: ExecutorFabric, task: object) -> None:
    if is_handle(task) and not is_task(task):  # type: ignore[arg-type]
        raise Unsupported(ex.kind, "revoke", "revoke takes a task handle, not a worker")


def _one_sync(value: object) -> Iterator:
    if value is not None:
        yield value


async def _one_async(value: object) -> AsyncIterator:
    if value is not None:
        yield value


def _sync(ex: object, verb: str) -> None:
    """The sync runner needs cap ``sync`` (a class answering by handle needs none)."""
    if isinstance(ex, ExecutorFabric) and not has(ex, "sync"):
        raise Unsupported(ex.kind, "sync", f"{verb} under the sync runner")


# --- create --------------------------------------------------------------------


class Launch(_Atom, ScalarAction):
    """Hands out one worker and yields its handle.

    Args:
        ex: the node yielding the executor. Defaults to the class's ref.
        init: a bracket this one worker comes up holding, overriding the
            executor's own; carried as a value, so a Ref works too.

    Yields:
        The worker handle, a dict.
    """

    _mutates = Declared(value=frozenset({0}), name="mutates")

    def __init__(self, ex: Nu | None = None, init: Bracket | Nu | None = None) -> None:
        node = _ex_node(type(self), ex)
        check_static(node, "launch")
        super().__init__(node, _init_node(init))

    def _compile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        def thunk(rt: Runtime) -> object:
            ex = _executor(children[0](rt), "launch")
            _sync(ex, "launch")
            return ex.launch(_optional(children[1](rt)))  # type: ignore[union-attr]

        return thunk

    def _acompile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        async def athunk(rt: Runtime) -> object:
            ex = _executor(await children[0](rt), "launch")
            return await ex.alaunch(_optional(await children[1](rt)))  # type: ignore[union-attr]

        return athunk


class Workers(_Atom, StreamQuery):
    """Every live worker handed out, in launch order, as handles.

    Args:
        ex: the node yielding the executor.

    Yields:
        Worker handles; a snapshot taken before the stream starts.
    """

    def __init__(self, ex: Nu | None = None) -> None:
        node = _ex_node(type(self), ex)
        check_static(node, "workers")
        super().__init__(node)

    def _compile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        def thunk(rt: Runtime) -> object:
            return iter(_executor(children[0](rt), "workers").workers())  # type: ignore[union-attr]

        return thunk

    def _acompile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        async def athunk(rt: Runtime) -> object:
            handles = _executor(await children[0](rt), "workers").workers()  # type: ignore[union-attr]

            async def gen() -> AsyncIterator:
                for handle in handles:
                    yield handle

            return gen()

        return athunk


# --- run work --------------------------------------------------------------------


class Teleport(_Atom, Policy):
    """Runs the body on a worker and yields what it produced there.

    Request/reply, for work that finishes. A policy over where, not what.

    Args:
        ex: the node yielding the executor.
        body: the Nu to run there, or a lambda over ``args``.
        worker: the node yielding the worker handle.
        **args: values for the body lambda, by parameter name, evaluated
            here and shipped with the body.

    Notes:
        - The body is ``children[0]`` (Span transparency); the constructor
          still takes ``ex`` first.
        - The body sees the worker's Context plus the shipped args, never the
          caller's.
        - Cancelling the Teleport cancels the body where it runs. A body
          ended by someone else's ``Cancel`` raises ``Cancelled``; a worker
          gone raises ``WorkerGone`` with its cause.

    Yields:
        The body's value on the worker.
    """

    def __init__(
        self,
        ex: Nu | None = None,
        body: object = None,
        worker: object = None,
        /,
        **args: object,
    ) -> None:
        node = _ex_node(type(self), ex)
        check_static(node, "teleport")
        tree, self._ship, terms = Binding.of_named("Teleport", body, args)
        super().__init__(tree, node, worker, *terms)

    def _compile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        body_term, binding = self._children[0], self._ship
        args = children[3:]

        def thunk(rt: Runtime) -> object:
            ex = _executor(children[1](rt), "teleport")
            _sync(ex, "teleport")
            worker = children[2](rt)
            values = [arg(rt) for arg in args]
            result = ex.teleport(worker, shipped(binding, values, body_term))  # type: ignore[union-attr]
            if rt.program.attrs[Attr.CHILD_CARDINALITY][nid] is Cardinality.STREAM:
                return _one_sync(result)
            return result

        return thunk

    def _acompile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        body_term, binding = self._children[0], self._ship
        args = children[3:]

        async def athunk(rt: Runtime) -> object:
            ex = _executor(await children[1](rt), "teleport")
            worker = await children[2](rt)
            values = [await arg(rt) for arg in args]
            result = await ex.ateleport(worker, shipped(binding, values, body_term))  # type: ignore[union-attr]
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
    """Runs the body as a task, fire and supervise, and yields its task handle.

    Yields once the executor accepted the task: mp and cluster after the
    worker's ack, tasks and threads at once (the task may still be pending).
    The body's value is dropped; values come back through ``Teleport`` or
    state.

    Args:
        ex: the node yielding the executor.
        body: the tree to run, or a lambda over ``args``. Kept as
            ``Literal(body)``, never evaluated in the caller.
        worker: a worker handle to run it on (cap ``workers``), or None.
            On mp and cluster, None launches a worker the task owns; the
            task's end stops it.
        **args: values for the body lambda, by parameter name.

    Notes:
        - The body is data, not part of the tree: no walker, rewrite or
          analysis reaches it. Apply any pass it needs to the body before
          building the Dispatch.
        - An error the body raises never raises here. It is kept on the
          task's Status and logged.

    Yields:
        The task handle, a dict.
    """

    _mutates = Declared(value=frozenset({0}), name="mutates")

    def __init__(
        self,
        ex: Nu | None = None,
        body: object = None,
        worker: object = None,
        /,
        **args: object,
    ) -> None:
        node = _ex_node(type(self), ex)
        check_static(node, "dispatch")
        fabric = static_fabric(node)
        if fabric is not None and worker is not None and not has(fabric, "workers"):
            raise Unsupported(fabric.kind, "dispatch", "worker= needs cap 'workers'")
        tree, self._ship, terms = Binding.of_named("Dispatch", body, args)
        super().__init__(node, worker, Literal(_dispatch_body(tree)), *terms)

    def _compile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        binding = self._ship
        args = children[3:]

        def thunk(rt: Runtime) -> object:
            ex = _executor(children[0](rt), "dispatch")
            _sync(ex, "dispatch")
            worker = _optional(children[1](rt))
            _check_dispatch(ex, worker)  # type: ignore[arg-type]
            body_term = children[2](rt)
            values = [arg(rt) for arg in args]
            return ex.dispatch(shipped(binding, values, body_term), worker)  # type: ignore[union-attr]

        return thunk

    def _acompile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        binding = self._ship
        args = children[3:]

        async def athunk(rt: Runtime) -> object:
            ex = _executor(await children[0](rt), "dispatch")
            worker = _optional(await children[1](rt))
            _check_dispatch(ex, worker)  # type: ignore[arg-type]
            body_term = await children[2](rt)
            values = [await arg(rt) for arg in args]
            return await ex.adispatch(shipped(binding, values, body_term), worker)  # type: ignore[union-attr]

        return athunk


class Revoke(_Atom, ScalarAction):
    """Drops a pending task so it never starts; whether it did.

    Pending: dropped, exit ``revoked``, True. Started or ended: no effect,
    False. A worker handle is refused (``Unsupported``).

    Args:
        ex: the node yielding the executor.
        task: the node yielding the task handle.

    Yields:
        A bool.
    """

    _mutates = Declared(value=frozenset({0}), name="mutates")

    def __init__(self, ex: Nu | None = None, task: object = None) -> None:
        node = _ex_node(type(self), ex)
        check_static(node, "revoke")
        if is_handle(task) and not is_task(task):  # type: ignore[arg-type]
            msg = "Revoke takes a task handle, not a worker handle"
            raise TypeError(msg)
        super().__init__(node, task)

    def _compile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        def thunk(rt: Runtime) -> object:
            task = children[1](rt)
            ex = _executor(children[0](rt), "revoke", task)
            _sync(ex, "revoke")
            _check_revoke(ex, task)  # type: ignore[arg-type]
            return ex.revoke(task)  # type: ignore[union-attr]

        return thunk

    def _acompile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        async def athunk(rt: Runtime) -> object:
            task = await children[1](rt)
            ex = _executor(await children[0](rt), "revoke", task)
            _check_revoke(ex, task)  # type: ignore[arg-type]
            return await ex.arevoke(task)  # type: ignore[union-attr]

        return athunk


class _TargetCommand(_Atom, Command):
    """A VOID verb over ``(ex, target)``: ``Interrupt``, ``Cancel``, ``Kill``."""

    _mutates = Declared(value=frozenset({0}), name="mutates")
    _verb: ClassVar[str] = ""
    _sync_method: ClassVar[str] = ""
    _async_method: ClassVar[str] = ""

    def __init__(self, ex: Nu | None = None, target: object = None) -> None:
        node = _ex_node(type(self), ex)
        check_static(node, self._verb)
        super().__init__(node, target)

    def _compile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        verb, method, fabric = self._verb, self._sync_method, _slot_fabric(self)

        def thunk(rt: Runtime) -> None:
            target = children[1](rt)
            ex = _executor(children[0](rt), verb, target, fabric)
            if isinstance(ex, type):
                ex.reap(target)  # type: ignore[union-attr]
                return
            _sync(ex, verb)
            getattr(ex, method)(target)

        return thunk

    def _acompile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        verb, method, fabric = self._verb, self._async_method, _slot_fabric(self)

        async def athunk(rt: Runtime) -> None:
            target = await children[1](rt)
            ex = _executor(await children[0](rt), verb, target, fabric)
            if isinstance(ex, type):
                await asyncio.to_thread(ex.reap, target)  # type: ignore[union-attr]
                return
            await getattr(ex, method)(target)

        return athunk


class Interrupt(_TargetCommand):
    """Asks a task (or every task on a worker) to end, cooperatively.

    Sets the task's ``TaskSignal`` and records ``interrupted_at``. Returns
    at once; the body decides, reading ``interrupted()`` or waiting in
    ``until_interrupted()``. A task that ends after it exits ``interrupted``.

    Args:
        ex: the node yielding the executor.
        target: the node yielding a task or worker handle.
    """

    _verb = "interrupt"
    _sync_method = "interrupt"
    _async_method = "ainterrupt"


class Cancel(_TargetCommand):
    """Raises into the body: a cancel at its next await (every body on a worker).

    On mp a task that owns its worker, and a worker handle, get SIGINT,
    which also reaches sync code. The task exits ``cancelled``.

    Args:
        ex: the node yielding the executor.
        target: the node yielding a task or worker handle.
    """

    _verb = "cancel"
    _sync_method = "cancel"
    _async_method = "acancel"


class Kill(_TargetCommand):
    """Ends by force, now: the worker (and so every task on it) or the task's worker.

    No teardown runs. Idempotent. With nothing bound, a handle of slot 0's
    kind is ended from this process by the fabric class's ``reap`` (cap
    ``reap``).

    Args:
        ex: the node yielding the executor.
        target: the node yielding a task or worker handle.
    """

    _verb = "kill"
    _sync_method = "kill"
    _async_method = "akill"


class Stop(_Atom, ScalarAction):
    """Ends gracefully within ``grace`` and yields the status after.

    A task: interrupt, then cancel at 60% of ``grace``, wait the rest (its
    owned worker's stop follows). A worker: the executor's ladder.

    Args:
        ex: the node yielding the executor.
        target: the node yielding a task or worker handle.
        grace: the budget in seconds; None means the executor's.

    Yields:
        A ``Status``.
    """

    _mutates = Declared(value=frozenset({0}), name="mutates")

    def __init__(self, ex: Nu | None = None, target: object = None, grace: object = None) -> None:
        node = _ex_node(type(self), ex)
        check_static(node, "stop")
        super().__init__(node, target, grace)

    def _compile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        def thunk(rt: Runtime) -> object:
            target = children[1](rt)
            ex = _executor(children[0](rt), "stop", target)
            _sync(ex, "stop")
            return ex.stop(target, _optional(children[2](rt)))  # type: ignore[union-attr]

        return thunk

    def _acompile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        async def athunk(rt: Runtime) -> object:
            target = await children[1](rt)
            ex = _executor(await children[0](rt), "stop", target)
            return await ex.astop(target, _optional(await children[2](rt)))  # type: ignore[union-attr]

        return athunk


# --- inspect ---------------------------------------------------------------------


class Status(_Atom, ScalarQuery):
    """Everything the executor knows about a task or worker, alive or ended.

    A read of the executor's books: never blocks, never contacts a worker.
    With nothing bound, a handle of slot 0's kind is answered by the fabric
    class's ``probe``, from any process.

    Args:
        ex: the node yielding the executor.
        target: the node yielding a task or worker handle.

    Yields:
        A ``Status``.
    """

    def __init__(self, ex: Nu | None = None, target: object = None) -> None:
        super().__init__(_ex_node(type(self), ex), target)

    def _compile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        fabric = _slot_fabric(self)

        def thunk(rt: Runtime) -> object:
            target = children[1](rt)
            return _status(_executor(children[0](rt), "status", target, fabric), target)

        return thunk

    def _acompile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        fabric = _slot_fabric(self)

        async def athunk(rt: Runtime) -> object:
            target = await children[1](rt)
            ex = _executor(await children[0](rt), "status", target, fabric)
            if isinstance(ex, type):
                return await asyncio.to_thread(ex.probe, target)  # type: ignore[union-attr]
            return ex.status(target)  # type: ignore[union-attr]

        return athunk


def _status(ex: object, target: object) -> object:
    if isinstance(ex, type):
        return ex.probe(target)  # type: ignore[attr-defined]
    return ex.status(target)  # type: ignore[attr-defined]


class Wait(_Atom, ScalarQuery):
    """Waits until a task or worker has ended, at most ``timeout``, and yields its status.

    Never raises on a timeout: the status comes back as it stands.

    Args:
        ex: the node yielding the executor.
        target: the node yielding a task or worker handle.
        timeout: the longest wait in seconds; None waits as long as it takes.

    Yields:
        A ``Status``.
    """

    def __init__(self, ex: Nu | None = None, target: object = None, timeout: object = None) -> None:
        super().__init__(_ex_node(type(self), ex), target, timeout)

    def _compile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        def thunk(rt: Runtime) -> object:
            target = children[1](rt)
            ex = _executor(children[0](rt), "wait", target)
            _sync(ex, "wait")
            return ex.wait(target, _optional(children[2](rt)))  # type: ignore[union-attr]

        return thunk

    def _acompile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        async def athunk(rt: Runtime) -> object:
            target = await children[1](rt)
            ex = _executor(await children[0](rt), "wait", target)
            return await ex.await_exit(target, _optional(await children[2](rt)))  # type: ignore[union-attr]

        return athunk


# --- in the body ---------------------------------------------------------------------


class IsInterrupted(_Atom, ScalarQuery):
    """Whether the running task was asked to end (``interrupt``). False outside any executor task.

    Reads the nearest ``TaskSignal`` bound on the Context, so inside a nested
    executor it reads that task's own flag.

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
    """Completes once the running task is asked to end; never outside any executor task.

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
