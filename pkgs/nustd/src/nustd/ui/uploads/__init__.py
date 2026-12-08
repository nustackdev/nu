"""nustd.ui.uploads -- what a program reads of a picked file, through its tab's view.

A file the person picks in the browser stays there until the program asks
for bytes. Then the browser POSTs them on a second connection beside the ws,
into a temp area the host owns, and the program hears a token back over the
ws. Bytes never ride the ws and the browser never learns a server path.

This package is the program side only, and knows no server:

- ``view``         -- ``UploadView``, one tab's resolve only view of the area,
                      and the ``root / sid / token`` layout it shares with it.
- ``interactions`` -- the commands a program sends a tab (``Pull``, ``Slice``,
                      ``Cancel``, ``Discard``, ``RemoveFile``) and the reads
                      (``ReadSlice``, ``ReadBytes``, ``OpenFile``).
- ``errors``       -- ``UploadError`` and its subclasses, one per failure code.

The host side (the area, the intake route, the bracket that opens them and
the per-tab binding of the view) is ``nustd.ui.hosting.uploads``. The refs
that hand these out are in ``nustd.ui.refs``.
"""

from __future__ import annotations

from .errors import (
    FileGone,
    NoFile,
    UploadCanceled,
    UploadError,
    UploadFailed,
    UploadNoSpace,
    UploadRefused,
    UploadTooLarge,
)
from .interactions import (
    BYTES_WARN,
    STEP,
    Cancel,
    Discard,
    OpenFile,
    Pull,
    ReadBytes,
    ReadSlice,
    RemoveFile,
    Slice,
)
from .view import UPLOAD_PREFIX, UploadView, check_sid, check_token, tab_dir, upload_file


__all__ = [
    "BYTES_WARN",
    "STEP",
    "UPLOAD_PREFIX",
    "Cancel",
    "Discard",
    "FileGone",
    "NoFile",
    "OpenFile",
    "Pull",
    "ReadBytes",
    "ReadSlice",
    "RemoveFile",
    "Slice",
    "UploadCanceled",
    "UploadError",
    "UploadFailed",
    "UploadNoSpace",
    "UploadRefused",
    "UploadTooLarge",
    "UploadView",
    "check_sid",
    "check_token",
    "tab_dir",
    "upload_file",
]
