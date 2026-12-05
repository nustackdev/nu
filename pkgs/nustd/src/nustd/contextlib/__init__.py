r"""Nu surface for Python's ``contextlib`` stream redirects: ``redirect_stdout`` and ``redirect_stderr``.

Each is a bracket that points ``sys.stdout`` (or ``sys.stderr``) at a target
for the body's span and puts the old stream back on exit, as Python's do::

    import io
    import nustd.contextlib as contextlib

    buf = io.StringIO()
    nu.run(contextlib.redirect_stdout(buf, body=nu.print("hi")))
    buf.getvalue()  # "hi\n"

The same caveat as Python's: the swap is process wide. Every thread and
task in the process writes to the target while the body runs, and two
redirects open at once in different tasks undo each other on exit. To tell
apart the output of bodies running side by side in one process, use
``nustd.capture``.
"""

from __future__ import annotations

from .redirect import RedirectStderr, RedirectStdout, redirect_stderr, redirect_stdout


__all__ = ["RedirectStderr", "RedirectStdout", "redirect_stderr", "redirect_stdout"]
