"""MConstruct: python source in, a Nu term out.

Covers the term MConstruct yields, the ``MEval(MConstruct(...))`` pair under
both runtimes, brace resolution (bound, tagged, and the unbound fallback),
Nu-computed source and scope children, and the failure surface.
"""

from __future__ import annotations

import os
import sys
import textwrap

import pytest

import nu
from nu.meta import ConstructionError, MConstruct, PyBrace


class Seed(nu.Shape):
    """Values a test seeds the Context with, read by the tree as computed arguments."""

    entry = nu.ObjectRef.slot()
    scope = nu.ObjectRef.slot()
    stored_program = nu.ObjectRef.slot()
    which = nu.ObjectRef.slot()
    who = nu.ObjectRef.slot()


def _seeded(values: dict) -> nu.Context:
    return nu.Context().bind(dict, dict(values), Seed)


def src(text: str) -> str:
    return textwrap.dedent(text).lstrip()


# A snippet an expression could not be: it defines a class at module level
# and the entry point builds a tree over it.
GREETING = src("""
    import nu

    class Greeting:
        def __init__(self, who):
            self.who = who

        def render(self):
            return 'hello ' + self.who

    def out(who='world'):
        return nu.Str(Greeting(who).render())
""")

HELLO = src("""
    import nu

    def out():
        return nu.Str('hi')
""")

BROKEN = src("""
    import nu

    def out():
        return 1 / 0
""")

# Which interpreter built the term, reported as a Nu the parent can run.
PID = src("""
    import nu
    import os

    def out():
        return nu.Int(os.getpid())
""")


def venv_brace(body: nu.Nu, **kwargs: object) -> nu.Nu:
    return nu.Provide(PyBrace, kwargs={"python": sys.executable, **kwargs}, body=body)


# --- MConstruct yields a term -----------------------------------------------


def test_load_yields_a_nu_term() -> None:
    term, _ = nu.run(MConstruct(HELLO))
    assert isinstance(term, nu.Nu)


def test_the_term_it_yields_actually_runs() -> None:
    term, _ = nu.run(MConstruct(HELLO))
    assert nu.run(term)[0] == "hi"


async def test_load_yields_a_nu_term_async() -> None:
    term, _ = await nu.arun(MConstruct(HELLO))
    assert isinstance(term, nu.Nu)
    assert nu.run(term)[0] == "hi"


def test_construct_is_flat_on_the_nu_surface() -> None:
    assert nu.MConstruct is MConstruct


# --- MEval(MConstruct(...)) end to end ---------------------------------------


def test_eval_over_load_sync() -> None:
    value, _ = nu.run(nu.MEval(MConstruct(GREETING)))
    assert value == "hello world"


async def test_eval_over_load_async() -> None:
    value, _ = await nu.arun(nu.MEval(MConstruct(GREETING)))
    assert value == "hello world"


# --- brace resolution ---------------------------------------------------


def test_no_brace_bound_falls_back_to_in_process() -> None:
    # A bare MConstruct in a plain tree, no Provide anywhere.
    value, _ = nu.run(nu.MEval(MConstruct(GREETING)))
    assert value == "hello world"


def test_in_process_brace_bound_by_provide() -> None:
    tree = nu.Provide(PyBrace, kwargs={}, body=nu.MEval(MConstruct(GREETING)))
    assert nu.run(tree)[0] == "hello world"


def test_venv_brace_bound_by_provide() -> None:
    assert nu.run(venv_brace(nu.MEval(MConstruct(GREETING))))[0] == "hello world"


async def test_venv_brace_bound_by_provide_async() -> None:
    value, _ = await nu.arun(venv_brace(nu.MEval(MConstruct(GREETING))))
    assert value == "hello world"


def test_a_venv_brace_builds_in_the_child_not_here() -> None:
    # The proof the brace was used at all: the constructed term carries the
    # pid of whoever built it, and that is not this process.
    child_pid, _ = nu.run(venv_brace(nu.MEval(MConstruct(PID))))
    assert child_pid != os.getpid()
    assert nu.run(nu.MEval(MConstruct(PID)))[0] == os.getpid()


def test_a_tagged_brace_is_selected_by_tag() -> None:
    # Two live children under two brackets. The tag decides which one built
    # the term, so the two pids differ.
    tree = nu.Provide(
        PyBrace,
        kwargs={"python": sys.executable},
        body=nu.Provide(
            PyBrace,
            kwargs={"python": sys.executable},
            body=nu.Eq(
                nu.MEval(MConstruct(PID, brace="second")),
                nu.MEval(MConstruct(PID)),
            ),
            tag="second",
        ),
    )
    assert nu.run(tree)[0] is False


def test_the_brace_tag_can_be_computed() -> None:
    tree = nu.Provide(
        PyBrace,
        kwargs={"python": sys.executable},
        body=nu.Provide(
            PyBrace,
            kwargs={"python": sys.executable},
            body=nu.Eq(
                nu.MEval(MConstruct(PID, brace=Seed.which)),
                nu.MEval(MConstruct(PID)),
            ),
            tag="second",
        ),
    )
    assert nu.run(tree, _seeded({"which": "second"}))[0] is False


def test_one_child_serves_many_loads_inside_one_provide() -> None:
    tree = venv_brace(
        nu.And(
            nu.Eq(nu.MEval(MConstruct(PID)), nu.MEval(MConstruct(PID))),
            nu.Eq(nu.MEval(MConstruct(PID)), nu.MEval(MConstruct(PID))),
        )
    )
    assert nu.run(tree)[0] is True


# --- computed children --------------------------------------------------


def test_source_can_arrive_from_a_computed_child() -> None:
    # The kv-ref path in miniature: the source is not a literal in the tree,
    # it is read at runtime from somewhere else.
    ctx = _seeded({"stored_program": GREETING})
    value, _ = nu.run(nu.MEval(MConstruct(Seed.stored_program)), ctx)
    assert value == "hello world"


def test_scope_values_can_be_computed_children() -> None:
    ctx = _seeded({"who": "kv"})
    tree = nu.MEval(MConstruct(GREETING, scope={"who": Seed.who}))
    assert nu.run(tree, ctx)[0] == "hello kv"


async def test_scope_values_can_be_computed_children_async() -> None:
    ctx = _seeded({"who": "kv"})
    tree = nu.MEval(MConstruct(GREETING, scope={"who": Seed.who}))
    value, _ = await nu.arun(tree, ctx)
    assert value == "hello kv"


def test_scope_values_cross_into_a_venv_brace() -> None:
    ctx = _seeded({"who": "venv"})
    tree = venv_brace(nu.MEval(MConstruct(GREETING, scope={"who": Seed.who})))
    assert nu.run(tree, ctx)[0] == "hello venv"


def test_a_literal_scope_value_auto_wraps() -> None:
    assert nu.run(nu.MEval(MConstruct(GREETING, scope={"who": "you"})))[0] == "hello you"


def test_entry_point_name_is_a_child() -> None:
    source = src("""
        import nu

        def build():
            return nu.Str('built')
    """)
    ctx = _seeded({"entry": "build"})
    tree = nu.MEval(MConstruct(source, entry=Seed.entry))
    assert nu.run(tree, ctx)[0] == "built"


def test_filename_is_a_child_and_reaches_the_diagnostic() -> None:
    with pytest.raises(ConstructionError) as excinfo:
        nu.run(MConstruct(BROKEN, filename="<movies>"))
    assert "<movies>" in excinfo.value.diagnostic.traceback


# --- failures -----------------------------------------------------------


def test_a_failing_snippet_raises_with_a_usable_diagnostic() -> None:
    with pytest.raises(ConstructionError) as excinfo:
        nu.run(MConstruct(BROKEN))
    diag = excinfo.value.diagnostic
    assert diag.lineno == 4
    assert "ZeroDivisionError" in diag.message
    assert "1 / 0" in diag.traceback


async def test_a_failing_snippet_raises_under_arun() -> None:
    with pytest.raises(ConstructionError):
        await nu.arun(MConstruct(BROKEN))


def test_a_failing_snippet_in_a_venv_brace_raises_too() -> None:
    with pytest.raises(ConstructionError) as excinfo:
        nu.run(venv_brace(MConstruct(BROKEN)))
    assert "ZeroDivisionError" in excinfo.value.diagnostic.message


def test_a_syntax_error_raises() -> None:
    with pytest.raises(ConstructionError, match="does not parse"):
        nu.run(MConstruct("def out(:\n    pass\n"))


def test_load_never_yields_a_diagnostic() -> None:
    # The whole reason it raises: a downstream MEval only ever sees terms.
    with pytest.raises(ConstructionError):
        nu.run(nu.MEval(MConstruct(BROKEN)))


# --- MEval's placement law, as it lands on a loaded tree -----------------
#
# Recorded, not endorsed. MEval checks the *inner* tree's atoms against where
# the MEval node itself sits, so a loaded program can be refused for reasons
# that live entirely in the outer tree. Neither branch is anything MConstruct or
# Provide(PyBrace, ...) introduces: a plain Literal carrier does the same,
# and a brace bracket is portable, so it never puts the root on the loop.


def test_a_brace_bracket_does_not_put_the_tree_on_the_loop() -> None:
    from nu.lang.attributes import Attr

    tree = venv_brace(nu.MEval(MConstruct(HELLO)))
    program = nu.compile(tree)
    assert program.attrs[Attr.HAS_ASYNC_ONLY_ATOM][0] is False
    assert program.attrs[Attr.ON_LOOP][0] is False


async def test_an_async_only_loaded_tree_is_refused_off_the_loop() -> None:
    # A valid program: MEval checks the core laws before placement, so the
    # inner tree has to pass them to reach the placement check at all.
    source = src("""
        import nu

        def out():
            return nu.Timeout(5.0, nu.Literal(1))
    """)
    with pytest.raises(RuntimeError, match="placed off the event loop"):
        await nu.arun(nu.MEval(MConstruct(source)))


async def test_a_sync_only_loaded_tree_is_refused_on_the_loop() -> None:
    # Timeout is async-only, so it puts the whole tree on the loop, and the
    # loaded tree's sync-only atom is then out of place.
    source = src("""
        import nu
        import nustd

        def out():
            return nustd.time.sleep(0.0)
    """)
    with pytest.raises(RuntimeError, match="placed on the event loop"):
        await nu.arun(nu.Timeout(5.0, nu.MEval(MConstruct(source))))


# --- children and nesting ---------------------------------------------

# A snippet that constructs another program. The term that inner construct
# builds comes out of a nested Runtime at run time.
NESTED = src("""
    import nu

    def out():
        return nu.MEval(nu.MConstruct("import nu\\ndef out():\\n    return nu.Str('inner')\\n"))
""")


def test_without_a_transform_the_term_comes_back_as_built() -> None:
    term, _ = nu.run(MConstruct(HELLO))
    assert nu.run(term)[0] == "hi"


def test_the_whole_scope_can_be_computed() -> None:
    ctx = _seeded({"scope": {"who": "you"}})
    term, _ = nu.run(MConstruct(GREETING, scope=Seed.scope), ctx)
    assert nu.run(term)[0] == "hello you"


def test_construct_has_no_fields() -> None:
    assert nu.tree.fields(MConstruct(HELLO, scope={"a": 1}, brace="x")) == {}


def test_construct_has_no_rewrite_slot() -> None:
    # Where a term lands is a transform now, applied by MTransform.
    with pytest.raises(TypeError):
        MConstruct(HELLO, rewrite=lambda term: term)  # type: ignore[call-arg]
    assert len(nu.tree.children(MConstruct(HELLO))) == 5


def test_a_nested_construct_runs() -> None:
    assert nu.run(nu.MEval(MConstruct(NESTED)))[0] == "inner"


# --- slow tier: the whole pipeline over a genuinely foreign venv --------


@pytest.mark.slow
def test_the_pipeline_runs_a_program_authored_against_a_foreign_dep(tmp_path) -> None:
    # test_constructors covers the transport against a foreign venv; this
    # covers the same venv reached through Provide(PyBrace) + MEval(MConstruct).
    from .test_constructors import build_foreign_venv

    root = build_foreign_venv(tmp_path / "foreign")
    source = src("""
        import nu
        import nu_foreign_probe

        class Tagged:
            tag = nu_foreign_probe.text('dune')

        def out():
            return nu.Str(Tagged.tag)
    """)
    tree = nu.Provide(PyBrace, kwargs={"python": str(root)}, body=nu.MEval(MConstruct(source)))
    assert nu.run(tree)[0] == "nu_foreign_probe:dune"
