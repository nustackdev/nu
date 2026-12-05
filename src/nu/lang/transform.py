"""``Transform``: a ``Nu -> Nu`` callable, the noun a tree rewrite is.

A transform takes a term and gives back a term. It never mutates the one it
was handed: a changed tree is a new tree, built with ``evolve``, and a
subtree it leaves alone may come back by identity.

It is what the tree toolkit (``nu.tree.transform``) builds and composes, and
what :class:`~nu.meta.MTransform` applies to a term inside a running
program. The sibling of ``Law``: a law judges a compiled program, a
transform rewrites a term before it is compiled. Both are arguments to the
meta verbs, not values flowing through the tree.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, TypeAlias


if TYPE_CHECKING:
    from collections.abc import Callable

    from .nu import Nu


__all__ = ["Transform"]


Transform: TypeAlias = "Callable[[Nu], Nu]"
"""A tree transform: takes a Nu term and returns a new Nu term."""
