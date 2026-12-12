"""Disclosure containers: Collapsible and Drawer, as Refs alone and as Shapes.

Each carries one chrome value of its own, open vs closed, so each has a
``set()`` that writes only what it is given, and an ``on_change()`` for what
the tab sends back (a Collapsible's toggles, a Drawer's dismiss). Children are
separate nodes, open-ended, under a block flow.

Runs against a recording session, same harness as test_layers.
"""

from __future__ import annotations

import asyncio

import pytest

import nu
from nu import Context
from nustd.ui import Session
from nustd.ui.core.base import _wire_type_of
from nustd.ui.core.chains import boot_chains
from nustd.ui.core.interactions import Changed


class _RecordingSession:
    def __init__(self) -> None:
        self.frames: list = []

    async def send(self, frame: object) -> None:
        self.frames.append(frame)


def _frames(term):
    sess = _RecordingSession()
    asyncio.run(nu.arun(term, Context().bind(Session, sess)))
    return sess.frames


def _chain(frame):
    return [(seg, typ) for seg, typ, _ in frame.chain]


# --- Collapsible -------------------------------------------------------------


def test_collapsible_wire_type_and_slot_defaults():
    from nustd.ui import Collapsible, CollapsibleRef

    assert CollapsibleRef._wire_type == "Collapsible"
    assert _wire_type_of(Collapsible) == "Collapsible"
    assert CollapsibleRef.slot().props == {"title": "", "open": False}
    assert CollapsibleRef.slot(open=1).props["open"] is True


def test_collapsible_shape_slot_forwards_to_the_ref():
    from nustd.ui import Collapsible, CollapsibleRef

    assert Collapsible.slot().props == CollapsibleRef.slot().props
    assert Collapsible.slot(title="Details", open=True).props == {
        "title": "Details",
        "open": True,
    }
    assert "_wire_type" not in vars(Collapsible)
    assert "slot" not in vars(Collapsible)


def test_collapsible_set_writes_only_what_it_is_given():
    from nustd.ui import CollapsibleRef

    ref = CollapsibleRef("c")
    frames = _frames(
        ref.set(open=True)
        >> ref.set(title="Details")
        >> ref.set(open=False, title="Hidden")
        >> ref.set_open(True)
        >> ref.set_title("T"),
    )
    assert [f.op for f in frames] == ["write"] * 5
    assert [f.payload for f in frames] == [
        {"open": True},
        {"title": "Details"},
        {"open": False, "title": "Hidden"},
        {"open": True},
        {"title": "T"},
    ]
    assert frames[0].ref == ("c",)


def test_collapsible_on_change_is_a_changed():
    from nustd.ui import CollapsibleRef

    assert isinstance(CollapsibleRef("c").on_change(), Changed)


def test_collapsible_boot_chain_on_a_page():
    from nustd.ui import Collapsible, Column, TextRef

    class Details(Collapsible):
        note = TextRef.slot(value="inside")

    class Home(Column):
        details = Details.slot(title="Details", open=True)

    chains = boot_chains((), Home)
    assert [[lvl[:2] for lvl in c] for c in chains if c[0][0] == "details"] == [
        [("details", "Collapsible")],
        [("details", "Collapsible"), ("note", "Text")],
    ]
    [head] = [c for c in chains if [lvl[:2] for lvl in c] == [("details", "Collapsible")]]
    assert head[0][2] == {"title": "Details", "open": True}


def test_collapsible_shape_handle_drives_open_state():
    from nu import Shape
    from nustd.ui import Collapsible, Column, TextRef

    class Details(Collapsible):
        note = TextRef.slot()

    class Home(Column):
        details = Details.slot(title="Details")

    class App(Shape):
        home = Home.slot()

    [opened, wrote] = _frames(App.home.details.set(open=True) >> App.home.details.note.set("x"))
    assert opened.ref == ("home", "details")
    assert opened.payload == {"open": True}
    assert _chain(wrote) == [("home", "Column"), ("details", "Collapsible"), ("note", "Text")]


def test_collapsible_alone_holds_children():
    from nustd.ui import CollapsibleRef, ColumnRef, TextRef

    col = ColumnRef("col")
    details = CollapsibleRef("details", parent_ref=col, props={"title": "Details"})
    [frame] = _frames(TextRef("t", parent_ref=details).set("hi"))
    assert _chain(frame) == [("col", "Column"), ("details", "Collapsible"), ("t", "Text")]
    assert frame.chain[1][2] == {"title": "Details", "open": False}


def test_collapsible_header_is_a_row_part():
    from nustd.ui import ButtonRef, CollapsibleRef, RowRef

    details = CollapsibleRef("details", props={"title": "Details"})
    assert type(details.header) is RowRef
    [frame] = _frames(details.header["go"].to(ButtonRef).init())
    assert _chain(frame) == [("details", "Collapsible"), ("header", "Row"), ("go", "Button")]
    assert frame.chain[1][2]["gap"] == 2
    with pytest.raises(ValueError, match=r"reach it as \.header"):
        details["header"]


def test_collapsible_header_is_the_shape_slot():
    from nustd.ui import Collapsible, Column, Row, TextRef

    class Head(Row):
        name = TextRef.slot(value="read_file")

    class Call(Collapsible):
        header = Head.slot(gap=1)
        out = TextRef.slot()

    class Home(Column):
        call = Call.slot()

    assert Home.call.header._segment == "header"
    chains = boot_chains((), Home)
    assert [("call", "Collapsible"), ("header", "Row"), ("name", "Text")] in [
        [lvl[:2] for lvl in c] for c in chains
    ]


def test_collapsible_refuses_unknown_props():
    from nustd.ui import CollapsibleRef

    with pytest.raises(TypeError):
        CollapsibleRef("c", props={"side": "left"})


# --- Drawer ------------------------------------------------------------------


def test_drawer_wire_type_and_slot_defaults():
    from nustd.ui import Drawer, DrawerRef

    assert DrawerRef._wire_type == "Drawer"
    assert _wire_type_of(Drawer) == "Drawer"
    assert DrawerRef.slot().props == {
        "open": False,
        "title": "",
        "side": "right",
        "dismissible": True,
    }


@pytest.mark.parametrize("side", ["top", "bottom"])
def test_drawer_takes_only_left_or_right(side):
    from nustd.ui import DrawerRef

    # The bottom edge is the phone's bottom sheet, which every dialog becomes.
    with pytest.raises(ValueError, match="side"):
        DrawerRef.slot(side=side)


def test_drawer_shape_slot_forwards_to_the_ref():
    from nustd.ui import Drawer, DrawerRef

    props = {"title": "Edit", "side": "left", "width": 560, "dismissible": False}
    assert Drawer.slot(**props).props == DrawerRef.slot(**props).props
    assert Drawer.slot(**props).props["side"] == "left"
    assert "_wire_type" not in vars(Drawer)
    assert "slot" not in vars(Drawer)


def test_drawer_set_writes_only_what_it_is_given():
    from nustd.ui import DrawerRef

    ref = DrawerRef("s")
    frames = _frames(
        ref.set(open=True)
        >> ref.set(title="Edit host")
        >> ref.set(open=False, title="Closed")
        >> ref.set_open(False)
        >> ref.set_title("T"),
    )
    assert [f.payload for f in frames] == [
        {"open": True},
        {"title": "Edit host"},
        {"open": False, "title": "Closed"},
        {"open": False},
        {"title": "T"},
    ]


def test_drawer_on_change_is_a_changed():
    from nustd.ui import DrawerRef

    assert isinstance(DrawerRef("s").on_change(), Changed)


def test_drawer_alone_under_a_column():
    from nustd.ui import ColumnRef, DrawerRef, TextRef

    col = ColumnRef("col")
    drawer = DrawerRef("inspector", parent_ref=col, props={"title": "Edit", "side": "left"})
    [opened, wrote] = _frames(drawer.set(open=True) >> TextRef("t", parent_ref=drawer).set("hi"))
    assert opened.ref == ("col", "inspector")
    assert opened.payload == {"open": True}
    assert _chain(wrote) == [("col", "Column"), ("inspector", "Drawer"), ("t", "Text")]
    assert wrote.chain[1][2] == {
        "open": False,
        "title": "Edit",
        "side": "left",
        "dismissible": True,
    }


def test_drawer_boot_chain_on_a_page():
    from nustd.ui import ButtonRef, Column, Drawer, Form, InputRef

    class EditForm(Form):
        name = InputRef.slot()
        save = ButtonRef.slot(label="Save")

    class Inspector(Drawer):
        form = EditForm.slot()

    class Home(Column):
        inspector = Inspector.slot(title="Edit host", open=True)

    chains = [c for c in boot_chains((), Home) if c[0][0] == "inspector"]
    assert [[lvl[:2] for lvl in c] for c in chains] == [
        [("inspector", "Drawer")],
        [("inspector", "Drawer"), ("form", "Form")],
        [("inspector", "Drawer"), ("form", "Form"), ("name", "Input")],
        [("inspector", "Drawer"), ("form", "Form"), ("save", "Button")],
    ]
    assert chains[0][0][2]["open"] is True
    assert chains[0][0][2]["title"] == "Edit host"


# --- Popover -----------------------------------------------------------------


def test_popover_wire_type_and_slot_defaults():
    from nustd.ui import Popover, PopoverRef

    assert PopoverRef._wire_type == "Popover"
    assert _wire_type_of(Popover) == "Popover"
    assert PopoverRef.slot().props == {
        "label": "",
        "icon": "",
        "tooltip": "",
        "title": "",
        "variant": "ghost",
        "size": "sm",
        "side": "bottom",
        "edge": "end",
        "open": False,
    }
    assert PopoverRef.slot(open=1).props["open"] is True
    assert Popover.slot(icon="settings-2").props == PopoverRef.slot(icon="settings-2").props


def test_popover_refuses_a_side_or_edge_it_does_not_have():
    from nustd.ui import PopoverRef

    with pytest.raises(ValueError, match="side"):
        PopoverRef.slot(side="middle")
    with pytest.raises(ValueError, match="edge"):
        PopoverRef.slot(edge="top")


def test_popover_open_and_trigger_writes():
    from nustd.ui import PopoverRef

    ref = PopoverRef("p")
    frames = _frames(
        ref.set(open=True) >> ref.set_open(False) >> ref.set_label("x") >> ref.set_tooltip("y")
    )
    assert [f.payload for f in frames] == [
        {"open": True},
        {"open": False},
        {"label": "x"},
        {"tooltip": "y"},
    ]
    assert isinstance(ref.on_change(), Changed)


def test_popover_body_lands_under_it():
    from nustd.ui import ColumnRef, PopoverRef, TextRef

    col = ColumnRef("col")
    pop = PopoverRef("settings", parent_ref=col, props={"icon": "settings-2"})
    [frame] = _frames(TextRef("t", parent_ref=pop).set("tucked away"))
    assert _chain(frame) == [("col", "Column"), ("settings", "Popover"), ("t", "Text")]


# --- a Field's actions ---------------------------------------------------------


def test_field_actions_is_a_part_beside_the_control():
    from nustd.ui import FieldRef, InputRef, PopoverRef, RowRef

    field = FieldRef("f")
    assert isinstance(field.actions, RowRef)
    pop = field.actions.to(PopoverRef.slot(icon="settings-2"))
    assert isinstance(pop, PopoverRef)
    assert isinstance(field.control.to(InputRef.slot()), InputRef)
    with pytest.raises(TypeError, match="one control"):
        InputRef("other", parent_ref=field)


def test_a_field_shape_may_declare_actions_besides_its_control():
    from nustd.ui import Field, FieldRef, InputRef, PopoverRef

    class Named(Field):
        actions = PopoverRef.slot(icon="settings-2")
        value = InputRef.slot()

    ref = FieldRef("f", section_cls=Named)
    assert isinstance(ref.control, InputRef)
    assert isinstance(ref.actions, PopoverRef)
    with pytest.raises(RuntimeError, match="exactly one"):

        class Two(Field):
            actions = PopoverRef.slot()
            a = InputRef.slot()
            b = InputRef.slot()
