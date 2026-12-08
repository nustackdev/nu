"""``MValidate``: judge a compiled program against laws inside a running program.

The tree side of :func:`nu.engine.validate`. The carrier yields a compiled
:class:`~nu.engine.Program`; ``MValidate`` runs the given laws over every node
of it and yields the same program, or raises ``ValidationError`` on an
error-level violation. So a program chosen or built at run time can be held
to rules chosen at run time (no file system, no kv writes) before
:class:`~nu.meta.eval.MEval` drives it.

Children and fields
-------------------

``[program, laws]``, and no fields. Laws given as ``Law`` objects are packed
into one literal tuple; given as one Nu, it is evaluated and must yield a
list or tuple of them. Left out, the child is cut and they are the core
``LAWS``, read when the program is judged, so ``MValidate(program)`` is the
tree side of ``nu.validate``.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from nu.engine import Law, Program
from nu.lang import ScalarQuery
from nu.lang.nu import Nu
from nu.lang.sentinels import UNSET, Unset


if TYPE_CHECKING:
    from collections.abc import Callable, Iterable

    from nu.lang.args import ListArg
    from nu.lang.runtime import Runtime


__all__ = ["MValidate"]


class MValidate(ScalarQuery):
    """Validates the program its child yields against the given laws.

    Args:
        program: a Nu yielding a compiled ``Program`` (an ``MCompile``).
        laws: the laws to judge it by. Either an iterable of ``Law``
            objects, packed into one literal tuple, or one Nu yielding a list
            or tuple of them. Left out, the core ``LAWS``, what
            ``nu.validate`` checks.

    Notes:
        - Yields the very program it was handed, so ``MEval`` downstream
          drives what was judged, with no recompile.
        - Warning-level violations pass; only error-level ones raise. Read
          warnings with ``nu.gate`` on the host side.
        - Given laws replace the core ones rather than add to them, as
          ``nu.engine.validate`` takes exactly the laws it is handed.
          ``nu.mrun`` and a bare ``MEval`` still run the core laws on every
          drive; ``MProgram.eval()`` does not.
        - An empty list of laws is a pass-through.

    Yields:
        The same ``Program``.

    Raises:
        ValidationError: a law yields an error-level violation. The error's
            ``violations`` lists every one found.
        TypeError: the child did not yield a ``Program``, or an item in
            ``laws`` is not a ``Law``.

    Example:
        >>> from nu.lang.laws.predicates import of_sort
        >>> no_commands = nu.lang.Law(
        ...     "no_commands",
        ...     scope=of_sort(nu.lang.Sort.COMMAND),
        ...     holds=lambda program, path: False,
        ...     message="commands are not allowed here",
        ... )
        >>> program = nu.MCompile(nu.Literal(nu.Int(6) * 7))
        >>> nu.run(nu.MEval(nu.MValidate(program, (no_commands,))))[0]
        42
    """

    def __init__(self, program: object, laws: Iterable[Law] | ListArg[Law] | Unset = UNSET) -> None:
        if laws is UNSET:
            super().__init__(program)
            return
        # A plain iterable is packed into one literal tuple; a term stays as given.
        if not isinstance(laws, Nu):
            laws = tuple(laws)
        super().__init__(program, laws)

    @staticmethod
    def _judge(program: object, laws: object) -> Program:
        """``program`` once every law in ``laws`` holds on it; UNSET is the core ``LAWS``."""
        from nu.engine import validate as _validate

        if not isinstance(program, Program):
            msg = f"MValidate: the program child yielded {type(program).__name__}, not a Program"
            raise TypeError(msg)
        if laws is UNSET:
            from nu.lang.laws import LAWS

            laws = tuple(LAWS)
        if not isinstance(laws, (list, tuple)):
            msg = f"MValidate: laws must be a list or tuple of Law, got {type(laws).__name__}"
            raise TypeError(msg)
        for law in laws:
            if not isinstance(law, Law):
                msg = f"MValidate: {type(law).__name__} is not a Law"
                raise TypeError(msg)
        return _validate(program, *laws)

    def _compile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        program, *given = children

        def thunk(rt: Runtime) -> object:
            laws = given[0](rt) if given else UNSET
            return MValidate._judge(program(rt), laws)

        return thunk

    def _acompile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        program, *given = children

        async def athunk(rt: Runtime) -> object:
            laws = await given[0](rt) if given else UNSET
            return MValidate._judge(await program(rt), laws)

        return athunk
