"""The kv leaf for a UUID: kept as its hyphenated str in KV storage.

The leaf pairs the ``nustd.uuid`` value form with the kv leaf and
translates at the boundary: ``set`` lowers the value, a read lifts it back, so
the ref is an operand of the real value throughout. The leaf lives with
its library, not in ``nustd.kv``: a container declared with the Python type
holds untyped ``ObjectRef`` children, and a container declared with the leaf
class holds this one.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from nustd.kv.refs import ItemRef
from nustd.uuid.forms import UUIDSurface


if TYPE_CHECKING:
    from uuid import UUID


__all__ = ["UUIDRef"]


class UUIDRef(ItemRef, UUIDSurface):
    """A UUID leaf in KV storage, stored as its canonical hyphenated str.

    Notes:
        - Str on disk rather than 16 raw bytes, so the stored value is
          readable in a dump and matches what other systems expect.
        - Reads parse back to a UUID, so ``version``, ``int_`` and ``hex``
          are on the ref.
        - An absent leaf reads as NULL.

    Example:
        class Session(Shape):
            token = UUIDRef.slot()
        run(Session.token.set(uuid4()), ctx)
    """

    def _lift(self, raw: object) -> UUID:
        """Parse the stored str back to a UUID."""
        import uuid

        return raw if isinstance(raw, uuid.UUID) else uuid.UUID(str(raw))

    def _lower(self, value: object) -> object:
        """Store the value as its str form.

        Runs on the value when the write runs, so a literal and a term take one path.
        """
        return str(value)
