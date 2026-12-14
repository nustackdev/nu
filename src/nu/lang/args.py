"""Argument type aliases for Nu kind class signatures.

A kind that takes a python ``int`` (or a Nu that yields one) declares
its slot type as ``IntArg`` rather than spelling ``int | Nu | Null``
each time. The aliases keep concrete kind signatures short and readable
while still admitting the full algebraic surface (a raw python value, a
Nu sub-tree producing one, or NULL from an absent read).

Each specialized alias also admits ``Object`` explicitly: the honest
terminal is consumable everywhere. This is redundant with the ``Nu
[Any]`` variance trick (``Nu[Any]`` already substitutes for ``Nu[int]``
etc.), but stating it in the alias makes the surface readable in code -
you can see at a glance that ``IntArg`` welcomes a dynamic value.

``Arg[T]`` is the generic form. The specialized aliases (``IntArg``,
``StrArg``, ...) cover the common scalar and collection cases.

Import note: ``Object`` lives in ``nu.forms`` which imports from
``nu.lang``, so a runtime import here would cycle. PEP 695 ``type`` aliases
evaluate their RHS lazily (``TypeAliasType.__value__`` is only touched by
mypy or explicit introspection), so a ``TYPE_CHECKING``-only import is
sufficient: mypy sees the name, runtime never does.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, TypeAlias, TypeVar

from typing_extensions import TypeAliasType, TypeVarTuple


if TYPE_CHECKING:
    from collections.abc import Callable

    from nu.forms.primitives import Object

    from .nu import Nu
    from .null import Null


__all__ = [
    "Arg",
    "BoolArg",
    "BytesArg",
    "CallableArg",
    "DictArg",
    "FloatArg",
    "FrozenSetArg",
    "IntArg",
    "ListArg",
    "NoneArg",
    "SetArg",
    "StrArg",
    "TupleArg",
]


_T = TypeVar("_T")
_K = TypeVar("_K")
_V = TypeVar("_V")
_Ts = TypeVarTuple("_Ts")


Arg = TypeAliasType("Arg", "_T | Nu[_T] | Object | Null", type_params=(_T,))

IntArg: TypeAlias = "int | Nu[int] | Object | Null"
FloatArg: TypeAlias = "float | Nu[float] | Object | Null"
StrArg: TypeAlias = "str | Nu[str] | Object | Null"
BoolArg: TypeAlias = "bool | Nu[bool] | Object | Null"
BytesArg: TypeAlias = "bytes | Nu[bytes] | Object | Null"
NoneArg: TypeAlias = "Nu[None] | Object | Null | None"
CallableArg: TypeAlias = "Callable[..., Any] | Nu[Callable[..., Any]] | Object | Null"

ListArg = TypeAliasType("ListArg", "list[_V] | Nu[list[_V]] | Object | Null", type_params=(_V,))
DictArg = TypeAliasType(
    "DictArg", "dict[_K, _V] | Nu[dict[_K, _V]] | Object | Null", type_params=(_K, _V)
)
SetArg = TypeAliasType("SetArg", "set[_T] | Nu[set[_T]] | Object | Null", type_params=(_T,))
FrozenSetArg = TypeAliasType(
    "FrozenSetArg", "frozenset[_T] | Nu[frozenset[_T]] | Object | Null", type_params=(_T,)
)
TupleArg = TypeAliasType(
    "TupleArg", "tuple[*_Ts] | Nu[tuple[*_Ts]] | Object | Null", type_params=(_Ts,)
)
