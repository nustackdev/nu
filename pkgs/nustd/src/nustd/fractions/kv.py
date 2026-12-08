"""The kv leaf for a Fraction: kept as its ``n/d`` str, so the ratio stays exact.

The leaf pairs the ``nustd.fractions`` value form with the kv leaf and
translates at the boundary: ``set`` lowers the value, a read lifts it back, so
the ref is an operand of the real value throughout. The leaf lives with
its library, not in ``nustd.kv``: a container declared with the Python type
holds untyped ``ObjectRef`` children, and a container declared with the leaf
class holds this one.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from nustd.fractions.forms import FractionSurface
from nustd.kv.refs import ItemRef


if TYPE_CHECKING:
    from fractions import Fraction


__all__ = ["FractionRef"]


class FractionRef(ItemRef, FractionSurface):
    """A Fraction leaf in KV storage, stored as its ``numerator/denominator`` str.

    Notes:
        - Stored as str, so the ratio survives exactly instead of being
          flattened to a float.
        - Reads parse back to a Fraction, already in lowest terms because
          that is what Fraction does with the str.
        - An absent leaf reads as NULL.

    Example:
        class Split(Shape):
            share = FractionRef.slot()
        run(Split.share.set(Fraction(1, 3)), ctx)
    """

    def _lift(self, raw: object) -> Fraction:
        """Parse the stored str back to a Fraction."""
        from fractions import Fraction as FractionCls

        return raw if isinstance(raw, FractionCls) else FractionCls(raw)  # type: ignore[arg-type]

    def _lower(self, value: object) -> object:
        """Store the value as its str form.

        Runs on the value when the write runs, so a literal and a term take one path.
        """
        return str(value)
