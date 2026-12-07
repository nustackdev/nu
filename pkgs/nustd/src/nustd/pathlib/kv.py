"""The kv leaf for a path: kept as its str in KV storage.

The leaf pairs the ``nustd.pathlib`` value form with the kv leaf and
translates at the boundary: ``set`` lowers the value, a read lifts it back, so
the ref is an operand of the real value throughout. The leaf lives with
its library, not in ``nustd.kv``: a container declared with the Python type
holds untyped ``ObjectRef`` children, and a container declared with the leaf
class holds this one.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from nustd.kv.refs import ItemRef
from nustd.pathlib.forms import PathSurface


if TYPE_CHECKING:
    from pathlib import PurePath


__all__ = ["PathRef"]


class PathRef(ItemRef, PathSurface):
    """A filesystem path leaf in KV storage, stored as its str form.

    Notes:
        - Reads come back as a PurePath, so the path surface is the pure
          one: parts, parents, suffixes, joins. Nothing here touches a
          filesystem.
        - Stored as written, so a path written on one platform reads back
          with that platform's separators.
        - An absent leaf reads as NULL.

    Example:
        class Job(Shape):
            outdir = PathRef.slot()
        run(Job.outdir.set(PurePath("/var/log")), ctx)
    """

    def _lift(self, raw: object) -> PurePath:
        """Parse the stored str back to a PurePath."""
        from pathlib import PurePath

        return raw if isinstance(raw, PurePath) else PurePath(str(raw))

    def _lower(self, value: object) -> object:
        """Store the value as its str form.

        Runs on the value when the write runs, so a literal and a term take one path.
        """
        return str(value)
