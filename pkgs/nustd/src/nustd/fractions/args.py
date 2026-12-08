"""Argument aliases for ``nustd.fractions``: a Fraction, as a value or a term yielding one.

Spelled like ``nu``'s own (``nu.StrArg``): strings, so they cost nothing at
run time and read in any signature, as ``nustd.fractions.FractionArg``.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, TypeAlias


if TYPE_CHECKING:
    from fractions import Fraction

    from nu.lang import Arg


__all__ = ["FractionArg"]

FractionArg: TypeAlias = "Arg[Fraction]"
