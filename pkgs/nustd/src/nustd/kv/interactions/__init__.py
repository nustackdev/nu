"""Virtuals interactions, split by domain (item / collections / atomicity).

- ``item``: leaf-level unsafe primitive read/write/delete + container setup
  (load + store optimization internals for tree deformers).
- ``collections``: container-level unsafe scan / clear.
- ``kh57``: sampled and whole reads of an int-keyed range.
- ``ordered``: placement, moves and ends of an ordered dict.
- ``extract``: whole-container read, NULL where nothing is written.
- ``atomicity``: snapshot / transaction brackets + conflict-aware retry.
- ``search``: index a leaf as it is written, query the index with every hit
  checked against the store, a ref's logical and physical paths.
"""

from .atomicity import (
    CONFLICT_ERRORS,
    Atomic,
    RetryOnConflict,
    Snapshot,
    Transaction,
    _has_virtuals_write,
)
from .collections import ClearPrimitivesUnsafeCmd, ScanPrimitivesUnsafe
from .extract import ViewExtract
from .item import (
    InitItemCmd,
    ItemPrimitiveDeleteUnsafeCmd,
    ItemPrimitiveGetUnsafe,
    ItemPrimitiveSetCmd,
    ItemPrimitiveSetUnsafeCmd,
    ItemPrimitiveSetUnsafeParentSkipCmd,
)
from .kh57 import Kh57Range, Kh57Sample
from .ordered import (
    OrderedFirst,
    OrderedInsertAfterCmd,
    OrderedInsertBeforeCmd,
    OrderedLast,
    OrderedMoveAfterCmd,
    OrderedMoveBeforeCmd,
)
from .search import Index, IndexQuery, RefPaths, Unindex


__all__ = [
    "CONFLICT_ERRORS",
    "Atomic",
    "ClearPrimitivesUnsafeCmd",
    "Index",
    "IndexQuery",
    "InitItemCmd",
    "ItemPrimitiveDeleteUnsafeCmd",
    "ItemPrimitiveGetUnsafe",
    "ItemPrimitiveSetCmd",
    "ItemPrimitiveSetUnsafeCmd",
    "ItemPrimitiveSetUnsafeParentSkipCmd",
    "Kh57Range",
    "Kh57Sample",
    "OrderedFirst",
    "OrderedInsertAfterCmd",
    "OrderedInsertBeforeCmd",
    "OrderedLast",
    "OrderedMoveAfterCmd",
    "OrderedMoveBeforeCmd",
    "RefPaths",
    "RetryOnConflict",
    "ScanPrimitivesUnsafe",
    "Snapshot",
    "Transaction",
    "Unindex",
    "ViewExtract",
    "_has_virtuals_write",
]
