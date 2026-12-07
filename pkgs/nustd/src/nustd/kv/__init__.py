"""nustd.kv: virtuals (polymorphic views) KV-storage fabric for Nu Shapes.

Refs over virtuals views backed by a tkv snapshot / transaction.

Strings in kv can be indexed into a search fabric as they are written
(``Index``, ``Unindex``) and found again with every hit checked against the
store (``IndexQuery``).

Usage::

    from nustd.kv import IntRef, StrRef, ShapeRef, Atomic
    from nu import Context
    from nu.domains.shape import Shape

    class User(Shape):
        name = StrRef.slot()
        age = IntRef.slot()
"""

import nustd.kv._compat  # noqa: F401  (register the virtuals views with Extractable)
from nustd.kv import errors, fabrics, interactions, paths, presets, refs, tree, views
from nustd.kv.errors import BracketError, NullAddressError
from nustd.kv.interactions import (
    CONFLICT_ERRORS,
    Atomic,
    ClearPrimitivesUnsafeCmd,
    Index,
    IndexQuery,
    InitItemCmd,
    ItemPrimitiveDeleteUnsafeCmd,
    ItemPrimitiveGetUnsafe,
    ItemPrimitiveSetCmd,
    ItemPrimitiveSetUnsafeCmd,
    ItemPrimitiveSetUnsafeParentSkipCmd,
    Kh57Range,
    Kh57Sample,
    OrderedFirst,
    OrderedInsertAfterCmd,
    OrderedInsertBeforeCmd,
    OrderedLast,
    OrderedMoveAfterCmd,
    OrderedMoveBeforeCmd,
    RefPaths,
    RetryOnConflict,
    ScanPrimitivesUnsafe,
    Snapshot,
    Transaction,
    Unindex,
)
from nustd.kv.paths import ValuePathSer, ViewPathSer
from nustd.kv.presets import (
    inmem_observer,
    lmdb_navigator,
    lmdb_navigator_redis,
    memory_navigator,
    memory_storage,
    proxy_observer,
    redis_observer,
    rocksdb_navigator,
    rocksdb_navigator_redis,
    rocksdb_storage,
    rocksdb_storage_redis,
    served_observer,
    sqlite_navigator,
    sqlite_navigator_redis,
)
from nustd.kv.refs import (
    BoolRef,
    BytesRef,
    DictRef,
    FloatRef,
    IntRef,
    Kh57Ref,
    ListRef,
    LogDictRef,
    MSourceRef,
    ObjectRef,
    OrderedDictRef,
    PointRef,
    PrimitiveDictRef,
    PrimitiveFrozenSetRef,
    PrimitiveListRef,
    PrimitiveSetRef,
    PrimitiveTupleRef,
    RingRef,
    SetRef,
    ShapeRef,
    StrRef,
)
from nustd.kv.tree import atomic, auto_flow_atomic


__all__ = [  # noqa: RUF022
    # Submodules
    "errors",
    "fabrics",
    "interactions",
    "paths",
    "presets",
    "refs",
    "tree",
    "views",
    # Interactions: Item
    "InitItemCmd",
    "ItemPrimitiveGetUnsafe",
    "ItemPrimitiveSetUnsafeCmd",
    "ItemPrimitiveSetUnsafeParentSkipCmd",
    "ItemPrimitiveDeleteUnsafeCmd",
    "ItemPrimitiveSetCmd",
    # Interactions: Collection
    "ClearPrimitivesUnsafeCmd",
    "ScanPrimitivesUnsafe",
    # Interactions: kh57
    "Kh57Sample",
    "Kh57Range",
    # Interactions: ordered
    "OrderedInsertBeforeCmd",
    "OrderedInsertAfterCmd",
    "OrderedMoveAfterCmd",
    "OrderedMoveBeforeCmd",
    "OrderedFirst",
    "OrderedLast",
    # Interactions: ring
    # Interactions: Atomicity
    "Atomic",
    "Snapshot",
    "Transaction",
    "RetryOnConflict",
    "CONFLICT_ERRORS",
    # Interactions: Search
    "Index",
    "Unindex",
    "IndexQuery",
    "RefPaths",
    # Tree
    "atomic",
    "auto_flow_atomic",
    # Errors
    "BracketError",
    "NullAddressError",
    # Paths
    "ValuePathSer",
    "ViewPathSer",
    # Presets - imperative (context managers)
    "memory_storage",
    "rocksdb_storage_redis",
    "rocksdb_storage",
    # Presets - bracket-form (drop into nu.With(...))
    "inmem_observer",
    "lmdb_navigator",
    "lmdb_navigator_redis",
    "memory_navigator",
    "proxy_observer",
    "redis_observer",
    "rocksdb_navigator_redis",
    "rocksdb_navigator",
    "served_observer",
    "sqlite_navigator",
    "sqlite_navigator_redis",
    # Refs: leaves
    "BoolRef",
    "BytesRef",
    "FloatRef",
    "IntRef",
    "ObjectRef",
    "StrRef",
    # Refs: containers
    "DictRef",
    "Kh57Ref",
    "ListRef",
    "LogDictRef",
    "RingRef",
    "OrderedDictRef",
    "SetRef",
    "ShapeRef",
    # Refs: read-only
    "PointRef",
    # Refs: whole-blob compound (primitives)
    "PrimitiveDictRef",
    "PrimitiveFrozenSetRef",
    "PrimitiveListRef",
    "PrimitiveSetRef",
    "PrimitiveTupleRef",
    # Refs: stored Nu programs (prog)
    "MSourceRef",
]
