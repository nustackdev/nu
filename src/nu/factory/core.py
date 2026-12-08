"""``InteractionFactory``: the generic mechanism for building atoms from callables.

One mechanism, ``InteractionFactory``: pass a base kind, a name, and a callable,
get back a real ``Nu`` subclass wired with sync / async thunks and
declared attributes. It collapses the "resolve the children, call
a Python function, return the result" boilerplate that most non-hot
interactions are.

``nu.core`` atoms stay hand-written end-to-end (a clean thunk, no extra hop)
for the hot path. The factory is for the rest: anything that just bridges to
a host callable.

A method call needs no special support here: an *unbound* method is a plain
callable whose first argument is the receiver, so ``d.weekday()`` is
``date.weekday(d)``. Bind the unbound method and pass the receiver as the
first child.

Supported base kinds: ``ScalarQuery``, ``Command``, ``ScalarAction``. Stream
(query or action), reduction, flow, and span have non-trivial dispatch shapes
the factory does not reproduce.

Yield semantics follow the base:
- ``ScalarQuery`` / ``ScalarAction`` -- the function's return value is yielded.
- ``Command`` -- the function runs for its side effect; the thunk returns ``None``.

Arguments. Children passed positionally land as positional args to the
callable; children passed by keyword land as keyword args. The split is
recorded in the atom's fields so ``compile`` can rebuild the call::

    DateOf(2026, 6, 30)            -> date(2026, 6, 30)
    DatetimeReplace(dt, hour=9)    -> datetime.replace(dt, hour=9)

Sync vs async is inferred from the callable. An ``async def`` produces a
class whose ``compile`` falls back to the base (which raises) and whose
``acompile`` awaits the function; the class also declares
``requires_async = True``. A plain ``def`` produces both paths.

NULL: no special handling. A NULL child is passed to the function like any
value, and the function's own Python decides.

Declared attributes are passed by keyword. Raw values are wrapped in
``Declared``; pre-built ``Attribute`` instances (including computed
``Synthesized`` / ``Inherited``) pass through unchanged::

    Touch = InteractionFactory(
        Command, "Touch", pathlib.Path.touch,
        mutates=frozenset({0}),
    )

The callable always receives resolved values, never the children's terms: a
ref child arrives as the value it holds, so a factory atom cannot write a
ref. Writes go through the ref's own interactions.

The thunks come from ``nu.lang.call``, the mechanism ``Literal(factory=f,
**kwargs)`` runs on too: a factory atom fixes the callable per class, a
factory Literal carries it as a field.

Note: IDEs and static type checkers see the return as ``type[B]`` where ``B``
is the base; they cannot show a docstring or signature specific to the
synthesised class. Hand-write the class when IDE discoverability matters.
"""

from __future__ import annotations

import copyreg
import inspect
import sys
from typing import TYPE_CHECKING, TypeVar, cast

from nu.engine.structure import Attribute, Declared
from nu.lang.call import call_athunk, call_thunk
from nu.lang.kinds import (
    Command,
    Flow,
    Reduction,
    ScalarAction,
    ScalarQuery,
    Span,
    StreamAction,
    StreamQuery,
)
from nu.lang.nu import Nu


if TYPE_CHECKING:
    from collections.abc import Callable

    from nu.lang.runtime import Runtime


__all__ = ["InteractionFactory"]

B = TypeVar("B", bound="Nu")

_ALLOWED_BASES: tuple[type, ...] = (ScalarQuery, Command, ScalarAction)
_REJECTED_BASES: tuple[type, ...] = (StreamQuery, StreamAction, Reduction, Flow, Span)


# --- pickling -------------------------------------------------------------
#
# A built atom has no class statement to be found by. Decorated, it sits at
# its function's name, and pickles as that reference. Otherwise its class
# pickles as the recipe it was built from (base, name, function, attributes),
# the function by reference, and unpickling returns the atom this process
# already built from that recipe, or builds it. Either way a term holding one
# reaches a pool worker as the same atom. A lambda has no reference to pickle
# by, so its atom never does.

#: Every atom built in this process, by recipe: unpickling hands back the same class.
_BUILT: dict[tuple[object, type, str], type] = {}

#: The metaclass built atoms take, one per base metaclass: what ``copyreg`` keys on.
_METAS: dict[type, type] = {}


def _built(base: type, name: str, fn: Callable[..., object], attributes: dict[str, object]) -> type:
    """The atom built from this recipe: the one this process holds, else a fresh build."""
    atom = _BUILT.get((fn, base, name))
    return atom if atom is not None else InteractionFactory(base, name, fn, **attributes)


def _reduce_built(cls: type) -> str | tuple[object, ...]:
    _, name, fn, _ = cls._recipe  # type: ignore[attr-defined]
    module = sys.modules.get(cls.__module__)
    for at in (name, getattr(fn, "__name__", None)):
        if at and getattr(module, at, None) is cls:
            return at
    return _built, cls._recipe  # type: ignore[attr-defined]


def _meta_for(base: type) -> type:
    meta = type(base)
    if meta not in _METAS:
        _METAS[meta] = type(f"Built{meta.__name__}", (meta,), {})
        copyreg.pickle(_METAS[meta], _reduce_built)
    return _METAS[meta]


def InteractionFactory(  # noqa: N802 -- a class factory; reads as a class at the call site
    base: type[B],
    name: str,
    fn: Callable[..., object],
    **attributes: object,
) -> type[B]:
    """Build a ``Nu`` subclass bound to a Python callable.

    See the module docstring for semantics. Returns a fresh class named
    ``name`` whose metaclass collects every declared attribute (and
    ``requires_async`` for ``async def`` targets).
    """
    if not isinstance(base, type):
        msg = (
            f"InteractionFactory base must subclass ScalarQuery, Command, "
            f"or ScalarAction (got {base!r})"
        )
        raise TypeError(msg)
    if issubclass(base, _REJECTED_BASES):
        msg = (
            f"InteractionFactory does not support stream, reduction, flow, "
            f"or span kinds (got {base.__name__})"
        )
        raise TypeError(msg)
    if not issubclass(base, _ALLOWED_BASES):
        msg = (
            f"InteractionFactory base must subclass ScalarQuery, Command, "
            f"or ScalarAction (got {base!r})"
        )
        raise TypeError(msg)

    is_async = inspect.iscoroutinefunction(fn) or inspect.isasyncgenfunction(fn)
    is_command = issubclass(base, Command)

    namespace: dict[str, object] = {}
    namespace["__module__"] = getattr(fn, "__module__", None) or __name__
    namespace["_recipe"] = (base, name, fn, dict(attributes))
    for attr_name, value in attributes.items():
        if isinstance(value, Attribute):
            if value.name is None:
                value.name = attr_name
            namespace[f"_{attr_name}"] = value
        else:
            namespace[f"_{attr_name}"] = Declared(value=value, name=attr_name)

    if is_async:
        namespace["_requires_async"] = Declared(value=True, name="requires_async")

    def init_method(self: Nu, *args: object, **kwargs: object) -> None:
        Nu.__init__(self, *args, *kwargs.values())
        # The keyword names are structure: they say which trailing child is
        # which parameter. The positional count follows from them. Underscore-
        # named: the base may be a Form (``Object``) whose ``__getattr__`` a
        # public field would shadow.
        self._kwkeys = tuple(kwargs.keys())

    namespace["__init__"] = init_method

    if not is_async:

        def compile_method(
            self: Nu,
            nid: int,
            children: tuple[Callable[[Runtime], object], ...],
        ) -> Callable[[Runtime], object]:
            kwkeys = cast("tuple[str, ...]", getattr(self, "_kwkeys", ()))
            npos = len(children) - len(kwkeys)
            return call_thunk(fn, children[:npos], kwkeys, children[npos:], void=is_command)

        namespace["_compile"] = compile_method

    def acompile_method(
        self: Nu,
        nid: int,
        children: tuple[Callable[[Runtime], object], ...],
    ) -> Callable[[Runtime], object]:
        kwkeys = cast("tuple[str, ...]", self._kwkeys)  # type: ignore[attr-defined]
        npos = len(children) - len(kwkeys)
        return call_athunk(fn, children[:npos], kwkeys, children[npos:], void=is_command)

    namespace["_acompile"] = acompile_method
    namespace["__doc__"] = f"Built atom calling {getattr(fn, '__qualname__', fn)!r}."

    atom = _meta_for(base)(name, (base,), namespace)
    _BUILT.setdefault((fn, base, name), atom)
    return atom  # type: ignore[return-value]
