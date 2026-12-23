"""The errors kv raises on its own: a bad address, and a term no bracket fits.

Everything else a kv read or write can raise comes from the layer that found
it: Python's ``KeyError`` for a key that is not there, the storage's own
errors for a lost commit.
"""

from __future__ import annotations

from virtuals.tkv.storage import StorageTransactionError


__all__ = [
    "BracketError",
    "NullAddressError",
    "PartialCommitError",
]


class NullAddressError(LookupError):
    """A read, a write or a watch under a ref path with a NULL segment.

    A segment is NULL when the key it was given read nothing, eg an id looked
    up in an index that has no entry for it. The path then addresses nothing,
    so any access through it raises this, and nothing is read or written.
    Branch on the key first: ``If(IsNull(key), NullForm.create(), ...)``.

    Example:
        State.rows[Index.by_key["gone"]].count  # raises this
        State.rows[Index.by_key["gone"]].count.set(1)  # raises this
    """


class BracketError(ValueError):
    """``atomic`` was handed a term that writes two stores, which no one commit can cover.

    Raised when it runs, before anything is read or written: a Shape is only a
    label, and which store it means is known then. Two Shapes on one store are
    one commit and fine. Two stores are two commits: bracket each write on its
    own.
    """


class PartialCommitError(StorageTransactionError):
    """A transaction over several shards lost one shard's commit after another had landed.

    One commit covers one shard, so the shards already committed stay
    committed and the rest were aborted. Never retried: a rerun would apply
    the landed writes twice. The lost commit is its cause.
    """
