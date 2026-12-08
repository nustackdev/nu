"""Argument aliases for ``nustd.datetime``: a date, datetime, time, timedelta or timezone, as a value or a term yielding one.

Spelled like ``nu``'s own (``nu.StrArg``): strings, so they cost nothing at
run time and read in any signature, as ``nustd.datetime.DateArg``.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, TypeAlias


if TYPE_CHECKING:
    from datetime import date, datetime, time, timedelta, timezone

    from nu.lang import Arg


__all__ = ["DateArg", "DatetimeArg", "TimeArg", "TimedeltaArg", "TimezoneArg"]

DateArg: TypeAlias = "Arg[date]"
DatetimeArg: TypeAlias = "Arg[datetime]"
TimeArg: TypeAlias = "Arg[time]"
TimedeltaArg: TypeAlias = "Arg[timedelta]"
TimezoneArg: TypeAlias = "Arg[timezone]"
