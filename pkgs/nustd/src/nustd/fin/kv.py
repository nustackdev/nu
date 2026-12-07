"""The kv leaves for basis points and percentages: kept as their raw number in KV storage.

Each leaf pairs the ``nustd.fin`` value form with the kv leaf and
translates at the boundary: ``set`` lowers the value, a read lifts it back, so
the ref is an operand of the real value throughout. The leaves live with
their library, not in ``nustd.kv``: a container declared with the Python type
holds untyped ``ObjectRef`` children, and a container declared with the leaf
class holds these.
"""

from __future__ import annotations

from nustd.fin.forms import BasisPointSurface, PercentageSurface
from nustd.fin.native import PyBasisPoint, PyPercentage
from nustd.kv.refs import ItemRef


__all__ = ["BasisPointRef", "PercentageRef"]


class BasisPointRef(ItemRef, BasisPointSurface):
    """A BasisPoint leaf in KV storage, stored as the raw int count of bps.

    Notes:
        - Stored as an int, so a rate is exact and no float rounding creeps
          in between writes and reads.
        - Reads wrap the int back into a BasisPoint, so the conversions
          (``to_pct``, ``to_dec``) and the fee helpers are there on the ref.
        - An absent leaf reads as NULL, not as zero bps.

    Example:
        class Fee(Shape):
            taker = BasisPointRef.slot()
        run(Fee.taker.set(25), ctx)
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
    """A Percentage leaf in KV storage, stored as the raw float percentage.

    Notes:
        - Stored as the percentage itself, not as a fraction: 12.5 percent
          is 12.5 on disk, not 0.125.
        - Reads wrap the float back into a Percentage, so the conversions
          (``to_dec``, ``to_bps``) and the apply helpers are on the ref.
        - Float storage, so it carries float rounding; BasisPointRef is the
          exact one.

    Example:
        class Fee(Shape):
            slippage = PercentageRef.slot()
        run(Fee.slippage.set(0.5), ctx)
    """

    def _lift(self, raw: object) -> PyPercentage:
        """Wrap the stored float back as a Percentage."""
        return raw if isinstance(raw, PyPercentage) else PyPercentage(float(raw))  # type: ignore[arg-type]

    def _lower(self, value: object) -> object:
        """Store the value as a plain float, the percentage itself: 12.5 for 12.5 percent.

        Runs on the value when the write runs, so a literal and a term take one path.
        """
        return float(value)  # type: ignore[arg-type]
