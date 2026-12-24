"""MEval promise: declared expectations on an inner tree's attributes.

An MEval's carrier resolves to a Nu term whose shape is unknown at outer
compile time. A *promise* pins any subset of ``{sort, cardinality,
has_async_only_atom, has_sync_only_atom}`` in the MEval's fields; the runtime
validates the inner tree's actual attributes against each pinned field
and raises :class:`EvalPromiseError` on mismatch. Every field but ``sort`` is
also the MEval's own value in the outer tree's folds.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from nu.lang.attributes import Attr


if TYPE_CHECKING:
    from nu.engine.compilation import Program


__all__ = ["PROMISE_FIELDS", "PROMISE_KEY", "EvalPromiseError", "check_promise"]


# Field holding the promise dict on an MEval term. The name is shared
# vocabulary with ``nu.lang.attributes`` (whose folds read the promise through
# ``promised``, without importing MEval).
PROMISE_KEY = "dyn_promise"


# Valid promise field names; a promise dict may hold any subset of these.
PROMISE_FIELDS = frozenset({"sort", "cardinality", "has_async_only_atom", "has_sync_only_atom"})


class EvalPromiseError(RuntimeError):
    """Raised when an MEval's resolved inner tree contradicts its declared promise.

    Notes:
        - Also raised when the carrier yields neither a Nu term nor a
          compiled Program, or a Program compiled against another schema:
          the promise every MEval makes whether or not it pins any field.
        - Fires per axis, so the message names the field that disagreed and
          both values, not just that something did.
    """


def check_promise(inner_program: Program, promise: dict[str, Any]) -> None:
    """Validate ``inner_program``'s root attributes against ``promise``.

    Fires per axis with a targeted message. A promise with no fields set is
    a no-op.
    """
    if not promise:
        return
    attrs = inner_program.attrs

    if "sort" in promise:
        # SORT is Declared; not stored in the attrs column store.
        actual = inner_program.attr((), Attr.SORT)
        expected = promise["sort"]
        # Sort match is exact or subsort ancestor: interior sorts (INTERACTION,
        # QUERY, ...) accept any descendant. Use subsort to reflect the tree.
        from nu.lang.attributes.sort import subsort

        if not subsort(actual, expected):
            msg = f"MEval promise mismatch on sort: expected {expected!r}, inner tree is {actual!r}"
            raise EvalPromiseError(msg)

    if "cardinality" in promise:
        actual = attrs[Attr.CHILD_CARDINALITY][0]
        expected = promise["cardinality"]
        if actual is not expected:
            msg = (
                f"MEval promise mismatch on cardinality: expected {expected!r}, "
                f"inner tree resolves to {actual!r}"
            )
            raise EvalPromiseError(msg)

    if "has_async_only_atom" in promise:
        actual = bool(attrs[Attr.HAS_ASYNC_ONLY_ATOM][0])
        expected = bool(promise["has_async_only_atom"])
        if actual != expected:
            msg = (
                f"MEval promise mismatch on has_async_only_atom: expected "
                f"{expected}, inner tree is {actual}"
            )
            raise EvalPromiseError(msg)

    if "has_sync_only_atom" in promise:
        actual = bool(attrs[Attr.HAS_SYNC_ONLY_ATOM][0])
        expected = bool(promise["has_sync_only_atom"])
        if actual != expected:
            msg = (
                f"MEval promise mismatch on has_sync_only_atom: expected "
                f"{expected}, inner tree is {actual}"
            )
            raise EvalPromiseError(msg)
