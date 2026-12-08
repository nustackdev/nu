"""One call that stands up a whole storage stack, in either of two forms.

A working KV fabric is six things bound together: a Codec, a Transport, a
Publisher, an Observer, a Storage and a Navigator. Writing that out by hand is
six lines that are the same six lines every time, in an order that matters,
with a ``publisher_type=`` on the Storage that has to agree with the Publisher
above it. The presets here are those lines, already correct, named after the
backend they stand up.

The ``*_navigator`` and ``*_observer`` functions return a ``With`` bracket
composed of ``Provide`` peers. It drops straight into a tree as the fabric a
program runs against, and being an ordinary bracket it gets bind order and
LIFO teardown for free::

    app = nu.With(nustd.kv.rocksdb_navigator(".db"), body=program)

The ``*_storage`` functions are the other form: plain context managers handing
back a live ``StorageProtocol``, for wiring a Context by hand rather than
through the tree. The two forms are independent; neither is built on the other.

Every navigator preset takes ``tags``, folded onto every binding it makes:
Codec, Transport, Publisher, Observer, Storage and Navigator alike. That is how
a shard names itself: bind one preset per shard under its own tag, and a Ref
carrying that scope routes to the whole stack, reactivity included.

The ``_redis`` variants swap the in-process Publisher and Observer for Redis
ones, which is what makes change notifications cross process boundaries. The
plain variants keep everything in-process and need nothing running.

``inmem_observer`` and ``redis_observer`` bind the listening half alone, for an
actor that reacts to changes without owning a storage of its own.

``served_observer`` and ``proxy_observer`` are the other way to cross a process
boundary, over a socket rather than Redis. The process holding the storage
serves its observer; the process holding a proxied Navigator binds it and hears
the writes it did not make.
"""

from __future__ import annotations

from contextlib import contextmanager
from typing import TYPE_CHECKING

from nu.lang.sentinels import UNSET, Unset


if TYPE_CHECKING:
    from collections.abc import Generator, Sequence

    from nu.context import With
    from nu.lang import BoolArg, DictArg, FloatArg, IntArg, NoneArg, Nu, StrArg
    from virtuals.tkv.storage import StorageProtocol


__all__ = [
    "inmem_observer",
    "lmdb_navigator",
    "lmdb_navigator_redis",
    "lmdb_storage",
    "memory_navigator",
    "memory_storage",
    "proxy_observer",
    "redis_observer",
    "rocksdb_navigator",
    "rocksdb_navigator_redis",
    "rocksdb_storage",
    "rocksdb_storage_redis",
    "served_observer",
    "sqlite_navigator",
    "sqlite_navigator_redis",
    "sqlite_storage",
]


def _given(**kwargs: object) -> dict[str, object]:
    """The kwargs a caller gave: an UNSET one is left out, so the fabric's own default applies."""
    return {k: v for k, v in kwargs.items() if v is not UNSET}


@contextmanager
def memory_storage() -> Generator[StorageProtocol, None, None]:
    """Create in-memory storage with no-op codec and in-memory publisher.

    No persistence, no serialization: Python objects stored as-is.
    Useful for testing, prototyping, and ephemeral service handles.

    Yields:
        Configured in-memory storage instance
    """
    from virtuals.codecs import NoOpCodec
    from virtuals.publishers.mem import InMemoryPublisher
    from virtuals.storages.mem import InMemoryStorage
    from virtuals.tkv.transport import InMemoryTransport

    transport = InMemoryTransport()
    with (
        InMemoryPublisher(transport=transport) as publisher,
        InMemoryStorage(
            codec=NoOpCodec(),
            publisher=publisher,
        ) as storage,
    ):
        yield storage


@contextmanager
def lmdb_storage(
    path: str,
    read_only: bool = False,
    map_size: int = 10 * 1024 * 1024 * 1024,
    max_readers: int = 126,
    subdir: bool = True,
    sync: bool = True,
) -> Generator[StorageProtocol, None, None]:
    """Create LMDB storage with binary codec and in-memory publisher.

    Args:
        path: Path to LMDB env (directory if subdir=True, file otherwise).
        read_only: Open the environment read-only.
        map_size: Maximum on-disk size in bytes. Default 10 GiB.
        max_readers: Maximum concurrent reader slots.
        subdir: If True, treat `path` as a directory; if False, as the env file.
        sync: If True, fsync data pages after each commit.

    Yields:
        Configured LMDB storage instance.
    """
    from virtuals.codecs import BinaryCodec
    from virtuals.publishers.mem import InMemoryPublisher
    from virtuals.storages.lmdb import LMDBStorage
    from virtuals.tkv.transport import InMemoryTransport

    transport = InMemoryTransport()
    with (
        InMemoryPublisher(transport=transport) as publisher,
        LMDBStorage(
            path=path,
            codec=BinaryCodec(),
            publisher=publisher,
            read_only=read_only,
            map_size=map_size,
            max_readers=max_readers,
            subdir=subdir,
            sync=sync,
        ) as storage,
    ):
        yield storage


@contextmanager
def sqlite_storage(
    path: str,
    read_only: bool = False,
    synchronous: str = "NORMAL",
    busy_timeout: float = 60.0,
    mmap_size: int | None = None,
) -> Generator[StorageProtocol, None, None]:
    """Create SQLite storage with binary codec and in-memory publisher.

    Args:
        path: Path to the database file.
        read_only: Open the file read-only (snapshots only).
        synchronous: ``PRAGMA synchronous``. NORMAL skips the fsync per commit.
        busy_timeout: Seconds a writer waits for the write lock.
        mmap_size: Bytes of the file to read through a memory map.

    Yields:
        Configured SQLite storage instance.
    """
    from virtuals.codecs import BinaryCodec
    from virtuals.publishers.mem import InMemoryPublisher
    from virtuals.storages.sqlite import SQLiteStorage
    from virtuals.tkv.transport import InMemoryTransport

    transport = InMemoryTransport()
    with (
        InMemoryPublisher(transport=transport) as publisher,
        SQLiteStorage(
            path=path,
            codec=BinaryCodec(),
            publisher=publisher,
            read_only=read_only,
            synchronous=synchronous,
            busy_timeout=busy_timeout,
            mmap_size=mmap_size,
        ) as storage,
    ):
        yield storage


@contextmanager
def rocksdb_storage(
    path: str,
    read_only: bool = False,
    secondary_path: str | None = None,
    secondary_refresh_interval: float | None = 0.01,
) -> Generator[StorageProtocol, None, None]:
    """Create RocksDB storage with binary codec and in-memory publisher.

    Args:
        path: Path to RocksDB database directory
        read_only: Open database in read-only mode
        secondary_path: Path to secondary RocksDB instance
        secondary_refresh_interval: Interval in seconds for background
            try_catch_up_with_primary on secondary DBs. None disables.

    Yields:
        Configured RocksDB storage instance
    """
    from virtuals.codecs import BinaryCodec
    from virtuals.publishers.mem import InMemoryPublisher
    from virtuals.storages.rocksdb import RocksDBStorage
    from virtuals.tkv.transport import InMemoryTransport

    transport = InMemoryTransport()
    with (
        InMemoryPublisher(transport=transport) as publisher,
        RocksDBStorage(
            path=path,
            codec=BinaryCodec(),
            publisher=publisher,
            read_only=read_only,
            secondary_path=secondary_path,
            secondary_refresh_interval=secondary_refresh_interval,
        ) as storage,
    ):
        yield storage


@contextmanager
def rocksdb_storage_redis(
    path: str,
    read_only: bool = False,
    secondary_path: str | None = None,
    secondary_refresh_interval: float | None = 0.01,
    redis_url: str = "redis://localhost:6379",
    channel_prefix: str = "nu",
) -> Generator[StorageProtocol, None, None]:
    """Create RocksDB storage with binary codec and Redis publisher.

    Args:
        path: Path to RocksDB database directory
        read_only: Permissions
        secondary_path: Open as secondary rocksdb storage
        secondary_refresh_interval: Interval in seconds for background
            try_catch_up_with_primary on secondary DBs. None disables.
        redis_url: Redis service url
        channel_prefix: Redis channel prefix

    Yields:
        Configured RocksDB storage instance
    """
    from virtuals.codecs import BinaryCodec
    from virtuals.publishers.redis_pubsub import RedisPublisher
    from virtuals.storages.rocksdb import RocksDBStorage

    with (
        RedisPublisher(
            redis_url=redis_url,
            channel_prefix=channel_prefix,
        ) as publisher,
        RocksDBStorage(
            path=path,
            codec=BinaryCodec(),
            publisher=publisher,
            read_only=read_only,
            secondary_path=secondary_path,
            secondary_refresh_interval=secondary_refresh_interval,
        ) as storage,
    ):
        yield storage


# =========================================================================
# Bracket-form presets: drop into a ``nu.With(...)`` tree.
#
# Each factory returns a single ``With`` bracket that peers ``Provide``s the
# whole Codec + Transport + Publisher + Observer + Storage (+ Navigator)
# stack. Same order and LIFO teardown as a hand-written
# ``With(Provide(Codec, ...), Provide(InMemoryTransport, ...), ...)``.
#
# ``tags=`` folds onto all six bindings, and each fabric is handed the same
# tags for its own ctx lookups (``storage_tags=``, ``codec_tags=``,
# ``publisher_tags=``, ``transport_tags=``), so a shard is one self-contained
# stack rather than a tagged storage sitting on shared untagged machinery.
#
# Every value argument (path, flags, sizes, urls) may be a term: ``Provide``
# evaluates its kwargs on entry. An option left out is no kwarg at all, so
# the fabric's own default applies.
# =========================================================================


def memory_navigator(
    *,
    tags: Sequence[object] = (),
) -> With:
    """Stands up a whole in-memory storage stack, gone when the process ends.

    Nothing is serialized and nothing is written: the codec is a no-op, so
    Python objects are held as themselves. That makes it the fastest backend
    and the only one where a stored value is identical, not merely equal, to
    what went in. Reach for it in tests, examples, and anywhere the state is
    meant to die with the process.

    Args:
        tags: shape tags folded onto every binding this makes, so a sharded
            program can name this stack. Empty binds it as the default that
            untagged Refs resolve to.

    Notes:
        - Binds the full stack: Codec, Transport, Publisher, Observer,
          Storage and Navigator, in that order, tearing down LIFO.
        - Change notification works, but only within the process.
        - Values are not copied on the way in or out, so mutating a stored
          object mutates what a later read returns.

    Example:
        app = nu.With(nustd.kv.memory_navigator(), body=program)
    """
    from nu.context import Provide, With
    from nustd.kv.fabrics import (
        Codec,
        InMemoryObserver,
        InMemoryPublisher,
        InMemoryStorage,
        InMemoryTransport,
        Navigator,
        noop_kwargs,
    )

    tags = tuple(tags)
    return With(
        Provide(Codec, kwargs=noop_kwargs(), tags=tags),
        Provide(InMemoryTransport, kwargs={}, tags=tags),
        Provide(InMemoryPublisher, kwargs={"transport_tags": tags}, tags=tags),
        Provide(InMemoryObserver, kwargs={"transport_tags": tags}, tags=tags),
        Provide(
            InMemoryStorage,
            kwargs={"codec_tags": tags, "publisher_tags": tags},
            tags=tags,
        ),
        Provide(
            Navigator,
            kwargs={"storage_type": InMemoryStorage, "storage_tags": tags},
            tags=tags,
        ),
    )


def rocksdb_navigator(
    path: StrArg,
    *,
    tags: Sequence[object] = (),
    read_only: BoolArg = False,
    secondary_path: StrArg | Unset = UNSET,
    secondary_refresh_interval: FloatArg | NoneArg | Unset = UNSET,
    disable_wal: BoolArg = False,
    options: DictArg[str, object] | Unset = UNSET,
) -> With:
    """Stands up a persistent RocksDB stack with in-process change notification.

    The default choice for anything that has to survive a restart. Values are
    pickled through the binary codec, writes are transactional, and the whole
    thing needs nothing running beside it. Change notifications reach only
    listeners in this process; for cross-process, see
    ``rocksdb_navigator_redis``.

    Args:
        path: the database directory. Created if it is not there.
        tags: shape tags folded onto every binding this makes, so a sharded
            program can name this stack.
        read_only: open without taking the write lock, so several processes
            can read the same database at once. Writes will fail.
        secondary_path: open as a secondary instance, tailing the primary at
            ``path`` and keeping its own state under this directory. Reads
            are live-ish, writes are not possible. Left out, a primary.
        secondary_refresh_interval: the shortest gap, in seconds, between
            catch-ups with the primary. Catch-up runs lazily when a snapshot
            opens and the last one is older than this. 0 catches up on every
            snapshot; None never does, leaving freshness to the caller.
            Left out, the storage's own default, 0.01.
        disable_wal: skip the write-ahead log. Faster, and a crash loses
            whatever had not been flushed.
        options: raw RocksDB options, merged over the defaults. Left out,
            the defaults alone.

    Notes:
        - Binds the full stack: Codec, Transport, Publisher, Observer,
          Storage and Navigator, in that order, tearing down LIFO.
        - Only one process at a time may hold the database for writing.
          Fan reads out with ``read_only`` or ``secondary_path``.
        - Values go through pickle, so anything stored has to be picklable
          and a class rename can strand old data.

    Example:
        app = nu.With(nustd.kv.rocksdb_navigator(".dbcounter"), body=program)
    """
    from nu.context import Provide, With
    from nustd.kv.fabrics import (
        Codec,
        InMemoryObserver,
        InMemoryPublisher,
        InMemoryTransport,
        Navigator,
        RocksDBStorage,
        binary_kwargs,
    )

    tags = tuple(tags)
    return With(
        Provide(Codec, kwargs=binary_kwargs(), tags=tags),
        Provide(InMemoryTransport, kwargs={}, tags=tags),
        Provide(InMemoryPublisher, kwargs={"transport_tags": tags}, tags=tags),
        Provide(InMemoryObserver, kwargs={"transport_tags": tags}, tags=tags),
        Provide(
            RocksDBStorage,
            kwargs={
                "path": path,
                "codec_tags": tags,
                "publisher_tags": tags,
                "read_only": read_only,
                "disable_wal": disable_wal,
                **_given(
                    secondary_path=secondary_path,
                    secondary_refresh_interval=secondary_refresh_interval,
                    options=options,
                ),
            },
            tags=tags,
        ),
        Provide(
            Navigator,
            kwargs={"storage_type": RocksDBStorage, "storage_tags": tags},
            tags=tags,
        ),
    )


def rocksdb_navigator_redis(
    path: StrArg,
    *,
    tags: Sequence[object] = (),
    read_only: BoolArg = False,
    secondary_path: StrArg | Unset = UNSET,
    secondary_refresh_interval: FloatArg | NoneArg | Unset = UNSET,
    disable_wal: BoolArg = False,
    options: DictArg[str, object] | Unset = UNSET,
    redis_url: StrArg = "redis://localhost:6379",
    channel_prefix: StrArg = "nu",
) -> With:
    """Stands up a persistent RocksDB stack whose changes reach other processes.

    Same storage as ``rocksdb_navigator``; what differs is who hears about a
    write. The in-process Publisher and Observer are replaced by Redis ones,
    so a change made here wakes a reactive program running somewhere else.
    That is the shape for a writer process plus a fleet of readers reacting
    to it.

    Args:
        path: the database directory. Created if it is not there.
        tags: shape tags folded onto every binding this makes, so a sharded
            program can name this stack.
        read_only: open without taking the write lock. Writes will fail.
        secondary_path: open as a secondary instance, tailing the primary at
            ``path`` and keeping its own state under this directory. Left
            out, a primary.
        secondary_refresh_interval: the shortest gap, in seconds, between
            catch-ups with the primary. Catch-up runs lazily when a snapshot
            opens and the last one is older than this. 0 catches up on every
            snapshot; None never does, leaving freshness to the caller.
            Left out, the storage's own default, 0.01.
        disable_wal: skip the write-ahead log. Faster, and a crash loses
            whatever had not been flushed.
        options: raw RocksDB options, merged over the defaults. Left out,
            the defaults alone.
        redis_url: where the Redis carrying the notifications lives.
        channel_prefix: namespaces the pub/sub channels, so two unrelated
            deployments can share one Redis without hearing each other.

    Notes:
        - Binds Codec, Publisher, Observer, Storage and Navigator. No
          Transport: the Redis pair does not need one.
        - Redis has to be reachable when the bracket sets up, and a program
          bound to it fails at setup rather than at the first write.
        - Notifications only. The data still lives in RocksDB, so Redis
          going down costs change delivery, not storage.
        - Every writer and every listener must agree on ``channel_prefix``
          or the notifications go nowhere visible.

    Example:
        app = nu.With(
            nustd.kv.rocksdb_navigator_redis(".db", redis_url="redis://cache:6379"),
            body=program,
        )
    """
    from nu.context import Provide, With
    from nustd.kv.fabrics import (
        Codec,
        Navigator,
        RedisObserver,
        RedisPublisher,
        RocksDBStorage,
        binary_kwargs,
    )

    tags = tuple(tags)
    return With(
        Provide(Codec, kwargs=binary_kwargs(), tags=tags),
        Provide(
            RedisPublisher,
            kwargs={"redis_url": redis_url, "channel_prefix": channel_prefix},
            tags=tags,
        ),
        Provide(
            RedisObserver,
            kwargs={"redis_url": redis_url, "channel_prefix": channel_prefix},
            tags=tags,
        ),
        Provide(
            RocksDBStorage,
            kwargs={
                "path": path,
                "publisher_type": RedisPublisher,
                "codec_tags": tags,
                "publisher_tags": tags,
                "read_only": read_only,
                "disable_wal": disable_wal,
                **_given(
                    secondary_path=secondary_path,
                    secondary_refresh_interval=secondary_refresh_interval,
                    options=options,
                ),
            },
            tags=tags,
        ),
        Provide(
            Navigator,
            kwargs={"storage_type": RocksDBStorage, "storage_tags": tags},
            tags=tags,
        ),
    )


def lmdb_navigator(
    path: StrArg,
    *,
    tags: Sequence[object] = (),
    read_only: BoolArg = False,
    map_size: IntArg = 10 * 1024 * 1024 * 1024,
    max_readers: IntArg = 126,
    subdir: BoolArg = True,
    sync: BoolArg = True,
) -> With:
    """Stands up a persistent LMDB stack with in-process change notification.

    LMDB is a memory-mapped B-tree: reads are cheap and lock-free, and many
    readers can share an environment with a writer without blocking it. What
    it asks in return is that you size the map up front, since ``map_size`` is
    a ceiling the database cannot grow past at run time.

    Args:
        path: the environment. A directory when ``subdir`` is true, the env
            file itself when it is not.
        tags: shape tags folded onto every binding this makes, so a sharded
            program can name this stack.
        read_only: open the environment read-only.
        map_size: the ceiling on the database, in bytes. Reserved as
            address space rather than allocated, so a generous value costs
            little. Defaults to 10 GiB.
        max_readers: how many reader slots the environment holds. A reader
            past the ceiling fails rather than waits.
        subdir: whether ``path`` names a directory or the env file.
        sync: fsync after each commit. Turning it off is faster and puts
            recent commits at risk in a crash.

    Notes:
        - Binds the full stack: Codec, Transport, Publisher, Observer,
          Storage and Navigator, in that order, tearing down LIFO.
        - Values go through pickle, so anything stored has to be picklable.
        - Exceeding ``map_size`` is a hard failure on write, not a resize.

    Example:
        app = nu.With(nustd.kv.lmdb_navigator(".dblmdb"), body=program)
    """
    from nu.context import Provide, With
    from nustd.kv.fabrics import (
        Codec,
        InMemoryObserver,
        InMemoryPublisher,
        InMemoryTransport,
        LMDBStorage,
        Navigator,
        binary_kwargs,
    )

    tags = tuple(tags)
    return With(
        Provide(Codec, kwargs=binary_kwargs(), tags=tags),
        Provide(InMemoryTransport, kwargs={}, tags=tags),
        Provide(InMemoryPublisher, kwargs={"transport_tags": tags}, tags=tags),
        Provide(InMemoryObserver, kwargs={"transport_tags": tags}, tags=tags),
        Provide(
            LMDBStorage,
            kwargs={
                "path": path,
                "codec_tags": tags,
                "publisher_tags": tags,
                "read_only": read_only,
                "map_size": map_size,
                "max_readers": max_readers,
                "subdir": subdir,
                "sync": sync,
            },
            tags=tags,
        ),
        Provide(
            Navigator,
            kwargs={"storage_type": LMDBStorage, "storage_tags": tags},
            tags=tags,
        ),
    )


def lmdb_navigator_redis(
    path: StrArg,
    *,
    tags: Sequence[object] = (),
    read_only: BoolArg = False,
    map_size: IntArg = 10 * 1024 * 1024 * 1024,
    max_readers: IntArg = 126,
    subdir: BoolArg = True,
    sync: BoolArg = True,
    redis_url: StrArg = "redis://localhost:6379",
    channel_prefix: StrArg = "nu",
) -> With:
    """Stands up a persistent LMDB stack whose changes reach other processes.

    Same storage as ``lmdb_navigator``; the in-process Publisher and Observer
    are replaced by Redis ones, so a write here wakes a reactive program in
    another process.

    Args:
        path: the environment. A directory when ``subdir`` is true, the env
            file itself when it is not.
        tags: shape tags folded onto every binding this makes, so a sharded
            program can name this stack.
        read_only: open the environment read-only.
        map_size: the ceiling on the database, in bytes. Defaults to 10 GiB.
        max_readers: how many reader slots the environment holds.
        subdir: whether ``path`` names a directory or the env file.
        sync: fsync after each commit.
        redis_url: where the Redis carrying the notifications lives.
        channel_prefix: namespaces the pub/sub channels, so two unrelated
            deployments can share one Redis without hearing each other.

    Notes:
        - Binds Codec, Publisher, Observer, Storage and Navigator. No
          Transport: the Redis pair does not need one.
        - Redis has to be reachable when the bracket sets up.
        - Defaults to the ``"nu"`` channel prefix, like every Redis preset.
          Two stacks meant to stay apart on one Redis need their own.

    Example:
        app = nu.With(
            nustd.kv.lmdb_navigator_redis(".dblmdb", redis_url="redis://cache:6379"),
            body=program,
        )
    """
    from nu.context import Provide, With
    from nustd.kv.fabrics import (
        Codec,
        LMDBStorage,
        Navigator,
        RedisObserver,
        RedisPublisher,
        binary_kwargs,
    )

    tags = tuple(tags)
    return With(
        Provide(Codec, kwargs=binary_kwargs(), tags=tags),
        Provide(
            RedisPublisher,
            kwargs={"redis_url": redis_url, "channel_prefix": channel_prefix},
            tags=tags,
        ),
        Provide(
            RedisObserver,
            kwargs={"redis_url": redis_url, "channel_prefix": channel_prefix},
            tags=tags,
        ),
        Provide(
            LMDBStorage,
            kwargs={
                "path": path,
                "publisher_type": RedisPublisher,
                "codec_tags": tags,
                "publisher_tags": tags,
                "read_only": read_only,
                "map_size": map_size,
                "max_readers": max_readers,
                "subdir": subdir,
                "sync": sync,
            },
            tags=tags,
        ),
        Provide(
            Navigator,
            kwargs={"storage_type": LMDBStorage, "storage_tags": tags},
            tags=tags,
        ),
    )


def sqlite_navigator(
    path: StrArg,
    *,
    tags: Sequence[object] = (),
    read_only: BoolArg = False,
    synchronous: StrArg = "NORMAL",
    busy_timeout: FloatArg = 60.0,
    mmap_size: IntArg | Unset = UNSET,
    cache_size: IntArg | Unset = UNSET,
    pragmas: DictArg[str, object] | Unset = UNSET,
) -> With:
    """Stands up a persistent SQLite stack with in-process change notification.

    One database file in WAL mode, needing nothing outside the standard
    library. Many processes can open the same file and write it directly:
    writers take turns on one file lock, readers never wait for a writer, and
    a snapshot is a fixed view for as long as it stays open. The lock is an OS
    file lock, so a process that dies mid-transaction releases it and leaves
    nothing half-written behind.

    Args:
        path: the database file. Its ``-wal`` and ``-shm`` companions are
            kept next to it.
        tags: shape tags folded onto every binding this makes, so a sharded
            program can name this stack.
        read_only: open the file read-only. Snapshots only; the directory
            still has to be writable, since WAL readers keep an index file
            beside the database.
        synchronous: how hard a commit presses on the disk. ``"NORMAL"``
            never corrupts the file, even on power loss, and skips the fsync
            per commit, at the price of the last few commits before a power
            cut. ``"FULL"`` fsyncs every commit.
        busy_timeout: seconds a writer waits for its turn before giving up
            with a lock timeout, which ``RetryOnConflict`` retries. Defaults
            to a minute, since writers are expected to queue.
        mmap_size: bytes of the file to read through a memory map. Faster
            reads for a file that fits; left out, it stays off.
        cache_size: SQLite's page cache per connection, in pages if positive
            and KiB if negative. Left out, SQLite's default.
        pragmas: any other ``PRAGMA`` to set on each connection, by name.

    Notes:
        - Binds the full stack: Codec, Transport, Publisher, Observer,
          Storage and Navigator, in that order, tearing down LIFO.
        - Values go through pickle, so anything stored has to be picklable.
        - One writer at a time per file, across all processes. A second
          Transaction opened while the same thread already holds one fails
          at once instead of waiting on itself.
        - Change notifications stay in this process. Use
          ``sqlite_navigator_redis`` for writers in other processes to wake
          a reactive program here.

    Example:
        app = nu.With(nustd.kv.sqlite_navigator(".db.sqlite"), body=program)
    """
    from nu.context import Provide, With
    from nustd.kv.fabrics import (
        Codec,
        InMemoryObserver,
        InMemoryPublisher,
        InMemoryTransport,
        Navigator,
        SQLiteStorage,
        binary_kwargs,
    )

    tags = tuple(tags)
    return With(
        Provide(Codec, kwargs=binary_kwargs(), tags=tags),
        Provide(InMemoryTransport, kwargs={}, tags=tags),
        Provide(InMemoryPublisher, kwargs={"transport_tags": tags}, tags=tags),
        Provide(InMemoryObserver, kwargs={"transport_tags": tags}, tags=tags),
        Provide(
            SQLiteStorage,
            kwargs={
                "path": path,
                "codec_tags": tags,
                "publisher_tags": tags,
                "read_only": read_only,
                "synchronous": synchronous,
                "busy_timeout": busy_timeout,
                **_given(mmap_size=mmap_size, cache_size=cache_size, pragmas=pragmas),
            },
            tags=tags,
        ),
        Provide(
            Navigator,
            kwargs={"storage_type": SQLiteStorage, "storage_tags": tags},
            tags=tags,
        ),
    )


def sqlite_navigator_redis(
    path: StrArg,
    *,
    tags: Sequence[object] = (),
    read_only: BoolArg = False,
    synchronous: StrArg = "NORMAL",
    busy_timeout: FloatArg = 60.0,
    mmap_size: IntArg | Unset = UNSET,
    cache_size: IntArg | Unset = UNSET,
    pragmas: DictArg[str, object] | Unset = UNSET,
    redis_url: StrArg = "redis://localhost:6379",
    channel_prefix: StrArg = "nu",
) -> With:
    """Stands up a persistent SQLite stack whose changes reach other processes.

    Same storage as ``sqlite_navigator``; the in-process Publisher and
    Observer are replaced by Redis ones, so a write here wakes a reactive
    program in another process.

    Args:
        path: the database file.
        tags: shape tags folded onto every binding this makes, so a sharded
            program can name this stack.
        read_only: open the file read-only.
        synchronous: ``"NORMAL"`` (no fsync per commit) or ``"FULL"``.
        busy_timeout: seconds a writer waits for its turn.
        mmap_size: bytes of the file to read through a memory map; left
            out, it stays off.
        cache_size: SQLite's page cache per connection; left out, SQLite's
            default.
        pragmas: any other ``PRAGMA`` to set on each connection, by name.
        redis_url: where the Redis carrying the notifications lives.
        channel_prefix: namespaces the pub/sub channels, so two unrelated
            deployments can share one Redis without hearing each other.

    Notes:
        - Binds Codec, Publisher, Observer, Storage and Navigator. No
          Transport: the Redis pair does not need one.
        - Redis has to be reachable when the bracket sets up.
        - Defaults to the ``"nu"`` channel prefix, like every Redis preset.

    Example:
        app = nu.With(
            nustd.kv.sqlite_navigator_redis(".db.sqlite", redis_url="redis://cache:6379"),
            body=program,
        )
    """
    from nu.context import Provide, With
    from nustd.kv.fabrics import (
        Codec,
        Navigator,
        RedisObserver,
        RedisPublisher,
        SQLiteStorage,
        binary_kwargs,
    )

    tags = tuple(tags)
    return With(
        Provide(Codec, kwargs=binary_kwargs(), tags=tags),
        Provide(
            RedisPublisher,
            kwargs={"redis_url": redis_url, "channel_prefix": channel_prefix},
            tags=tags,
        ),
        Provide(
            RedisObserver,
            kwargs={"redis_url": redis_url, "channel_prefix": channel_prefix},
            tags=tags,
        ),
        Provide(
            SQLiteStorage,
            kwargs={
                "path": path,
                "publisher_type": RedisPublisher,
                "codec_tags": tags,
                "publisher_tags": tags,
                "read_only": read_only,
                "synchronous": synchronous,
                "busy_timeout": busy_timeout,
                **_given(mmap_size=mmap_size, cache_size=cache_size, pragmas=pragmas),
            },
            tags=tags,
        ),
        Provide(
            Navigator,
            kwargs={"storage_type": SQLiteStorage, "storage_tags": tags},
            tags=tags,
        ),
    )


# =========================================================================
# Standalone Observer presets: read-only actors that consume notifications
# without owning a publishing storage.
# =========================================================================


def inmem_observer(*, tags: Sequence[object] = ()) -> With:
    """Binds the listening half of the in-process notification pair, alone.

    Transport and Observer with no Publisher and no Storage, for a program
    that reacts to changes but owns none of them. Only useful when the
    publisher it listens to lives in the same process, which is rare: two
    programs sharing a process usually share a navigator preset instead, and
    that already binds an Observer. The cross-process case is
    ``redis_observer``.

    Args:
        tags: shape tags folded onto both bindings, so a sharded program
            reaches this observer under the same tag as its storage.

    Notes:
        - Binds nothing that can read or write data. A Ref evaluated under
          this bracket alone has no Navigator to resolve against.
        - Bind it once at process scope, not per request.

    Example:
        app = nu.With(nustd.kv.inmem_observer(), body=reactor)
    """
    from nu.context import Provide, With
    from nustd.kv.fabrics import InMemoryObserver, InMemoryTransport

    tags = tuple(tags)
    return With(
        Provide(InMemoryTransport, kwargs={}, tags=tags),
        Provide(InMemoryObserver, kwargs={"transport_tags": tags}, tags=tags),
    )


def redis_observer(
    redis_url: StrArg = "redis://localhost:6379",
    channel_prefix: StrArg = "nu",
    *,
    tags: Sequence[object] = (),
) -> With:
    """Binds a Redis subscriber alone, for a program that only reacts.

    The listening half of a Redis-published stack, with no Publisher and no
    Storage of its own. This is what a reader process binds when the writes
    happen elsewhere: a dashboard repainting on someone else's counter, a
    handler firing on someone else's insert.

    Args:
        redis_url: where the Redis carrying the notifications lives.
        channel_prefix: must match the publishing side's, or nothing
            arrives. Every Redis preset defaults to ``"nu"``.
        tags: shape tags folded onto the binding, so a sharded program
            reaches this observer under the same tag as its storage.

    Notes:
        - Binds nothing that can read or write data. Pair it with a storage
          preset if the reactor also needs to read what changed.
        - Redis has to be reachable when the bracket sets up.
        - Bind it once at process scope, not per request.

    Example:
        app = nu.With(
            nustd.kv.redis_observer(redis_url="redis://cache:6379"),
            body=reactor,
        )
    """
    from nu.context import Provide, With
    from nustd.kv.fabrics import RedisObserver

    return With(
        Provide(
            RedisObserver,
            kwargs={"redis_url": redis_url, "channel_prefix": channel_prefix},
            tags=tuple(tags),
        ),
    )


def served_observer(
    address: StrArg,
    *,
    target_tag: object = UNSET,
    transport: StrArg = "tcp",
    executor: StrArg = "threaded",
) -> With:
    """Puts this process's change feed on a socket, for other processes to hear.

    The other half of ``proxy_observer``, and the piece that lets a worker
    holding nothing but a proxied Navigator react to a write it did not make.
    A proxy carries calls, not notifications, so without this the only way to
    tell a worker something changed is to kill it and start another one.

    Bind it beside the served Navigator, in the process that owns the storage.

    Args:
        address: ``host:port`` to listen on.
        target_tag: the tag the observer is bound under; left out for an
            untagged one. A tagless lookup never reaches a tagged binding.
        transport: ``"tcp"`` or ``"unix"``. Must match the subscriber's.
        executor: how connections are served. ``"threaded"`` is the one that
            fits, because every subscriber holds its connection open for as
            long as it is listening.

    Notes:
        - Process scope. One of these serves every subscriber that ever
          connects, so it belongs at the head, not in anything per request.
        - Serves a ``HostedObserver`` rather than the backend itself, which
          is what keeps a subscriber's death from leaving a receiver behind.
        - The storage side is unchanged: this adds ears, it does not move
          where writes happen.

    Example:
        app = nu.With(
            nustd.kv.rocksdb_navigator(".db"),
            nustd.kv.served_observer("127.0.0.1:19001"),
            body=program,
        )
    """
    from nu.context import Provide, With
    from nustd.kv.fabrics import HostedObserver
    from nustd.proxy import InvisiblesServer

    return With(
        Provide(HostedObserver, kwargs=_given(target_tag=target_tag)),
        Provide(
            InvisiblesServer,
            kwargs={
                "target": HostedObserver,
                "address": address,
                "transport": transport,
                "executor": executor,
            },
        ),
    )


def proxy_observer(
    address: StrArg,
    body: Nu | Unset = UNSET,
    *,
    tag: object = UNSET,
    transport: StrArg = "tcp",
    timeout: FloatArg = 5.0,
    max_retries: IntArg = 3,
) -> Nu:
    """Binds another process's change feed, over the socket it serves it on.

    What a worker puts beside its proxied Navigator so it hears the writes
    every other process makes, instead of only its own. Subscribing and
    binding travel out as ordinary calls; the callback goes the other way as a
    reverse proxy, which is what ``bg_serve`` is for.

    Args:
        address: where the far side's ``served_observer`` is listening.
        body: what runs while the connection is open; left out, the bracket
            is a peer in a ``nu.With``.
        tag: the tag to bind the observer under here, if the program shards;
            left out, untagged.
        transport: ``"tcp"`` or ``"unix"``. Must match the serving side's.
        timeout: seconds a call waits on the far side.
        max_retries: connect attempts before giving up, with a growing pause
            between them.

    Notes:
        - Async only, like every ``InvisiblesProxy``. Use ``nu.arun``.
        - Process scope. Bind it once at the head of a worker, not per
          subscription.
        - A subscription outlives nothing: when this process dies the far
          side drops its receiver on the next key rather than keeping a
          corpse around to fail on every write after.

    Example:
        init = nu.With(
            nustd.proxy.InvisiblesProxy(Navigator, address=nav_address),
            nustd.kv.proxy_observer(obs_address),
        )
    """
    from nu.core.reactive import ObserverProtocol
    from nustd.proxy import InvisiblesProxy

    return InvisiblesProxy(
        ObserverProtocol,
        *(() if body is UNSET else (body,)),
        address=address,
        **_given(tag=tag),
        transport=transport,
        timeout=timeout,
        max_retries=max_retries,
        bg_serve=True,
    )
