"""Argument aliases for ``nustd.pathlib``: a path, as a value or a term yielding one.

Spelled like ``nu``'s own (``nu.StrArg``): strings, so they cost nothing at
run time and read in any signature, as ``nustd.pathlib.PurePathArg``.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, TypeAlias


if TYPE_CHECKING:
    import os
    from pathlib import Path, PurePath

    from nu.lang import Arg, StrArg


__all__ = ["PathArg", "PathLikeArg", "PurePathArg"]

PurePathArg: TypeAlias = "Arg[PurePath]"
PathArg: TypeAlias = "Arg[Path]"
PathLikeArg: TypeAlias = "StrArg | Arg[os.PathLike[str]]"
