"""Errors: raising, checking, and running a body under a failure policy.

Raise and check:

- ``Raise`` / ``raise_`` - raise an exception at run time.
- ``Reject`` - raise when a condition holds; ``Ensure`` - raise unless it
  does. The two mirror each other; both are flows.
- ``Require`` - the query form: a value when a condition holds, else a raise.

Policies (spans, transparent over their body):

- ``TryCatch`` - try / catch / else / finally with a typed error filter.
- ``Retry`` - re-run the body on failure, with backoff and a typed filter.
- ``Timeout`` - bound the body in time.
"""

from __future__ import annotations

from .policies import Retry, Timeout, TryCatch
from .raise_ import Ensure, Raise, Reject, raise_
from .require import Require


__all__ = ["Ensure", "Raise", "Reject", "Require", "Retry", "Timeout", "TryCatch", "raise_"]
