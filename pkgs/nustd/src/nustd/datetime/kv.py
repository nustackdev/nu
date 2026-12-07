"""The kv leaves for dates, times, durations and offsets, kept as text or seconds.

Each leaf pairs the ``nustd.datetime`` value form with the kv leaf and
translates at the boundary: ``set`` lowers the value, a read lifts it back, so
the ref is an operand of the real value throughout. The leaves live with
their library, not in ``nustd.kv``: a container declared with the Python type
holds untyped ``ObjectRef`` children, and a container declared with the leaf
class holds these.
"""

from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone

from nustd.datetime._iso import datetime_from_iso, time_from_iso
from nustd.datetime._offset import UTC, parse_timezone
from nustd.datetime.forms import (
    DateSurface,
    DatetimeSurface,
    TimedeltaSurface,
    TimeSurface,
    TimezoneSurface,
)
from nustd.kv.refs import ItemRef


__all__ = ["DateRef", "DatetimeRef", "TimeRef", "TimedeltaRef", "TimezoneRef"]


class DateRef(ItemRef, DateSurface):
    """A date leaf in KV storage, stored as an ISO ``YYYY-MM-DD`` str.

    Notes:
        - ISO on disk, so stored dates sort lexicographically in the same
          order they sort chronologically.
        - Reads parse back to a date, so the field accessors and the
          arithmetic work on the value.
        - An absent leaf reads as NULL.

    Example:
        class Order(Shape):
            booked = DateRef.slot()
        run(Order.booked.set(date(2026, 1, 31)), ctx)
    """

    def _lift(self, raw: object) -> date:
        """Parse the stored ISO str back to a date."""
        return raw if isinstance(raw, date) else date.fromisoformat(str(raw))

    def _lower(self, value: object) -> object:
        """Store a date as its ISO str; a str is taken as ISO already.

        Runs on the value when the write runs, so a literal and a term take one path.
        """
        return value.isoformat() if isinstance(value, date) else str(value)


class DatetimeRef(ItemRef, DatetimeSurface):
    """A datetime leaf in KV storage, stored as an ISO str.

    Notes:
        - ISO on disk, tz offset included when the datetime carries one;
          a naive datetime stays naive through the round trip.
        - A leaf holding a number instead of a str is read as a POSIX
          timestamp and comes back as an aware UTC datetime, which is how a
          slot written by something outside Nu still reads.
        - An absent leaf reads as NULL.

    Example:
        class Order(Shape):
            filled_at = DatetimeRef.slot()
        run(Order.filled_at.set(datetime.now(UTC)), ctx)
    """

    def _lift(self, raw: object) -> datetime:
        """Parse the stored ISO str (or epoch) back to a datetime."""
        if isinstance(raw, datetime):
            return raw
        if isinstance(raw, (int, float)):
            return datetime.fromtimestamp(raw, tz=UTC)
        return datetime_from_iso(str(raw))

    def _lower(self, value: object) -> object:
        """Store a datetime as its ISO str; a str is taken as ISO already.

        Runs on the value when the write runs, so a literal and a term take one path.
        """
        return value.isoformat() if isinstance(value, datetime) else str(value)


class TimeRef(ItemRef, TimeSurface):
    """A time-of-day leaf in KV storage, stored as an ISO ``HH:MM:SS`` str.

    Notes:
        - A wall-clock time with no date attached, so nothing about it
          orders across days.
        - Reads parse back to a time, keeping any tz offset the str carried.
        - An absent leaf reads as NULL.

    Example:
        class Window(Shape):
            opens = TimeRef.slot()
        run(Window.opens.set(time(9, 30)), ctx)
    """

    def _lift(self, raw: object) -> time:
        """Parse the stored ISO str back to a time."""
        return raw if isinstance(raw, time) else time_from_iso(str(raw))

    def _lower(self, value: object) -> object:
        """Store a time as its ISO str; a str is taken as ISO already.

        Runs on the value when the write runs, so a literal and a term take one path.
        """
        return value.isoformat() if isinstance(value, time) else str(value)


class TimedeltaRef(ItemRef, TimedeltaSurface):
    """A timedelta leaf in KV storage, stored as a float count of seconds.

    Notes:
        - One number on disk, so stored durations compare and sort as
          numbers without being parsed first.
        - Reads rebuild the timedelta from that count, so ``days``,
          ``seconds`` and the arithmetic are on the value.
        - An absent leaf reads as NULL, not as a zero duration.

    Example:
        class Job(Shape):
            timeout = TimedeltaRef.slot()
        run(Job.timeout.set(timedelta(minutes=5)), ctx)
    """

    def _lift(self, raw: object) -> timedelta:
        """Rebuild the timedelta from the stored total-seconds float."""
        return raw if isinstance(raw, timedelta) else timedelta(seconds=float(raw))  # type: ignore[arg-type]

    def _lower(self, value: object) -> object:
        """Store a timedelta as its total seconds; a number is taken as seconds already.

        Runs on the value when the write runs, so a literal and a term take one path.
        """
        return value.total_seconds() if isinstance(value, timedelta) else float(value)  # type: ignore[arg-type]


class TimezoneRef(ItemRef, TimezoneSurface):
    """A fixed-offset timezone leaf in KV storage, stored as its offset str.

    Notes:
        - Holds a fixed offset only, spelled the way ``str(timezone)``
          spells it: ``UTC`` or ``UTC+05:30``.
        - A named zone is not what this slot stores: writing a ZoneInfo
          stores its name, and reading that leaf back raises.
        - An absent leaf reads as NULL.

    Example:
        class Desk(Shape):
            zone = TimezoneRef.slot()
        run(Desk.zone.set(timezone(timedelta(hours=4))), ctx)
    """

    def _lift(self, raw: object) -> timezone:
        """Parse the stored offset str back to a timezone."""
        return raw if isinstance(raw, timezone) else parse_timezone(str(raw))

    def _lower(self, value: object) -> object:
        """Store the value as its str form.

        Runs on the value when the write runs, so a literal and a term take one path.
        """
        return str(value)
