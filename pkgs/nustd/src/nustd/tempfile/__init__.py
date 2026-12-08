"""``nustd.tempfile``: where temporary files go, read from the process a tree runs in.

Only ``gettempdir`` lives here: making temporary files and dirs is the
``nustd.fs`` fabric's (``nustd.fs.tmp``, ``make_temp``).
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from nustd.os.interactions import Gettempdir
from nustd.os.refs import PROCESS


if TYPE_CHECKING:
    from nu.forms import Str


__all__ = ["gettempdir"]


def gettempdir() -> Str:
    """The temp dir: ``tempfile.gettempdir()``, of the process the tree runs in.

    Example:
        >>> isinstance(nu.run(nustd.tempfile.gettempdir())[0], str)
        True
    """
    from nu.forms import Str

    return Str(Gettempdir(PROCESS))
