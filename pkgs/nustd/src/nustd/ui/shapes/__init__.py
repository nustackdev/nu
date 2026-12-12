"""Shapes: layer 2, a declarative DSL over the container Refs.

A Shape is a ``Section`` subclass with ``_ref_cls`` set to its container Ref.
Everything that decides what reaches the browser lives on that Ref: the slot
props and their defaults (``Section.slot`` only forwards), the chrome methods
on the bound Ref, and the wire type (``class Toolbar(Row)`` draws as ``Row``
because ``RowRef`` does). A Shape adds one thing, named child slots, so a
subclass reads as the tree it draws.

Anything a Shape declares can also be built from Refs alone; see
``nustd.ui.refs``. Modules here import from ``nustd.ui.refs.collections`` and
``nustd.ui.core`` only, never from the ``nustd.ui.refs`` package root.

- container: Container, the page frame.
- flow:   Column, Row.
- grid:   Grid, equal cells.
- input_group: InputGroup, a field and its buttons on one line.
- line:   Line, slots that run inline.
- chrome: Card, Tabs, Dialog, Accordion, Form, Fieldset, Field.
- disclosure: Collapsible, Popover, Drawer.
- list:   List, one item per slot.
- page:   PageSection, NavList.
- quote:  Quote, a header line over quoted slots.
"""

from __future__ import annotations

from .chrome import Accordion, Card, Dialog, Field, Fieldset, Form, Tabs
from .container import Container
from .disclosure import Collapsible, Drawer, Popover
from .flow import Column, Row
from .grid import Grid
from .input_group import InputGroup
from .line import Line
from .list import List
from .page import NavList, PageSection
from .quote import Quote


__all__ = [
    "Accordion",
    "Card",
    "Collapsible",
    "Column",
    "Container",
    "Dialog",
    "Drawer",
    "Field",
    "Fieldset",
    "Form",
    "Grid",
    "InputGroup",
    "Line",
    "List",
    "NavList",
    "PageSection",
    "Popover",
    "Quote",
    "Row",
    "Tabs",
]
