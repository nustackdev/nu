"""OutputRef: the Ref the capture terms reach the open capture's ``Output`` through."""

from __future__ import annotations

from typing import TYPE_CHECKING

from nu.context import FabricRef

from .fabric import Output
from .interactions import Pending, Take


if TYPE_CHECKING:
    from nu.forms import List
    from nu.forms.primitives import Bool


__all__ = ["OutputRef"]


class OutputRef(FabricRef):
    """The innermost open capture's ``Output``.

    Notes:
        - Reading it is a lookup: the ``Output`` a ``Capture`` bound, or
          NULL outside one. ``take`` and ``pending`` raise outside one.

    Yields:
        The bound ``Output``, or NULL.

    Example:
        out = capture.OutputRef()
        capture.capture(body=work >> Job.log.extend(out.take(final=True)))
    """

    fabric = Output

    def take(self, *, final: object = False) -> List:
        """The lines caught and not taken yet; see ``Take``."""
        from nu.forms import List

        return List(Take(self, final))

    def pending(self) -> Bool:
        """Whether a whole line was caught since the last take; see ``Pending``."""
        from nu.forms.primitives import Bool

        return Bool(Pending(self))
