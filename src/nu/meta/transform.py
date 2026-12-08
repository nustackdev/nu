"""``MTransform``: apply tree transforms to a term inside a running program.

The bridge between the tree toolkit and the meta level. A
:data:`~nu.lang.Transform` is a plain ``Nu -> Nu`` callable, built and
composed host side with ``nu.tree``; ``MTransform`` is the one interaction
that applies them, at run time, to a term some other node yielded. Nothing in
``nu.tree`` is an interaction itself.

So a transform can be chosen at run time (read out of a ref, picked by a
selector), and it is applied wherever the tree runs: a quoted body shipped to
a pool carries its transforms with it and is rewritten on the other side.

Children and fields
-------------------

``[term, transforms]``, and no fields. ``term`` yields the Nu term to
rewrite; ``transforms`` yields the transforms to apply, in order. Given as
callables they are packed into one literal tuple; given as one Nu, it is
evaluated and must yield a list or tuple of them.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from nu.lang import ScalarQuery
from nu.lang.nu import Nu


if TYPE_CHECKING:
    from collections.abc import Callable, Iterable

    from nu.lang import Transform
    from nu.lang.args import ListArg
    from nu.lang.runtime import Runtime


__all__ = ["MTransform"]


class MTransform(ScalarQuery):
    """Applies transforms to the term its child yields, left to right.

    Args:
        term: a Nu yielding the term to rewrite (an ``MConstruct``, a
            ``Literal`` holding a tree, another ``MTransform``).
        transforms: the transforms to apply, in order. Either an iterable of
            ``Nu -> Nu`` callables, packed into one literal tuple, or one Nu
            yielding a list or tuple of them, which is how a transform chosen
            at run time gets in.

    Notes:
        - Applied in order: ``MTransform(t, (f, g))`` yields ``g(f(term))``,
          the same as ``compose(f, g)`` from ``nu.tree``.
        - Non-mutating, like every transform: the term the child yielded is
          left as it was, and the rewritten one is a new term.
        - The transforms run on this side of any brace, on the term that came
          back, so they are live python callables. Shipped to another process
          with the tree, they cross through cloudpickle.
        - An empty set of transforms yields the term unchanged.

    Yields:
        The term after every transform, unevaluated.

    Raises:
        TypeError: the child did not yield a Nu term, the transforms child
            did not yield a list or tuple, an item in it is not callable, or
            a transform returned something that is not a Nu term.

    Example:
        >>> def doubled(term):
        ...     return term * 2
        >>> term, _ = nu.run(nu.MTransform(nu.Literal(nu.Int(21)), (doubled,)))
        >>> nu.run(term)[0]
        42
    """

    def __init__(self, term: object, transforms: Iterable[Transform] | ListArg[Transform]) -> None:
        # A plain iterable is packed into one literal tuple; a term stays as given.
        if not isinstance(transforms, Nu):
            transforms = tuple(transforms)
        super().__init__(term, transforms)

    @staticmethod
    def _apply(term: object, transforms: object) -> Nu:
        """``term`` after every transform in ``transforms``, each result checked."""
        from nu.tree import compose

        if not isinstance(term, Nu):
            msg = f"MTransform: the term child yielded {type(term).__name__}, not a Nu term"
            raise TypeError(msg)
        if not isinstance(transforms, (list, tuple)):
            msg = (
                "MTransform: transforms must be a list or tuple of Nu -> Nu callables, "
                f"got {type(transforms).__name__}"
            )
            raise TypeError(msg)
        return compose(*(_checked(t) for t in transforms))(term)

    def _compile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        term, transforms = children

        def thunk(rt: Runtime) -> object:
            return MTransform._apply(term(rt), transforms(rt))

        return thunk

    def _acompile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        term, transforms = children

        async def athunk(rt: Runtime) -> object:
            return MTransform._apply(await term(rt), await transforms(rt))

        return athunk


def _checked(transform: object) -> Transform:
    """``transform`` with its result checked to be a Nu term."""
    if not callable(transform):
        msg = f"MTransform: {type(transform).__name__} is not a Nu -> Nu callable"
        raise TypeError(msg)

    def checked(term: Nu) -> Nu:
        out = transform(term)
        if not isinstance(out, Nu):
            name = getattr(transform, "__name__", type(transform).__name__)
            msg = f"MTransform: transform {name} returned {type(out).__name__}, not a Nu term"
            raise TypeError(msg)
        return out

    return checked
