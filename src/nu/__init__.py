# ruff: noqa
"""Nu: the interaction primitive.

Build apps in one primitive that spans your whole stack (databases, UIs,
AI agents, and services). No glue. 50x less code.

Two ways to import. Grab what you need flat from the root:

    from nu import Int, Sequential, Retry, Nu, run

Or reach a subpackage by dot-access:

    import nu
    nu.forms.Int        nu.core.Add
    nu.surfaces.IntSurface
    nu.core.flows.Sequential     nu.core.errors.Retry
    nu.shape.Shape      nu.tree.map_nodes
    nu.mem.IntRef       nu.context.FabricRef

The mem fabric (``nu.mem``) is core: local state over plain dicts, its refs
and interactions flat at the root too. The other fabrics and the standard
library live one import away, in `nustd`::

    import nustd
    nustd.kv.presets.memory_storage    nustd.ui.Section
    nustd.decimal.mem.DecimalRef       nustd.uuid.UUID
"""

from __future__ import annotations

from importlib.metadata import PackageNotFoundError, version as _version


try:
    __version__ = _version("nucore")
except PackageNotFoundError:
    __version__ = "0.0.0+dev"
del _version, PackageNotFoundError

# Subpackage namespaces for dot-access.
# Early group: pure layers with no dependency on the flat root surface.
from . import context, core, engine, factory, forms, inspect, lang, meta, surfaces, tree
from .domains import shape

# The mem fabric builds on the shape domain and the forms, so it comes after.
from . import mem

# Flat re-exports: the program-authoring surface.
from .context import (
    Fabric,
    FabricExists,
    FabricRef,
    Bind,
    BindDict,
    BindList,
    With,
    Unbind,
)
from .core import *
from .core.flows import *
from .core.spans import *
from .core.errors import *
from .forms import *
from .surfaces import *

# Shape DSL only; fabric atoms (Load, SetCmd, ...) stay at nu.shape.*.
from .domains.shape import Shape, Slot

# The mem fabric's refs and interactions: local state is part of every program.
from .mem import (
    BoolRef,
    BytesRef,
    Debounce,
    DictRef,
    FloatRef,
    IntRef,
    ListRef,
    MSourceRef,
    ObjectRef,
    SetRef,
    ShapeRef,
    StrRef,
    Throttle,
    let,
)
from .domains.service import Method, Service

# The meta level (nu.meta): programs as values. Flat, because the M names are
# one authoring vocabulary: the value forms you start a chain from
# (``nu.MSource``, ``nu.MNu``, ``nu.MProgram``) sit with the other Forms on the
# flat surface, and the verbs they compose (``nu.MConstruct``,
# ``nu.MTransform``, ``nu.MCompile``, ``nu.MValidate``, ``nu.MEval``) sit with
# the other atoms, so a tree written without the methods reads the same.
# ``nu.mrun`` is the meta ``nu.run``: compile, validate and drive a term in
# the tree. The stored form, ``nu.MSourceRef``, comes in with the mem refs
# above. The surfaces, the brace resource and the error types stay at
# ``nu.meta.*``, the same way ``nustd.pool.pools.mp.ProcessPool`` does.
from .meta import (
    MCompile,
    MConstruct,
    MEval,
    MNu,
    MProgram,
    MSource,
    MTransform,
    MValidate,
    mrun,
)

# Language essentials, curated to the building blocks of a Nu program:
#   - the root kind (``Nu``) and ``Surface``, the methods mixin custom forms
#     and refs build on;
#   - the kind hierarchy (``Ref``, ``Interaction``, ``Query`` / ``ScalarQuery``
#     / ``StreamQuery``, ``Command``, ``Action`` / ``ScalarAction`` /
#     ``StreamAction``, ``Flow`` / ``Strategy`` / ``Control``, ``Span`` /
#     ``Bracket`` / ``Policy`` / ``Form``), and the reduction role (``Reduction`` and
#     its ``QueryReduction``, ``ActionReduction``, ``CommandReduction``);
#   - the argument aliases used in kind signatures (``Arg`` and the typed
#     ``*Arg`` aliases);
#   - ``Transform``, the ``Nu -> Nu`` callable the meta verbs and the tree
#     toolkit take.
from .lang import (
    Action,
    ActionReduction,
    Arg,
    BoolArg,
    Bracket,
    BytesArg,
    CallableArg,
    Command,
    CommandReduction,
    Context,
    Control,
    DictArg,
    FloatArg,
    Flow,
    Form,
    FrozenSetArg,
    IntArg,
    Interaction,
    ListArg,
    Literal,
    MutableLiteralWarning,
    NoneArg,
    Nu,
    Policy,
    Query,
    QueryReduction,
    Reduction,
    Ref,
    Runtime,
    ScalarAction,
    ScalarQuery,
    SetArg,
    Span,
    StrArg,
    Strategy,
    StreamAction,
    StreamQuery,
    Surface,
    Transform,
    TupleArg,
)

# Atom builders (nu.factory subpackage): factories + @host.
from .factory import (
    InteractionFactory,
    host,
)

# Display (nu.lang.render). ``print(term)`` and ``repr(term)`` already route
# here through the dunders; these are the flat handles (render_str takes as_=).
from .lang.render import render_repr, render_str

# Entry points.
from .lang.helpers import (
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

# NOTE: several flat re-exports above shadow Python builtins at module scope
# — coercion atoms (``set``/``frozenset``/``tuple``/``list``/``dict``/``int``/
# ``float``/``str``/``bool``), the builtin mirrors (``sorted``/``format``), IO
# atoms (``print``/``input``), and language
# helpers (``compile``/``eval``). They stay reachable as ``nu.set`` etc., but
# ``from nu import *`` skips them (see ``_SHADOWS_BUILTIN`` below) so callers
# don't get their builtins silently swapped. Any set/dict-builder logic in
# THIS file must use literals (``{...}``) — never the shadowed callables.
#
# __all__ = every name bound above (minus privates, the ``__future__`` shim,
# the internal ``domains`` layer, and any name shadowing a Python builtin),
# so ``from nu import *`` and IDE discovery see the flat surface. Builtin-
# shadowing names stay reachable as ``nu.<name>`` — the module dict is
# unchanged, only ``__all__`` is filtered — so ``import *`` cannot silently
# rebind ``set``/``print``/etc. in the caller's namespace.
import builtins as _builtins  # noqa: E402  (placed here to avoid the shadowed scope above)

_HIDDEN = {"annotations", "domains"}
_SHADOWS_BUILTIN = {n for n in dir(_builtins) if not n.startswith("_")}
_names = dir()
__all__ = _builtins.sorted(
    ({*_names} - _HIDDEN - _SHADOWS_BUILTIN) - {n for n in _names if n.startswith("_")}
)
del _builtins, _names
