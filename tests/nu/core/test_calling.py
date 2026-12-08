"""The ``nu.Callable`` form: a callable held as a value, run only by a host function that takes it."""

from __future__ import annotations

import nu


Apply = nu.host(lambda fn, *args: fn(*args), name="Apply")


def test_a_callable_picked_at_run_time_from_a_dict():
    table = nu.Dict({"lo": min, "hi": max})
    key = nu.Literal(factory=lambda: "lo")
    assert nu.run(Apply(nu.Callable(table.get_item(key)), 3, 7))[0] == 3


def test_a_callable_passes_through_a_let_slot():
    term = nu.let(lambda f: nu.Str(Apply(nu.Callable(f), "ab")).upper(), f=str)
    assert nu.run(term)[0] == "AB"


def test_the_form_yields_the_callable_itself():
    assert nu.run(nu.Callable(len))[0] is len


def test_is_callable_is_the_python_check():
    assert nu.run(nu.IsCallable(len))[0] is True
    assert nu.run(nu.IsCallable(5))[0] is False
