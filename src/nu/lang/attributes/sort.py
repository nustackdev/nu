"""Sort attribute: the structural taxonomy of a Term.

A sort is a node's structural category. Sorts form a tree with two roots, Ref
and Interaction; ``subsort`` walks it. The composition matrix records, per
parent sort, the child sorts that parent may hold; ``matrix_sort`` folds any
sort onto the ones that carry a row. The synthesized ``has_command`` folds
the sort tree to a subtree-presence flag.

The user-facing Term classes that declare these sorts live in
``nu.lang.kinds``; this module owns the value space (``Sort`` enum,
matrix, helpers) and the sort-flavored attribute folds only.
"""

from __future__ import annotations

import sys as _sys


if _sys.version_info >= (3, 11):
    from enum import StrEnum
else:
    from enum import Enum as _Enum

    class StrEnum(str, _Enum):
        """Backport of enum.StrEnum for Python 3.10."""

        def __new__(cls, value: str) -> StrEnum:
            member = str.__new__(cls, value)
            member._value_ = value
            return member

        def __str__(self) -> str:
            return str.__str__(self)


from typing import TYPE_CHECKING

from nu.engine import Attribute, Synthesized

from .names import Attr


if TYPE_CHECKING:
    from nu.engine import Path, Program

__all__ = [
    "ATTRIBUTES",
    "MATRIX",
    "Sort",
    "matrix_sort",
    "promised",
    "subsort",
]


class Sort(StrEnum):
    """A node's structural category, a member of the sort tree.

    The leaf sorts are the categories an actual node carries. The interior
    sorts (Interaction, Query, Command, Flow, Span) group them and exist for
    ``subsort`` queries; no node carries one directly.
    """

    REF = "ref"
    INTERACTION = "interaction"
    QUERY = "query"
    SCALAR_QUERY = "scalar_query"
    STREAM_QUERY = "stream_query"
    COMMAND = "command"
    SCALAR_COMMAND = "scalar_command"
    ACTION = "action"
    SCALAR_ACTION = "scalar_action"
    STREAM_ACTION = "stream_action"
    FLOW = "flow"
    STRATEGY = "strategy"
    CONTROL = "control"
    SPAN = "span"
    BRACKET = "bracket"
    POLICY = "policy"
    FORM = "form"
    DYNAMIC = "dynamic"


# The sort tree, as a child -> parent map. REF and INTERACTION are the roots.
_PARENT: dict[Sort, Sort] = {
    Sort.QUERY: Sort.INTERACTION,
    Sort.COMMAND: Sort.INTERACTION,
    Sort.ACTION: Sort.INTERACTION,
    Sort.FLOW: Sort.INTERACTION,
    Sort.SPAN: Sort.INTERACTION,
    Sort.SCALAR_QUERY: Sort.QUERY,
    Sort.STREAM_QUERY: Sort.QUERY,
    Sort.SCALAR_COMMAND: Sort.COMMAND,
    Sort.SCALAR_ACTION: Sort.ACTION,
    Sort.STREAM_ACTION: Sort.ACTION,
    Sort.STRATEGY: Sort.FLOW,
    Sort.CONTROL: Sort.FLOW,
    Sort.BRACKET: Sort.SPAN,
    Sort.POLICY: Sort.SPAN,
    Sort.FORM: Sort.SPAN,
    Sort.DYNAMIC: Sort.INTERACTION,
}


def subsort(sort: Sort, ancestor: Sort) -> bool:
    """Return whether ``sort`` is ``ancestor`` or descends from it in the tree."""
    current: Sort | None = sort
    while current is not None:
        if current == ancestor:
            return True
        current = _PARENT.get(current)
    return False


# The sorts that carry a matrix row, longest descent first so that
# ``matrix_sort`` resolves a sort to its nearest matrix ancestor.
_MATRIX_SORTS: tuple[Sort, ...] = (
    Sort.STREAM_QUERY,
    Sort.SCALAR_QUERY,
    Sort.SCALAR_COMMAND,
    Sort.SCALAR_ACTION,
    Sort.STREAM_ACTION,
    Sort.STRATEGY,
    Sort.CONTROL,
    Sort.BRACKET,
    Sort.POLICY,
    Sort.FORM,
    Sort.DYNAMIC,
    Sort.REF,
)


def matrix_sort(sort: Sort) -> Sort | None:
    """Resolve ``sort`` to the matrix sort it slot-fits as, or None.

    Anything under Command slot-fits as a ScalarCommand, and so on. An interior sort with no matrix row yields None.
    """
    for candidate in _MATRIX_SORTS:
        if subsort(sort, candidate):
            return candidate
    return None


# Dyn is the universal child: it slot-fits every existing matrix row. Every
# parent accepts a Dyn subtree because its declared sort is opaque until the
# carrier runs, so we let it through statically and let the promise + runtime
# dispatch surface any mismatch.
_UNIVERSAL = frozenset({Sort.DYNAMIC})


# Child sorts that produce a value, and child sorts that do work. Action is the
# dual citizen, in both cardinalities: a ScalarAction or StreamAction yields (so
# joins _VALUE) and mutates Context (so joins _WORK alongside Command). The Span
# sorts sit in both: a parent looks through a Span to its body anyway, so they
# only decide for a bodyless Span, which span_has_body already refuses. A
# StreamAction yielding into a scalar slot is gated by the cardinality law, not
# here, the same way a StreamQuery sits in _VALUE yet a scalar consumer must
# reduce it.
_VALUE = frozenset(
    {
        Sort.REF,
        Sort.SCALAR_QUERY,
        Sort.STREAM_QUERY,
        Sort.SCALAR_ACTION,
        Sort.STREAM_ACTION,
        Sort.BRACKET,
        Sort.POLICY,
        Sort.FORM,
    }
)
_WORK = frozenset(
    {
        Sort.SCALAR_COMMAND,
        Sort.SCALAR_ACTION,
        Sort.STREAM_ACTION,
        Sort.STRATEGY,
        Sort.CONTROL,
        Sort.BRACKET,
        Sort.POLICY,
        Sort.FORM,
    }
)
_ANY = _VALUE | _WORK

# The composition matrix: each parent sort mapped to the child sorts it holds.
# A value-producing parent holds values; a Strategy holds work; the parents
# that take a body (Control, Bracket, Policy) hold anything; a Form holds values
# only. Action's slots need values (the written value, the address) like
# Command's do, in either cardinality.
MATRIX: dict[Sort, frozenset[Sort]] = {
    Sort.REF: _VALUE | _UNIVERSAL,
    Sort.SCALAR_QUERY: _VALUE | _UNIVERSAL,
    Sort.STREAM_QUERY: _VALUE | _UNIVERSAL,
    Sort.SCALAR_COMMAND: _VALUE | _UNIVERSAL,
    Sort.SCALAR_ACTION: _VALUE | _UNIVERSAL,
    Sort.STREAM_ACTION: _VALUE | _UNIVERSAL,
    Sort.STRATEGY: _WORK | _UNIVERSAL,
    Sort.CONTROL: _ANY | _UNIVERSAL,
    Sort.BRACKET: _ANY | _UNIVERSAL,
    Sort.POLICY: _ANY | _UNIVERSAL,
    # A Form gives a body a typed surface, so the body must yield: a Ref, a
    # Query, an Action, or a Span over one. A Command or Flow body is refused.
    Sort.FORM: _VALUE | _UNIVERSAL,
    # A Dyn's sole child is its carrier, and the carrier must be value-yielding.
    # The eval_carrier_is_scalar law tightens this further to scalar cardinality.
    Sort.DYNAMIC: _VALUE | _UNIVERSAL,
}


def promised(program: Program, path: Path, name: str) -> object:
    """What the Dyn at ``path`` promises of its inner tree's attribute ``name``.

    A Dyn hides its inner tree from every fold; a promise is what is known of
    it before it is built, and the runtime checks the inner tree against it.
    None when nothing is promised, and at any node that is not a Dyn.
    """
    if program.attr(path, Attr.SORT) != Sort.DYNAMIC:
        return None
    promise = getattr(program.terms[program.nid_of(path)], "dyn_promise", None) or {}
    return promise.get(name)


# --- has_command: a sort fold -----------------------------------------------


def _is_command(program: Program, path: Path) -> bool:
    """A node is itself a Command."""
    return subsort(program.attr(path, Attr.SORT), Sort.COMMAND)


def _any(own: bool, children: list[bool]) -> bool:
    """Fold a flag up a subtree by disjunction."""
    return own or any(children)


def _is_dynamic(program: Program, path: Path) -> bool:
    """A node is itself a Dyn."""
    return subsort(program.attr(path, Attr.SORT), Sort.DYNAMIC)


ATTRIBUTES: tuple[Attribute, ...] = (
    Synthesized(
        name=Attr.HAS_COMMAND,
        base=_is_command,
        combine=_any,
        reads=(Attr.SORT,),
    ),
    Synthesized(
        name=Attr.HAS_DYNAMIC,
        base=_is_dynamic,
        combine=_any,
        reads=(Attr.SORT,),
    ),
)
