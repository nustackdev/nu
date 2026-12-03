"""Tests for ``nustd.pool``: the protocol's own units, and the shared conformance suite.

A pool joins ``test_conformance.py`` by owning
``tests/_lib/_support/pool_cases/case_<kind>.py`` with a ``CASE``; see that
package's docstring. Nothing in this directory changes per pool. Each
pool's own tests live in ``pools/<kind>/``.
"""
