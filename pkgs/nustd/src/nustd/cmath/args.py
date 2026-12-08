"""Argument aliases for ``nustd.cmath``: a complex, as a value or a term yielding one.

Spelled like ``nu``'s own (``nu.StrArg``): strings, so they cost nothing at
run time and read in any signature, as ``nustd.cmath.ComplexArg``.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, TypeAlias


if TYPE_CHECKING:
    from nu.lang import Arg


__all__ = ["ComplexArg"]

ComplexArg: TypeAlias = "Arg[complex]"
