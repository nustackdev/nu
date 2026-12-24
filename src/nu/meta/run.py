"""``mrun``: compile, validate and drive a term in one step, inside the tree.

The meta level's ``nu.run``. The verbs on the values mirror the rest of
``nu.lang`` one to one (``.compile()``, ``.validate()``, ``.eval()``);
``mrun`` is the all-in-one entry next to them, the way ``nu.run`` sits next
to ``nu.compile``, ``nu.validate`` and ``nu.eval``.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from nu.lang.sentinels import UNSET, Unset

from .surfaces import _running


if TYPE_CHECKING:
    from collections.abc import Callable
    from typing import Any

    from nu.lang import Nu
    from nu.lang.args import BoolArg


__all__ = ["mrun"]


def mrun(
    term: Nu,
    *,
    skip_validation: BoolArg = False,
    promise: dict[str, Any] | Unset = UNSET,
    on_error: Nu | Callable[..., Nu] | Unset = UNSET,
) -> Nu:
    """Compile a term, check it against the core laws, and drive it, in the tree.

    Args:
        term: an ``MNu``, or any Nu yielding a term (``.construct()``,
            ``.transform()``, a ``Literal`` holding a tree).
        skip_validation: drive the program without the core ``LAWS``, as
            ``nu.run(..., skip_validation=True)`` does: a bool, or a Nu
            yielding one (read from a ref, computed), read on every drive.
        promise: expectations pinned on the inner tree, as
            :class:`~nu.meta.eval.MEval` takes them.
        on_error: branch to run when construction or validation fails: a
            lambda over the caught error, or a tree that reads none. Given
            one, the whole thing is wrapped in a ``TryCatch`` filtered to
            ``ConstructionError`` and ``ValidationError``, and a lambda gets
            the caught error as its parameter (``err.exception`` is the live
            exception).

    Notes:
        - The same as ``term.compile().validate().eval()``, in one ``MEval``
          that compiles the term itself.
        - The result is one ``MEval``, so the program runs exactly once
          however many places read the yield. Compose the same ``mrun`` into
          two slots and it constructs and runs twice; store the yield in a
          Ref and read that instead.
        - ``on_error`` catches construction and validation only. What the
          program raises while running propagates.
        - ``skip_validation`` skips the laws only. The schema check, the
          promise and the sync refusal of async-only atoms still run.
        - Unpromised, the program runs where this stands, as
          :class:`~nu.meta.eval.MEval` says.

    Returns:
        A Nu yielding what the term yields when driven.

    Example:
        >>> nu.run(nu.mrun(nu.MNu.of(nu.Int(1) + 2)))[0]
        3
    """
    from nu.forms import Bool

    return _running(term, promise, on_error, validate=Bool(skip_validation).not_())
