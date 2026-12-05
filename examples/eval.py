"""Dynamic Nu tree evaluation: pick a Nu term, evaluate it in the same runtime.

``nu.MNu.of(term)`` holds a tree as data; ``.run()`` is an ``MEval`` over it.
"""

import nu


class State(nu.Shape):
    program = nu.StrRef.slot()
    result = nu.IntRef.slot()


REGISTRY: dict[str, nu.Nu] = {
    "double": State.result.set(State.result * 2),
    "square": State.result.set(State.result * State.result),
}

program = (
    State.result.set(7)
    >> State.program.set("double")
    >> nu.MNu.of(REGISTRY["double"]).run()
    >> nu.print(nu.str(State.result))
    >> State.program.set("square")
    >> nu.MNu.of(REGISTRY["square"]).run()
    >> nu.print(nu.str(State.result))
)


if __name__ == "__main__":
    ctx = nu.Context().bind(dict, {}, State)
    nu.run(program, ctx)
