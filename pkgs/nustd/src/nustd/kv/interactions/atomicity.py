"""Atomic boundaries over KV storage, and the retry that makes them survivable.

The core ``Snapshot`` and ``Transaction`` brackets are shape only: they mark a
region of the tree and run the body unchanged. The versions here fill that
shape in against real storage. Each overrides one lifecycle method, ``_open``,
written as a ``@contextmanager``: it finds the Navigator on the ctx, yields the
ctx with the storage open for the body, and closes it on
the way out. ``Transaction`` also overrides ``_aopen``, so that on an event
loop it can wait for a storage's writer slot without blocking the loop.

A handle opens on first use. A bracket that wraps a body which turns out never
to touch storage opens nothing, so wrapping generously costs nothing. That is
what makes ``atomic_steps`` safe to run over a whole tree.

Brackets merge. One that opens on a storage already open around it opens
nothing: a ``Transaction`` inside a ``Transaction`` forwards to it, and a
``Snapshot`` inside either reads through it. So nested transactions are one
transaction with one commit, at the outermost. Handles are matched by storage,
not by tag (``nustd.kv.handles``).

The open handles live in the contextmanager's frame. They are never put on
``self``, because a Term is immutable and one instance is shared across every
execution of the program that holds it.

``scope`` is a plain data attribute, not part of the lifecycle: a root Shape
that says which Navigator this boundary is for. The Shape's own Navigator is
looked up first, all its shards when it has any, then the main one. It is a
field of the atom, so a tree rewrite carries it through.
"""

from __future__ import annotations

from collections.abc import MappingView
from contextlib import asynccontextmanager, contextmanager
from typing import TYPE_CHECKING

import nu
from nu.core.errors import Retry
from nu.core.flows.strategy import Sequential
from nu.core.spans import Snapshot as _CoreSnapshot
from nu.core.spans import Transaction as _CoreTransaction
from nu.lang.null import Null
from nu.lang.sentinels import UNSET, Unset
from virtuals import Navigator
from virtuals.container import ContainerNotFoundError
from virtuals.tkv.storage import (
    StorageLockTimeoutError,
    StorageTransactionConflictError,
)
from virtuals.view import Faceted, ViewBase

from ..errors import BracketError, PartialCommitError
from ..handles import Handles, Joined, OpenSnapshot, OpenTransaction, handles_of
from ..refs.base import PrimitiveRef, ViewRef


if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Callable, Hashable, Iterator, Mapping

    from nu.lang import Command, FloatArg, Flow, IntArg, Nu, Span
    from nu.lang.runtime import Context, Runtime
    from virtuals.tkv.storage import StorageProtocol, WriteSlotProtocol


__all__ = [
    "CONFLICT_ERRORS",
    "Atomic",
    "RetryOnConflict",
    "Snapshot",
    "Transaction",
    "_has_virtuals_write",
]


def _wrap_body(children: tuple[Nu, ...]) -> Nu:
    """Pack a variadic body into a single Span body slot."""
    if len(children) == 1:
        return children[0]
    return Sequential(*children)


def _has_virtuals_write(node: Nu) -> bool:
    """Whether the subtree writes a kv ref: one sits in a slot its node declares as mutating.

    The same reading ``atomic`` and ``atomic_steps`` make. A write through
    anything else (a mem ref, a form wrapping a kv ref) does not count.
    """
    return nu.tree.has_write_on_fabric(node, (ViewRef, PrimitiveRef))


def _storages(ctx: Context, scope: Hashable | None) -> dict[int, StorageProtocol]:
    """The storages ``scope`` means here, by id, found the way a ref rooted there finds its Navigator.

    Several when the Shape is split over shards; shards on one storage count once.
    """
    tags = (scope,) if scope is not None else ()
    navigators = [nav for _, nav in ctx.predicates(Navigator, *tags)]
    if not navigators:
        try:
            navigators = [ctx.get(Navigator, *tags)]
        except LookupError:
            # No Navigator of its own and no plain main one: the main shards, if any.
            navigators = [nav for _, nav in ctx.predicates(Navigator)]
            if not navigators:
                raise
    return {id(nav.storage): nav.storage for nav in navigators}


def _read_out(value: object) -> object:
    """What a bracket yields, every view in it read out: the store closes behind the bracket.

    Looks through plain lists, tuples and dicts, and turns the live keys,
    values and items of a view into a list. A value holding no view is handed
    on as it is. A container never written reads NULL, as ``extract`` has it.
    """
    if isinstance(value, ViewBase):
        try:
            return value.eager.extract() if isinstance(value, Faceted) else value.extract()  # type: ignore[attr-defined]
        except ContainerNotFoundError as err:
            if err.site != value.container.site:
                raise
            return Null(".".join(map(str, err.site[1:])))
    if isinstance(value, MappingView):
        return [_read_out(v) for v in value]
    kind = type(value)
    if kind is list or kind is tuple:
        read = [_read_out(v) for v in value]  # type: ignore[attr-defined]
        same = all(new is old for new, old in zip(read, value, strict=True))  # type: ignore[call-overload]
        return value if same else kind(read)  # type: ignore[call-arg]
    if kind is dict:
        out = {k: _read_out(v) for k, v in value.items()}  # type: ignore[attr-defined]
        return value if all(out[k] is value[k] for k in out) else out  # type: ignore[index]
    return value


class _ReadsOut:
    """A kv bracket's body slot: its value leaves read out. A stream is drained inside, so it passes."""

    def _compile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        body, *config = children

        def read_out(rt: Runtime) -> object:
            return _read_out(body(rt))

        return super()._compile(nid, (read_out, *config))  # type: ignore[misc]

    def _acompile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        body, *config = children

        async def aread_out(rt: Runtime) -> object:
            return _read_out(await body(rt))

        return super()._acompile(nid, (aread_out, *config))  # type: ignore[misc]


def _abort_all(txns: list, error: BaseException | None = None) -> None:
    """Abort every one, whatever one of them raises; the first such error is raised at the end."""
    failure: Exception | None = None
    for txn in txns:
        try:
            txn.abort(error)
        except Exception as exc:
            failure = failure or exc
    if failure is not None:
        raise failure


def _commit_all(txns: list) -> None:
    """Commit each shard's transaction; once one is lost, abort the rest.

    Raises:
        PartialCommitError: a commit was lost after another had landed.
        StorageTransactionAbortedError: a transaction inside failed. Nothing landed.
    """
    left = list(txns)
    landed = False
    try:
        for txn in txns:
            txn.check()
        while left:
            landed |= left.pop(0).commit()
    except BaseException as err:
        _abort_all(left, err)
        if landed and isinstance(err, CONFLICT_ERRORS):
            msg = "one shard lost its commit after another had landed"
            raise PartialCommitError(msg) from err
        raise


class Snapshot(_ReadsOut, _CoreSnapshot):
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
        - Inside a ``Transaction`` or another ``Snapshot`` on the same storage
          it opens nothing and reads through that one, so what is composed
          from snapshots is one consistent read.
        - Over a sharded Shape, one snapshot per shard; all close on exit.
        - Read-only: a mutating op placed inside needs a ``Transaction``.

    Yields:
        The body's own value. A live view, or one inside a list, tuple or
        dict, is read out as plain Python values: the store closes behind it.

    Example:
        app = nu.With(
            nustd.kv.memory_navigator(),
            body=Snapshot(State.counters["hits"], State.counters["misses"]),
        )
    """

    def __init__(self, *children: Nu, scope: Hashable | None = None) -> None:
        super().__init__(_wrap_body(children))
        # A field: Term.evolve (used by the bottom-up rewrite in
        # atomic_steps) copies it across rebuilds. Underscore-named so the
        # public ``scope`` stays a read-only property.
        self._scope: Hashable | None = scope

    @property
    def scope(self) -> Hashable | None:
        """Shape tag for atomic routing."""
        return self._scope

    @contextmanager
    def _open(self, ctx: Context) -> Iterator[Context]:
        """Provide a snapshot, opened on first read, for the body; close it on exit."""
        around = handles_of(ctx)
        mine = {
            key: OpenSnapshot(storage)
            for key, storage in _storages(ctx, self.scope).items()
            if around.find(storage) is None
        }
        try:
            yield ctx.bind(Handles, around.over(snapshots=mine)) if mine else ctx
        finally:
            for snapshot in mine.values():
                snapshot.close()


class Transaction(_ReadsOut, _CoreTransaction):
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
        - Inside another ``Transaction`` on the same storage it is part of
          that one: it writes through it and commits nothing. When its body
          raises, the whole transaction is lost, even if the error is caught
          before it reaches the outer one: that one then raises
          ``StorageTransactionAbortedError`` instead of committing.
        - Over a sharded Shape, one transaction per shard and each commits on
          its own: all or nothing holds per storage, not across them. A shard
          lost after another landed raises ``PartialCommitError``.
        - Committing can lose to a concurrent writer. Wrap in
          ``RetryOnConflict`` where that is expected.

    Yields:
        The body's own value, views read out as ``Snapshot`` does.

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

    #: Set (via ``evolve``) by ``atomic``: the other scopes the term writes, which
    #: have to mean the same store as this one for all of it to be one commit.
    _together: tuple[Hashable | None, ...] = ()

    def _written(self, ctx: Context) -> dict[int, StorageProtocol]:
        """The storages this transaction is on.

        Raises:
            BracketError: ``atomic`` placed it over writes that turn out to be
                in different stores.
        """
        storages = _storages(ctx, self.scope)
        for other in self._together:
            if _storages(ctx, other).keys() != storages.keys():
                names = " and ".join(
                    "the untagged store" if s is None else getattr(s, "__name__", repr(s))
                    for s in (self.scope, other)
                )
                msg = (
                    f"atomic: the term writes {names}, which are different stores; one commit "
                    "lands in one store, so bracket each write on its own"
                )
                raise BracketError(msg)
        return storages

    @contextmanager
    def _open(
        self, ctx: Context, *, slots: Mapping[int, WriteSlotProtocol] | None = None
    ) -> Iterator[Context]:
        """Open a transaction on first use, or join the one around it; commit on clean exit, abort on error.

        Args:
            ctx: the task's context.
            slots: writer slots already held, by ``id(storage)``, for the
                transactions to take over. Filled by ``_aopen``.
        """
        around = handles_of(ctx)
        opened: dict[int, OpenTransaction] = {}
        txns: list[OpenTransaction | Joined] = []
        for key, storage in self._written(ctx).items():
            outer = around.transaction(storage)
            if outer is not None:
                txns.append(Joined(outer))
            else:
                opened[key] = OpenTransaction(storage, (slots or {}).get(key))
                txns.append(opened[key])
        try:
            yield ctx.bind(Handles, around.over(transactions=opened)) if opened else ctx
        except BaseException as err:
            _abort_all(txns, err)
            raise
        else:
            _commit_all(txns)

    @asynccontextmanager
    async def _aopen(self, ctx: Context) -> AsyncIterator[Context]:
        """Wait for each storage's writer slot, then run ``_open`` with the slots held.

        Each writable storage's writer slot is waited on here
        (``areserve_write_slot``), so a coroutine never blocks the loop in
        the sync begin. The transaction takes the slot over and releases it on
        commit or abort; a slot no transaction took is released on the way
        out, on any BaseException too. A storage whose transaction is already
        open around this one is joined, so its slot is not waited on: that
        would be waiting on itself. A read-only storage reserves nothing.
        """
        around = handles_of(ctx)
        slots: dict[int, WriteSlotProtocol] = {}
        try:
            for key, storage in self._written(ctx).items():
                if storage.read_only or around.transaction(storage) is not None:
                    continue
                slots[key] = await storage.areserve_write_slot()
            with self._open(ctx, slots=slots) as inner:
                yield inner
        finally:
            for slot in slots.values():
                slot.release()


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
          slot, as ``atomic`` and ``atomic_steps`` read it. A mem write
          (``nu.let``) is no store write, and a form wrapped around a kv ref
          (``nu.Dict(ref).set_item(...)``) hides the ref: write on the ref.
        - It descends through everything, brackets included, so a write
          already covered by a nested Transaction still counts.
        - For a whole tree rather than one body, ``atomic_steps`` makes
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

    #: Set (via ``evolve``) on the ones ``atomic`` adds, which it takes off again
    #: inside a bigger ``atomic``: only the outermost commit can be lost.
    _by_atomic: bool = False

    def __init__(
        self,
        body: Nu,
        *,
        max_attempts: IntArg = 5,
        delay: FloatArg = 0.1,
        backoff: FloatArg = 2.0,
        jitter: FloatArg = 0.5,
        max_delay: FloatArg | None = None,
        errors: tuple[type[Exception], ...] | type[Exception] | Nu | Unset = UNSET,
        on_attempt_fail: Flow | Command | Span | Unset = UNSET,
        on_success: Flow | Command | Span | Unset = UNSET,
        on_fail: Flow | Command | Span | Unset = UNSET,
        except_errors: tuple[type[Exception], ...] | type[Exception] | Nu | Unset = UNSET,
    ) -> None:
        # Forwarded as given: Retry treats anything but UNSET as a hook set.
        super().__init__(
            body,
            max_attempts=max_attempts,
            delay=delay,
            backoff=backoff,
            jitter=jitter,
            max_delay=max_delay,
            errors=CONFLICT_ERRORS if errors is UNSET else errors,
            on_attempt_fail=on_attempt_fail,
            on_success=on_success,
            on_fail=on_fail,
            except_errors=except_errors,
        )
