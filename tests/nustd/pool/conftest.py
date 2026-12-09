"""Tests for ``nustd.pool``: the protocol's own units, and the shared conformance suite.

A pool joins ``test_conformance.py`` by owning
``tests/_lib/_support/pool_cases/case_<kind>.py`` with a ``CASE``; see that
package's docstring. Nothing in this directory changes per pool. Each
pool's own tests live in ``pools/<kind>/``.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest
from _support.pool_cases.case_cluster import ray_mode, shared_dir


if TYPE_CHECKING:
    from pathlib import Path


@pytest.fixture
def tmp_path(request: pytest.FixtureRequest, tmp_path: Path) -> Path:
    """Under tier B, a directory every node can reach and the daemons' user can write.

    Bodies report through files; on the live cluster they run on red or blue
    as the daemons' user, so pytest's own ``/tmp`` directory is neither there
    nor theirs. Elsewhere it is pytest's ``tmp_path``.
    """
    if ray_mode() != "cluster":
        return tmp_path
    return shared_dir(request.node.name)
