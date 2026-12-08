"""lmdb(), files() and s3(): bind a backend under a store's name for the span of a tree.

Every option is a child of the ``Provide``, so any one of them can be a term,
computed when the bracket opens: a path a mount yields, a bucket read from a
store. The backend checks them when it is built, on entry.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import nu
from nu.context import Provide
from nu.lang.sentinels import UNSET, Unset

from ._base import DEFAULT_COMMIT_INTERVAL
from .backends import FilesBackend, LMDBBackend, S3Backend
from .backends.files import DEFAULT_BATCH_SIZE as FILES_BATCH_SIZE
from .backends.lmdb import (
    DEFAULT_BATCH_SIZE,
    DEFAULT_CHUNK_SIZE,
    DEFAULT_MAP_SIZE,
    DEFAULT_MAX_READERS,
    DEFAULT_WRITEMAP,
)
from .backends.s3 import DEFAULT_PART_SIZE, DEFAULT_READ_WINDOW
from .fabric import BlobFabric
from .store import store_name


if TYPE_CHECKING:
    import os

    from nu.lang import BoolArg, FloatArg, IntArg, NoneArg, StrArg

    from .store import StoreRef


__all__ = ["files", "lmdb", "s3"]


def lmdb(
    store: StoreRef | str,
    path: StrArg | os.PathLike[str],
    *,
    map_size: IntArg = DEFAULT_MAP_SIZE,
    max_readers: IntArg = DEFAULT_MAX_READERS,
    writemap: BoolArg = DEFAULT_WRITEMAP,
    chunk_size: IntArg = DEFAULT_CHUNK_SIZE,
    batch_size: IntArg = DEFAULT_BATCH_SIZE,
    commit_interval: FloatArg | NoneArg = DEFAULT_COMMIT_INTERVAL,
) -> Provide:
    """Give a store an LMDB env at ``path``, open while the tree runs.

    Args:
        store: the store the backend binds under, its ``StoreRef`` or its name.
        path: the env directory, made on first open. Local disk only, never
            NFS.
        map_size: bytes of address space; the env cannot grow past it while
            open.
        max_readers: reader slots shared by every process on the env.
        writemap: put straight into the map rather than through C heap
            pages. On by default on Linux, off on macOS, where each commit
            costs time in proportion to ``map_size``; see ``LMDBBackend``.
        chunk_size: bytes per chunk a blob is cut into inside the env. Each
            blob keeps the size it was put with, so changing it is safe.
        batch_size: bytes of chunks per write txn. A put from a file or a
            stream holds one batch in memory.
        commit_interval: seconds a streamed put or append holds bytes before
            it commits them, batch full or not, so a follower sees a slow
            source within about that long; None commits by size alone.

    Notes:
        - A blob is limited by ``map_size`` alone.
        - Runs in one process that bind the same path share one open env,
          so they may overlap. They must agree on ``map_size``,
          ``max_readers`` and ``writemap``, or the later one raises.
        - Workers that open the same path must be started with ``spawn``.

    Example:
        nu.With(nustd.blob.lmdb(Media, ".store/media"), body=Media.put(b"..."))
    """
    options = nu.Dict.of(
        path=nu.str(path),
        map_size=map_size,
        max_readers=max_readers,
        writemap=writemap,
        chunk_size=chunk_size,
        batch_size=batch_size,
        commit_interval=commit_interval,
    )
    return Provide(
        BlobFabric, kwargs={"backend": LMDBBackend, "options": options}, tag=store_name(store)
    )


def files(
    store: StoreRef | str,
    root: StrArg | os.PathLike[str],
    *,
    batch_size: IntArg = FILES_BATCH_SIZE,
    commit_interval: FloatArg | NoneArg = DEFAULT_COMMIT_INTERVAL,
) -> Provide:
    """Give a store a directory of plain files at ``root``, one file per blob.

    Args:
        store: the store the backend binds under, its ``StoreRef`` or its name.
        root: the tree's root, made on first open.
        batch_size: bytes written between two commits of a put or an append.
        commit_interval: seconds a streamed put or append holds bytes before
            it commits them, batch full or not; None commits by size alone.

    Example:
        nu.With(nustd.blob.files(Media, "./media"), body=Media.put(b"..."))
    """
    options = nu.Dict.of(root=nu.str(root), batch_size=batch_size, commit_interval=commit_interval)
    return Provide(
        BlobFabric, kwargs={"backend": FilesBackend, "options": options}, tag=store_name(store)
    )


def s3(
    store: StoreRef | str,
    *,
    bucket: StrArg,
    prefix: StrArg = "",
    endpoint_url: StrArg | Unset = UNSET,
    region_name: StrArg | Unset = UNSET,
    profile_name: StrArg | Unset = UNSET,
    aws_access_key_id: StrArg | Unset = UNSET,
    aws_secret_access_key: StrArg | Unset = UNSET,
    aws_session_token: StrArg | Unset = UNSET,
    part_size: IntArg = DEFAULT_PART_SIZE,
    read_window: IntArg = DEFAULT_READ_WINDOW,
) -> Provide:
    """Give a store a bucket of any S3-compatible service, one object per blob.

    Args:
        store: the store the backend binds under, its ``StoreRef`` or its name.
        bucket: the bucket, made beforehand.
        prefix: put before every id to make its key; end it with ``/`` for a
            folder.
        endpoint_url: the service, for anything that is not AWS (R2, MinIO).
        region_name: the region; boto3's own default when left out.
        profile_name: an AWS profile to take credentials from.
        aws_access_key_id: a credential for boto3. Keys travel inside the
            tree, to every process it is sent to; leave all three out to let
            boto3 find credentials in each process (env, profile, role).
        aws_secret_access_key: as ``aws_access_key_id``.
        aws_session_token: as ``aws_access_key_id``, for temporary keys.
        part_size: bytes of a multipart put's first part, at least 5 MiB. A
            put holds one part in memory; a stream of unknown size doubles
            its parts every 1,000, so a blob reaches S3's 5 TiB.
        read_window: ranged GETs a stream keeps in flight.

    Example:
        nu.With(nustd.blob.s3(Media, bucket="media", prefix="space/"), body=Media.put(b"..."))
    """
    given = {
        "endpoint_url": endpoint_url,
        "region_name": region_name,
        "profile_name": profile_name,
        "aws_access_key_id": aws_access_key_id,
        "aws_secret_access_key": aws_secret_access_key,
        "aws_session_token": aws_session_token,
    }
    options = nu.Dict.of(
        bucket=bucket,
        prefix=prefix,
        part_size=part_size,
        read_window=read_window,
        **{k: v for k, v in given.items() if v is not UNSET},
    )
    return Provide(
        BlobFabric, kwargs={"backend": S3Backend, "options": options}, tag=store_name(store)
    )
