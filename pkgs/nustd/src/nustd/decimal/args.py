"""Argument aliases for ``nustd.decimal``: a Decimal, as a value or a term yielding one.

Spelled like ``nu``'s own (``nu.StrArg``): strings, so they cost nothing at
run time and read in any signature, as ``nustd.decimal.DecimalArg``.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, TypeAlias


if TYPE_CHECKING:
    from decimal import Decimal

    from nu.lang import Arg


__all__ = ["DecimalArg"]

DecimalArg: TypeAlias = "Arg[Decimal]"
