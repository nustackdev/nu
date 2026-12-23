"""What is open on each storage: how a kv ref finds the handle a bracket opened for it.

A bracket's scope is a label, a root Shape. Which storage that label means is
known only when the program runs: the Navigator bound under the Shape, one of
its shards, or the main Navigator when the Shape has none of its own. So a
handle is kept by **storage**, never by label. A bracket records what it opened
in a :class:`Handles` map on the Context; a ref resolves its Navigator and
takes the handle open on that Navigator's storage.

Merging follows from it. A ``Transaction`` opening on a storage that already
has one open around it records nothing new and forwards to it
(:class:`Joined`), so nested transactions are one transaction and one commit,
whatever labels they carry. A ``Snapshot`` inside a transaction, or inside
another snapshot, on the same storage reads through that one.

One transaction is all or nothing. When the body of a joined one raises, the
transaction it joined is marked failed, and it does not commit even if the
error was caught on the way up: what the failed part wrote is still in it.

Handles open on first use. They live in the bracket's own frame, reached here
through the Context the body runs on, never on a Term.
"""

from __future__ import annotations

import threading
from typing import TYPE_CHECKING

from virtuals.tkv.storage import (
    StorageLockTimeoutError,
    StorageTransactionAbortedError,
    StorageTransactionConflictError,
)


if TYPE_CHECKING:
    from collections.abc import Mapping

    from nu.lang.runtime import Context
    from virtuals.tkv.storage import (
        SnapshotProtocol,
        StorageProtocol,
        TransactionProtocol,
        WriteSlotProtocol,
    )


__all__ = ["Handles", "Joined", "OpenSnapshot", "OpenTransaction", "handles_of"]


_RETRYABLE = (StorageTransactionConflictError, StorageLockTimeoutError)


class _Open:
    """A handle on one storage, begun on first use, once however many threads ask."""

    __slots__ = ("_ended", "_handle", "_lock", "storage")

    def __init__(self, storage: StorageProtocol) -> None:
        self.storage = storage
        self._handle: object | None = None
        self._lock = threading.Lock()
        self._ended = False

    @property
    def live(self) -> bool:
        """Whether the bracket that owns this handle is still open."""
        return not self._ended

    def get(self) -> object:
        """The storage's handle, begun now if nothing used it yet."""
        if self._handle is None:
            with self._lock:
                if self._handle is None:
                    self._handle = self._begin()
        return self._handle

    def _begin(self) -> object:
        raise NotImplementedError


class OpenSnapshot(_Open):
    """The snapshot a ``Snapshot`` bracket holds on one storage."""

    __slots__ = ()

    def _begin(self) -> SnapshotProtocol:
        return self.storage.begin_snapshot()

    def close(self) -> None:
        """End it; a snapshot nothing read was never begun."""
        self._ended = True
        if self._handle is not None:
            self._handle.close()  # type: ignore[attr-defined]


class OpenTransaction(_Open):
    """The transaction the outermost ``Transaction`` holds on one storage: the only one that commits.

    Args:
        storage: the storage it is on.
        slot: that storage's writer slot when it was reserved up front; the
            transaction takes it over when it begins.
    """

    __slots__ = ("_slot", "failed")

    def __init__(self, storage: StorageProtocol, slot: WriteSlotProtocol | None = None) -> None:
        super().__init__(storage)
        self._slot = slot
        self.failed: BaseException | None = None
        """What a transaction joined to this one raised, whether or not it was caught since."""

    def _begin(self) -> TransactionProtocol:
        slot = self._slot
        if slot is not None and slot.held:
            return self.storage.begin_transaction(write_slot=slot)
        return self.storage.begin_transaction()

    def check(self) -> None:
        """Refuse to commit when a transaction joined to this one failed.

        Raises:
            StorageTransactionAbortedError: caused by the error that was caught.
                A conflict is raised as itself, so the retry around the whole
                transaction still sees it.
        """
        if self.failed is None:
            return
        if isinstance(self.failed, _RETRYABLE):
            raise self.failed
        msg = (
            "a transaction inside this one failed and its error was caught; "
            "they are one transaction, so nothing of it is kept"
        )
        raise StorageTransactionAbortedError(msg) from self.failed

    def commit(self) -> bool:
        """Commit; whether there was anything to commit."""
        self._ended = True
        if self._handle is None:
            return False
        self._handle.commit()  # type: ignore[attr-defined]
        return True

    def abort(self, error: BaseException | None = None) -> None:
        """Drop everything written."""
        del error
        self._ended = True
        if self._handle is not None:
            self._handle.abort()  # type: ignore[attr-defined]


class Joined:
    """A ``Transaction`` inside another on the same storage: forwards to it, commits nothing."""

    __slots__ = ("_outer",)

    def __init__(self, outer: OpenTransaction) -> None:
        self._outer = outer

    def check(self) -> None:
        """Nothing to refuse: the outer transaction checks when it commits."""

    def commit(self) -> bool:
        """Leave the commit to the outer transaction."""
        return False

    def abort(self, error: BaseException | None = None) -> None:
        """Mark the outer transaction failed: what this one wrote is in it."""
        if self._outer.failed is None:
            self._outer.failed = error


class Handles:
    """The handles open around a body, by storage. Immutable: a bracket binds a new one for its body.

    Bound on the Context under its own class. A handle whose bracket is over
    reads as not there, so work that runs on later opens its own.
    """

    __slots__ = ("_snapshots", "_transactions")

    def __init__(
        self,
        transactions: Mapping[int, OpenTransaction] | None = None,
        snapshots: Mapping[int, OpenSnapshot] | None = None,
    ) -> None:
        self._transactions = dict(transactions or {})
        self._snapshots = dict(snapshots or {})

    def transaction(self, storage: StorageProtocol) -> OpenTransaction | None:
        """The transaction open on ``storage``, or None."""
        held = self._transactions.get(id(storage))
        return held if held is not None and held.live else None

    def find(self, storage: StorageProtocol) -> OpenTransaction | OpenSnapshot | None:
        """What a ref living in ``storage`` goes through: its transaction, else its snapshot, else None."""
        held = self.transaction(storage)
        if held is not None:
            return held
        snapshot = self._snapshots.get(id(storage))
        return snapshot if snapshot is not None and snapshot.live else None

    def over(
        self,
        *,
        transactions: Mapping[int, OpenTransaction] | None = None,
        snapshots: Mapping[int, OpenSnapshot] | None = None,
    ) -> Handles:
        """These handles with ``transactions`` and ``snapshots`` opened on top."""
        return Handles(
            {**self._transactions, **(transactions or {})},
            {**self._snapshots, **(snapshots or {})},
        )


def handles_of(ctx: Context) -> Handles:
    """The handles open around whatever runs on ``ctx``."""
    return ctx.get(Handles) if ctx.has(Handles) else Handles()
