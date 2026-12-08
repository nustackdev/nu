"""The upload area: the temp folder of files a host's tabs posted.

The bytes of a picked file reach the server over http, into this area.
``UploadArea`` only manages the folder: one dir per tab under its root, one
file per pull or slice, each tab's dir swept when its connection closes, the
whole root removed when the server stops. It never opens a socket and never
reads a file. Programs read the files through ``UploadView``
(``nustd.ui.uploads``), which shares the layout and knows nothing of this.
"""

from __future__ import annotations

import shutil
import tempfile
import time
import uuid
from pathlib import Path
from typing import TYPE_CHECKING

from nu.context import Fabric
from nustd.ui.uploads.view import UploadView, check_token, tab_dir, upload_file


if TYPE_CHECKING:
    import os

    from nu.lang.runtime import Context
    from nustd.ws_server.fabric import WebServer, _Subscription


__all__ = ["STALE_AFTER", "UploadArea"]


# ---- the area -------------------------------------------------------------


#: A ``nu-uploads-*`` dir untouched this long belongs to a server that is gone.
STALE_AFTER = 24 * 60 * 60

_PREFIX = "nu-uploads-"
_PART = ".part"


class UploadArea(Fabric):
    """The temp area of one ui server: a folder of files the tabs posted.

    Opened by the bracket ``uploads`` returns, inside the ws server's own
    bracket, and bound on the Context under ``UploadArea``. Setup makes the
    root, clears stale areas a dead server left behind, and hooks the
    server's connection book so a tab's dir goes when its socket closes.
    Cleanup removes the root.

    Args:
        root: the folder to keep files in. Made at setup if missing, removed
            whole at cleanup, so give it a dir of its own. None leaves the
            area unplaced until ``place``, which the bracket ``uploads``
            returns does on entry.
        cap: the most bytes one file may carry, whole or in pieces. None,
            the default, takes any size: the disk is the limit, and a write
            that finds it full is answered as such.

    Notes:
        - Layout is ``root / sid / token``. A token is ``uuid4().hex``; a
          file still being written is ``token.part`` beside it.
        - Stale means untouched for a day: at setup any ``nu-uploads-*`` dir
          in the system temp dir, and anything inside ``root``, older than
          that is removed. A server idle for more than a day keeps working,
          it only loses what landed before.
        - ``path`` and ``drop`` are the same as on the ``UploadView`` a tab's
          program reads, so the host and a worker agree on every name.

    Example:
        bracket, routes = nustd.ui.hosting.uploads.uploads(root=".uploads")
        nu.With(listen(..., routes=routes), bracket, body=...)
    """

    def __init__(self, root: str | os.PathLike[str] | None = None, cap: int | None = None) -> None:
        self._root: Path | None = None
        self._cap: int | None = None
        self._server: WebServer | None = None
        self._sub: _Subscription | None = None
        if root is not None:
            self.place(root, cap)

    def place(self, root: str | os.PathLike[str], cap: int | None = None) -> None:
        """Set where the area keeps its files and how big one may be.

        ``uploads`` builds the area unplaced and its bracket places it on
        entry, from config values a program may compute; a host building
        the area by hand gives both to the constructor instead.

        Raises:
            ValueError: ``cap`` is not a byte count.
        """
        if cap is not None and (isinstance(cap, bool) or not isinstance(cap, int) or cap < 0):
            msg = f"cap is a byte count, got {cap!r}"
            raise ValueError(msg)
        self._root = Path(root).absolute()
        self._cap = cap

    @property
    def root(self) -> Path:
        """The folder the area keeps its files in.

        Raises:
            LookupError: the area is not placed yet: its bracket has not opened.
        """
        if self._root is None:
            msg = "the upload area has no root yet: open its bracket first"
            raise LookupError(msg)
        return self._root

    @property
    def cap(self) -> int | None:
        """The most bytes one file may carry; None for any size."""
        return self._cap

    # ---- lifecycle ----------------------------------------------------------

    def setup(self, ctx: Context) -> None:
        """Make the root, clear what is stale, and follow the server's tabs.

        Raises:
            LookupError: no ws server is open around this bracket. The area
                lives inside one: put it after ``listen(...)`` in the
                ``nu.With``.
        """
        # Here, not at the top: the ws server loads uvicorn and starlette, and
        # importing the area must not.
        from nustd.ws_server.fabric import WebServer

        if not ctx.has(WebServer):
            msg = "UploadArea opens inside a ws server; put it after listen(...) in the nu.With"
            raise LookupError(msg)
        self.root.mkdir(mode=0o700, parents=True, exist_ok=True)
        self._sweep_stale(time.time() - STALE_AFTER)
        server = ctx.get(WebServer)
        sub = server.subscribe()
        sub.bind(self._on_book)
        self._server = server
        self._sub = sub

    def cleanup(self) -> None:
        """Stop following the server and remove the root with all it holds."""
        if self._sub is not None:
            self._sub.close()
        self._sub = None
        self._server = None
        if self._root is not None:
            shutil.rmtree(self._root, ignore_errors=True)

    def _on_book(self, sid: object) -> None:
        """A connection opened or closed. A closed one loses its files."""
        if isinstance(sid, str) and not self.is_live(sid):
            self.sweep(sid)

    def _sweep_stale(self, before: float) -> None:
        here = self.root.resolve()
        for old in Path(tempfile.gettempdir()).glob(f"{_PREFIX}*"):
            if old.resolve() != here and old.is_dir() and _touched(old) < before:
                shutil.rmtree(old, ignore_errors=True)
        for old in self.root.iterdir():
            if _touched(old) < before:
                _remove(old)

    # ---- the folder ---------------------------------------------------------

    def is_live(self, sid: str) -> bool:
        """Whether ``sid`` is a connection the server holds open right now."""
        server = self._server
        return server is not None and server.session(sid) is not None

    def new(self, sid: str) -> tuple[str, Path]:
        """A fresh token for ``sid`` and the ``.part`` path to write it to."""
        home = tab_dir(self.root, sid)
        home.mkdir(mode=0o700, parents=True, exist_ok=True)
        token = uuid.uuid4().hex
        return token, home / f"{token}{_PART}"

    def land(self, sid: str, token: str) -> Path:
        """Rename ``token.part`` to ``token``: the file is whole."""
        home = tab_dir(self.root, sid)
        final = home / check_token(token)
        (home / f"{token}{_PART}").rename(final)
        return final

    def path(self, sid: str, token: str) -> Path:
        """The landed file ``token`` names in ``sid``'s dir.

        Raises:
            ValueError: a malformed sid or token, or one resolving outside
                ``root / sid``.
            FileNotFoundError: nothing landed under it.
        """
        return upload_file(self.root, sid, token)

    def drop(self, sid: str, token: str) -> None:
        """Remove one file, and its ``.part`` if it is still being written."""
        home = tab_dir(self.root, sid)
        check_token(token)
        (home / token).unlink(missing_ok=True)
        (home / f"{token}{_PART}").unlink(missing_ok=True)

    def sweep(self, sid: str) -> None:
        """Remove everything ``sid`` posted."""
        shutil.rmtree(tab_dir(self.root, sid), ignore_errors=True)

    def view(self, sid: str) -> UploadView:
        """The resolve only view of this area for one tab."""
        return UploadView(self.root, sid)

    def __repr__(self) -> str:
        return f"UploadArea(root={str(self._root)!r}, cap={self._cap})"


def _touched(path: Path) -> float:
    """The latest mtime of ``path`` and, for a dir, what sits right in it."""
    try:
        latest = path.stat().st_mtime
        if path.is_dir():
            for child in path.iterdir():
                latest = max(latest, child.stat().st_mtime)
    except OSError:
        return float("inf")  # gone or unreadable meanwhile: not ours to judge
    return latest


def _remove(path: Path) -> None:
    if path.is_dir() and not path.is_symlink():
        shutil.rmtree(path, ignore_errors=True)
    else:
        path.unlink(missing_ok=True)
