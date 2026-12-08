"""Ready-made rewriters: whole tree passes to run on a built tree before it compiles.

Where ``transform`` holds the tools to write a tree rewrite, this module holds
rewrites already written, each a :data:`~nu.lang.Transform` to call on a root
or hand to :class:`~nu.meta.MTransform`. Each knows the kinds it rewrites and
keeps what the tree yields unchanged.

- ``strip_forms`` -- drop every Form, its body taking its place.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from nu.lang.kinds import _Form


if TYPE_CHECKING:
    from nu.lang import Nu


__all__ = ["strip_forms"]


def strip_forms(root: Nu) -> Nu:
    """Drop every Form, its body taking its place in the parent.

    A Form only gives its body a typed surface and yields the body's value
    unchanged, so once the tree is built it does nothing at run. Stripped,
    the tree compiles and runs the same with fewer nodes; what it loses is
    the Form nodes an inspected tree would show. A subtree shared in the
    DAG stays shared, and one with no Form in it is kept as it was.

    Notes:
        - Run it after validation, never before: the law refusing a Form
          over a command needs the Form there to refuse it.
    """
    done: dict[int, Nu] = {}

    def strip(node: Nu) -> Nu:
        while isinstance(node, _Form):
            node = node._children[0]
        hit = done.get(id(node))
        if hit is not None:
            return hit
        out = node
        if node._children:
            kids = tuple(strip(c) for c in node._children)
            if any(k is not c for k, c in zip(kids, node._children, strict=True)):
                out = node.evolve(children=kids)
        done[id(node)] = out
        return out

    return strip(root)
