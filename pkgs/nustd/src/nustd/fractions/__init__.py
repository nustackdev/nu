"""Nu surface for Python's ``fractions`` module - exact rational arithmetic.

Mirrors ``fractions`` 1-1: ``Fraction`` is the class (a Form), backed by
``fractions.Fraction``. ``fractions`` has no module-level functions, so there
are just two layers: ``forms`` (the class) and ``interactions`` (the
constructor and method atoms; property reads use core ``GetAttr``,
arithmetic and comparison use the core atoms). Import it like the stdlib::

    from nustd.fractions import Fraction
    import nustd.fractions as fractions    # fractions.Fraction.of(1, 3), ...

The leaves that hold these values in a Shape slot sit one submodule per
fabric: ``nustd.fractions.mem`` for ``nu.mem``, loaded with this package, and
``nustd.fractions.kv`` for ``nustd.kv``, imported by its own path.
"""

from __future__ import annotations

from nustd.fractions import mem
from nustd.fractions.args import FractionArg
from nustd.fractions.forms import Fraction


__all__ = ["Fraction", "FractionArg", "mem"]
