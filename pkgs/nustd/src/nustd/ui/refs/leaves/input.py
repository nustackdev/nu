"""Input Refs -- tab-owned; server reads via `read` + `notify` path.

Also home to the two Refs with both faces, `MarkdownRef` and `CodeRef`:
read-only by default (``readonly=True``), editable with ``readonly=False``,
readable either way.

The browser owns the live value. Host reads via `Ref` (round-trip
through session), subscribes via `.on_input()` / `.on_change()` /
`.on_submit()` / `.on_click()`.

The contract every input shares (``InputLeaf``):

- the seed is ``value=`` at the slot, whatever the value's kind (text, a
  bool, a pick, a list), and ``set(value)`` writes it; ``reset()`` puts the
  seed back;
- every notify names its event: ``on_change()`` hears ``{event: "change",
  value}``, sent when a value is committed and only when it moved (blur,
  Enter, a pick, a toggle, a release), with the value it moved to;
  an input whose value moves while the person works it (a text field, a
  slider, a color, a board; ``Moves``) also sends ``{event: "input", value}``
  per keystroke or drag tick, heard by ``on_input()``, before the change
  that commits it. Discrete ones (a checkbox, a select, a date) only change;
  ``on_submit()`` hears ``{event: "submit",
  value}``, sent when the person asks to send (Enter in a single-line field,
  shift+Enter in a multi-line one, or Enter with ``submit_on="enter"``;
  cmd/ctrl+Enter is never a send, it is the app's) with the value sent, so the reaction
  needs no read back and ``clear_on_submit`` loses nothing. Enter that
  changed the value sends the change first, then the submit;
- the common props: ``label``, ``disabled``, ``readonly``, ``required``,
  ``autofocus`` and ``size``, with ``set_label``, ``set_disabled``,
  ``set_readonly`` and ``set_required``. Inside a ``Field`` the Field labels
  the control, and its help, error and required land on the control itself.
  A disabled ``Fieldset`` or ``Form`` disables every input in it;
- ``focus()`` moves the keyboard focus to the input;
- an input whose empty is "nothing picked" (``NumberInputRef``,
  ``SelectRef``, ``RadioGroupRef``, ``DatePickerRef``, ``TimePickerRef``,
  ``DateTimePickerRef``) holds no value when empty: a read gives NULL and a
  form's values carry None. Its slot's ``value=`` defaults to None, and
  ``set("")`` clears it.
"""

from __future__ import annotations

import math
from typing import TYPE_CHECKING, Any, Literal, get_args

from typing_extensions import Self

import nu
from nu.lang.null import NULL
from nu.lang.sentinels import UNSET
from nustd.ui.core import (
    CHANGE,
    CLICK,
    SUBMIT,
    Changed,
    Changes,
    Emits,
    Focus,
    Moves,
    Reset,
    Submits,
    Write,
)

from ..vocab import ControlSize, Target
from ..vocab import set_href as _set_href
from .base import LeafRef


if TYPE_CHECKING:
    from nu.lang import Nu
    from nu.lang.args import BoolArg, FloatArg, ListArg, NoneArg, StrArg
    from nu.lang.sentinels import Unset


Variant = Literal["primary", "secondary", "outline", "ghost", "soft", "danger", "link"]


def _common(
    *,
    label: str,
    disabled: bool,
    readonly: bool,
    required: bool,
    autofocus: bool,
    size: ControlSize,
) -> dict[str, object]:
    """The props every input declares, in one place."""
    return {
        "label": label,
        "disabled": bool(disabled),
        "readonly": bool(readonly),
        "required": bool(required),
        "autofocus": bool(autofocus),
        "size": size,
    }


class InputLeaf(Changes, LeafRef):
    """What every input Ref is: a live value in the browser, read, written, heard.

    Abstract. ``Changes`` makes it readable (reading the Ref is a round trip
    for the live value) and heard committed (``on_change``). ``set`` writes
    it, ``reset`` puts the slot's ``value=`` back. The common props have
    their setters here.
    """

    def set(self, value: Any) -> Nu:
        return Write(self, value)

    def reset(self) -> Nu:
        """Put the value the slot declared back. Sends no change."""
        return Reset(self)

    def focus(self) -> Nu:
        """Move the keyboard focus to this input."""
        return Focus(self)

    def set_label(self, text: StrArg) -> Nu:
        from nu.forms import Dict

        return Write(self, Dict.of(label=text))

    def set_disabled(self, flag: BoolArg) -> Nu:
        from nu.forms import Dict

        return Write(self, Dict.of(disabled=flag))

    def set_readonly(self, flag: BoolArg) -> Nu:
        from nu.forms import Dict

        return Write(self, Dict.of(readonly=flag))

    def set_required(self, flag: BoolArg) -> Nu:
        from nu.forms import Dict

        return Write(self, Dict.of(required=flag))


#: Which key sends a multi-line input. ``"shift+enter"``: shift+Enter sends,
#: Enter is the newline. ``"enter"``: the chat composer, Enter sends and
#: shift+Enter is the newline. Cmd/ctrl+Enter never sends: it is the app's.
SubmitOn = Literal["shift+enter", "enter"]

_SUBMIT_ON: tuple[str, ...] = get_args(SubmitOn)


def _submit_on(owner: str, value: object) -> str:
    """``value`` when it names a send key, else fail loud with the choices."""
    if value not in _SUBMIT_ON:
        msg = f"{owner} submit_on is one of {', '.join(_SUBMIT_ON)}, not {value!r}"
        raise ValueError(msg)
    return value  # type: ignore[return-value]


class _Nullable:
    """Mixin: the input holds no value when empty, so a read gives NULL."""

    def _lift(self, raw: object) -> object:
        return NULL if raw is None else raw


class _Placeholder:
    """Mixin: the input shows a placeholder while empty."""

    def set_placeholder(self, text: StrArg) -> Nu:
        from nu.forms import Dict

        return Write(self, Dict.of(placeholder=text))  # type: ignore[arg-type]


class ButtonRef(Emits, LeafRef):
    """Click trigger; subscribe via `.on_click()`.

    `size` runs 20, 24, 32 and 44 px tall, the icon-only square too. `link`
    is the text-link look on a button. With `href` the button is a real
    anchor wearing the button look, so cmd-click opens a tab and a host that
    routes its own links routes this one; a click still reaches `.on_click()`.
    For a link that should read as one, `LinkRef` takes button looks too.

    `icon` names a lucide icon in kebab case, drawn before the label. With an
    empty label the button draws as a square icon button, named for screen
    readers by `tooltip` (or the icon name when there is none). `tooltip` is
    the hover hint, shown whenever it is set.

    Inside a Form a button submits only with `submit=True`; every other
    button is a plain one, so a Cancel never submits. The Form's submit
    payload names the submit button that fired by its slot name. `loading`
    draws a spinner in place of the icon and takes no clicks; a Form that is
    busy spins its submit buttons on its own.

    Any lucide name draws (https://lucide.dev/icons), the same names every
    Ref with an `icon` takes. An unknown name draws the label alone.
    """

    _wire_type = "Button"

    @classmethod
    def slot(
        cls,
        *,
        label: str = "",
        variant: Variant = "primary",
        disabled: bool = False,
        icon: str = "",
        tooltip: str = "",
        size: ControlSize = "md",
        href: str = "",
        target: Target = "_self",
        submit: bool = False,
        loading: bool = False,
        autofocus: bool = False,
    ) -> Self:
        return super().slot(
            label=label,
            variant=variant,
            disabled=disabled,
            icon=icon,
            tooltip=tooltip,
            size=size,
            href=href,
            target=target,
            submit=bool(submit),
            loading=bool(loading),
            autofocus=bool(autofocus),
        )

    def on_click(self) -> Changed:
        return Changed(self, CLICK)

    def set_label(self, text: StrArg) -> Nu:
        from nu.forms import Dict

        return Write(self, Dict.of(label=text))

    def set_variant(self, name: Variant | StrArg) -> Nu:
        from nu.forms import Dict

        return Write(self, Dict.of(variant=name))

    def set_disabled(self, flag: BoolArg) -> Nu:
        from nu.forms import Dict

        return Write(self, Dict.of(disabled=flag))

    def set_loading(self, flag: BoolArg) -> Nu:
        from nu.forms import Dict

        return Write(self, Dict.of(loading=flag))

    def set_icon(self, name: StrArg) -> Nu:
        from nu.forms import Dict

        return Write(self, Dict.of(icon=name))

    def set_tooltip(self, text: StrArg) -> Nu:
        from nu.forms import Dict

        return Write(self, Dict.of(tooltip=text))

    def set_size(self, name: ControlSize | StrArg) -> Nu:
        from nu.forms import Dict

        return Write(self, Dict.of(size=name))

    def set_href(self, url: StrArg, target: Target | StrArg = UNSET) -> Nu:
        """Point the button somewhere; an empty url makes it a plain trigger again."""
        return _set_href(self, url, target)

    def set(
        self,
        label: StrArg,
        variant: Variant | StrArg = UNSET,
        disabled: BoolArg = UNSET,
        icon: StrArg = UNSET,
        tooltip: StrArg = UNSET,
    ) -> Nu:
        from nu.forms import Dict

        payload: dict[str, object] = {"label": label}
        if variant is not UNSET:
            payload["variant"] = variant
        if disabled is not UNSET:
            payload["disabled"] = disabled
        if icon is not UNSET:
            payload["icon"] = icon
        if tooltip is not UNSET:
            payload["tooltip"] = tooltip
        return Write(self, Dict.of(**payload))


class CheckboxRef(InputLeaf):
    """Boolean toggle whose checked state lives in the browser."""

    _wire_type = "Checkbox"

    @classmethod
    def slot(
        cls,
        *,
        label: str = "",
        value: bool = False,
        disabled: bool = False,
        readonly: bool = False,
        required: bool = False,
        autofocus: bool = False,
        size: ControlSize = "md",
    ) -> Self:
        return super().slot(
            value=bool(value),
            **_common(
                label=label,
                disabled=disabled,
                readonly=readonly,
                required=required,
                autofocus=autofocus,
                size=size,
            ),
        )

    def set(self, value: BoolArg) -> Nu:
        return Write(self, value)


class DatePickerRef(_Nullable, Submits, _Placeholder, InputLeaf):
    """Date input whose ISO yyyy-mm-dd value lives in the browser (NULL for none).

    A pick is a change. Enter on the closed picker submits; Space and the
    down arrow open the calendar.
    """

    _wire_type = "DatePicker"

    @classmethod
    def slot(
        cls,
        *,
        label: str = "",
        placeholder: str = "",
        min: str = "",
        max: str = "",
        value: str | None = None,
        disabled: bool = False,
        readonly: bool = False,
        required: bool = False,
        autofocus: bool = False,
        size: ControlSize = "md",
    ) -> Self:
        return super().slot(
            placeholder=placeholder,
            min=min,
            max=max,
            value=value or None,
            **_common(
                label=label,
                disabled=disabled,
                readonly=readonly,
                required=required,
                autofocus=autofocus,
                size=size,
            ),
        )

    def set(self, value: StrArg) -> Nu:
        return Write(self, value)


InputType = Literal["text", "search", "email", "url", "tel", "password", "number"]

_INPUT_TYPES: tuple[str, ...] = get_args(InputType)


class InputRef(Moves, Submits, _Placeholder, InputLeaf):
    """Text input whose value lives in the browser.

    A read sees what is under the caret, and `on_input()` hears each
    keystroke. Blur commits (a change, when the text moved), Enter commits and submits, and focus stays in the field.
    `clear_on_submit` puts the seed back after each submit, for a field you
    type into, send, and type into again; the submit's payload carries the
    text sent (``sub["value"]``).

    Default face is display (Inter); code-shaped fields opt into
    JetBrains Mono via `mono=True`, which flips `font-mono` at render time.

    `type` picks the field, the value is text for every one:

    - `text`, `email`, `url`, `tel`: the native field; the browser picks the
      on-screen keyboard and checks the format on a Form submit.
    - `search`: a magnifier before the text and a clear button after it;
      the button and Escape clear the field and commit at once (a change).
    - `password`: the text is hidden, with a show / hide toggle.
    - `number`: a numeric keyboard over text that may stay empty, for an
      optional number such as a filter's "any". For a number the program
      reads as a number, with steps, min and max, use `NumberInputRef`.

    Inside a `Form`, `required`, `max_length`, `pattern` (a regular
    expression the whole text must match) and the `email` format are checked
    before the form submits; a failing field shows why and takes focus.

    For a field with a button that acts on it (Search, Send, Add), put both
    in an `InputGroup`.
    """

    _wire_type = "Input"

    @classmethod
    def slot(
        cls,
        *,
        label: str = "",
        placeholder: str = "",
        value: str = "",
        type: InputType = "text",
        max_length: int | None = None,
        pattern: str = "",
        mono: bool = False,
        clear_on_submit: bool = False,
        disabled: bool = False,
        readonly: bool = False,
        required: bool = False,
        autofocus: bool = False,
        size: ControlSize = "md",
    ) -> Self:
        if type not in _INPUT_TYPES:
            msg = f"InputRef type is one of {', '.join(_INPUT_TYPES)}, not {type!r}"
            raise ValueError(msg)
        return super().slot(
            placeholder=placeholder,
            value=value,
            type=type,
            max_length=max_length,
            pattern=pattern,
            mono=mono,
            clear_on_submit=bool(clear_on_submit),
            **_common(
                label=label,
                disabled=disabled,
                readonly=readonly,
                required=required,
                autofocus=autofocus,
                size=size,
            ),
        )

    def set(self, value: StrArg) -> Nu:
        return Write(self, value)


class CodeRef(Moves, Submits, InputLeaf):
    """Source code, read-only by default. Value is the text, both ways.

    Read-only it renders a highlighted block with a copy button. With
    `readonly=False` the same view becomes an editor: the server seeds the text
    with `set`, reads it back through `Ref` like any input Ref, and subscribes
    with `on_change()`. The browser commits on a quiet moment in the typing,
    on blur and on the send key, not on every keystroke, and a commit never
    submits. A read sees the text as it stands, edits not
    committed yet included. `on_input()` hears each keystroke with that text
    as ``value``. The send key also submits
    (`on_submit()`, the text sent as ``sub["value"]``) and submits the `Form`
    around it, this editor's text in its values. It is shift+Enter with Enter
    the newline, or the other way round with `submit_on="enter"`, as on every
    multi-line input. `clear_on_submit` puts the seed back after each submit. One engine for
    both modes, so flipping `readonly` never changes how the code looks. A
    disabled `Fieldset` or `Form` around it makes it read-only.

    Last actor wins, same as `MarkdownRef`. A `set` from the server replaces
    the buffer outright, a notify from the browser replaces the server's
    copy, and there is no merge.

    Diff mode: give it an `original` and the view shows `value` as a unified
    diff against that old text, removed lines above the lines that replaced
    them, added and removed lines washed, long unchanged runs folded behind a
    bar that opens them. Highlighting stays on. A diff is read-only whatever
    `readonly` says, and a `Form` does not gather it. `""` is a diff against
    nothing (every line added); `None`, the default, is no diff. A new text on
    either side redraws the diff in place: `set(new, original=old)` moves
    both at once, `set_original(old)` just the old side, and
    `set_original(None)` turns the diff off.

    Args:
        original: the old text `value` is compared against. `None` is no
            diff.
        language: a language name or alias (`python`, `sql`, `markdown`,
            `shell`, `yaml`, `ts`, `json`, ...). Anything unknown renders
            unhighlighted rather than failing.
        line_numbers: `None` follows the mode, numbered while editable and
            bare while read-only.
        wrap: soft-wrap long lines instead of scrolling sideways.
        show_copy: the copy button, shown only while read-only.
        min_height, max_height: pixels. The view grows with its content
            between the bounds, then scrolls. `None` is no bound.
        submit_on: the send key, `"shift+enter"` or `"enter"`.
    """

    _wire_type = "Code"

    @classmethod
    def slot(
        cls,
        *,
        value: str = "",
        original: str | None = None,
        language: str = "",
        readonly: bool = True,
        line_numbers: bool | None = None,
        wrap: bool = False,
        show_copy: bool = True,
        min_height: int | None = None,
        max_height: int | None = None,
        submit_on: SubmitOn = "shift+enter",
        clear_on_submit: bool = False,
    ) -> Self:
        return super().slot(
            value=value,
            original=original,
            language=language,
            readonly=bool(readonly),
            line_numbers=line_numbers,
            wrap=wrap,
            show_copy=show_copy,
            min_height=min_height,
            max_height=max_height,
            submit_on=_submit_on("CodeRef", submit_on),
            clear_on_submit=bool(clear_on_submit),
        )

    def set(self, value: StrArg, original: StrArg | NoneArg | Unset = UNSET) -> Nu:
        # Scalar shortcut: just the text when the old side stays put. Both
        # sides in one write, so a diff never draws against a stale original.
        from nu.forms import Dict

        if original is UNSET:
            return Write(self, value)
        return Write(self, Dict.of(value=value, original=original))

    def set_original(self, text: StrArg | None) -> Nu:
        from nu.forms import Dict

        return Write(self, Dict.of(original=text))

    def set_language(self, name: StrArg) -> Nu:
        from nu.forms import Dict

        return Write(self, Dict.of(language=name))


class NumberInputRef(_Nullable, Moves, Submits, _Placeholder, InputLeaf):
    """Numeric input whose value lives in the browser (NULL while empty).

    Typing is local; blur, Enter, a stepper click or an arrow key commits.
    Each move of the number is heard by `on_input()`. Enter also submits. A cleared field holds no number, never a zero.
    Inside a `Form`, `min`, `max` and `required` are checked before it
    submits.
    """

    _wire_type = "NumberInput"

    @classmethod
    def slot(
        cls,
        *,
        label: str = "",
        placeholder: str = "",
        min: float | None = None,
        max: float | None = None,
        step: float = 1.0,
        value: float | None = None,
        disabled: bool = False,
        readonly: bool = False,
        required: bool = False,
        autofocus: bool = False,
        size: ControlSize = "md",
    ) -> Self:
        return super().slot(
            placeholder=placeholder,
            min=min,
            max=max,
            step=step,
            value=value,
            **_common(
                label=label,
                disabled=disabled,
                readonly=readonly,
                required=required,
                autofocus=autofocus,
                size=size,
            ),
        )

    def set_min(self, value: FloatArg | None) -> Nu:
        from nu.forms import Dict

        return Write(self, Dict.of(min=value))

    def set_max(self, value: FloatArg | None) -> Nu:
        from nu.forms import Dict

        return Write(self, Dict.of(max=value))

    def set_step(self, value: FloatArg) -> Nu:
        from nu.forms import Dict

        return Write(self, Dict.of(step=value))

    def set(
        self,
        value: FloatArg,
        min: FloatArg = UNSET,
        max: FloatArg = UNSET,
        step: FloatArg = UNSET,
        label: StrArg = UNSET,
    ) -> Nu:
        # Scalar shortcut: just the number when no extra kwargs are passed.
        from nu.forms import Dict

        if min is UNSET and max is UNSET and step is UNSET and label is UNSET:
            return Write(self, value)
        payload: dict[str, object] = {"value": value}
        if min is not UNSET:
            payload["min"] = min
        if max is not UNSET:
            payload["max"] = max
        if step is not UNSET:
            payload["step"] = step
        if label is not UNSET:
            payload["label"] = label
        return Write(self, Dict.of(**payload))


class MarkdownRef(Moves, Submits, _Placeholder, InputLeaf):
    """A markdown document, read-only by default. Value is the markdown, both ways.

    The browser never shows the source. Read-only it renders the document;
    with `readonly=False` the same view becomes a live wysiwyg editor: the
    server writes the source with `set`, reads it back through `Ref` like any
    input Ref, and subscribes with `on_change()`. The browser notifies back
    on a quiet moment or on blur. `on_input()` hears each edit with the
    document's markdown as ``value``, and a read between saves sees that
    same text, edits not saved yet included. A read right after a save
    answers that save. One engine for both modes, so a document
    looks the same whether or not you can type in it.

    The send key saves at once and submits (`on_submit()`, the markdown sent
    as ``sub["value"]``), and submits the `Form` around it, this document's
    text in its values: an editable document is a composer as much as a page.
    It is shift+Enter with Enter breaking the line, or with
    `submit_on="enter"` the other way round, shift+Enter then doing what
    Enter would (a new list item, the cell below). It sends from a table too;
    inside a code fence both keys stay the fence's. `clear_on_submit` puts
    the seed back after each submit.

    The dialect: paragraphs, headings, bullet, numbered and checkbox lists,
    quotes, code fences, GFM pipe tables, rules, images, bold, italic, inline
    code and links. Code fences are syntax highlighted, with a language picker
    when editable. Table cells hold inline content only, a pipe inside one is
    backslash-escaped, and the editor writes every table in one form (outer
    pipes, one space of padding, `---` / `:---` / `:---:` / `---:` delimiters).

    Last actor wins. There is no merge, no OT, no CRDT: a `set` from the
    server replaces the document outright, and a notify from the browser
    replaces the server's copy. Two people typing into the same Ref at the
    same time will clobber each other, by design.
    """

    _wire_type = "Markdown"

    @classmethod
    def slot(
        cls,
        *,
        value: str = "",
        placeholder: str = "",
        readonly: bool = True,
        submit_on: SubmitOn = "shift+enter",
        clear_on_submit: bool = False,
    ) -> Self:
        return super().slot(
            value=value,
            placeholder=placeholder,
            readonly=bool(readonly),
            submit_on=_submit_on("MarkdownRef", submit_on),
            clear_on_submit=bool(clear_on_submit),
        )

    def set(self, value: StrArg) -> Nu:
        return Write(self, value)


def _normalize_options(opts: object) -> list[dict[str, str]]:
    """Accept ["a", "b"] or [{"value": "a", "label": "A"}] and return the dict form."""
    if not isinstance(opts, (list, tuple)):
        return []
    out: list[dict[str, str]] = []
    for item in opts:
        if isinstance(item, str):
            out.append({"value": item, "label": item})
        elif isinstance(item, dict):
            value = str(item.get("value", "")) if item.get("value") is not None else ""
            label = str(item.get("label", value)) if item.get("label") is not None else value
            out.append({"value": value, "label": label})
    return out


NormalizeOptions = nu.host(_normalize_options, name="NormalizeOptions")


def _options_write(ref: InputLeaf, opts: object) -> Nu:
    """The ``set_options`` write, the options normalized when it runs."""
    from nu.forms import Dict

    return Write(ref, Dict.of(options=NormalizeOptions(opts)))


Orientation = Literal["vertical", "horizontal"]


class RadioGroupRef(_Nullable, InputLeaf):
    """Single-choice radio group whose value lives in the browser (NULL for none).

    `label` names the group (or the Field around it does).
    """

    _wire_type = "RadioGroup"

    @classmethod
    def slot(
        cls,
        *,
        options: list[str] | list[dict[str, str]] | None = None,
        value: str | None = None,
        orientation: Orientation = "vertical",
        label: str = "",
        disabled: bool = False,
        readonly: bool = False,
        required: bool = False,
        autofocus: bool = False,
        size: ControlSize = "md",
    ) -> Self:
        return super().slot(
            options=_normalize_options(options or []),
            value=value or None,
            orientation=orientation,
            **_common(
                label=label,
                disabled=disabled,
                readonly=readonly,
                required=required,
                autofocus=autofocus,
                size=size,
            ),
        )

    def set(self, value: StrArg) -> Nu:
        return Write(self, value)

    def set_options(self, opts: ListArg[str] | ListArg[dict[str, str]]) -> Nu:
        return _options_write(self, opts)


class SelectRef(_Nullable, _Placeholder, InputLeaf):
    """Dropdown single-select whose value lives in the browser (NULL for none).

    `searchable=True` swaps the picker for one with a filter field, for long
    option lists. Options, value, reads and notifies stay the same.
    """

    _wire_type = "Select"

    @classmethod
    def slot(
        cls,
        *,
        options: list[str] | list[dict[str, str]] | None = None,
        value: str | None = None,
        placeholder: str = "",
        searchable: bool = False,
        label: str = "",
        disabled: bool = False,
        readonly: bool = False,
        required: bool = False,
        autofocus: bool = False,
        size: ControlSize = "md",
    ) -> Self:
        return super().slot(
            options=_normalize_options(options or []),
            value=value or None,
            placeholder=placeholder,
            searchable=searchable,
            **_common(
                label=label,
                disabled=disabled,
                readonly=readonly,
                required=required,
                autofocus=autofocus,
                size=size,
            ),
        )

    def set(self, value: StrArg) -> Nu:
        return Write(self, value)

    def set_options(self, opts: ListArg[str] | ListArg[dict[str, str]]) -> Nu:
        return _options_write(self, opts)

    def set_searchable(self, flag: BoolArg) -> Nu:
        from nu.forms import Dict

        return Write(self, Dict.of(searchable=flag))


SketchTool = Literal["pen", "rect", "ellipse", "line", "arrow"]
SketchControl = Literal["tools", "stroke", "fill", "size", "undo", "redo", "clear"]

#: Every tool a board can offer, in toolbar order.
SKETCH_TOOLS: tuple[str, ...] = ("pen", "rect", "ellipse", "line", "arrow")
#: Every toolbar item, in toolbar order.
SKETCH_CONTROLS: tuple[str, ...] = ("tools", "stroke", "fill", "size", "undo", "redo", "clear")
_DEFAULT_KEYS = ("tool", "stroke", "fill", "size")


def _num(v: object) -> float | None:
    if isinstance(v, bool):
        return None
    try:
        n = float(v)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None
    return n if math.isfinite(n) else None


def _clamp(n: float) -> float:
    return min(max(n, 0.0), 1.0)


def _points(raw: object, *, pressure: bool) -> list[list[float]]:
    if not isinstance(raw, list | tuple):
        return []
    out: list[list[float]] = []
    for p in raw:
        if not isinstance(p, list | tuple) or len(p) < 2:
            continue
        x, y = _num(p[0]), _num(p[1])
        if x is None or y is None:
            continue
        pt = [_clamp(x), _clamp(y)]
        if pressure and len(p) > 2 and (pr := _num(p[2])) is not None:
            pt.append(_clamp(pr))
        out.append(pt)
    return out


def _style(el: dict, out: dict[str, Any], *, fill: bool) -> dict[str, Any]:
    """Carry the optional style fields over when they are well-formed."""
    keys = ("stroke", "fill") if fill else ("stroke",)
    for key in keys:
        v = el.get(key)
        if isinstance(v, str) and v.strip():
            out[key] = v.strip()
    w = _num(el.get("width"))
    if w is not None and w > 0:
        out["width"] = min(w, 1.0)
    return out


def _normalize_element(raw: object) -> dict[str, Any] | None:
    # A bare list of points is a pen stroke: the first sketch pad's value.
    if isinstance(raw, list | tuple):
        raw = {"type": "path", "points": raw}
    if not isinstance(raw, dict):
        return None
    kind = raw.get("type")
    if kind == "path":
        pts = _points(raw.get("points"), pressure=True)
        return _style(raw, {"type": "path", "points": pts}, fill=False) if pts else None
    if kind in ("rect", "ellipse"):
        x, y, w, h = (_num(raw.get(k)) for k in ("x", "y", "w", "h"))
        if x is None or y is None or w is None or h is None:
            return None
        if w < 0:
            x, w = x + w, -w
        if h < 0:
            y, h = y + h, -h
        x, y = _clamp(x), _clamp(y)
        w, h = min(w, 1.0 - x), min(h, 1.0 - y)
        if w <= 0 and h <= 0:
            return None
        return _style(raw, {"type": kind, "x": x, "y": y, "w": w, "h": h}, fill=True)
    if kind in ("line", "arrow"):
        pts = _points(raw.get("points"), pressure=False)
        if len(pts) < 2:
            return None
        return _style(raw, {"type": kind, "points": [pts[0], pts[-1]]}, fill=False)
    return None


def _normalize_elements(raw: object) -> list[dict[str, Any]]:
    """Elements as plain dicts of the documented shape; anything off-shape dropped.

    Coordinates clamp to 0..1, a rect or ellipse with a negative side flips to
    a positive one, a line keeps its two ends, and a bare list of points is a
    pen stroke. Style fields (``stroke``, ``fill``, ``width``) are kept when
    well-formed and left out otherwise: the board fills them from its
    defaults, so what the browser hands back always carries them.
    """
    if not isinstance(raw, list | tuple):
        return []
    return [el for item in raw if (el := _normalize_element(item)) is not None]


NormalizeElements = nu.host(_normalize_elements, name="NormalizeElements")


def _subset(name: str, given: object, allowed: tuple[str, ...]) -> list[str]:
    if given is None:
        return list(allowed)
    if isinstance(given, str) or not isinstance(given, list | tuple):
        raise TypeError(f"SketchBoardRef {name} takes a list of names from {allowed}")
    unknown = [g for g in given if g not in allowed]
    if unknown:
        raise ValueError(f"SketchBoardRef {name}: unknown {unknown}; pick from {allowed}")
    # Toolbar order, whatever order they were named in.
    return [a for a in allowed if a in given]


class SketchBoardRef(Moves, InputLeaf):
    """A board a person draws on with a pointer; the elements live in the browser.

    Pen ink (pressure-aware from a pen), rects, ellipses, lines and arrows,
    with a small floating toolbar for the tool, colors, size, undo, redo and
    clear. A program draws on it too: write elements and they appear.

    The value is a list of elements, every coordinate normalized to 0..1 of
    the board with the origin top-left, ``width`` a fraction of the board's
    shorter side::

        {"type": "path", "points": [[x, y], [x, y, pressure], ...], "stroke": "ink", "width": 0.012}
        {"type": "rect" | "ellipse", "x": .., "y": .., "w": .., "h": .., "stroke": .., "fill": .., "width": ..}
        {"type": "line" | "arrow", "points": [[x1, y1], [x2, y2]], "stroke": .., "width": ..}

    A color is a palette name that follows the theme (``ink``, ``gray``,
    ``red``, ``amber``, ``green``, ``blue``, ``violet``, each also as
    ``<name>-soft`` for fills) or any CSS color (``"#e11d48"``). ``"none"`` is
    no fill. A written element may leave out ``stroke``, ``fill`` and
    ``width``; the board fills them from ``defaults``, so a read always has
    them.

    The browser sends a change once per element, when the pointer lifts, and
    once per undo, redo and clear, so ``on_change()`` fires on those and never
    per move. ``on_input()`` hears each point while a stroke is drawn, its
    ``value`` the elements with the one in flight last. ``set(elements)`` draws from the server, ``set([])`` or ``clear()``
    wipes, and reading the Ref gives the elements. Last actor wins: a ``set``
    replaces the board outright and starts its undo history over.

    Args:
        width: board width in px. It never grows past its container.
        height: board height in px; ``None`` is square. The aspect holds as it
            shrinks.
        tools: which tools exist, from ``pen``, ``rect``, ``ellipse``,
            ``line``, ``arrow``. ``None`` is all of them.
        controls: which toolbar items show, from ``tools``, ``stroke``,
            ``fill``, ``size``, ``undo``, ``redo``, ``clear``. ``None`` is all
            of them, ``[]`` is no toolbar.
        defaults: where the board starts: ``tool``, ``stroke``, ``fill`` and
            ``size`` (a width fraction). Unset keys keep the board's own
            (``pen``, ``ink``, ``none``, ``0.012``).
        readonly: draws the value and takes no input, no toolbar.
        label: drawn above the board, and its accessible name.
        value: elements to start with.
    """

    _wire_type = "SketchBoard"

    @classmethod
    def slot(
        cls,
        *,
        width: int = 280,
        height: int | None = None,
        tools: list[SketchTool] | None = None,
        controls: list[SketchControl] | None = None,
        defaults: dict[str, object] | None = None,
        readonly: bool = False,
        label: str = "",
        value: list[dict[str, Any]] | None = None,
    ) -> Self:
        enabled = _subset("tools", tools, SKETCH_TOOLS)
        if not enabled:
            raise ValueError("SketchBoardRef tools: name at least one tool")
        shown = _subset("controls", controls, SKETCH_CONTROLS)
        start = dict(defaults or {})
        unknown = [k for k in start if k not in _DEFAULT_KEYS]
        if unknown:
            raise ValueError(
                f"SketchBoardRef defaults: unknown {unknown}; pick from {_DEFAULT_KEYS}"
            )
        if "tool" in start and start["tool"] not in enabled:
            raise ValueError(
                f"SketchBoardRef defaults: tool {start['tool']!r} is not in tools {enabled}"
            )
        if "size" in start:
            size = _num(start["size"])
            if size is None or size <= 0:
                raise ValueError(
                    "SketchBoardRef defaults: size is a positive fraction of the board"
                )
            start["size"] = size
        return super().slot(
            width=int(width),
            height=None if height is None else int(height),
            tools=enabled,
            controls=shown,
            defaults=start,
            readonly=bool(readonly),
            label=label,
            value=_normalize_elements(value or []),
        )

    def _lift(self, raw: object) -> list[dict[str, Any]]:
        return _normalize_elements(raw)

    def set(self, elements: ListArg[dict[str, Any]]) -> Nu:
        """Draw ``elements``, normalized when it runs (see the class)."""
        return Write(self, NormalizeElements(elements))

    def clear(self) -> Nu:
        return Write(self, [])


class SliderRef(Moves, InputLeaf):
    """Numeric slider whose value lives in the browser.

    Dragging is local, each tick heard by `on_input()`; the release (or an
    arrow key) commits, heard by `on_change()`.
    """

    _wire_type = "Slider"

    @classmethod
    def slot(
        cls,
        *,
        min: float = 0.0,
        max: float = 100.0,
        step: float = 1.0,
        value: float = 0.0,
        label: str = "",
        show_value: bool = True,
        disabled: bool = False,
        readonly: bool = False,
        required: bool = False,
        autofocus: bool = False,
        size: ControlSize = "md",
    ) -> Self:
        return super().slot(
            min=min,
            max=max,
            step=step,
            value=value,
            show_value=show_value,
            **_common(
                label=label,
                disabled=disabled,
                readonly=readonly,
                required=required,
                autofocus=autofocus,
                size=size,
            ),
        )

    def set_min(self, value: FloatArg) -> Nu:
        from nu.forms import Dict

        return Write(self, Dict.of(min=value))

    def set_max(self, value: FloatArg) -> Nu:
        from nu.forms import Dict

        return Write(self, Dict.of(max=value))

    def set_step(self, value: FloatArg) -> Nu:
        from nu.forms import Dict

        return Write(self, Dict.of(step=value))

    def set_show_value(self, flag: BoolArg) -> Nu:
        from nu.forms import Dict

        return Write(self, Dict.of(show_value=flag))

    def set(
        self,
        value: FloatArg,
        min: FloatArg = UNSET,
        max: FloatArg = UNSET,
        step: FloatArg = UNSET,
        label: StrArg = UNSET,
        show_value: BoolArg = UNSET,
    ) -> Nu:
        # Scalar shortcut: just the number when no extra kwargs are passed.
        from nu.forms import Dict

        if all(x is UNSET for x in (min, max, step, label, show_value)):
            return Write(self, value)
        payload: dict[str, object] = {"value": value}
        if min is not UNSET:
            payload["min"] = min
        if max is not UNSET:
            payload["max"] = max
        if step is not UNSET:
            payload["step"] = step
        if label is not UNSET:
            payload["label"] = label
        if show_value is not UNSET:
            payload["show_value"] = show_value
        return Write(self, Dict.of(**payload))


class SwitchRef(InputLeaf):
    """On/off switch whose state lives in the browser."""

    _wire_type = "Switch"

    @classmethod
    def slot(
        cls,
        *,
        label: str = "",
        value: bool = False,
        disabled: bool = False,
        readonly: bool = False,
        required: bool = False,
        autofocus: bool = False,
        size: ControlSize = "md",
    ) -> Self:
        return super().slot(
            value=bool(value),
            **_common(
                label=label,
                disabled=disabled,
                readonly=readonly,
                required=required,
                autofocus=autofocus,
                size=size,
            ),
        )

    def set(self, value: BoolArg) -> Nu:
        return Write(self, value)


class TagInputRef(Moves, Submits, _Placeholder, InputLeaf):
    """Multi-tag entry field whose committed list lives in the browser.

    Enter with text adds a tag (a change); Enter on an empty draft submits.
    `on_input()` hears the draft as it is typed: ``value`` is the tags, as
    a read gives them, and ``draft`` the text not yet a tag.
    """

    _wire_type = "TagInput"

    @classmethod
    def slot(
        cls,
        *,
        label: str = "",
        placeholder: str = "",
        value: list[str] | None = None,
        max_tags: int | None = None,
        allow_duplicates: bool = False,
        clear_on_submit: bool = False,
        disabled: bool = False,
        readonly: bool = False,
        required: bool = False,
        autofocus: bool = False,
        size: ControlSize = "md",
    ) -> Self:
        return super().slot(
            placeholder=placeholder,
            value=list(value or []),
            max_tags=max_tags,
            allow_duplicates=allow_duplicates,
            clear_on_submit=bool(clear_on_submit),
            **_common(
                label=label,
                disabled=disabled,
                readonly=readonly,
                required=required,
                autofocus=autofocus,
                size=size,
            ),
        )

    def set(self, value: ListArg[str]) -> Nu:
        return Write(self, value)


class TextAreaRef(Moves, Submits, _Placeholder, InputLeaf):
    """Multi-line text input whose value lives in the browser.

    Each keystroke is heard by `on_input()`. A quiet moment in the typing and
    a blur commit (`on_change()`), and neither submits. shift+Enter commits
    and submits, plain Enter is a newline. `submit_on="enter"` makes it a chat composer: Enter submits and
    shift+Enter is the newline, the same switch every multi-line input takes. Focus stays in the field after a submit, and
    `clear_on_submit` empties it for the next message.

    `auto_resize=True` maps to the primitive's `field-sizing: content` mode.
    Default face is display (Inter); `mono=True` flips `font-mono` at render
    for code-shaped fields.
    """

    _wire_type = "TextArea"

    @classmethod
    def slot(
        cls,
        *,
        value: str = "",
        placeholder: str = "",
        rows: int = 4,
        max_length: int | None = None,
        auto_resize: bool = False,
        mono: bool = False,
        submit_on: SubmitOn = "shift+enter",
        clear_on_submit: bool = False,
        label: str = "",
        disabled: bool = False,
        readonly: bool = False,
        required: bool = False,
        autofocus: bool = False,
        size: ControlSize = "md",
    ) -> Self:
        return super().slot(
            value=value,
            placeholder=placeholder,
            rows=rows,
            max_length=max_length,
            auto_resize=auto_resize,
            mono=mono,
            submit_on=_submit_on("TextAreaRef", submit_on),
            clear_on_submit=bool(clear_on_submit),
            **_common(
                label=label,
                disabled=disabled,
                readonly=readonly,
                required=required,
                autofocus=autofocus,
                size=size,
            ),
        )

    def set(self, value: StrArg) -> Nu:
        return Write(self, value)


class ToggleRef(InputLeaf):
    """Two-state toolbar button whose pressed state lives in the browser.

    Pressed or not is the value, read live like `SwitchRef`'s. `SwitchRef`
    stays the control for a setting; this is for a toolbar (bold, wrap, pin).
    `icon` takes the same lucide names as `ButtonRef.icon`, drawn before the
    label; with an empty label the icon name is the accessible name.
    """

    _wire_type = "Toggle"

    @classmethod
    def slot(
        cls,
        *,
        label: str = "",
        icon: str = "",
        value: bool = False,
        disabled: bool = False,
        readonly: bool = False,
        required: bool = False,
        autofocus: bool = False,
        size: ControlSize = "md",
    ) -> Self:
        return super().slot(
            icon=icon,
            value=bool(value),
            **_common(
                label=label,
                disabled=disabled,
                readonly=readonly,
                required=required,
                autofocus=autofocus,
                size=size,
            ),
        )

    def set(self, value: BoolArg) -> Nu:
        return Write(self, value)

    def set_icon(self, name: StrArg) -> Nu:
        from nu.forms import Dict

        return Write(self, Dict.of(icon=name))


__all__ = [
    "CHANGE",
    "CLICK",
    "SUBMIT",
    "ButtonRef",
    "CheckboxRef",
    "CodeRef",
    "DatePickerRef",
    "InputLeaf",
    "InputRef",
    "MarkdownRef",
    "NumberInputRef",
    "RadioGroupRef",
    "SelectRef",
    "SketchBoardRef",
    "SliderRef",
    "SwitchRef",
    "TagInputRef",
    "TextAreaRef",
    "ToggleRef",
]
