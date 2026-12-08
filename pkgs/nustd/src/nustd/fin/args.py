"""Argument aliases for ``nustd.fin``: a percentage or basis point, or the plain number it is read from, as a value or a term yielding one.

Spelled like ``nu``'s own (``nu.StrArg``): strings, so they cost nothing at
run time and read in any signature, as ``nustd.fin.PercentageArg``.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, TypeAlias


if TYPE_CHECKING:
    from nu.lang import Arg, FloatArg, IntArg
    from nustd.fin.native import PyBasisPoint, PyPercentage


__all__ = ["BasisPointArg", "PercentageArg"]

PercentageArg: TypeAlias = "Arg[PyPercentage] | FloatArg"
BasisPointArg: TypeAlias = "Arg[PyBasisPoint] | IntArg"
