"""Sources: the ``On*`` queries that open a ``Subscription``.

``on`` holds the single-view sources (``OnChange``, ``OnChildChange``,
``OnChildrenChange``, ``OnDescendantsChange``, ``OnPrimitiveChange``); ``any``
holds ``OnAny``, one subscription over several, and ``OnAnyEach``, over one per element of a list.
"""

from .any import OnAny, OnAnyEach
from .on import (
    OnChange,
    OnChildChange,
    OnChildrenChange,
    OnDescendantsChange,
    OnLenChange,
    OnOrderChange,
    OnPrimitiveChange,
)


__all__ = [
    "OnAny",
    "OnAnyEach",
    "OnChange",
    "OnChildChange",
    "OnChildrenChange",
    "OnDescendantsChange",
    "OnLenChange",
    "OnOrderChange",
    "OnPrimitiveChange",
]
