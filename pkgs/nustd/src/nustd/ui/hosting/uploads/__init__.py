"""nustd.ui.hosting.uploads -- the host side of uploads: the area, its intake, the per-tab view.

- ``area``    -- ``UploadArea``, the temp folder of posted files and its lifecycle.
- ``intake``  -- the ``POST /_nu/upload/{sid}`` route that fills the area.
- ``presets`` -- ``uploads``, the area's bracket and route as one pair, and
                 ``upload_view``, binding each arm its tab's ``UploadView``.

Importing this package loads no web server: starlette is ``intake``'s
alone, imported when ``uploads`` builds the route, and the area reaches the
ws server only when it opens.
"""

from __future__ import annotations

from .area import STALE_AFTER, UploadArea
from .presets import UploadViewFor, upload_view, uploads


__all__ = ["STALE_AFTER", "UploadArea", "UploadViewFor", "upload_view", "uploads"]
