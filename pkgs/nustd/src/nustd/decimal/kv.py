"""The kv leaf for a Decimal: kept as its exact str, so no digit is lost in KV storage.

The leaf pairs the ``nustd.decimal`` value form with the kv leaf and
translates at the boundary: ``set`` lowers the value, a read lifts it back, so
the ref is an operand of the real value throughout. The leaf lives with
its library, not in ``nustd.kv``: a container declared with the Python type
holds untyped ``ObjectRef`` children, and a container declared with the leaf
class holds this one.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from nustd.decimal.forms import DecimalSurface
from nustd.kv.refs import ItemRef


if TYPE_CHECKING:
    from decimal import Decimal


__all__ = ["DecimalRef"]


class DecimalRef(ItemRef, DecimalSurface):
    """A Decimal leaf in KV storage, kept exact by storing its str form.

    Notes:
        - Stored as str, so the value round-trips digit for digit; that is
          the whole reason to pick this over FloatRef for money.
        - Reads parse back to a Decimal, so the arithmetic on the ref is
          decimal arithmetic, not float arithmetic.
        - An absent leaf reads as NULL, not as zero.

    Example:
        class Order(Shape):
            price = DecimalRef.slot()
        run(Order.price.set(Decimal("19.99")), ctx)
    """

    def _lift(self, raw: object) -> Decimal:
        """Parse the stored str back to a Decimal."""
        from decimal import Decimal as DecimalCls

        return raw if isinstance(raw, DecimalCls) else DecimalCls(raw)  # type: ignore[arg-type]

    def _lower(self, value: object) -> object:
        """Store the value as its str form.

        Runs on the value when the write runs, so a literal and a term take one path.
        """
        return str(value)
