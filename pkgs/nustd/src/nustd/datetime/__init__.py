"""Nu surface for Python's ``datetime`` module.

Mirrors ``datetime`` 1-1: the classes ``date`` / ``datetime`` / ``time`` /
``timedelta`` / ``timezone`` are Forms. ``datetime`` has no module-level
functions, so there is no ``functions`` layer - just ``forms`` (the classes)
and ``interactions`` (the constructor atoms; method calls use the shared
``nu.lang.MethodCallQuery``). Import it like the stdlib::

    from nustd.datetime import date, timedelta
    import nustd.datetime as datetime    # datetime.date.today(), ...

The leaves that hold these values in a Shape slot sit one submodule per
fabric: ``nustd.datetime.mem`` for ``nu.mem``, loaded with this package, and
``nustd.datetime.kv`` for ``nustd.kv``, imported by its own path.
"""

from __future__ import annotations

from nustd.datetime import mem
from nustd.datetime.args import DateArg, DatetimeArg, TimeArg, TimedeltaArg, TimezoneArg
from nustd.datetime.forms import date, datetime, time, timedelta, timezone


__all__ = [
    "DateArg",
    "DatetimeArg",
    "TimeArg",
    "TimedeltaArg",
    "TimezoneArg",
    "date",
    "datetime",
    "mem",
    "time",
    "timedelta",
    "timezone",
]
