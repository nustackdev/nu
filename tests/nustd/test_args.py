"""Every nustd module with forms exports its argument aliases, importable at run time."""

from __future__ import annotations

import importlib

import pytest


EXPORTS = {
    "nustd.datetime": ["DateArg", "DatetimeArg", "TimeArg", "TimedeltaArg", "TimezoneArg"],
    "nustd.decimal": ["DecimalArg"],
    "nustd.fractions": ["FractionArg"],
    "nustd.cmath": ["ComplexArg"],
    "nustd.uuid": ["UUIDArg"],
    "nustd.fin": ["PercentageArg", "BasisPointArg"],
    "nustd.pathlib": ["PathArg", "PurePathArg", "PathLikeArg"],
}


@pytest.mark.parametrize(("module", "names"), EXPORTS.items(), ids=EXPORTS)
def test_a_module_exports_its_args(module, names):
    mod = importlib.import_module(module)
    for name in names:
        assert name in mod.__all__
        assert isinstance(getattr(mod, name), str)
