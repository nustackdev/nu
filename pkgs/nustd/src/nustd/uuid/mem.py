"""The mem leaf for a UUID: kept as its hyphenated str in a plain dict.

The leaf pairs the ``nustd.uuid`` value form with the mem leaf and
translates at the boundary: ``set`` lowers the value, a read lifts it back, so
the ref is an operand of the real value throughout. The leaf lives with
its library, not in ``nu.mem``: a container declared with the Python type
holds untyped ``ObjectRef`` children, and a container declared with the leaf
class holds this one.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from nu.mem.refs import ItemRef
from nustd.uuid.forms import UUIDSurface


if TYPE_CHECKING:
    from uuid import UUID


__all__ = ["UUIDRef"]


class UUIDRef(ItemRef, UUIDSurface):
    """A UUID slot in the dict substrate, stored as its hyphenated string.

    Args:
        address: this level's key, a literal or a Nu term yielding one.

    Notes:
        - Parsing on read is ``uuid.UUID(str)``, which takes the hyphenated
          form, a bare hex run, or a URN, so a hand-filled dict is forgiving.

    Yields:
        A UUID parsed from the stored string. NULL when the slot was never
        written.

    Example:
        >>> import uuid
        >>> class Row(nu.Shape):
        ...     rid = nustd.uuid.mem.UUIDRef.slot()
        >>> data = {}
        >>> ctx = nu.Context().bind(dict, data, Row)
        >>> _ = nu.run(Row.rid.set(uuid.UUID(int=1)), ctx)
        >>> data
        {'rid': '00000000-0000-0000-0000-000000000001'}
        >>> nu.run(Row.rid.int_(), ctx)[0]
        1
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
