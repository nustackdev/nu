"""``@host``: decorator sugar over ``InteractionFactory``.

Turns a host Python callable into a Nu atom with minimal ceremony. Default
base is ``ScalarQuery``; the atom name defaults to the function's snake_case
``__name__`` in CamelCase, so ``creation_mint`` builds ``CreationMint``.

    @nu.host
    def creation_mint(tx) -> str: ...

    @nu.host(base=Command)
    def dispatch(x, y) -> None: ...

Also usable as a plain wrapper on an existing callable::

    MintFromTx = nu.host(extract_mint, name="MintFromTx")

A term holding the atom pickles (to a pool worker, say) when the atom sits at
module level under the name pickle looks it up by: the function's own name
when decorated, ``name`` when wrapped. Wrapping without ``name`` leaves the
plain function at that name, so the atom does not pickle.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from nu.lang.kinds import ScalarQuery

from .core import InteractionFactory


if TYPE_CHECKING:
    from collections.abc import Callable

    from nu.lang.nu import Nu


__all__ = ["host"]


def _snake_to_camel(snake: str) -> str:
    return "".join(w[:1].upper() + w[1:] for w in snake.lstrip("_").split("_"))


def host(  # type: ignore[misc]
    fn: Callable[..., object] | None = None,
    *,
    name: str | None = None,
    base: type[Nu] | None = None,
    **attributes: object,
) -> object:
    """Decorator sugar over ``InteractionFactory``: turn a host callable into a Nu atom.

    Default base is ``ScalarQuery``; the atom name defaults to the function's
    snake_case ``__name__`` in CamelCase. A lambda has no usable name, so it
    needs ``name``.
    """

    def wrap(f: Callable[..., object]) -> type[Nu]:
        atom_name = name or _snake_to_camel(getattr(f, "__name__", "Host"))
        atom_base = base or ScalarQuery
        atom = InteractionFactory(atom_base, atom_name, f, **attributes)
        if name is None:
            # Decorated, the atom takes the function's place in its module.
            atom.__qualname__ = getattr(f, "__qualname__", atom_name)
        return atom

    if fn is None:
        return wrap
    return wrap(fn)
