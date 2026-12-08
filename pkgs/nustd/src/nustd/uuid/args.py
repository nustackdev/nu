"""Argument aliases for ``nustd.uuid``: a UUID, as a value or a term yielding one.

Spelled like ``nu``'s own (``nu.StrArg``): strings, so they cost nothing at
run time and read in any signature, as ``nustd.uuid.UUIDArg``.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, TypeAlias


if TYPE_CHECKING:
    from uuid import UUID

    from nu.lang import Arg


__all__ = ["UUIDArg"]

UUIDArg: TypeAlias = "Arg[UUID]"
