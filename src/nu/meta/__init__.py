"""nu.meta: the meta level, programs as values inside nu.

The Python primitives that make and run nu programs (construct, transform,
compile, validate, eval) bridged into the tree as interactions, with a surface
method on each. Everything on this level carries the ``M`` prefix: a value is
``M`` plus the Python class it carries (form bare, surface and ref suffixed),
a verb is ``M`` plus the Python function it mirrors.

Values, one family each:

- ``MSource`` / ``MSourceSurface`` / ``MSourceRef`` -- source text that
  constructs a term. Stored, it is a ``MSourceRef`` (``nu.MSourceRef`` in mem,
  ``nustd.kv.MSourceRef`` in kv).
- ``MNu`` / ``MNuSurface`` -- a Nu term, code held as data. ``MNu.of(tree)``
  quotes a tree held in Python.
- ``MProgram`` / ``MProgramSurface`` -- the engine's compiled ``Program``.

Verbs, one atom each:

- ``MConstruct`` -- source in, the term it constructs out, built in the
  ``PyBrace`` bound on ctx.
- ``MTransform`` -- a term after ``Nu -> Nu`` transforms, applied in order.
- ``MCompile`` -- a term compiled against the running program's schema.
- ``MValidate`` -- a program judged by laws (the core ``LAWS`` when none are
  given), yielded unchanged.
- ``MEval`` -- a term or a program, validated against the core ``LAWS``
  (unless built with ``validate=False``) and driven in this runtime, sharing
  ctx and budget.

The pipeline, as surface methods, and its one-step form::

    MSource(src).construct().transform(t).compile().validate().eval()
    mrun(MSource(src).construct().transform(t))

The meta level mirrors ``nu.lang`` one to one: ``nu.compile`` is
``.compile()`` (``MCompile``), ``nu.validate`` is ``.validate()``
(``MValidate``), ``nu.eval`` is ``.eval()`` (``MEval(..., validate=False)``)
and ``nu.run`` is ``mrun`` (``MEval``). Next to them, ``PyBrace.construct``
is ``MConstruct`` and ``nu.tree.compose`` is ``MTransform``. Module-level
functions here carry the lowercase ``m``; methods on the values do not.

``PyBrace`` is the environment source is *constructed* in, bound on ctx with
``Provide``. No Nu is ever run inside a brace and nothing but plain data
crosses into one; exactly two things come back, a Nu term or a Diagnostic.

``nu.lang`` keeps the vocabulary MEval leans on (``Sort.DYNAMIC``,
``Attr.HAS_DYNAMIC``) but has no knowledge of MEval itself. Importing
``nu.meta`` registers MEval's placement law (``eval_carrier_is_scalar``) into
``nu.lang.laws.LAWS``.
"""

from __future__ import annotations

from .brace import PyBrace
from .compile import MCompile
from .construct import MConstruct
from .constructors import BraceError, Constructor, InProcess, Venv
from .diagnostics import ConstructionError, Diagnostic
from .eval import MEval
from .eval_promise import EvalPromiseError
from .forms import MNu, MProgram, MSource
from .run import mrun
from .surfaces import MNuSurface, MProgramSurface, MSourceSurface
from .transform import MTransform
from .validate import MValidate


__all__ = [
    "BraceError",
    "ConstructionError",
    "Constructor",
    "Diagnostic",
    "EvalPromiseError",
    "InProcess",
    "MCompile",
    "MConstruct",
    "MEval",
    "MNu",
    "MNuSurface",
    "MProgram",
    "MProgramSurface",
    "MSource",
    "MSourceSurface",
    "MTransform",
    "MValidate",
    "PyBrace",
    "Venv",
    "mrun",
]


# Register the meta laws with ``nu.lang.laws.LAWS`` at import time. LAWS is a
# mutable list on the lang side; every consumer reads it live. Kept guarded so
# a re-import (e.g. reloading during tests) does not double-add.
def _register_meta_laws() -> None:
    from nu.lang import laws as _lang_laws

    from .laws import LAWS as META_LAWS

    if getattr(_lang_laws, "_meta_laws_registered", False):
        return
    _lang_laws.LAWS.extend(META_LAWS)
    _lang_laws._meta_laws_registered = True


_register_meta_laws()
