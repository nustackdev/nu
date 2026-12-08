"""``nustd.redis.client.codec``: key normalization, ordering, prefix globs and value round trips."""

from __future__ import annotations

import pytest
from virtuals_binary_codec import EncodeError

from nustd.redis.client.codec import (
    decode_key,
    decode_value,
    encode_key,
    encode_value,
    match_pattern,
    normalize_key,
)


@pytest.mark.parametrize(
    ("key", "expected"),
    [
        ("a", ("a",)),
        (7, (7,)),
        (("user", 42), ("user", 42)),
        (["user", 42], ("user", 42)),
        (("a",), ("a",)),
    ],
)
def test_normalize(key: object, expected: tuple) -> None:
    assert normalize_key(key) == expected


def test_a_primitive_and_its_one_tuple_are_one_key() -> None:
    assert encode_key("a") == encode_key(("a",)) == encode_key(["a"])


def test_a_list_key_is_the_tuple_key() -> None:
    assert encode_key(["user", 42]) == encode_key(("user", 42))


@pytest.mark.parametrize("key", ["a", "", 0, -5, 2**62, ("user", 42), ("a", "b", 3)])
def test_key_round_trip(key: object) -> None:
    assert decode_key(encode_key(key)) == key


def test_a_one_tuple_decodes_to_its_element() -> None:
    assert decode_key(encode_key(("a",))) == "a"


def test_encoded_keys_sort_as_the_tuples() -> None:
    keys = [("b",), ("a", 10), ("a", 2), ("a", -1), ("a",), ("a", "z")]
    by_bytes = sorted(keys, key=encode_key)
    assert by_bytes == [("a",), ("a", -1), ("a", 2), ("a", 10), ("a", "z"), ("b",)]


def test_a_tuple_prefix_is_a_byte_prefix() -> None:
    assert encode_key(("user", 42, "x")).startswith(encode_key(("user", 42)))
    assert encode_key(("user", 42)).startswith(encode_key("user"))
    assert not encode_key("user").startswith(encode_key("us"))


def test_match_pattern_is_the_prefix_then_a_star() -> None:
    assert match_pattern("user") == encode_key("user") + b"*"
    assert match_pattern(["user", 1]) == encode_key(("user", 1)) + b"*"


def test_match_pattern_escapes_glob_specials() -> None:
    raw = encode_key("a*?[]\\b")
    pattern = match_pattern("a*?[]\\b")
    assert (
        pattern
        == raw.replace(b"\\", b"\\\\")
        .replace(b"*", b"\\*")
        .replace(b"?", b"\\?")
        .replace(b"[", b"\\[")
        .replace(b"]", b"\\]")
        + b"*"
    )


@pytest.mark.parametrize("key", [1.5, None, b"x", {"a": 1}, True, ("a", False)])
def test_a_bad_key_shape_is_a_type_error(key: object) -> None:
    with pytest.raises(TypeError, match="redis key"):
        encode_key(key)


@pytest.mark.parametrize("key", [("a", 1.5), ("a", None), (("a",),), (), ("a", 2**70)])
def test_a_bad_component_is_the_codecs_error(key: object) -> None:
    with pytest.raises(EncodeError):
        encode_key(key)


@pytest.mark.parametrize(
    "value",
    ["text", "", 0, -3, 1.25, None, True, b"\x00\xff", [1, "a"], {"a": [1, {"b": b"x"}]}],
)
def test_value_round_trip(value: object) -> None:
    assert decode_value(encode_value(value)) == value


def test_bytes_stay_bytes_and_str_stays_str() -> None:
    assert type(decode_value(encode_value(b"x"))) is bytes
    assert type(decode_value(encode_value("x"))) is str


def test_a_tuple_value_comes_back_a_list() -> None:
    assert decode_value(encode_value((1, 2))) == [1, 2]
