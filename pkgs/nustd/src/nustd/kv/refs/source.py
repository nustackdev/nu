"""kv source leaf: Nu source stored in a slot, constructible from it.

The stored form is the value form (source text on both sides), so the leaf
carries an interface rather than a codec: the ``MSource`` surface.
"""

from __future__ import annotations

from nu.meta import MSourceSurface

from .items import ItemRef


__all__ = ["MSourceRef"]


class MSourceRef(ItemRef, MSourceSurface):
    """A Nu program stored as source text in a KV leaf, with the MSource verbs.

    Reading it yields the source verbatim, the same as any str leaf. What the
    MSource surface adds is the ability to turn that stored text into a term
    and run it, so a program becomes a value a shape can hold, write and
    replace at run time.

    Notes:
        - No codec: source text is both the stored form and the value form,
          unlike the std refs that translate between the two.
        - Construction errors surface when the stored source is constructed,
          not when it is written, so bad source stores fine.

    Example:
        class App(Shape):
            job = MSourceRef.slot()
        run(App.job.set(SOURCE), ctx)
        run(nu.mrun(App.job.construct()), ctx)
    """
