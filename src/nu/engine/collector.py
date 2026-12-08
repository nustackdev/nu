"""``paused()``: the cyclic garbage collector held off while a burst of allocations runs.

Compiling a tree, pickling or unpickling one, allocates a few objects per
node and frees none of them. Each burst lets the collector run, and its older
generations walk every live object, the whole tree included, again and again
for nothing: on a tree of a hundred thousand nodes that is most of the time
spent. Paused for the burst, the collector catches up on its own afterwards,
on what is really garbage.
"""

from __future__ import annotations

import gc
from contextlib import contextmanager
from typing import TYPE_CHECKING


if TYPE_CHECKING:
    from collections.abc import Iterator

__all__ = ["paused"]


@contextmanager
def paused() -> Iterator[None]:
    """The collector off inside, back as it was after. Nested or threaded, the outermost restores it."""
    was = gc.isenabled()
    if was:
        gc.disable()
    try:
        yield
    finally:
        if was:
            gc.enable()
