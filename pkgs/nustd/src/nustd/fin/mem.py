"""The mem leaves for basis points and percentages: kept as their raw number in a plain dict.

Each leaf pairs the ``nustd.fin`` value form with the mem leaf and
translates at the boundary: ``set`` lowers the value, a read lifts it back, so
the ref is an operand of the real value throughout. The leaves live with
their library, not in ``nu.mem``: a container declared with the Python type
holds untyped ``ObjectRef`` children, and a container declared with the leaf
class holds these.
"""

from __future__ import annotations

from nu.mem.refs import ItemRef
from nustd.fin.forms import BasisPointSurface, PercentageSurface
from nustd.fin.native import PyBasisPoint, PyPercentage


__all__ = ["BasisPointRef", "PercentageRef"]


class BasisPointRef(ItemRef, BasisPointSurface):
    """A BasisPoint slot in the dict substrate, stored as a raw int of bps.

    Args:
        address: this level's key, a literal or a Nu term yielding one.

    Notes:
        - Stored as the bps count itself (250 for 2.5%), an int, so no
          rounding creeps in the way a stored float would.

    Yields:
        A BasisPoint wrapping the stored int. NULL when the slot was never
        written.

    Example:
        >>> from nustd.fin import PyBasisPoint
        >>> class Fees(nu.Shape):
        ...     taker = nustd.fin.mem.BasisPointRef.slot()
        >>> data = {}
        >>> ctx = nu.Context().bind(dict, data, Fees)
        >>> _ = nu.run(Fees.taker.set(PyBasisPoint(250)), ctx)
        >>> data
        {'taker': 250}
        >>> nu.run(Fees.taker.apply(1000), ctx)[0]
        25.0
    """

    def _lift(self, raw: object) -> PyBasisPoint:
        """Wrap the stored int back as a BasisPoint."""
        return raw if isinstance(raw, PyBasisPoint) else PyBasisPoint(int(raw))  # type: ignore[arg-type]

    def _lower(self, value: object) -> object:
        """Store the value as a plain int; a fractional input truncates toward zero.

        Runs on the value when the write runs, so a literal and a term take one path.
        """
        return int(value)  # type: ignore[call-overload]


class PercentageRef(ItemRef, PercentageSurface):
    """A Percentage slot in the dict substrate, stored as a raw float.

    Args:
        address: this level's key, a literal or a Nu term yielding one.

    Notes:
        - Stored as the percentage number itself (2.5 for 2.5%), not the
          0.025 decimal fraction.

    Yields:
        A Percentage wrapping the stored float. NULL when the slot was never
        written.

    Example:
        >>> from nustd.fin import PyPercentage
        >>> class Fees(nu.Shape):
        ...     rate = nustd.fin.mem.PercentageRef.slot()
        >>> data = {}
        >>> ctx = nu.Context().bind(dict, data, Fees)
        >>> _ = nu.run(Fees.rate.set(PyPercentage(2.5)), ctx)
        >>> data
        {'rate': 2.5}
        >>> nu.run(Fees.rate.to_bps(), ctx)[0]
        250
    """

    def _lift(self, raw: object) -> PyPercentage:
        """Wrap the stored float back as a Percentage."""
        return raw if isinstance(raw, PyPercentage) else PyPercentage(float(raw))  # type: ignore[arg-type]

    def _lower(self, value: object) -> object:
        """Store the value as a plain float, the percentage itself: 12.5 for 12.5 percent.

        Runs on the value when the write runs, so a literal and a term take one path.
        """
        return float(value)  # type: ignore[arg-type]
