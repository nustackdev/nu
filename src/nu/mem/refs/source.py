"""mem source leaf: Nu source stored in a slot, constructible from it.

The stored form is the value form (source text on both sides), so the leaf
carries an interface rather than a codec: the ``MSource`` surface.
"""

from __future__ import annotations

from nu.meta.surfaces import MSourceSurface

from .items import ItemRef


__all__ = ["MSourceRef"]


class MSourceRef(ItemRef, MSourceSurface):
    """A slot holding Nu program source, with the MSource verbs on it.

    The stored value is Python source text defining ``out()``, and the same
    text on both sides: no codec, unlike the ``std`` refs whose domain type
    the substrate cannot hold. What the ``MSource`` surface adds is the
    interface - ``construct`` builds the term the source describes, and
    ``nu.mrun(ref.construct())`` builds it and drives it - so a program becomes a
    field like any other, written and rewritten while the app is up.

    Args:
        address: this level's key, a literal or a Nu term yielding one.

    Notes:
        - Reading the ref yields the source verbatim; ``.construct()`` is
          what turns it into a tree.
        - Constructing from a slot that was never written raises:
          construction gets NULL where it wants source.

    Yields:
        The stored source text.

    Example:
        >>> class App(nu.Shape):
        ...     job = nu.MSourceRef.slot()
        >>> source = '''
        ... import nu
        ...
        ... def out(n):
        ...     return nu.Add(n, 2)
        ... '''
        >>> ctx = nu.Context().bind(dict, {}, App)
        >>> _ = nu.run(App.job.set(source), ctx)
        >>> nu.run(nu.mrun(App.job.construct(scope={"n": 1})), ctx)[0]
        3
    """
