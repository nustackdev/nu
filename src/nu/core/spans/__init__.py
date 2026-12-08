"""Span atoms: transparent Interactions that wrap a body to govern a region.

A Span does no work of its own; it forwards the body's yield in the same shape
(TRANSPARENT cardinality) and shapes the surroundings. The body is the
required slot-0 child; auxiliary children sit alongside and are consumed
internally. The execution policies (``TryCatch``, ``Retry``, ``Timeout``) are
spans too, and live with the rest of error handling in ``nu.core.errors``.

Bracket:
``Snapshot``, ``Transaction`` - lifecycle boundaries. The core ships them as
model-level shapes with no-op hooks (a bare bracket runs its body); a fabric
subclasses them and overrides the lifecycle hooks to drive a real store.
"""

from __future__ import annotations

from .bracket import Snapshot, Transaction


__all__ = ["Snapshot", "Transaction"]
