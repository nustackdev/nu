"""The meta level's value forms: ``MSource``, ``MNu``, ``MProgram``.

Programs as values inside nu. Each form wraps one child yielding the value
its family carries and gives it the verbs of its surface
(:mod:`nu.meta.surfaces`)::

    MSource(text)            source text           .construct()
    MNu(child), MNu.of(t)    a Nu term             .transform() .compile()
    MProgram(child)          a compiled Program    .validate() .eval()

The verbs compose, they do not hide. ``nu.mrun(MSource(src).construct())``
is visibly an ``MEval`` over an ``MNu`` over an ``MConstruct``, walkable and
attributable like any other tree, so every consumer that reasons over trees
(attribute sweeps, effect classification, promise checks) reaches it with no
special case for programs.

Mixed into a substrate ref, ``MSourceSurface`` becomes a program-valued slot
(``nu.MSourceRef``, ``nustd.kv.MSourceRef``) whose child reads the source out
of storage. A term and a compiled program have no ref: a term is built, a
program is compiled, and neither is stored.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from nu.lang import Form

from .surfaces import MNuSurface, MProgramSurface, MSourceSurface


if TYPE_CHECKING:
    from nu.lang import Nu


__all__ = ["MNu", "MProgram", "MSource"]


class MSource(MSourceSurface, Form[str]):
    """Python source that constructs a Nu term.

    The child yields the source text: a literal when the program is written
    inline, a ref when it is stored (``MSourceRef``). Reading it yields the
    text; ``.construct()`` is what turns it into a term.

    Notes:
        - No ``.of()`` constructor. ``MSource(source)`` with a bare ``str``
          is already the right node, because ``Nu`` auto-wraps a non-Term
          child into a ``Literal``.
        - Nothing runs a source directly. Running is
          ``nu.mrun(src.construct())``, so the construct step is always
          visible in the tree and in the code.
        - Everything the value carries is a ``Str``: source text is what a
          program is until something constructs it.

    Example:
        >>> src = '''
        ... import nu
        ... def out():
        ...     return nu.Int(6) * nu.Int(7)
        ... '''
        >>> nu.run(nu.mrun(nu.MSource(src).construct()))[0]
        42
    """


class MNu(MNuSurface, Form["Nu"]):
    """A Nu yielding a term: code held as data.

    ``MNu(child)`` wraps a child that yields a term when evaluated: an
    ``MConstruct``, an ``MTransform``, a ``Literal`` holding a tree. Like
    every form it evaluates its child, so ``MNu(nu.Int(1) + 2)`` runs the sum
    and hands ``3`` on as the term. A tree held in Python goes in through
    :meth:`MNu.of`.

    Notes:
        - ``.transform()`` exists only here: a term is rewritten before it
          is compiled, never after.
        - No ``.run()``. ``nu.mrun(term)`` compiles, validates and drives
          it, the way Python ``nu.run`` takes a term.

    Example:
        >>> term, _ = nu.run(nu.MNu.of(nu.Int(6) * 7))
        >>> nu.run(term)[0]
        42
    """

    @classmethod
    def of(cls, tree: Nu) -> MNu:
        """A tree held in Python, as a term value. Quoted: held as data, not evaluated.

        Args:
            tree: the Nu tree to carry.

        Notes:
            - Unlike every other ``.of()``, this one does not evaluate what
              it is given. The tree goes into a ``Literal`` and comes out as
              the same tree, unrun, which is what makes it code to rewrite,
              compile or run later rather than a value now.
            - ``MNu.of(tree)`` is ``MNu(Literal(tree))``.

        Yields:
            ``tree`` itself, as a term.

        Example:
            >>> counter = nu.MNu.of(nu.Int(1) + 2)
            >>> term, _ = nu.run(counter)
            >>> isinstance(term, nu.Nu)
            True
            >>> nu.run(nu.mrun(counter))[0]
            3
        """
        from nu.lang import Literal

        return cls(Literal(tree))


class MProgram(MProgramSurface, Form["Program"]):
    """The engine's compiled ``Program`` as a runtime value.

    ``MProgram(child)`` wraps a child that yields a compiled program, which
    is what ``MCompile`` yields. It is what laws judge (``.validate()``) and
    what ``MEval`` drives (``.eval()``) with no recompile.

    Notes:
        - Compiled against the running program's schema. ``MEval`` refuses a
          program compiled against another one.
        - A program holds per-node closures, so it lives in one process and
          refuses to pickle. Ship the term and compile it where it runs.

    Example:
        >>> chain = nu.MNu.of(nu.Int(6) * 7).compile().validate()
        >>> nu.run(chain.eval())[0]
        42
    """
