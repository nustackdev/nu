"""Where kv meets the full text fabric: index a leaf as it is written, find it again, check it is there.

The fts fabric knows nothing about kv and kv knows nothing about fts; this
package is the only code that holds both. A doc in the index is a kv leaf
named by two paths, both below the store's root: ``logical``, the path a
reader writes, is the doc's id, and ``physical``, the key the value is stored
at with every data-layer segment a composite view keeps its children under,
is the doc's data, the pointer a hit is read back through. Both go to the
fabric as bytes, encoded with virtuals' binary key codec, and come back as
paths.

- ``Index`` and ``Unindex`` run one leaf ``set`` or ``erase`` and keep the
  index in step with it once the write has committed. Both yield what the
  write yields.
- ``IndexQuery`` takes a page from the index and checks every hit against
  the store before it is shown: one point get at the physical path, and a
  dropped doc when nothing is there.
- ``RefPaths`` yields a ref's two paths.

Index writes are not part of the kv transaction: they wait for its commit
and are let go when it aborts, so the index never holds a write the store
has not committed, nor loses a doc to an erase that rolled back. A parent
erased whole never tells its leaves; ``IndexQuery`` drops their docs when it
meets them.
"""

from __future__ import annotations

from .brackets import Index, Unindex
from .paths import RefPaths
from .query import IndexQuery


__all__ = ["Index", "IndexQuery", "RefPaths", "Unindex"]
