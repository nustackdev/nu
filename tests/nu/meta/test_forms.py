"""The meta level's value forms: ``MSource``, ``MNu``, ``MProgram``, and what their verbs compose to.

Covers each family's verbs standalone, every construction argument threading
through ``.construct()``, the ``on_error`` branch under both runtimes, what a
catch branch can read off the caught error, ``MNu.of`` holding a tree as data,
and the chaining examples of the meta level design. The substrate refs that
mix ``MSourceSurface`` into a stored slot are tested next to their own
substrates (``tests/nustd/kv/functional/test_source_ref.py``,
``tests/nu/mem/test_source_ref.py``).
"""

from __future__ import annotations

import os
import sys
import textwrap

import pytest

import nu
from nu.engine import Law, Program
from nu.engine.validation import ValidationError
from nu.lang.laws.predicates import of_sort
from nu.meta import (
    ConstructionError,
    MCompile,
    MConstruct,
    MEval,
    MNu,
    MProgram,
    MSource,
    MTransform,
    MValidate,
    PyBrace,
)


class Seed(nu.Shape):
    """Values a test seeds the Context with, read by the tree as computed arguments."""

    entry = nu.ObjectRef.slot()
    who = nu.ObjectRef.slot()
    transforms = nu.ObjectRef.slot()
    laws = nu.ObjectRef.slot()


def _seeded(values: dict) -> nu.Context:
    return nu.Context().bind(dict, dict(values), Seed)


def src(text: str) -> str:
    return textwrap.dedent(text).lstrip()


GREETING = src("""
    import nu

    def out(who='world'):
        return nu.Str('hello ' + who)
""")

BROKEN = src("""
    import nu

    def out():
        return 1 / 0
""")

PID = src("""
    import nu
    import os

    def out():
        return nu.Int(os.getpid())
""")

TIMES_TEN = src("""
    import nu

    def out(n=1):
        return nu.Int(n) * 10
""")


def venv_brace(body: nu.Nu, tag: object = None) -> nu.Nu:
    if tag is None:
        return nu.Provide(PyBrace, kwargs={"python": sys.executable}, body=body)
    return nu.Provide(PyBrace, kwargs={"python": sys.executable}, body=body, tag=tag)


def plus_one(term: nu.Nu) -> nu.Nu:
    return nu.Int(term) + 1


def doubled(term: nu.Nu) -> nu.Nu:
    return nu.Int(term) * 2


# --- the names ----------------------------------------------------------


def test_every_meta_name_is_flat_on_the_nu_surface() -> None:
    assert nu.MSource is MSource
    assert nu.MNu is MNu
    assert nu.MProgram is MProgram
    assert nu.MConstruct is MConstruct
    assert nu.MTransform is MTransform
    assert nu.MCompile is MCompile
    assert nu.MValidate is MValidate
    assert nu.MEval is MEval
    assert nu.MSourceRef is nu.mem.MSourceRef


def test_the_old_names_are_gone() -> None:
    for name in ("Eval", "LoadNu", "Program", "ProgramRef"):
        assert not hasattr(nu, name)
    assert not hasattr(nu, "prog")


# --- MSource ------------------------------------------------------------


def test_a_bare_string_is_all_it_takes() -> None:
    # No ``.of()`` classmethod: a Form wraps one child and a plain str
    # literalizes on the way into the tree, so the source is the child.
    assert nu.run(nu.Str(MSource(GREETING)))[0] == GREETING


def test_source_is_hashable() -> None:
    assert len({MSource(GREETING), MSource(GREETING)}) == 2


def test_source_has_only_construct() -> None:
    # .load() was renamed, running is nu.mrun(.construct()), rewrite= is .transform().
    source = MSource(GREETING)
    assert not hasattr(source, "load")
    assert not hasattr(source, "run")
    assert not hasattr(source, "transform")


def test_construct_composes_an_mnu_over_an_mconstruct() -> None:
    tree = MSource(GREETING).construct()
    assert isinstance(tree, MNu)
    assert isinstance(nu.tree.children(tree)[0], MConstruct)


def test_construct_yields_a_term_without_running_it() -> None:
    term, _ = nu.run(MSource(GREETING).construct())
    assert isinstance(term, nu.Nu)
    assert nu.run(term)[0] == "hello world"


async def test_construct_yields_a_term_async() -> None:
    term, _ = await nu.arun(MSource(GREETING).construct())
    assert isinstance(term, nu.Nu)


def test_mrun_over_a_construct_drives_the_term() -> None:
    tree = nu.mrun(MSource(GREETING).construct())
    assert isinstance(tree, MEval)
    assert nu.run(tree)[0] == "hello world"


async def test_mrun_over_a_construct_async() -> None:
    value, _ = await nu.arun(nu.mrun(MSource(GREETING).construct()))
    assert value == "hello world"


# --- argument threading through .construct() ----------------------------


ENTRY_SOURCE = src("""
    import nu

    def build():
        return nu.Str('built')
""")


def test_entry_threads_through() -> None:
    assert nu.run(nu.mrun(MSource(ENTRY_SOURCE).construct(entry="build")))[0] == "built"


def test_entry_can_be_computed() -> None:
    ctx = _seeded({"entry": "build"})
    tree = nu.mrun(MSource(ENTRY_SOURCE).construct(entry=Seed.entry))
    assert nu.run(tree, ctx)[0] == "built"


def test_scope_threads_through() -> None:
    assert nu.run(nu.mrun(MSource(GREETING).construct(scope={"who": "you"})))[0] == "hello you"


def test_scope_values_can_be_computed() -> None:
    ctx = _seeded({"who": "attrs"})
    tree = nu.mrun(MSource(GREETING).construct(scope={"who": Seed.who}))
    assert nu.run(tree, ctx)[0] == "hello attrs"


def test_filename_threads_through() -> None:
    with pytest.raises(ConstructionError) as excinfo:
        nu.run(nu.mrun(MSource(BROKEN).construct(filename="<movies>")))
    assert "<movies>" in excinfo.value.diagnostic.traceback


def test_brace_threads_through() -> None:
    # Two live braces, one tagged. The tag decides which interpreter built
    # the term, so the two pids differ.
    tree = venv_brace(
        venv_brace(
            nu.Eq(
                nu.mrun(MSource(PID).construct(brace="second")),
                nu.mrun(MSource(PID).construct()),
            ),
            tag="second",
        )
    )
    assert nu.run(tree)[0] is False


def test_brace_picks_the_interpreter() -> None:
    # Only a tagged brace is bound, so an untagged construct falls back
    # in-process and the tagged one goes out to the child.
    tagged, _ = nu.run(venv_brace(MSource(PID).construct(brace="second"), tag="second"))
    untagged, _ = nu.run(venv_brace(MSource(PID).construct(), tag="second"))
    assert nu.run(tagged)[0] != os.getpid()
    assert nu.run(untagged)[0] == os.getpid()


# --- the subprocess path ------------------------------------------------


def test_run_under_a_venv_brace() -> None:
    assert nu.run(venv_brace(nu.mrun(MSource(GREETING).construct())))[0] == "hello world"


async def test_run_under_a_venv_brace_async() -> None:
    value, _ = await nu.arun(venv_brace(nu.mrun(MSource(GREETING).construct())))
    assert value == "hello world"


def test_scope_crosses_into_a_venv_brace() -> None:
    tree = venv_brace(nu.mrun(MSource(GREETING).construct(scope={"who": "venv"})))
    assert nu.run(tree)[0] == "hello venv"


# --- MNu ----------------------------------------------------------------


def test_mnu_evaluates_its_child() -> None:
    # Not quoting: a form evaluates its child, so the sum runs and its
    # value is what comes out.
    assert nu.run(MNu(nu.Int(1) + 2))[0] == 3


def test_mnu_of_holds_the_tree_as_data() -> None:
    body = nu.Int(1) + 2
    term, _ = nu.run(MNu.of(body))
    assert term is body


def test_mnu_of_does_not_run_the_tree() -> None:
    class Box(nu.Shape):
        hits = nu.IntRef.slot()

    store: dict = {}
    ctx = nu.Context().bind(dict, store, Box)
    nu.run(MNu.of(Box.hits.set(1)), ctx)
    assert store == {}
    nu.run(nu.mrun(MNu.of(Box.hits.set(1))), ctx)
    assert store == {"hits": 1}


def test_mnu_of_is_mnu_over_a_literal() -> None:
    tree = MNu.of(nu.Int(1))
    assert isinstance(nu.tree.children(tree)[0], nu.Literal)


def test_transform_composes_an_mnu_over_an_mtransform() -> None:
    tree = MNu.of(nu.Int(1)).transform(plus_one)
    assert isinstance(tree, MNu)
    assert isinstance(nu.tree.children(tree)[0], MTransform)


def test_transform_yields_the_rewritten_term() -> None:
    term, _ = nu.run(MNu.of(nu.Int(20)).transform(plus_one))
    assert nu.run(term)[0] == 21


def test_several_transforms_apply_left_to_right() -> None:
    one_call = nu.mrun(MNu.of(nu.Int(20)).transform(plus_one, doubled))
    chained = nu.mrun(MNu.of(nu.Int(20)).transform(plus_one).transform(doubled))
    assert nu.run(one_call)[0] == 42
    assert nu.run(chained)[0] == 42


def test_transforms_can_be_chosen_at_run_time() -> None:
    ctx = _seeded({"transforms": [doubled, plus_one]})
    assert nu.run(nu.mrun(MNu.of(nu.Int(20)).transform(Seed.transforms)), ctx)[0] == 41


def test_mixing_a_nu_with_plain_transforms_is_refused() -> None:
    with pytest.raises(TypeError, match="not both"):
        MNu.of(nu.Int(1)).transform(Seed.transforms, plus_one)


def test_a_transform_returning_a_non_nu_raises() -> None:
    with pytest.raises(TypeError, match="returned int"):
        nu.run(MNu.of(nu.Int(1)).transform(lambda term: 5))


def test_compile_composes_an_mprogram_over_an_mcompile() -> None:
    tree = MNu.of(nu.Int(1)).compile()
    assert isinstance(tree, MProgram)
    assert isinstance(nu.tree.children(tree)[0], MCompile)


def test_compile_yields_a_program() -> None:
    program, _ = nu.run(MNu.of(nu.Int(6) * 7).compile())
    assert isinstance(program, Program)
    assert program._schema is nu.lang.SCHEMA


def test_mrun_on_a_term_is_one_meval() -> None:
    tree = nu.mrun(MNu.of(nu.Int(6) * 7))
    assert isinstance(tree, MEval)
    assert nu.run(tree)[0] == 42


def test_mrun_takes_a_promise() -> None:
    from nu.meta import EvalPromiseError

    with pytest.raises(EvalPromiseError, match="cardinality"):
        nu.run(nu.mrun(MNu.of(nu.Int(1)), promise={"cardinality": nu.lang.Cardinality.STREAM}))


# --- MProgram -----------------------------------------------------------


def _forbid(sort: nu.lang.Sort, name: str) -> Law:
    return Law(name, scope=of_sort(sort), holds=lambda program, path: False, message=name)


NO_COMMANDS = _forbid(nu.lang.Sort.COMMAND, "no_commands")
NO_ADDS = Law(
    "no_adds",
    scope=lambda program, path: type(program.terms[program.id_of[path]]).__name__ == "Add",
    holds=lambda program, path: False,
    message="no adds",
)


@pytest.fixture
def no_adds_is_core():
    """``NO_ADDS`` registered as a core law for the duration of a test."""
    nu.lang.LAWS.append(NO_ADDS)
    yield
    nu.lang.LAWS.remove(NO_ADDS)


def test_validate_composes_an_mprogram_over_an_mvalidate() -> None:
    tree = MNu.of(nu.Int(1)).compile().validate(NO_COMMANDS)
    assert isinstance(tree, MProgram)
    assert isinstance(nu.tree.children(tree)[0], MValidate)


def test_validate_yields_the_same_program() -> None:
    compiled = nu.compile(nu.Int(1))
    program, _ = nu.run(MProgram(nu.Literal(compiled)).validate(NO_COMMANDS))
    assert program is compiled


def test_validate_passes_a_lawful_program() -> None:
    assert nu.run(MNu.of(nu.Int(6) * 7).compile().validate(NO_ADDS).eval())[0] == 42


def test_validate_raises_on_a_violation() -> None:
    with pytest.raises(ValidationError, match="no_adds"):
        nu.run(MNu.of(nu.Int(1) + 2).compile().validate(NO_ADDS).eval())


def test_validate_takes_laws_chosen_at_run_time() -> None:
    ctx = _seeded({"laws": [NO_ADDS]})
    with pytest.raises(ValidationError, match="no_adds"):
        nu.run(MNu.of(nu.Int(1) + 2).compile().validate(Seed.laws).eval(), ctx)


def test_program_eval_is_one_meval_over_the_program() -> None:
    tree = MNu.of(nu.Int(6) * 7).compile().validate().eval()
    assert isinstance(tree, MEval)
    assert isinstance(nu.tree.children(tree)[0], MProgram)
    assert nu.run(tree)[0] == 42


def test_validate_with_no_laws_checks_the_core_laws(no_adds_is_core: None) -> None:
    with pytest.raises(ValidationError, match="no_adds"):
        nu.run(MNu.of(nu.Int(1) + 2).compile().validate().eval())


def test_validate_with_no_laws_is_mvalidate_over_none() -> None:
    tree = MNu.of(nu.Int(1)).compile().validate()
    assert nu.run(nu.tree.children(nu.tree.children(tree)[0])[1])[0] is None


def test_program_eval_skips_the_core_laws(no_adds_is_core: None) -> None:
    assert nu.run(MNu.of(nu.Int(1) + 2).compile().eval())[0] == 3


async def test_program_eval_skips_the_core_laws_async(no_adds_is_core: None) -> None:
    value, _ = await nu.arun(MNu.of(nu.Int(1) + 2).compile().eval())
    assert value == 3


def test_program_eval_still_checks_the_promise() -> None:
    from nu.meta import EvalPromiseError

    tree = MNu.of(nu.Int(1)).compile().eval(promise={"cardinality": nu.lang.Cardinality.STREAM})
    with pytest.raises(EvalPromiseError, match="cardinality"):
        nu.run(tree)


def test_program_eval_still_refuses_another_schema() -> None:
    from nu.meta import EvalPromiseError

    foreign = nu.compile(nu.Int(1))
    object.__setattr__(foreign, "_schema", object())
    with pytest.raises(EvalPromiseError, match="another schema"):
        nu.run(MProgram(nu.Literal(foreign)).eval())


def test_mrun_checks_the_core_laws(no_adds_is_core: None) -> None:
    with pytest.raises(ValidationError, match="no_adds"):
        nu.run(nu.mrun(MNu.of(nu.Int(1) + 2)))


def test_mrun_skip_validation_drives_without_the_laws(no_adds_is_core: None) -> None:
    assert nu.run(nu.mrun(MNu.of(nu.Int(1) + 2), skip_validation=True))[0] == 3


def test_mrun_skip_validation_can_be_read_from_a_ref(no_adds_is_core: None) -> None:
    class Flags(nu.Shape):
        skip = nu.BoolRef.slot()

    tree = nu.mrun(MNu.of(nu.Int(1) + 2), skip_validation=Flags.skip)
    assert nu.run(tree, nu.Context().bind(dict, {"skip": True}, Flags))[0] == 3
    with pytest.raises(ValidationError, match="no_adds"):
        nu.run(tree, nu.Context().bind(dict, {"skip": False}, Flags))


async def test_mrun_skip_validation_computed_async(no_adds_is_core: None) -> None:
    tree = nu.mrun(MNu.of(nu.Int(1) + 2), skip_validation=nu.Int(2) > 1)
    assert (await nu.arun(tree))[0] == 3


def test_meval_validate_is_a_child(no_adds_is_core: None) -> None:
    tree = MEval(nu.Literal(nu.Int(1) + 2), validate=nu.Int(1) > 2)
    assert len(nu.tree.children(tree)) == 2
    assert nu.run(tree)[0] == 3


def test_mrun_is_reachable_flat_and_under_meta() -> None:
    assert nu.mrun is nu.meta.mrun


def test_term_and_program_have_no_run() -> None:
    assert not hasattr(MNu.of(nu.Int(1)), "run")
    assert not hasattr(MNu.of(nu.Int(1)).compile(), "run")


def test_program_has_no_transform() -> None:
    # Rewriting happens before compiling, never after.
    assert not hasattr(MNu.of(nu.Int(1)).compile(), "transform")


# --- on_error -----------------------------------------------------------


def test_without_on_error_a_construction_failure_propagates() -> None:
    with pytest.raises(ConstructionError):
        nu.run(nu.mrun(MSource(BROKEN).construct()))


def test_on_error_wraps_in_a_trycatch() -> None:
    tree = nu.mrun(MSource(BROKEN).construct(), on_error=nu.Literal("caught"))
    assert isinstance(tree, nu.TryCatch)
    # The filter is the last child, run like any other.
    assert nu.run(nu.tree.children(tree)[-1])[0] == (ConstructionError, ValidationError)


def test_on_error_branch_runs_and_forwards_its_value() -> None:
    assert (
        nu.run(nu.mrun(MSource(BROKEN).construct(), on_error=nu.Literal("caught")))[0] == "caught"
    )


async def test_on_error_branch_runs_under_arun() -> None:
    value, _ = await nu.arun(nu.mrun(MSource(BROKEN).construct(), on_error=nu.Literal("caught")))
    assert value == "caught"


def test_on_error_leaves_a_working_program_alone() -> None:
    tree = nu.mrun(MSource(GREETING).construct(), on_error=nu.Literal("caught"))
    assert nu.run(tree)[0] == "hello world"


def test_on_error_catches_a_core_law_violation() -> None:
    lawless = src("""
        import nu

        def out():
            return nu.Race(nu.Literal(1), nu.Literal(2))
    """)
    assert (
        nu.run(nu.mrun(MSource(lawless).construct(), on_error=nu.Literal("caught")))[0] == "caught"
    )


def test_on_error_catches_a_validate_violation() -> None:
    tree = MNu.of(nu.Int(1) + 2).compile().validate(NO_ADDS).eval(on_error=nu.Literal("caught"))
    assert nu.run(tree)[0] == "caught"


def test_on_error_does_not_swallow_what_the_program_itself_raises() -> None:
    # The filter is construction and validation only. This snippet
    # constructs fine and blows up while running, which is the program's
    # failure, not the construct's.
    boom = src("""
        import nu

        def out():
            return nu.Int(1) / nu.Int(0)
    """)
    with pytest.raises(ZeroDivisionError):
        nu.run(nu.mrun(MSource(boom).construct(), on_error=nu.Literal("caught")))


def test_on_error_also_catches_a_venv_brace_failure() -> None:
    tree = venv_brace(nu.mrun(MSource(BROKEN).construct(), on_error=nu.Literal("caught")))
    assert nu.run(tree)[0] == "caught"


# --- reading the diagnostic from inside the catch branch ----------------


def test_the_catch_branch_can_read_the_error_as_a_string() -> None:
    tree = nu.mrun(MSource(BROKEN).construct(), on_error=lambda error: nu.str(error))
    value, _ = nu.run(tree)
    assert "ZeroDivisionError" in value
    assert "(line 4)" in value


def _lineno(error: nu.Nu) -> nu.Nu:
    return nu.GetAttr(nu.GetAttr(nu.GetAttr(error, "exception"), "diagnostic"), "lineno")


def test_the_catch_branch_can_read_the_diagnostic_fields() -> None:
    assert nu.run(nu.mrun(MSource(BROKEN).construct(), on_error=_lineno))[0] == 4


async def test_the_catch_branch_reads_the_diagnostic_under_arun() -> None:
    value, _ = await nu.arun(nu.mrun(MSource(BROKEN).construct(), on_error=_lineno))
    assert value == 4


# --- the chaining examples ----------------------------------------------


def test_chain_source_in_a_literal() -> None:
    assert nu.run(nu.mrun(nu.MSource(TIMES_TEN).construct()))[0] == 10


def test_chain_source_stored_with_scope() -> None:
    class App(nu.Shape):
        job = nu.MSourceRef.slot()

    ctx = nu.Context().bind(dict, {"job": TIMES_TEN}, App)
    assert nu.run(nu.mrun(App.job.construct(scope={"n": 3})), ctx)[0] == 30


def test_chain_reroot_a_snippet_under_its_block() -> None:
    snippet = src("""
        import nu

        class Section(nu.Shape):
            inp = nu.IntRef.slot()

        def out():
            return Section.inp.set(7)
    """)

    class Section(nu.Shape):
        inp = nu.IntRef.slot()

    class Page(nu.Shape):
        sections = nu.DictRef.slot(Section)
        section = nu.MSourceRef.slot()

    store: dict = {"section": snippet}
    ctx = nu.Context().bind(dict, store, Page)
    tree = nu.mrun(Page.section.construct().transform(nu.shape.rerooter(Page.sections["form"])))
    nu.run(tree, ctx)
    assert store["sections"] == {"form": {"inp": 7}}


def test_chain_several_transforms() -> None:
    tree = nu.mrun(MSource(TIMES_TEN).construct().transform(plus_one, doubled, plus_one))
    assert nu.run(tree)[0] == 23


def test_chain_compile_once_validate_eval() -> None:
    tree = MSource(TIMES_TEN).construct().compile().validate(NO_COMMANDS, NO_ADDS).eval()
    assert nu.run(tree)[0] == 10


def test_chain_full_with_runtime_transforms_and_laws() -> None:
    ctx = _seeded({"transforms": [plus_one], "laws": [NO_COMMANDS]})
    tree = (
        MSource(TIMES_TEN)
        .construct(scope={"n": 4})
        .transform(Seed.transforms)
        .compile()
        .validate(Seed.laws)
        .eval()
    )
    assert nu.run(tree, ctx)[0] == 41


def test_chain_a_tree_held_in_python() -> None:
    assert nu.run(nu.mrun(MNu.of(nu.Int(20)).transform(plus_one, doubled)))[0] == 42


def test_chain_construct_only_keeps_the_term() -> None:
    class Inspect(nu.Shape):
        last = nu.ObjectRef.slot()

    store: dict = {}
    ctx = nu.Context().bind(dict, store, Inspect)
    nu.run(Inspect.last.set(MSource(TIMES_TEN).construct()), ctx)
    assert isinstance(store["last"], nu.Nu)
    assert nu.run(store["last"])[0] == 10


def test_chain_construction_failure_as_an_outcome() -> None:
    class Log(nu.Shape):
        last = nu.ObjectRef.slot()

    store: dict = {}
    ctx = nu.Context().bind(dict, store, Log)
    tree = nu.mrun(
        MSource(BROKEN).construct(),
        on_error=lambda err: Log.last.set(nu.GetAttr(err, "exception")),
    )
    nu.run(tree, ctx)
    assert isinstance(store["last"], ConstructionError)


def test_chain_a_transformed_body_crosses_a_process_boundary() -> None:
    # The pool example's carrier: transform the quoted body, then run it.
    # The whole tree, transforms included, goes through cloudpickle and
    # runs in a fresh interpreter.
    import subprocess

    from nu.lang import wire

    tree = nu.mrun(MNu.of(nu.Int(20)).transform(lambda term: nu.Int(term) * 2 + 2))
    payload = wire.dumps(tree)
    script = (
        "import sys, nu\n"
        "from nu.lang import wire\n"
        "print(nu.run(wire.loads(sys.stdin.buffer.read()))[0])\n"
    )
    out = subprocess.run(  # noqa: S603
        [sys.executable, "-c", script], input=payload, capture_output=True, check=True
    )
    assert out.stdout.decode().strip() == "42"
