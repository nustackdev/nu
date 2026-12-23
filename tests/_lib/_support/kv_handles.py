"""What a kv bracket has open for the body a probe runs in."""

from __future__ import annotations

from typing import TYPE_CHECKING

from nustd.kv.handles import handles_of
from virtuals import Navigator


if TYPE_CHECKING:
    from nu.lang.runtime import Runtime


def held_on(rt: Runtime, *tags: object) -> object | None:
    """The handle open on the store of the Navigator bound under ``tags``, or None. ``.get()`` begins it."""
    return handles_of(rt.ctx).find(rt.ctx.get(Navigator, *tags).storage)
