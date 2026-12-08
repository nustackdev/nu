"""The upload presets: the area and its route as one pair, and each tab's view.

Two halves, built together by ``uploads`` so they share one area: the
``UploadArea`` bracket and the intake route. A host mounts both; nudle's
``serve`` does, and nuspace will.

The program side reads one tab's corner of the area through ``UploadView``,
which ``upload_view`` binds in each arm.
"""

from __future__ import annotations

from contextlib import asynccontextmanager, contextmanager
from typing import TYPE_CHECKING, cast

import nu
from nu.lang import UNSET, Bracket, Unset
from nustd import fs
from nustd.ui.uploads.view import UploadView
from nustd.ws_server.session import session_id

from .area import _PREFIX, UploadArea


if TYPE_CHECKING:
    import os
    from collections.abc import AsyncIterator, Iterator

    from starlette.routing import Route

    from nu.lang import Literal, Nu
    from nu.lang.runtime import Context
    from nustd.pathlib import PathLikeArg


__all__ = ["UploadViewFor", "upload_view", "uploads"]


#: The fs mount a left out root is a fresh temp dir of.
_TMP = fs.FsRef("nu-uploads")


class _OpenArea(Bracket):
    """Place an area built already, set it up, bind it under ``UploadArea``, clean it up.

    ``uploads`` builds the area at tree build time, since its route needs the
    same instance before any server is up. Its root and cap are config
    children, evaluated when this bracket opens, so either may be a term.
    On entry the bracket places the area at them, then opens it through the
    area's own fabric lifecycle: ``setup`` / ``cleanup`` under ``nu.run``,
    ``asetup`` / ``acleanup`` under ``nu.arun``. Cleanup only runs when setup
    completed.

    Args:
        area: the area to open. A config child, carried as given.
        root: the folder for posted files, a term or a path.
        cap: the most bytes one file may carry, or None for any size.
        body: the tree that runs with the area bound.
    """

    def __init__(
        self,
        area: UploadArea,
        root: object,
        cap: object = None,
        body: Nu | Unset = UNSET,
    ) -> None:
        super().__init__(body, area, root, cap)

    @property
    def area(self) -> UploadArea:
        """The area this bracket opens, the same instance its route writes to."""
        return cast("UploadArea", cast("Literal", self._children[1]).value)

    @contextmanager
    def _open(
        self, ctx: Context, area: UploadArea, root: str | os.PathLike[str], cap: int | None
    ) -> Iterator[Context]:
        area.place(root, cap)
        area.setup(ctx)
        try:
            yield ctx.bind(UploadArea, area)
        finally:
            area.cleanup()

    @asynccontextmanager
    async def _aopen(
        self, ctx: Context, area: UploadArea, root: str | os.PathLike[str], cap: int | None
    ) -> AsyncIterator[Context]:
        area.place(root, cap)
        await area.asetup(ctx)
        try:
            yield ctx.bind(UploadArea, area)
        finally:
            await area.acleanup()


class _TmpArea(nu.With):
    """The area opened over a fresh temp mount: ``fs.tmp`` then ``_OpenArea`` at its root.

    A ``nu.With`` like any other, used where the bare ``_OpenArea`` is, with
    the same ``area`` read.
    """

    @property
    def area(self) -> UploadArea:
        """The area this bracket opens, the same instance its route writes to."""
        return cast("_OpenArea", self.brackets[-1]).area


def uploads(
    root: PathLikeArg | Unset = UNSET,
    *,
    cap: nu.IntArg | Unset = UNSET,
) -> tuple[_OpenArea | _TmpArea, list[Route]]:
    """The temp area's bracket and its intake route, sharing one area.

    The area is built here, so its route can be handed to the server, but
    its root and cap are read when the bracket opens: either may be a term
    (a store read, a ``let`` slot) as well as a literal.

    Args:
        root: the folder for posted files, made at setup if missing and
            removed at cleanup. Not given, each opening mounts a fresh
            ``nu-uploads-*`` temp dir (``nustd.fs.tmp``) and keeps the files
            there; the mount removes it at close.
        cap: the most bytes one file may carry, whole or in pieces. A
            bigger file is answered 413, before reading when its size is
            declared, at the first byte past the cap otherwise. Not given,
            any size goes; a disk that fills mid write is answered 507.

    Returns:
        ``(bracket, routes)``. The bracket goes in the ``nu.With`` after the
        ws server's (it follows that server's connections); the routes go in
        that server's ``routes=``. ``bracket.area`` is the area both share.

    Raises:
        ValueError: when the bracket opens, ``cap`` is not a byte count.

    Example:
        bracket, routes = uploads()
        nu.With(
            listen(session_cls=WsSession, routes=routes),
            bracket,
            body=sessions_fold(lambda sid: session_for(sid, upload_view(program))),
        )
    """
    # Here, not at the top: the route is starlette's, and importing this
    # package must not load it.
    from .intake import _route

    area = UploadArea()
    held_cap = None if cap is UNSET else cap
    routes = [_route(area)]
    if root is UNSET:
        return _TmpArea(
            fs.tmp(tag=_TMP, prefix=_PREFIX), _OpenArea(area, _TMP.where(), held_cap)
        ), routes
    return _OpenArea(area, root, held_cap), routes


# ---- the program side -------------------------------------------------------


class UploadViewFor(Bracket):
    """Bind this arm's ``UploadView``: the area, seen from one tab.

    Reads the session id ``session_for`` bound for the arm
    (``nustd.ws_server.session.SessionId``) and binds the area's view for it, so the
    upload refs under it reach their tab's files and url without knowing
    the area or the host.

    Args:
        body: the tree that runs with the view bound.
    """

    def __init__(self, body: Nu | Unset = UNSET) -> None:
        super().__init__(body)

    @asynccontextmanager
    async def _aopen(self, ctx: Context) -> AsyncIterator[Context]:
        sid = session_id(ctx, "UploadViewFor")
        if not ctx.has(UploadArea):
            msg = "UploadViewFor found no UploadArea; open the uploads bracket around the fold"
            raise LookupError(msg)
        yield ctx.bind(UploadView, ctx.get(UploadArea).view(sid))


def upload_view(body: Nu | Unset = UNSET) -> UploadViewFor:
    """``UploadViewFor`` over ``body``, inside ``session_for``.

    Example:
        sessions_fold(lambda sid: session_for(sid, upload_view(run_once(program))))
    """
    return UploadViewFor(body)
