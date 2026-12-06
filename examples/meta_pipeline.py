"""The meta pipeline: python source in, a running Nu program out.

``MConstruct`` constructs a Nu term from source; ``MEval`` drives the term it
yields. ``PyBrace`` says where the constructing happens - here, or in another
interpreter entirely.

``MSource`` is the surface over that pair (``nu.mrun(src.construct())``),
and ``MSourceRef`` is the same surface on a storage slot, so a program stored
in a fabric runs with ``nu.mrun(Shape.job.construct())``. In between, a term
can be transformed (``.transform()``), compiled once (``.compile()``), judged
by laws (``.validate()``) and driven (``.eval()``).
"""

import sys

import nu


# The stored program. It is a module, not an expression, and the reason
# shows: it declares a Shape at module level, which no expression can do.
# The entry point takes `who` from the scope the caller offers.
SOURCE = """
import nu


class Guest(nu.Shape):
    name = nu.StrRef.slot()
    greeting = nu.StrRef.slot()


def out(who):
    return (
        Guest.name.set(who)
        >> Guest.greeting.set(nu.Add("hello ", Guest.name))
        >> nu.print(Guest.greeting)
    )
"""


def demo_bare() -> None:
    print("=" * 60)
    print("1. MConstruct alone: source in, a Nu term out")
    print("=" * 60)

    term, _ = nu.run(nu.MConstruct(SOURCE, scope={"who": "world"}))
    print(f"  constructed: {type(term).__name__}")

    # No brace bound anywhere, so it was built right here.
    print(f"  is a Nu: {isinstance(term, nu.Nu)}")


def demo_in_process_brace() -> None:
    print("=" * 60)
    print("2. MEval(MConstruct(...)) under an in-process brace")
    print("=" * 60)

    tree = nu.Provide(
        nu.meta.PyBrace,
        kwargs={},
        body=nu.MEval(nu.MConstruct(SOURCE, scope={"who": "in-process"})),
    )
    nu.run(tree, nu.Context().bind(dict, {}))


def demo_venv_brace() -> None:
    print("=" * 60)
    print("3. The same program, built in another interpreter")
    print("=" * 60)

    # sys.executable is not a foreign venv, but it is a genuinely separate
    # process: the tree is constructed there and comes home over the wire.
    tree = nu.Provide(
        nu.meta.PyBrace,
        kwargs={"python": sys.executable},
        body=nu.MEval(nu.MConstruct(SOURCE, scope={"who": "venv"})),
    )
    nu.run(tree, nu.Context().bind(dict, {}))


def demo_program_form() -> None:
    print("=" * 60)
    print("5. MSource: the same pipeline as a Form")
    print("=" * 60)

    # The verbs are composers, not atoms: what comes back is the tree you
    # would have written by hand.
    tree = nu.mrun(nu.MSource(SOURCE).construct(scope={"who": "form"}))
    print(f"  {repr(tree)[:56]}...")
    nu.run(tree, nu.Context().bind(dict, {}))


def demo_program_ref() -> None:
    print("=" * 60)
    print("6. MSourceRef: a program stored in a fabric")
    print("=" * 60)

    class Jobs(nu.Shape):
        greeter = nu.MSourceRef.slot()

    # The source is a stored value like any other string, and the slot
    # carries the verbs, so the store and the run are the same two moves.
    # Two bindings on one dict: the Jobs-scoped one the slot writes through,
    # and an unscoped one the constructed program's own Shape lands in.
    data: dict = {}
    ctx = nu.Context().bind(dict, data).bind(dict, data, Jobs)
    nu.run(Jobs.greeter.set(SOURCE), ctx)
    nu.run(nu.mrun(Jobs.greeter.construct(scope={"who": "storage"})), ctx)

    # A broken program stored the same way, handled in the tree instead of
    # by a python try block. The catch lambda reads the line it died on.
    nu.run(Jobs.greeter.set("import nu\n\ndef out(who):\n    return 1 / 0\n"), ctx)

    def line(error: nu.Nu) -> nu.Nu:
        return nu.GetAttr(nu.GetAttr(nu.GetAttr(error, "exception"), "diagnostic"), "lineno")

    caught = nu.run(nu.mrun(Jobs.greeter.construct(scope={"who": "nobody"}), on_error=line), ctx)[0]
    print(f"  construction failed on line {caught}")


def demo_chain() -> None:
    print("=" * 60)
    print("7. The whole chain: construct, transform, compile once, validate, run")
    print("=" * 60)

    def shout(term: nu.Nu) -> nu.Nu:
        return term >> nu.print("  (transformed in the tree)")

    no_commands = nu.lang.Law(
        "no_commands",
        scope=nu.lang.laws.predicates.of_sort(nu.lang.Sort.COMMAND),
        holds=lambda program, path: False,
        message="this host allows no commands",
    )
    # The snippet writes, so this host's law refuses it, and on_error reports
    # why instead of crashing. Drop .validate(no_commands) and it runs.
    tree = (
        nu.MSource(SOURCE)
        .construct(scope={"who": "chain"})
        .transform(shout)
        .compile()
        .validate(no_commands)
        .eval(on_error=lambda error: nu.print(nu.str(error)))
    )
    nu.run(tree, nu.Context().bind(dict, {}))


def demo_failure() -> None:
    print("=" * 60)
    print("4. A snippet that does not construct")
    print("=" * 60)

    broken = "import nu\n\ndef out():\n    return 1 / 0\n"
    try:
        nu.run(nu.MEval(nu.MConstruct(broken, filename="<broken>")))
    except nu.meta.ConstructionError as exc:
        print(f"  {exc.diagnostic}")


if __name__ == "__main__":
    demo_bare()
    demo_in_process_brace()
    demo_venv_brace()
    demo_failure()
    demo_program_form()
    demo_program_ref()
    demo_chain()
