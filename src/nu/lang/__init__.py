"""Nu the language, layer 1 on the engine.

``lang`` is Nu defined on top of ``nu.engine``. Top-level vocabulary:

- ``nu``         - the ``Nu`` base class.
- ``kinds``      - the kind taxonomy (``Ref`` / ``Interaction`` / ``ScalarQuery`` / ...).
- ``surface``    - ``Surface``, the methods mixin a value ``Form`` and a typed Ref share.
- ``bracket``    - ``Bracket``, the lifecycle base every bracket subclasses.
- ``form``       - ``Form``, the node every value form extends.
- ``args``       - argument type aliases (``IntArg``, ``StrArg``, ...) for kind signatures.
- ``null``       - ``NULL``, the value an absent context read gives, and ``is_null``.
- ``sentinels``  - ``UNSET``, the internal argument marker.
- ``attributes`` - the attribute concerns (sort, cardinality, effects, execution).
- ``laws``       - ``LAWS`` and the predicate library.
- ``transform``  - ``Transform``, the ``Nu -> Nu`` callable a tree rewrite is.
- ``runtime``    - ``Runtime``, ``Context``, ``Budget``, lifecycle helpers.
- ``helpers``    - top-level user-facing entries (``run``, ``eval``, ``astream``, ...).
- ``wire``       - how a tree crosses a process boundary: cloudpickle both ways.

A Term is built from the kind taxonomy, ``compile``d against the schema,
then ``gate``d or ``validate``d, then driven through an entry.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from nu.engine import (
    Law,
    Predicate,
    Severity,
    Violation,
    gate,
    predicate,
)

from .args import (
    Arg,
    BoolArg,
    BytesArg,
    CallableArg,
    DictArg,
    FloatArg,
    FrozenSetArg,
    IntArg,
    ListArg,
    NoneArg,
    SetArg,
    StrArg,
    TupleArg,
)
from .attributes import (
    MATRIX,
    Attr,
    Cardinality,
    Effect,
    EffectSet,
    ExecOrder,
    Sort,
    build_schema,
    cardinality_of,
    matrix_sort,
    subsort,
)
from .bracket import Bracket
from .form import Form
from .kinds import (
    Action,
    ActionReduction,
    Command,
    CommandReduction,
    Control,
    Flow,
    Interaction,
    Policy,
    Query,
    QueryReduction,
    Reduction,
    Ref,
    ScalarAction,
    ScalarQuery,
    Span,
    Strategy,
    StreamAction,
    StreamQuery,
)
from .laws import LAWS
from .literal import Literal, MutableLiteralWarning
from .nu import Nu
from .null import NULL, Null, is_null
from .runtime import Context, Runtime
from .sentinels import (
    UNSET,
    Sentinel,
    Unset,
    is_sentinel,
)
from .surface import Surface
from .transform import Transform
from .typeinfo import TypeInfo, value_type_for


if TYPE_CHECKING:
    from nu.engine.structure import Schema

__all__ = [
    "LAWS",
    "MATRIX",
    "NULL",
    "SCHEMA",
    "UNSET",
    "Action",
    "ActionReduction",
    "Arg",
    "Attr",
    "BoolArg",
    "Bracket",
    "BytesArg",
    "CallableArg",
    "Cardinality",
    "Command",
    "CommandReduction",
    "Context",
    "Control",
    "DictArg",
    "Effect",
    "EffectSet",
    "ExecOrder",
    "FloatArg",
    "Flow",
    "Form",
    "FrozenSetArg",
    "IntArg",
    "Interaction",
    "Law",
    "ListArg",
    "Literal",
    "MutableLiteralWarning",
    "NoneArg",
    "Nu",
    "Null",
    "Policy",
    "Predicate",
    "Query",
    "QueryReduction",
    "Reduction",
    "Ref",
    "Runtime",
    "ScalarAction",
    "ScalarQuery",
    "Sentinel",
    "SetArg",
    "Severity",
    "Sort",
    "Span",
    "StrArg",
    "Strategy",
    "StreamAction",
    "StreamQuery",
    "Surface",
    "Transform",
    "TupleArg",
    "TypeInfo",
    "Unset",
    "Violation",
    "acollect",
    "aeval",
    "afirst",
    "alast",
    "arun",
    "build_schema",
    "cardinality_of",
    "collect",
    "compile",
    "eval",
    "eval_in_loop",
    "first",
    "gate",
    "is_null",
    "is_sentinel",
    "matrix_sort",
    "predicate",
    "run",
    "run_in_loop",
    "subsort",
    "validate",
    "value_type_for",
]

# The Nu schema, built and finalized once at import. Published, so a compiled
# Program pickles with a reference to it and recompiles against this same
# object on the other side.
SCHEMA: Schema = build_schema()

# Re-export the helper entries (compile/validate/run/eval/...) so callers can
# reach them as ``from nu.lang import compile`` too. Loaded after SCHEMA is
# built since helpers.compilation reads SCHEMA at import.
from .helpers import (  # noqa: E402
    acollect,
    aeval,
    afirst,
    alast,
    arun,
    collect,
    compile,
    eval,
    eval_in_loop,
    first,
    run,
    run_in_loop,
    validate,
)
