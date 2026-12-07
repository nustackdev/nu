"""Module-level functions for ``nustd.uuid`` - the function namespace.

These mirror ``uuid.uuid1`` / ``uuid.uuid3`` / ``uuid.uuid4`` / ``uuid.uuid5``:
free functions, not methods on the type. Each is a thin wrapper that builds its
constructor interaction atom and returns a ``UUID`` form. The atoms live in
``interactions``; the value type lives in ``forms``.

``uuid4`` / ``uuid1`` read randomness / the clock. ``uuid3`` / ``uuid5`` are
pure functions of their args.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from nu.lang import UNSET, Unset
from nustd.uuid.forms import UUID


if TYPE_CHECKING:
    from nu.lang import IntArg, StrArg
    from nustd.uuid.forms import UUIDArg


__all__ = ["uuid1", "uuid3", "uuid4", "uuid5"]


def uuid4() -> UUID:
    """A random UUID (version 4): mirrors ``uuid.uuid4()``."""
    from nustd.uuid.interactions import Uuid4Query

    return UUID(Uuid4Query())


def uuid1(node: IntArg | Unset = UNSET, clock_seq: IntArg | Unset = UNSET) -> UUID:
    """A host/time UUID (version 1): mirrors ``uuid.uuid1()``."""
    from nustd.uuid.interactions import Uuid1Query

    given = {"node": node, "clock_seq": clock_seq}
    return UUID(Uuid1Query(**{k: v for k, v in given.items() if v is not UNSET}))


def uuid3(namespace: UUIDArg, name: StrArg) -> UUID:
    """A name-based MD5 UUID (version 3): mirrors ``uuid.uuid3()``."""
    from nustd.uuid.interactions import Uuid3Query

    return UUID(Uuid3Query(namespace, name))


def uuid5(namespace: UUIDArg, name: StrArg) -> UUID:
    """A name-based SHA-1 UUID (version 5): mirrors ``uuid.uuid5()``."""
    from nustd.uuid.interactions import Uuid5Query

    return UUID(Uuid5Query(namespace, name))
