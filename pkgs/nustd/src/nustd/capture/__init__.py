r"""Nu capture: what a body writes to stdout and stderr, kept apart from what other bodies in the process write.

A process has one stdout and one stderr, and Python's redirects
(``nustd.contextlib.redirect_stdout``) swap them for the whole process. When
several bodies run side by side in one process, as tasks or threads, and each
one's output is wanted on its own, open a capture around each.

Surface:
    - Capture(cap, body=...), capture(...): the bracket. Binds a fresh
      ``Output`` for the body and catches the body's writes into it.
    - OutputRef(): the open capture's ``Output``. ``take(final=...)`` drains
      the lines caught, ``pending()`` asks if there are any.
    - Take, Pending: the terms those build.
    - Output: the buffer, a ``[ts, stream, text]`` entry per line.

Python level only: a write that goes through ``sys.stdout`` / ``sys.stderr``
is caught, C code or a subprocess writing to the file descriptor is not, and
neither is a thread started without the context. See ``.fabric`` for the
whole list.

What the body prints inside the capture is caught too, so hand the lines
on (to a store, a UI) rather than print them there.

Example::

    out = nustd.capture.OutputRef()
    # Job.log: a list ref somewhere real. Drain it every second while
    # ``work`` runs, and once more at the end.
    drain = Job.log.extend(out.take())
    live = nu.Race(work, nu.ForeverDo(nu.Delay(1.0) >> drain))
    nu.run(nustd.capture.capture(body=live >> Job.log.extend(out.take(final=True))))
"""

from __future__ import annotations

from .brackets import Capture, capture
from .fabric import STDERR, STDOUT, Output
from .interactions import Pending, Take
from .refs import OutputRef


__all__ = [
    "STDERR",
    "STDOUT",
    "Capture",
    "Output",
    "OutputRef",
    "Pending",
    "Take",
    "capture",
]
