"""Conditional atoms: value-yielding branch selection.

Maps Python's conditional expression (``x if cond else y``) and mapping-based
dispatch onto Nu ScalarQueries. Pure compute; no Context effect of their own.
Siblings to the mutating ``IfDo`` / ``SwitchDo`` in ``nu.core.flows.control`` - same
name family, different sort: the ``Do`` variants run one of N bodies for
effect and yield nothing; the ``Query`` variants yield one of N values and
mutate nothing.

Sorts: all ScalarQuery (Q).

Short-circuit: only the taken branch is evaluated - matches Python's
conditional expression, and lets ``If(cond, safe, unsafe)`` guard the
``unsafe`` branch from firing when ``cond`` is truthy.

NULL: a NULL condition is falsy, so ``If`` takes the else branch, and a NULL
selector matches no key. The taken branch's value passes through unchanged.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from nu.core._cases import case_labels, checked_labels
from nu.lang import ScalarQuery
from nu.lang.literal import Literal
from nu.lang.sentinels import UNSET, Unset


if TYPE_CHECKING:
    from collections.abc import Callable, Mapping

    from nu.engine import Term
    from nu.lang.runtime import Runtime

__all__ = ["If", "Switch", "literal_truth"]


def literal_truth(cond: Term) -> bool | Unset:
    """Whether ``cond`` is truthy, when it is a literal ``bool`` or ``None``; else UNSET.

    The branch terms fold on it at compile. A factory literal is a run time
    value and is never folded, nor is any other literal value.
    """
    if type(cond) is not Literal or cond.factory is not None:
        return UNSET
    if cond.value is not None and not isinstance(cond.value, bool):
        return UNSET
    return bool(cond.value)


class If(ScalarQuery):
    """The ``then`` branch if ``cond`` is truthy, else the ``else_`` branch.

    Args:
        cond: the condition to test.
        then: evaluated and yielded when ``cond`` is truthy.
        else_: evaluated and yielded when ``cond`` is falsy.

    Notes:
        - Short-circuits: only the taken branch is evaluated, matching
          Python's ``then if cond else else_``. This lets the untaken branch
          hold work that would fail or be unsafe to run.
        - Untyped: wrap it in the Form you want to keep working with, e.g.
          ``nu.Str(nu.If(c, "Admin", "Member")).upper()``.

    Yields:
        The taken branch's value. A NULL ``cond`` is falsy and takes ``else_``.

    Example:
        >>> nu.run(nu.If(True, "yes", "no"))[0]
        'yes'
        >>> nu.run(nu.If(False, "yes", "no"))[0]
        'no'
        >>> nu.run(nu.Str(nu.If(None, "Admin", "Member")).upper())[0]
        'MEMBER'
    """

    def _fold(self) -> Term:
        cond, then_, else_ = self._children
        truth = literal_truth(cond)
        if truth is UNSET:
            return self
        return then_ if truth else else_

    def _compile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        cond, then_, else_ = children

        def thunk(rt: Runtime) -> object:
            return then_(rt) if cond(rt) else else_(rt)

        return thunk

    def _acompile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        cond, then_, else_ = children

        async def athunk(rt: Runtime) -> object:
            return await (then_(rt) if await cond(rt) else else_(rt))

        return athunk


class Switch(ScalarQuery):
    """The case value whose key matches the selector, or the default.

    Args:
        selector: the value to match against the case keys.
        cases: a mapping from key to case value.
        default: yielded when no key matches. Optional: leave it out to
            raise KeyError on no match instead, like a dict lookup. Any
            value counts as given, None included.

    Notes:
        - Children: ``[selector, labels, *values, default?]``. ``labels`` is
          one child yielding the case keys in order, so a key can be a
          computed term (a ref, a kv read) and is evaluated on every run. The
          case count is a field: it is what splits the children before the
          program runs.
        - Keys are matched by equality against the selector value, in the
          mapping's iteration order; the first match wins.
        - Short-circuits: only the matching case value (or the default) is
          evaluated, not the others.
        - Sibling to the mutating ``nu.core.flows.control.SwitchDo``, which runs
          one of N bodies for effect instead of yielding a value.

    Yields:
        The matching case value, or the default when given and nothing
        matches. Raises KeyError when nothing matches and there is no
        default.

    Example:
        >>> nu.run(nu.Switch(2, {1: "one", 2: "two"}))[0]
        'two'
        >>> nu.run(nu.Switch(9, {1: "one", 2: "two"}, default="none"))[0]
        'none'
        >>> nu.run(nu.Switch(9, {1: "one", 2: "two"}, default=None))[0] is None
        True
    """

    def __init__(
        self,
        selector: object,
        cases: Mapping[object, Term],
        default: object | Unset = UNSET,
    ) -> None:
        values = list(cases.values())
        if default is not UNSET:
            values.append(default)
        super().__init__(selector, case_labels(cases), *values)
        self.n_cases = len(cases)

    def _compile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        selector, labels_t = children[0], children[1]
        values = children[2:]
        n_cases = self.n_cases
        has_default = len(values) > n_cases

        def thunk(rt: Runtime) -> object:
            s = selector(rt)
            labels = checked_labels(labels_t(rt), n_cases, "Switch")
            for i, key in enumerate(labels):
                if key == s:
                    return values[i](rt)
            if has_default:
                return values[-1](rt)
            raise KeyError(s)

        return thunk

    def _acompile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        selector, labels_t = children[0], children[1]
        values = children[2:]
        n_cases = self.n_cases
        has_default = len(values) > n_cases

        async def athunk(rt: Runtime) -> object:
            s = await selector(rt)
            labels = checked_labels(await labels_t(rt), n_cases, "Switch")
            for i, key in enumerate(labels):
                if key == s:
                    return await values[i](rt)
            if has_default:
                return await values[-1](rt)
            raise KeyError(s)

        return athunk
