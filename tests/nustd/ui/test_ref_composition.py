"""Structural + wire tests for nudle Refs, no browser required.

nudle renders in a browser, but its Ref layer is browser-independent and IS
testable here:

- navigation (``section.field`` via ``__getattr__`` -> ``Slot.create_ref``) is
  pure structure;
- ``evolve`` survival (metadata riding a tree rewrite) is pure structure;
- wire-path resolution + frame emission run through ``nu.arun`` against a *fake*
  ``WsSession`` that just records the ``Frame`` it is handed, no websocket,
  no browser.

Only the browser-side rendering is out of reach, and the Ref layer never touches
it. This file is the harness that lets the nudle payload migration be verified.
"""

from __future__ import annotations

import asyncio

import pytest

import nu
import nustd
from nu import Context, Shape
from nustd.ui import Column, Session
from nustd.ui.core import SectionRef
from nustd.ui.core.chains import boot_chains
from nustd.ui.refs import Row, TextRef


class Panel(Row):
    label = TextRef.slot()
    title = TextRef.slot()


class HomePage(Column):
    panel = Panel.slot()


class HomeApp(Shape):
    home = HomePage.slot()


class _RecordingSession:
    """Fake WsSession: records frames instead of sending over a websocket."""

    def __init__(self) -> None:
        self.frames: list = []

    async def send(self, frame: object) -> None:
        self.frames.append(frame)


# --- navigation -------------------------------------------------------------


def test_section_navigation_returns_child_ref():
    ref = SectionRef("panel", section_cls=Panel, owner_shape=Panel)
    child = ref.label
    assert isinstance(child, TextRef)
    assert child._parent is ref


def test_section_navigation_unknown_slot_raises():
    ref = SectionRef("panel", section_cls=Panel, owner_shape=Panel)
    with pytest.raises(AttributeError):
        _ = ref.nope


# --- evolve survival (the migration's risk point) --------------------


def test_evolve_preserves_section_state():
    ref = SectionRef("panel", section_cls=Panel, owner_shape=Panel)
    variant = ref.evolve(children=nu.tree.children(ref))
    assert type(variant) is SectionRef
    assert variant._segment == ref._segment
    assert variant._section_cls is Panel
    assert variant._owner_shape is Panel


def test_evolve_preserves_leaf_segment():
    child = SectionRef("panel", section_cls=Panel, owner_shape=Panel).label
    variant = child.evolve(children=nu.tree.children(child))
    assert type(variant) is TextRef
    assert variant._segment == child._segment


# --- wire path resolution + frame emission (through a fake session) ---------


def test_set_emits_frame_with_wire_path():
    sess = _RecordingSession()
    ctx = Context().bind(Session, sess)
    asyncio.run(nu.arun(HomeApp.home.panel.label.set("hi"), ctx))
    assert len(sess.frames) == 1
    assert sess.frames[0].ref == ("home", "panel", "label")
    assert sess.frames[0].payload == {"value": "hi"}


def test_set_wire_path_reflects_sibling_slot():
    sess = _RecordingSession()
    ctx = Context().bind(Session, sess)
    asyncio.run(nu.arun(HomeApp.home.panel.title.set("T"), ctx))
    assert sess.frames[0].ref == ("home", "panel", "title")


# --- nested sections: the address is the chain and only the chain -----------


class Toolbar(Row):
    text = TextRef.slot()


class NestedPage(Column):
    panel = type("PanelWithToolbar", (Row,), {"toolbar": Toolbar.slot()}).slot()


class NestedApp(Shape):
    nested = NestedPage.slot()


def test_section_class_handle_resolves_bare():
    """A Section holds no mount point, so a handle taken off the class is the
    whole chain: one segment, wherever that section happens to be declared."""
    sess = _RecordingSession()
    ctx = Context().bind(Session, sess)
    asyncio.run(nu.arun(Toolbar.text.set("x"), ctx))
    assert sess.frames[0].ref == ("text",)


def test_one_section_mounts_under_many_parents():
    """The same Section subclass on two pages: each chain gives its own
    address, no class-level mount point to collide over."""

    class Shared(Row):
        text = TextRef.slot()

    class LeftPage(Column):
        panel = Shared.slot()

    class RightPage(Column):
        other = Shared.slot()

    class TwoApp(Shape):
        left = LeftPage.slot()
        right = RightPage.slot()

    sess = _RecordingSession()
    ctx = Context().bind(Session, sess)
    asyncio.run(nu.arun(TwoApp.left.panel.text.set("l"), ctx))
    asyncio.run(nu.arun(TwoApp.right.other.text.set("r"), ctx))
    assert sess.frames[0].ref == ("left", "panel", "text")
    assert sess.frames[1].ref == ("right", "other", "text")


def test_same_slot_name_on_two_pages_does_not_collide():
    """Two pages both declaring `panel`: the page slot in front keeps them
    apart, which is the whole reason a page contributes a segment."""

    class Left(Column):
        panel = Panel.slot()

    class Right(Column):
        panel = Panel.slot()

    class TwinApp(Shape):
        left = Left.slot()
        right = Right.slot()

    sess = _RecordingSession()
    ctx = Context().bind(Session, sess)
    asyncio.run(nu.arun(TwinApp.left.panel.label.set("l"), ctx))
    asyncio.run(nu.arun(TwinApp.right.panel.label.set("r"), ctx))
    assert sess.frames[0].ref == ("left", "panel", "label")
    assert sess.frames[1].ref == ("right", "panel", "label")


def test_section_class_handle_boots_bare():
    """A Section taken off its class was never navigated to, so there is no
    segment to add in front: its slots start at their own names, which is
    what the boot chains of the class say too."""

    class Solo(Column):
        panel = Panel.slot()

    sess = _RecordingSession()
    ctx = Context().bind(Session, sess)
    asyncio.run(nu.arun(Solo.panel.label.set("x"), ctx))
    assert sess.frames[0].ref == ("panel", "label")
    assert [chain[-1][0] for chain in boot_chains((), Solo)] == ["panel", "label", "title"]


def test_kv_slot_on_a_page_stays_a_kv_path():
    """A ui Section is not special to the shape DSL, so a kv slot declared on one
    resolves as a plain kv path -- no ui Ref wedged under it."""

    class Mixed(Column):
        label = TextRef.slot()
        count = nustd.kv.IntRef.slot()

    ref = Mixed.count
    assert isinstance(ref, nustd.kv.IntRef)
    assert ref._parent is None


def test_write_carries_the_annotated_chain():
    """The chain is the path plus what the browser needs to build it: one
    (segment, type, props) triple per level, root-first, page included."""

    class Fields(Row):
        label = TextRef.slot(value="hi")

    class ChainPage(Column):
        fields = Fields.slot()

    class ChainApp(Shape):
        page = ChainPage.slot(gap=6)

    sess = _RecordingSession()
    ctx = Context().bind(Session, sess)
    asyncio.run(nu.arun(ChainApp.page.fields.label.set("x"), ctx))
    chain = sess.frames[0].chain
    assert [(seg, typ) for seg, typ, _ in chain] == [
        ("page", "Column"),
        ("fields", "Row"),
        ("label", "TextRef"),
    ]
    assert chain[0][2]["gap"] == 6  # what the page slot declares
    assert chain[1][2] == {}  # Row.slot() ships nothing it was not given
    assert chain[2][2] == {"value": "hi"}
    assert sess.frames[0].ref == tuple(seg for seg, _, _ in chain)


def test_append_carries_the_annotated_chain():
    from nustd.ui.refs import DataTableRef

    class TSec2(Row):
        t = DataTableRef.slot()

    class TPage2(Column):
        sec = TSec2.slot()

    class TApp2(Shape):
        table = TPage2.slot()

    sess = _RecordingSession()
    ctx = Context().bind(Session, sess)
    asyncio.run(nu.arun(TApp2.table.sec.t.append(["a", "b"]), ctx))
    assert [lvl[1] for lvl in sess.frames[0].chain] == ["Column", "Row", "DataTableRef"]


def test_deep_nested_page_path():
    """Column -> section -> nested section -> widget resolves the full chain."""
    sess = _RecordingSession()
    ctx = Context().bind(Session, sess)
    asyncio.run(nu.arun(NestedApp.nested.panel.toolbar.text.set("y"), ctx))
    assert sess.frames[0].ref == ("nested", "panel", "toolbar", "text")


# --- input read path (tab -> server): _aread -> _aresolve_address + _lift ----


def test_input_read_resolves_path_and_reads_session():
    """Input Refs read the live browser value: `_aread` resolves the wire path
    and calls `session.aread(path)`. Covers the read direction + `_lift`."""
    from nustd.ui.refs import InputRef

    class Form(Row):
        name = InputRef.slot()

    class FormPage(Column):
        form = Form.slot()

    class FormApp(Shape):
        form = FormPage.slot()

    class ReadSession(_RecordingSession):
        def __init__(self) -> None:
            super().__init__()
            self.reads: list[tuple[str, ...]] = []

        async def aread(self, path: tuple[str, ...], field: str | None = None) -> object:
            self.reads.append(path)
            return "browser-value"

    sess = ReadSession()
    ctx = Context().bind(Session, sess)
    result = asyncio.run(nu.arun(FormApp.form.form.name, ctx))
    assert sess.reads == [("form", "form", "name")]
    assert result[0] == "browser-value"


def test_markdown_round_trips_both_ways():
    """MarkdownRef is bidirectional: `set` ships the markdown source out as a
    bare string, and reading the handle pulls the browser's edited source back."""
    from nustd.ui.refs import MarkdownRef

    class Doc(Row):
        body = MarkdownRef.slot(placeholder="Write something", readonly=False)

    class DocPage(Column):
        doc = Doc.slot()

    class DocApp(Shape):
        doc = DocPage.slot()

    class ReadSession(_RecordingSession):
        async def aread(self, path: tuple[str, ...], field: str | None = None) -> object:
            return "# edited\n\nby the browser\n"

    sess = ReadSession()
    ctx = Context().bind(Session, sess)

    asyncio.run(nu.arun(DocApp.doc.doc.body.set("# seeded\n"), ctx))
    assert sess.frames[0].ref == ("doc", "doc", "body")
    assert sess.frames[0].op == "write"
    assert sess.frames[0].payload == "# seeded\n"

    result = asyncio.run(nu.arun(DocApp.doc.doc.body, ctx))
    assert result[0] == "# edited\n\nby the browser\n"


def test_markdown_partial_write_carries_a_dict():
    """The chrome setters use the map form, so flipping the mode does not
    also blow away the document."""
    from nustd.ui.refs import MarkdownRef

    class Doc2(Row):
        body = MarkdownRef.slot()

    class DocPage2(Column):
        doc = Doc2.slot()

    class DocApp2(Shape):
        doc = DocPage2.slot()

    sess = _RecordingSession()
    ctx = Context().bind(Session, sess)
    asyncio.run(nu.arun(DocApp2.doc.doc.body.set_readonly(False), ctx))
    assert sess.frames[0].payload == {"readonly": False}


def test_markdown_and_code_default_to_read_only():
    """Display is the common case, so both two-faced Refs start read-only."""
    from nustd.ui.refs import CodeRef, MarkdownRef

    assert MarkdownRef.slot().props["readonly"] is True
    assert CodeRef.slot().props["readonly"] is True


def test_code_round_trips_both_ways():
    """CodeRef ships the source as a bare string, reads the browser's buffer
    back, and drives language and mode through the map form."""
    from nustd.ui.refs import CodeRef

    class Src(Row):
        code = CodeRef.slot(language="python", readonly=False)

    class SrcPage(Column):
        src = Src.slot()

    class SrcApp(Shape):
        src = SrcPage.slot()

    class ReadSession(_RecordingSession):
        async def aread(self, path: tuple[str, ...], field: str | None = None) -> object:
            return "x = 2\n"

    sess = ReadSession()
    ctx = Context().bind(Session, sess)
    ref = SrcApp.src.src.code

    asyncio.run(nu.arun(ref.set("x = 1\n"), ctx))
    asyncio.run(nu.arun(ref.set_language("sql"), ctx))
    asyncio.run(nu.arun(ref.set_readonly(True), ctx))
    assert [f.payload for f in sess.frames] == [
        "x = 1\n",
        {"language": "sql"},
        {"readonly": True},
    ]

    result = asyncio.run(nu.arun(ref, ctx))
    assert result[0] == "x = 2\n"


# --- widget interaction sweep (auto-covers every leaf widget) ----------------


def _ref_modules():
    """Every module under nustd.ui.refs, subpackages included, in name order."""
    import importlib
    import pkgutil

    pkg = importlib.import_module("nustd.ui.refs")
    names = sorted(m.name for m in pkgutil.walk_packages(pkg.__path__, pkg.__name__ + "."))
    return [importlib.import_module(name) for name in names]


def _leaf_widgets(*, needs_on_change: bool = False):
    """(ref_cls, module_name) for every Ref leaf widget with set()
    (optionally: only those exposing on_change())."""
    import inspect

    from nustd.ui.core import Ref, SectionRef

    out = []
    for mod in _ref_modules():
        short = mod.__name__.rsplit(".", 1)[-1]
        for name, cls in inspect.getmembers(mod, inspect.isclass):
            if (
                issubclass(cls, Ref)
                and not issubclass(cls, SectionRef)  # SectionRef-backed = container, not a leaf
                and cls.__module__ == mod.__name__  # defined here, not a shim's re-export
                and not name.startswith("_")
                and callable(getattr(cls, "set", None))
                and (not needs_on_change or callable(getattr(cls, "on_change", None)))
            ):
                out.append((cls, short))
    return out


# A program cannot put a file in a picker or a take in a recorder: the upload
# and capture inputs' set raises by design (test_upload_refs and
# test_capture_refs pin it), so they are out of the write sweep.
_SET_WIDGETS = [(cls, mod) for cls, mod in _leaf_widgets() if mod not in ("upload", "capture")]
_CHANGED_WIDGETS = _leaf_widgets(needs_on_change=True)


def _mount(widget_cls):
    """A fresh Shape -> Column with `widget_cls` at `.page.sec.w`; returns the handle."""
    sec = type("WSec", (Row,), {"w": widget_cls.slot()})
    page = type("WPage", (Column,), {"sec": sec.slot()})
    app = type("WApp", (Shape,), {"page": page.slot()})
    return app.page.sec.w


@pytest.mark.parametrize("widget_cls,mod", _SET_WIDGETS, ids=[m for _, m in _SET_WIDGETS])
def test_widget_set_emits_write_frame(widget_cls, mod):
    # Widgets differ in payload shape (bare value vs a props dict), but every
    # one must resolve the same wire path and emit exactly one write frame:
    # that is the ref-layer contract this sweep pins.
    handle = _mount(widget_cls)
    sess = _RecordingSession()
    ctx = Context().bind(Session, sess)
    # A tone first (StatusDotRef) is checked against its set, so it gets a real one.
    first = "ok" if widget_cls.__name__ == "StatusDotRef" else "v"
    asyncio.run(nu.arun(handle.set(first), ctx))
    assert len(sess.frames) == 1
    assert sess.frames[0].ref == ("page", "sec", "w")
    # A chart's set(data) is a partial option, so it merges; set(option=...)
    # is its write.
    from nustd.ui.refs.leaves.chart import Chart

    assert sess.frames[0].op == ("merge" if issubclass(widget_cls, Chart) else "write")


@pytest.mark.parametrize("widget_cls,mod", _CHANGED_WIDGETS, ids=[m for _, m in _CHANGED_WIDGETS])
def test_input_widget_on_change_returns_subscription(widget_cls, mod):
    from nustd.ui.core import Changed

    handle = _mount(widget_cls)
    assert isinstance(handle.on_change(), Changed)


def test_widget_sweep_is_non_empty():
    # guard: if discovery silently returns nothing, the parametrized tests
    # would vacuously pass; pin that we actually cover a fleet of widgets.
    assert len(_SET_WIDGETS) >= 25
    assert len(_CHANGED_WIDGETS) >= 8


# --- wire types (declared, not sniffed) -------------------------------------


def _shipped_ref_classes():
    """Every concrete Ref class the kit defines under nustd.ui.refs.

    The abstract bases are skipped: they declare an empty wire type on
    purpose and never reach the wire.
    """
    import inspect

    from nustd.ui.core import Ref
    from nustd.ui.refs import (
        CollectionRef,
        DictCollectionRef,
        InputLeaf,
        LeafRef,
        ListCollectionRef,
        ShapeCollectionRef,
    )

    abstract = (
        CollectionRef,
        DictCollectionRef,
        ListCollectionRef,
        ShapeCollectionRef,
        LeafRef,
        InputLeaf,
    )

    out = []
    for mod in _ref_modules():
        for name, cls in inspect.getmembers(mod, inspect.isclass):
            if (
                issubclass(cls, Ref)
                and cls not in abstract
                and cls.__module__ == mod.__name__
                and not name.startswith("_")
            ):
                out.append(cls)
    return out


_SHIPPED = _shipped_ref_classes()


def test_shipped_ref_sweep_is_non_empty():
    assert len(_SHIPPED) >= 45


@pytest.mark.parametrize("cls", _SHIPPED, ids=[c.__name__ for c in _SHIPPED])
def test_shipped_ref_declares_its_own_wire_type(cls):
    # The wire type is inherited like any class attribute now, so a ref that
    # forgets to declare one does not fail loudly, it silently renders as
    # whatever its parent renders as. This sweep is what catches that.
    from nustd.ui.refs.leaves.chart import Chart

    if issubclass(cls, Chart):
        # Every typed chart is a builder over the one Chart node, on purpose.
        assert cls._wire_type == "Chart"
        return
    assert "_wire_type" in cls.__dict__, f"{cls.__name__} declares no _wire_type"
    assert cls.__dict__["_wire_type"], f"{cls.__name__} declares an empty _wire_type"


def _shipped_shapes():
    """Every Shape the kit defines under nustd.ui.shapes."""
    import importlib
    import inspect
    import pkgutil

    from nustd.ui.core import Section

    pkg = importlib.import_module("nustd.ui.shapes")
    out = []
    for info in sorted(pkgutil.walk_packages(pkg.__path__, pkg.__name__ + "."), key=str):
        mod = importlib.import_module(info.name)
        for name, cls in inspect.getmembers(mod, inspect.isclass):
            if issubclass(cls, Section) and cls.__module__ == mod.__name__ and name[0] != "_":
                out.append(cls)
    return out


_SHAPES = _shipped_shapes()


def test_shape_sweep_is_non_empty():
    assert len(_SHAPES) >= 10


@pytest.mark.parametrize("cls", _SHAPES, ids=[c.__name__ for c in _SHAPES])
def test_shape_draws_as_its_ref(cls):
    # A Shape declares no wire type of its own; it draws as its container Ref.
    from nustd.ui.core.base import _wire_type_of

    assert "_wire_type" not in cls.__dict__, f"{cls.__name__} declares its own _wire_type"
    assert cls._ref_cls._wire_type, f"{cls.__name__}'s Ref declares no _wire_type"
    assert _wire_type_of(cls) == cls._ref_cls._wire_type


def test_user_subclass_inherits_its_parents_wire_type():
    from nustd.ui.core.base import _wire_type_of

    class MyForm(Row):
        pass

    class Label(TextRef):
        pass

    assert _wire_type_of(MyForm) == "Row"
    assert _wire_type_of(Label) == "TextRef"


# --- section-level chrome ops: tabs, card (mount-ref pattern) ----------------


def test_tabs_set_active_emits_frame():
    """Section chrome is driven off the bound Ref, so it addresses the
    section's own slot on the page that declares it."""
    from nustd.ui.refs import Tabs

    class MyTabs(Tabs):
        pass

    class TabPage(Column):
        tabs = MyTabs.slot()

    class TabApp(Shape):
        tab = TabPage.slot()

    sess = _RecordingSession()
    ctx = Context().bind(Session, sess)
    asyncio.run(nu.arun(TabApp.tab.tabs.set_active("t1"), ctx))
    assert sess.frames[0].ref == ("tab", "tabs")
    assert sess.frames[0].op == "set_active"
    assert sess.frames[0].payload == "t1"
    # The chain rides along, so a Tabs nobody booted is created by this frame.
    assert [(seg, typ) for seg, typ, _ in sess.frames[0].chain] == [
        ("tab", "Column"),
        ("tabs", "Tabs"),
    ]


def test_card_set_title_emits_frame():
    from nustd.ui.refs import Card

    class MyCard(Card):
        pass

    class CardPage(Column):
        card = MyCard.slot()

    class CardApp(Shape):
        card = CardPage.slot()

    sess = _RecordingSession()
    ctx = Context().bind(Session, sess)
    asyncio.run(nu.arun(CardApp.card.card.set_title("hello"), ctx))
    assert sess.frames[0].ref == ("card", "card")
    assert sess.frames[0].op == "set_title"
    assert sess.frames[0].payload == "hello"
    # The chain rides along, so a Card nobody booted is created by this frame.
    assert [(seg, typ) for seg, typ, _ in sess.frames[0].chain] == [
        ("card", "Column"),
        ("card", "Card"),
    ]
    assert sess.frames[0].chain[-1][2] == {
        "title": "",
        "subtitle": "",
        "caption": "",
        "href": "",
        "target": "_self",
    }


def test_table_append_emits_frame():
    from nustd.ui.refs import DataTableRef

    class TSec(Row):
        t = DataTableRef.slot()

    class TablePage(Column):
        sec = TSec.slot()

    class TableApp(Shape):
        table = TablePage.slot()

    sess = _RecordingSession()
    ctx = Context().bind(Session, sess)
    asyncio.run(nu.arun(TableApp.table.sec.t.append(["a", "b"]), ctx))
    assert sess.frames[0].ref == ("table", "sec", "t")


# --- empty state and status dot: slot props and partial writes ---------------


def _frames(term):
    sess = _RecordingSession()
    asyncio.run(nu.arun(term, Context().bind(Session, sess)))
    return sess.frames


def test_empty_state_seeds_chrome_and_merges_writes():
    from nustd.ui.refs import EmptyStateRef

    handle = _mount(EmptyStateRef)
    [frame] = _frames(handle.set("No planes yet", description="Create one to start"))
    assert frame.chain[-1][1:] == (
        "EmptyStateRef",
        {
            "label": "",
            "description": "",
            "size": "md",
            "icon": "",
            "action": "",
            "action_href": "",
            "action_target": "_self",
        },
    )
    assert frame.payload == {"label": "No planes yet", "description": "Create one to start"}
    assert _frames(handle.set_size("sm"))[0].payload == {"size": "sm"}


def test_status_dot_set_carries_tone_first():
    from nustd.ui.refs import StatusDotRef

    handle = _mount(StatusDotRef)
    [frame] = _frames(handle.set("ok", label="Connected", pulse=True))
    assert frame.chain[-1][1:] == (
        "StatusDotRef",
        {"tone": "neutral", "label": "", "pulse": False},
    )
    assert frame.payload == {"tone": "ok", "label": "Connected", "pulse": True}
    assert _frames(handle.set_pulse(False))[0].payload == {"pulse": False}


def test_badge_dashed_rides_the_variant_slot():
    from nustd.ui.refs import BadgeRef

    badge = _mount(BadgeRef)
    assert _frames(badge.set("empty", variant="dashed"))[0].payload == {
        "label": "empty",
        "variant": "dashed",
    }


def test_kbd_set_carries_label_first():
    from nustd.ui.refs import KbdRef

    handle = _mount(KbdRef)
    [frame] = _frames(handle.set("K", variant="ghost"))
    assert frame.chain[-1][1:] == ("KbdRef", {"label": "", "variant": "default", "size": "md"})
    assert frame.payload == {"label": "K", "variant": "ghost"}
    assert _frames(handle.set_size("sm"))[0].payload == {"size": "sm"}


def test_shortcut_carries_key_names_not_glyphs():
    from nustd.ui.refs import ShortcutRef

    handle = _mount(ShortcutRef)
    [frame] = _frames(handle.set(["mod", "K"], size="sm"))
    assert frame.chain[-1][1:] == (
        "ShortcutRef",
        {"keys": [], "variant": "default", "size": "md"},
    )
    assert frame.payload == {"keys": ["mod", "K"], "size": "sm"}
    assert _frames(handle.set_variant("ghost"))[0].payload == {"variant": "ghost"}


def test_list_set_carries_items_first():
    from nustd.ui.refs import ListRef

    handle = _mount(ListRef)
    [frame] = _frames(handle.set(["a", "b"], variant="number"))
    assert frame.chain[-1][1:] == ("List", {"items": [], "variant": "bullet", "start": 1})
    assert frame.payload == {"items": ["a", "b"], "variant": "number"}
    assert _frames(handle.append("c"))[0].payload == "c"
    assert _frames(handle.clear())[0].payload == {"items": []}


def test_status_squares_set_carries_counts_first():
    from nustd.ui.refs import StatusSquaresRef

    handle = _mount(StatusSquaresRef)
    [frame] = _frames(handle.set({"ok": 994, "danger": 3}, max_items=5))
    assert frame.chain[-1][1:] == (
        "StatusSquaresRef",
        {"counts": {}, "max_items": 10, "labels": {}, "total": "overflow"},
    )
    assert frame.payload == {"counts": {"ok": 994, "danger": 3}, "max_items": 5}
    assert _frames(handle.set_total("never"))[0].payload == {"total": "never"}


def test_calendar_heatmap_set_carries_values_first():
    from nustd.ui.refs import CalendarHeatmapRef

    handle = _mount(CalendarHeatmapRef)
    days = {"2026-11-09": {"jobs": 2, "builds": 7}, "2026-11-10": 3}
    [frame] = _frames(handle.set(days, end="2026-11-10"))
    assert frame.chain[-1][1] == "CalendarHeatmapRef"
    assert frame.chain[-1][2]["values"] == {}
    assert frame.chain[-1][2]["weeks"] == 53
    assert frame.payload == {"values": days, "end": "2026-11-10"}
    assert _frames(handle.set_tone("accent-2"))[0].payload == {"tone": "accent-2"}


def test_relative_time_sends_the_stamp_once():
    from datetime import datetime, timezone

    from nustd.ui.refs import RelativeTimeRef

    handle = _mount(RelativeTimeRef)
    [frame] = _frames(handle.set(1_762_776_000_000, mode="duration"))
    assert frame.chain[-1][1:] == ("RelativeTimeRef", {"ts": None, "mode": "ago"})
    assert frame.payload == {"ts": 1_762_776_000_000, "mode": "duration"}
    assert _frames(handle.set_mode("ago"))[0].payload == {"mode": "ago"}

    when = datetime(2026, 11, 10, 12, tzinfo=timezone.utc)
    assert RelativeTimeRef.slot(ts=when).props["ts"] == when.timestamp() * 1000


# --- variants and tones: a slot checks when declared, a setter when it runs ---


@pytest.mark.parametrize(
    "build",
    [
        lambda ui: ui.BadgeRef.slot(variant="success"),
        lambda ui: ui.AlertRef.slot(variant="error"),
        lambda ui: ui.GaugeRef.slot(variant="info"),
        lambda ui: ui.StatusDotRef.slot(tone="green"),
        lambda ui: ui.StatusPillRef.slot(tone="bad"),
    ],
)
def test_an_unknown_variant_or_tone_on_a_slot_fails_loud_with_the_list(build):
    from nustd import ui

    with pytest.raises(ValueError, match=r"is one of .*neutral.*, not '"):
        build(ui)


@pytest.mark.parametrize(
    "write",
    [
        lambda ui: ui.BadgeRef("b").set("x", "success"),
        lambda ui: ui.BadgeRef("b").set_variant("primary"),
        lambda ui: ui.AlertRef("a").set("t", variant="warning"),
        lambda ui: ui.GaugeRef("g").set_variant("good"),
        lambda ui: ui.StatusDotRef("d").set("up"),
        lambda ui: ui.StatusPillRef("p").set("x", tone="red"),
        lambda ui: ui.StatusPillRef("p").set_tone("success"),
        lambda ui: ui.StatusPillRef("p").set_tone(nu.Str("succ") + "ess"),
    ],
)
def test_an_unknown_variant_or_tone_in_a_setter_fails_loud_when_it_runs(write):
    from nustd import ui

    term = write(ui)
    with pytest.raises(ValueError, match=r"is one of .*neutral.*, not '"):
        _frames(term)


def test_known_variants_pass():
    import nu
    from nustd import ui

    assert ui.BadgeRef.slot(variant="dashed").props["variant"] == "dashed"
    [frame] = _frames(ui.StatusPillRef("p").set("x", tone=nu.Str("o") + "k"))
    assert frame.payload == {"tone": "ok", "label": "x"}
    [frame] = _frames(ui.BadgeRef("b").set_variant("dashed"))
    assert frame.payload == {"variant": "dashed"}
