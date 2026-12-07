"""Atomic boundaries over KV storage, and the retry that makes them survivable.

The core ``Snapshot`` and ``Transaction`` brackets are shape only: they mark a
region of the tree and run the body unchanged. The versions here fill that
shape in against real storage. Each overrides one lifecycle method, ``_open``,
written as a ``@contextmanager``: it finds the Navigator on the ctx, yields the
ctx with a handle provided under it for the body, and tears the handle down on
the way out. ``Transaction`` also overrides ``_aopen``, so that on an event
loop it can wait for a storage's writer slot without blocking the loop.

Binding is lazy, through ``ctx.lazy``. A bracket that wraps a body which turns
out never to touch storage opens nothing, so wrapping generously costs nothing.
That is what makes ``auto_flow_atomic`` safe to run over a whole tree.

The open handles live in the contextmanager's frame, captured by closure. They
are never put on ``self``, because a Term is immutable and one instance is
shared across every execution of the program that holds it.

``scope`` is a plain data attribute, not part of the lifecycle: a shape tag
that says which Navigator this boundary is for. In a sharded setup, several
Navigators sit on the ctx under different tags, and the tag routes the bracket
to the right one. It is a field of the atom, so a tree rewrite carries it through.
"""

from __future__ import annotations

import inspect
from contextlib import asynccontextmanager, contextmanager
from typing import TYPE_CHECKING

import nu
from nu.core.flows.strategy import Sequential
from nu.core.spans import Retry
from nu.core.spans import Snapshot as _CoreSnapshot
from nu.core.spans import Transaction as _CoreTransaction
from virtuals import Navigator
from virtuals.tkv.storage import (
    SnapshotProtocol,
    StorageLockTimeoutError,
    StorageTransactionConflictError,
    TransactionProtocol,
    WriteSlotProtocol,
)

from ..refs.base import PrimitiveRef, ViewRef


if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Callable, Hashable, Iterator

    from nu.lang import FloatArg, IntArg, Nu
    from nu.lang.runtime import Context, Runtime


__all__ = [
    "CONFLICT_ERRORS",
    "Atomic",
    "RetryOnConflict",
    "Snapshot",
    "Transaction",
    "_after_commit",
    "_has_virtuals_write",
]


def _scope_tags(scope: Hashable | None) -> tuple:
    """Build scope tags for ctx.get / ctx.lazy."""
    return (scope,) if scope is not None else ()


def _wrap_body(children: tuple[Nu, ...]) -> Nu:
    """Pack a variadic body into a single Span body slot."""
    if len(children) == 1:
        return children[0]
    return Sequential(*children)


def _has_virtuals_write(node: Nu) -> bool:
    """Whether the subtree writes a kv ref: one sits in a slot its node declares as mutating.

    The same reading ``atomic`` and ``auto_flow_atomic`` make. A write through
    anything else (a mem ref, a form wrapping a kv ref) does not count.
    """
    return nu.tree.has_write_on_fabric(node, (ViewRef, PrimitiveRef))


def _scope_navigators(ctx: Context, scope: Hashable | None) -> list[tuple[dict, Navigator]]:
    """Every Navigator under ``scope``, with its guard predicates (empty if unsharded)."""
    tags = _scope_tags(scope)
    return ctx.predicates(Navigator, *tags) or [({}, ctx.get(Navigator, *tags))]


def _provide_lazy(
    ctx: Context,
    protocol: type,
    scope: Hashable | None,
    begin: Callable[[Navigator], object],
    opened: list,
) -> Context:
    """Provide ``protocol`` for every Navigator under ``scope``, each opened on first use.

    A sharded setup (predicate-guarded Navigators) gets one guarded binding per
    shard; otherwise the one Navigator under the tag gets a plain binding.
    ``begin(nav)`` opens a handle; every handle opened lands in ``opened`` for
    the caller to close, commit or abort.

    Returns:
        ``ctx`` with the lazy bindings pushed on top.
    """
    tags = _scope_tags(scope)
    inner = ctx
    for preds, nav in _scope_navigators(ctx, scope):

        def open_handle(nav: Navigator = nav) -> object:
            handle = begin(nav)
            opened.append(handle)
            return handle

        inner = inner.lazy(protocol, open_handle, *tags, **preds)
    return inner


class _HeldWriteSlots(dict[int, WriteSlotProtocol]):
    """Writer slots held for the Transaction body in scope, by ``id(storage)``.

    Bound on the ctx by ``Transaction._aopen`` so a nested
    Transaction on the same storage borrows the enclosing slot instead of
    waiting on it, which would wait on itself.
    """


class _AfterCommit(list["Callable[[], object]"]):
    """Work held for the commit of the Transaction in scope, in the order it was asked for.

    Bound on the ctx by ``Transaction._open`` under the bracket's scope tag,
    a fresh one per entry, so a retried attempt starts empty. Each job runs
    once every transaction the bracket opened has committed; an abort drops
    them all. A job is a zero-arg callable; on the async runtime one that
    returns an awaitable is awaited.
    """


def _after_commit(rt: Runtime, scope: Hashable | None, job: Callable[[], object]) -> object:
    """Hold ``job`` for the commit of the Transaction ``scope`` writes through, or run it now.

    With no Transaction in scope there is no commit to wait for: the job
    runs at once and what it returns comes back, an awaitable included.

    Returns:
        None when held, else the job's own return.
    """
    tags = _scope_tags(scope)
    if not rt.ctx.has(_AfterCommit, *tags):
        return job()
    rt.ctx.get(_AfterCommit, *tags).append(job)
    return None


def _begin_transaction(nav: Navigator, slots: dict[int, WriteSlotProtocol]) -> TransactionProtocol:
    """Begin a transaction on ``nav``'s storage, handing it the writer slot if one is held.

    ``slots`` maps ``id(storage)`` to a slot reserved up front by
    ``Transaction._aopen``. Only a slot still held is handed over; a second
    transaction on the same storage begins as usual.
    """
    storage = nav.storage
    slot = slots.get(id(storage))
    if slot is not None and slot.held:
        return storage.begin_transaction(write_slot=slot)
    return storage.begin_transaction()


class Snapshot(_CoreSnapshot):
    """Gives its body one consistent read view of storage, and closes it after.

    Every read inside sees storage as it stood when the snapshot opened, so a
    body reading the same key twice gets the same answer both times even if a
    concurrent writer moved it in between. Nothing is committed on the way out;
    there is nothing to commit.

    Args:
        *children: the body. Several are run in order as one Sequential.
        scope: which Navigator to snapshot, by shape tag. None means the
            untagged one, which is the whole story unless storage is sharded.

    Notes:
        - The snapshot opens on first read, not on entry, so a body that
          never touches storage opens nothing.
        - Under a stream body the boundary spans the whole drain, not just
          the call that builds the stream, so the consumer still reads
          against a live snapshot.
        - With several Navigators bound under the same tag, one snapshot is
          opened per Navigator and all of them close on exit.
        - Binds no write handle, so a mutating op placed inside has no
          transaction of its own to write through.

    Yields:
        The body's own value, unchanged.

    Example:
        app = nu.With(
            nustd.kv.memory_navigator(),
            body=Snapshot(State.counters["hits"], State.counters["misses"]),
        )
    """

    def __init__(self, *children: Nu, scope: Hashable | None = None) -> None:
        super().__init__(_wrap_body(children))
        # A field: Term.evolve (used by the bottom-up rewrite in
        # auto_flow_atomic) copies it across rebuilds. Underscore-named so the
        # public ``scope`` stays a read-only property.
        self._scope: Hashable | None = scope

    @property
    def scope(self) -> Hashable | None:
        """Shape tag for atomic routing."""
        return self._scope

    @contextmanager
    def _open(self, ctx: Context) -> Iterator[Context]:
        """Provide a snapshot, opened on first read, for the body; close it on exit."""
        snaps: list[SnapshotProtocol] = []
        try:
            yield _provide_lazy(
                ctx, SnapshotProtocol, self.scope, lambda nav: nav.storage.begin_snapshot(), snaps
            )
        finally:
            for snap in snaps:
                snap.close()


class Transaction(_CoreTransaction):
    """Runs its body inside a write transaction: all of it lands, or none of it.

    Writes buffer in the transaction and become visible to everyone else at
    the commit, which happens when the body finishes cleanly. Anything raised
    out of the body aborts instead, and the exception carries on up, so a
    half-applied write is not a state the rest of the program can observe.
    Reads inside see the transaction's own pending writes.

    Args:
        *children: the body. Several are run in order as one Sequential.
        scope: which Navigator to open the transaction against, by shape
            tag. None means the untagged one.

    Notes:
        - The transaction opens on first use, not on entry, so a body that
          never touches storage opens nothing and commits nothing.
        - On the async runtime, a storage with a writer slot (SQLite) is
          waited for on entry, without blocking the event loop, so
          concurrent coroutines queue for it instead of failing. The
          transaction itself still opens on first use, but the slot is held
          for the whole body, even one that never touches storage.
        - Under a stream body the boundary spans the whole drain, so the
          commit waits for the consumer to finish rather than firing when
          the stream is built.
        - Aborts on any BaseException, including cancellation, not only on
          Exception.
        - With several Navigators bound under the same tag, one transaction
          is opened per Navigator and each commits on its own. Atomicity is
          per storage, not across them.
        - Committing can lose to a concurrent writer. Wrap in
          ``RetryOnConflict`` where that is expected.
        - Work an interaction holds for the commit (a full text index put,
          say) runs once every transaction here has committed, and never
          after an abort.

    Yields:
        The body's own value, unchanged.

    Example:
        class State(nu.Shape):
            hits = nustd.kv.IntRef.slot()

        app = nu.With(
            nustd.kv.memory_navigator(),
            body=RetryOnConflict(Transaction(State.hits.inc())),
        )
    """

    def __init__(self, *children: Nu, scope: Hashable | None = None) -> None:
        super().__init__(_wrap_body(children))
        # See Snapshot.__init__.
        self._scope: Hashable | None = scope

    @property
    def scope(self) -> Hashable | None:
        """Shape tag for atomic routing."""
        return self._scope

    @contextmanager
    def _open(
        self,
        ctx: Context,
        *,
        slots: dict[int, WriteSlotProtocol] | None = None,
        held: _AfterCommit | None = None,
    ) -> Iterator[Context]:
        """Provide a transaction, opened on first use, for the body; commit on clean exit, abort on error.

        Args:
            ctx: the task's context.
            slots: writer slots already held, by ``id(storage)``, for the
                transactions to take over. Filled by ``_aopen``.
            held: the work to hold for the commit, left for the caller to
                run. None runs it here, once every transaction committed.
        """
        owned = slots or {}
        jobs = _AfterCommit() if held is None else held
        txns: list[TransactionProtocol] = []
        try:
            yield _provide_lazy(
                ctx.bind(_AfterCommit, jobs, *_scope_tags(self.scope)),
                TransactionProtocol,
                self.scope,
                lambda nav: _begin_transaction(nav, owned),
                txns,
            )
        except BaseException:
            for txn in txns:
                txn.abort()
            raise
        else:
            for txn in txns:
                txn.commit()
        if held is None:
            for job in jobs:
                job()

    @asynccontextmanager
    async def _aopen(self, ctx: Context) -> AsyncIterator[Context]:
        """Wait for each storage's writer slot, then run ``_open`` with the slots held.

        Each writable storage's writer slot is waited on here
        (``areserve_write_slot``), so a coroutine never blocks the loop in
        the sync begin. The
        lazy transaction takes the slot over and releases it on commit or
        abort; a slot no transaction took is released on the way out, on
        any BaseException too. A slot an enclosing Transaction holds is
        borrowed, not waited on, and left for that Transaction to release.
        A read-only storage reserves nothing. Work held for the commit runs
        after the slots are released, each awaitable awaited.
        """
        enclosing = ctx.get(_HeldWriteSlots) if ctx.has(_HeldWriteSlots) else {}
        slots = _HeldWriteSlots()
        owned: list[WriteSlotProtocol] = []
        jobs = _AfterCommit()
        try:
            for _, nav in _scope_navigators(ctx, self.scope):
                storage = nav.storage
                key = id(storage)
                if key in slots:
                    continue
                if key in enclosing:
                    slots[key] = enclosing[key]
                    continue
                if storage.read_only:
                    continue
                slots[key] = await storage.areserve_write_slot()
                owned.append(slots[key])
            with self._open(ctx.bind(_HeldWriteSlots, slots), slots=slots, held=jobs) as inner:
                yield inner
        finally:
            for slot in owned:
                slot.release()
        for job in jobs:
            done = job()
            if inspect.isawaitable(done):
                await done


def Atomic(  # noqa: N802 (factory mimics class spelling)
    *children: Nu,
    scope: Hashable | None = None,
) -> Snapshot | Transaction:
    """Brackets a body with whichever boundary its own writes call for.

    Saves the caller from having to know whether a branch mutates. It scans
    the body for a kv ref in a slot its node declares as mutating and returns
    a Transaction if it finds one, a Snapshot if it does not.

    The decision is made here, while the tree is being built, so what ends up
    in the tree is an ordinary ``Snapshot`` or ``Transaction`` node and every
    later pass sees a concrete type rather than a choice still to be made.

    Args:
        *children: the body. Several are run in order as one Sequential.
        scope: the shape tag handed to whichever bracket is chosen.

    Notes:
        - Spelled like a class because it stands in for one at every call
          site; it is a function and cannot be subclassed or matched on.
        - The scan reads declared mutation positions off the node classes,
          so it sees only writes already present in the tree at build time.
        - A write counts only where a kv ref itself sits in the mutating
          slot, as ``atomic`` and ``auto_flow_atomic`` read it. A mem write
          (``nu.let``) is no store write, and a form wrapped around a kv ref
          (``nu.Dict(ref).set_item(...)``) hides the ref: write on the ref.
        - It descends through everything, brackets included, so a write
          already covered by a nested Transaction still counts.
        - For a whole tree rather than one body, ``auto_flow_atomic`` makes
          the same decision per Flow branch.

    Example:
        app = nu.With(
            nustd.kv.memory_navigator(),
            body=Atomic(State.hits.inc()),  # a Transaction
        )
    """
    body = _wrap_body(children)
    if _has_virtuals_write(body):
        return Transaction(body, scope=scope)
    return Snapshot(body, scope=scope)


# =============================================================================
# RETRY ON CONFLICT
# =============================================================================


CONFLICT_ERRORS: tuple[type[Exception], ...] = (
    StorageTransactionConflictError,
    StorageLockTimeoutError,
)


class RetryOnConflict(Retry):
    """Re-runs its body when a storage transaction loses a race, and only then.

    Under concurrent writers a transaction that touches a hot key can fail to
    commit, or time out waiting for a lock. Neither is a real error: the work
    is still valid, it just needs doing again against fresh state. This is
    ``Retry`` with exactly those two failures selected, so everything else -
    a bug, a bad value, a missing key - still surfaces on the first try
    instead of being run four more times.

    Wrap it around the Transaction, not inside it. The retry has to re-enter
    the boundary for the second attempt to see the state that beat it.

    Args:
        body: the Term to re-run. Normally a Transaction.

    Notes:
        - Takes ``Retry``'s keyword-only tuning as well - ``max_attempts``,
          ``delay``, ``backoff``, ``jitter``, ``errors``, and the
          ``on_attempt_fail`` / ``on_success`` / ``on_fail`` hooks - with
          the same meanings.
        - The defaults differ from ``Retry``'s: five attempts rather than
          three, and a real delay with backoff and jitter, because they are
          set for hot-key contention rather than for a generic failure. The
          jitter is what stops a set of contending writers retrying in
          lockstep.
        - Passing ``errors`` replaces the conflict set entirely, so use it
          only to widen or narrow what counts as retryable.
        - Only the async path honours delay, backoff, jitter and the hooks.
          A sync run retries immediately.
        - Exhausting the attempts re-raises the last conflict, so a caller
          that must not fail needs its own ceiling above this one.

    Yields:
        The body's value from the attempt that commits.

    Example:
        app = nu.With(
            nustd.kv.memory_navigator(),
            body=RetryOnConflict(
                Transaction(State.hits.inc()),
                max_attempts=20,
            ),
        )
    """

    def __init__(
        self,
        body: Nu,
        *,
        max_attempts: IntArg = 5,
        delay: FloatArg = 0.1,
        backoff: FloatArg = 2.0,
        jitter: FloatArg = 0.5,
        errors: tuple[type[Exception], ...] | type[Exception] | None = None,
        on_attempt_fail: Nu | None = None,
        on_success: Nu | None = None,
        on_fail: Nu | None = None,
    ) -> None:
        super().__init__(
            body,
            max_attempts=max_attempts,
            delay=delay,
            backoff=backoff,
            jitter=jitter,
            errors=CONFLICT_ERRORS if errors is None else errors,
            on_attempt_fail=on_attempt_fail,
            on_success=on_success,
            on_fail=on_fail,
        )
