"""nustd.ui.hosting -- what any host of a ui (nudle, nuspace's web) wires around the program.

The one part of ``nustd.ui`` that knows a ws server exists: the rest is the
program side and never imports ``nustd.ws_server``.

- ``uploads`` -- the upload area, its intake route, and each tab's view.
"""

from __future__ import annotations

from . import uploads


__all__ = ["uploads"]
