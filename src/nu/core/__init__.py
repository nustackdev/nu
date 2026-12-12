"""Nu core: every interaction a program is built from.

``nu.core`` is the home of the atoms. Its own surface is the native standard
terms - the builtins - and the three other atom families sit beside them as
subpackages:

- ``flows``    - control flow (``Sequential``, ``Parallel``, ``Race``, ``IfDo``,
  ``WhileDo``).
- ``spans``    - transparent wrappers governing a region (``Transaction``,
  ``Snapshot``).
- ``errors``   - raising, checks and failure policies (``Raise``, ``Reject``,
  ``Ensure``, ``Require``, ``TryCatch``, ``Retry``, ``Timeout``).
- ``reactive`` - the reactivity standard: the observer contract, the
  ``On*Change`` atoms fabrics bind against, and the flows that run bodies on
  change (event: ``ReactOnce`` and kin; level: ``Reconcile`` and kin).

Everything under here is an Interaction. Forms (``nu.forms``), the kind
taxonomy (``nu.lang``) and the fabric refs (``nu.context``, and the fabrics in
``nustd``) are separate concerns with their own homes. The whole surface
re-exports flat from the root, so day to day you write ``nu.Add`` /
``nu.Sequential`` / ``nu.Retry`` and never name this package.

The native standard terms
-------------------------

Concrete atoms layered on ``nu.lang``'s sort taxonomy - the kinds a real Nu
program is built from. The goal is a 1:1 map of Python's native builtin
functions (the ones that are not methods of a class) onto Nu interactions:
``abs`` -> ``Abs``, ``getattr`` -> ``GetAttr``, ``print`` -> ``Print``. Library
functions (itertools, functools, ...) are not core; they land in ``nustd`` in a
later pass. Class methods land in extensions later too.

Files group atoms by **Python domain**, not by sort - one file per logical
family, crossing Query / Command / Action as the builtins do:

- ``literal`` - the constant-yielding ScalarQuery
- ``arithmetic`` - numeric ops (Add, Sub, Mul, Pow, Abs, DivMod, Round)
- ``comparison`` - ordering and identity (Eq, Lt, Gt, Is)
- ``logical`` - boolean ops (And, Or, Not, ToBool)
- ``conditional`` - value-yielding branch selection (If, Switch)
- ``bitwise`` - bit ops (BitAnd, BitOr, BitXor, LShift)
- ``cast`` - type construction / conversion (ToInt, ToStr, ToList, ToDict, ToSet)
- ``repr`` - representations (Repr, Format, Bin, Hex, Ord, Chr)
- ``access`` - item and attribute access (GetItem, Len, GetAttr, SetAttr)
- ``iteration`` - iterator sources (Iter, Next, Enumerate, Zip, Reversed) and StepUntil
- ``transform`` - iterable transforms (Map, Filter, Flatten as stream lenses;
  Sorted yields a list)
- ``reduction`` - stream-to-scalar folds (Sum, Min, Max, AnyOf, AllOf, Collect)
- ``reflection`` - introspection (Type, IsInstance, IsCallable, Id, Hash)
- ``null``     - the queries that know NULL (IsNull, Fallback)
- ``io`` - console effects through the stdio fabric (Print, Input).
        Logging lives at ``nustd.logging`` -- a Python ``logging`` module wrap.
- ``dynamic`` - host-namespace escape hatches (Globals, Locals)

This surface is the pure Python builtins. The fabric interactions (writing
through a Ref into the Context store, a database, stdio) live in their own
fabric dirs - ``nu.context`` owns ``FabricRef``, ``nu.mem`` the local
slots, not here - and the Forms layer (types, classes) has its own home at ``nu.forms``.
Flows, spans and errors (Seq, Par, If, Transaction, Retry) are the subpackages above.
"""

from __future__ import annotations

# Subpackage dot-access: ``nu.core.flows.Race``, ``nu.core.errors.Retry``,
# ``nu.core.reactive.OnChange``. Flows, spans and errors re-export flat from the nu
# root, not from here. The reactive atoms and flows are the exception: they
# re-export from here, the contract types (``Subscription``,
# ``ObserverProtocol``) stay at ``nu.core.reactive``.
from nu.core import errors, flows, reactive, spans  # noqa: F401
from nu.core.access import (
    Contains,
    DelAttr,
    DelItem,
    GetAttr,
    GetItem,
    HasAttr,
    Len,
    SetAttr,
    SetItem,
    Slice,
)
from nu.core.arithmetic import (
    Abs,
    Add,
    Div,
    DivMod,
    FloorDiv,
    MatMul,
    Mod,
    Mul,
    Neg,
    Pos,
    Pow,
    Round,
    Sub,
)
from nu.core.bitwise import (
    BitAnd,
    BitNot,
    BitOr,
    BitXor,
    LShift,
    RShift,
)
from nu.core.cast import (
    ToByteArray,
    ToBytes,
    ToComplex,
    ToDict,
    ToFloat,
    ToFrozenSet,
    ToInt,
    ToList,
    ToSet,
    ToStr,
    ToTuple,
)
from nu.core.cast_fns import (
    dict,
    float,
    format,
    frozenset,
    int,
    list,
    set,
    sorted,
    str,
    tuple,
)
from nu.core.comparison import Eq, Ge, Gt, Is, Le, Lt, Ne
from nu.core.conditional import If, Switch
from nu.core.dynamic import Globals, Locals
from nu.core.io import STDERR, STDIN, STDOUT, Input, Print, input, print
from nu.core.iteration import Enumerate, Iter, Next, Reversed, StepUntil, Zip
from nu.core.logical import And, Not, Or, ToBool, bool
from nu.core.null import Fallback, IsNull
from nu.core.reactive import (
    RECHECK_AFTER,
    RECHECK_EVERY,
    OnAny,
    OnAnyEach,
    OnChange,
    OnChildChange,
    OnChildrenChange,
    OnDescendantsChange,
    OnLenChange,
    OnOrderChange,
    OnPrimitiveChange,
    ReactEach,
    ReactEvery,
    ReactLatest,
    ReactLatestEach,
    ReactOnce,
    ReactWhile,
    Reconcile,
    ReconcileEach,
    ReconcileLatest,
    ReconcileLatestEach,
    ReconcileWhile,
    WaitUntil,
)
from nu.core.reduction import (
    AllOf,
    AnyOf,
    Collect,
    Count,
    First,
    Last,
    Max,
    Min,
    Sum,
)
from nu.core.reflection import (
    Dir,
    Hash,
    Id,
    IsCallable,
    IsInstance,
    IsSubclass,
    Type,
    Vars,
)
from nu.core.repr import (
    Ascii,
    Bin,
    Chr,
    Format,
    Hex,
    Oct,
    Ord,
    Repr,
)
from nu.core.transform import (
    Filter,
    Flatten,
    Map,
    SortBy,
    Sorted,
    Unique,
)


__all__ = [
    "RECHECK_AFTER",
    "RECHECK_EVERY",
    "STDERR",
    "STDIN",
    "STDOUT",
    "Abs",
    "Add",
    "AllOf",
    "And",
    "AnyOf",
    "Ascii",
    "Bin",
    "BitAnd",
    "BitNot",
    "BitOr",
    "BitXor",
    "Chr",
    "Collect",
    "Contains",
    "Count",
    "DelAttr",
    "DelItem",
    "Dir",
    "Div",
    "DivMod",
    "Enumerate",
    "Eq",
    "Fallback",
    "Filter",
    "First",
    "Flatten",
    "FloorDiv",
    "Format",
    "Ge",
    "GetAttr",
    "GetItem",
    "Globals",
    "Gt",
    "HasAttr",
    "Hash",
    "Hex",
    "Id",
    "If",
    "Input",
    "Is",
    "IsCallable",
    "IsInstance",
    "IsNull",
    "IsSubclass",
    "Iter",
    "LShift",
    "Last",
    "Le",
    "Len",
    "Locals",
    "Lt",
    "Map",
    "MatMul",
    "Max",
    "Min",
    "Mod",
    "Mul",
    "Ne",
    "Neg",
    "Next",
    "Not",
    "Oct",
    "OnAny",
    "OnAnyEach",
    "OnChange",
    "OnChildChange",
    "OnChildrenChange",
    "OnDescendantsChange",
    "OnLenChange",
    "OnOrderChange",
    "OnPrimitiveChange",
    "Or",
    "Ord",
    "Pos",
    "Pow",
    "Print",
    "RShift",
    "ReactEach",
    "ReactEvery",
    "ReactLatest",
    "ReactLatestEach",
    "ReactOnce",
    "ReactWhile",
    "Reconcile",
    "ReconcileEach",
    "ReconcileLatest",
    "ReconcileLatestEach",
    "ReconcileWhile",
    "Repr",
    "Reversed",
    "Round",
    "SetAttr",
    "SetItem",
    "Slice",
    "SortBy",
    "Sorted",
    "StepUntil",
    "Sub",
    "Sum",
    "Switch",
    "ToBool",
    "ToByteArray",
    "ToBytes",
    "ToComplex",
    "ToDict",
    "ToFloat",
    "ToFrozenSet",
    "ToInt",
    "ToList",
    "ToSet",
    "ToStr",
    "ToTuple",
    "Type",
    "Unique",
    "Vars",
    "WaitUntil",
    "Zip",
    "bool",
    "dict",
    "float",
    "format",
    "frozenset",
    "input",
    "int",
    "list",
    "print",
    "set",
    "sorted",
    "str",
    "tuple",
]
