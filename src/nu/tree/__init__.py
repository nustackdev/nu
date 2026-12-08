"""Nu tree -- traversal, queries, and structural transforms over Term trees.

The generic metaprogramming toolkit (Layer 2): a top-level package built
on ``lang``, domain-free. Every helper operates on the Term structure
(``._children`` / ``.evolve``) and the ``lang`` kinds (Flow / Ref /
Effect) -- it knows no domain or fabric.

Six modules:

- ``walk``    -- lazy traversals (preorder / postorder / bfs / leaves / ancestors).
- ``query``   -- read-only inspection (children / fields / find / find_first /
  count / size / depth / equal).
- ``transform`` -- generic Nu -> Nu transforms (compose / map_nodes / replace / wrap / ...).
- ``rewriters`` -- ready-made whole tree passes built on them (strip_forms).
- ``effects`` -- pre-compile effect analysis (is_pure / reads / writes / fabrics / touches_fabric).
- ``flow``    -- flow-aware wrapping primitives (wrap_flows / wrap_flow_children / is_flow).

Layering: ``engine`` holds the primitives (Term, Attribute, compile);
this toolkit sits above ``lang`` (``Transform`` itself is ``nu.lang``'s);
domain/fabric-specific transforms (e.g. re-rooting in
``domains.shape.transform``) sit above this.

These are host-side Python helpers, not interactions: none of them is a node
in a tree. :class:`~nu.meta.MTransform` is the one bridge that applies
transforms to a term inside a running program.
"""

from __future__ import annotations

from .effects import (
    fabrics,
    has_write_on_fabric,
    is_dynamic,
    is_pure,
    iter_effects,
    node_effects,
    reads,
    touches_fabric,
    writes,
)
from .flow import is_flow, wrap_flow_children, wrap_flows
from .query import children, count, depth, equal, fields, find, find_first, size
from .rewriters import strip_forms
from .transform import (
    apply,
    compose,
    conditional_wrap,
    graft,
    map_children,
    map_nodes,
    prune,
    replace,
    unwrap,
    wrap,
)
from .walk import ancestors, bfs, leaves, postorder, preorder


__all__ = [
    "ancestors",
    "apply",
    "bfs",
    "children",
    "compose",
    "conditional_wrap",
    "count",
    "depth",
    "equal",
    "fabrics",
    "fields",
    "find",
    "find_first",
    "graft",
    "has_write_on_fabric",
    "is_dynamic",
    "is_flow",
    "is_pure",
    "iter_effects",
    "leaves",
    "map_children",
    "map_nodes",
    "node_effects",
    "postorder",
    "preorder",
    "prune",
    "reads",
    "replace",
    "size",
    "strip_forms",
    "touches_fabric",
    "unwrap",
    "wrap",
    "wrap_flow_children",
    "wrap_flows",
    "writes",
]
