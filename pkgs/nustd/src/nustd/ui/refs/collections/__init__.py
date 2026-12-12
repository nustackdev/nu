"""Collection Refs: layer 1 layout. Flat re-exports of every Ref that holds children.

- base:   CollectionRef, the abstract base (the counterpart of LeafRef), and
          the kinds: DictCollectionRef, ListCollectionRef, ShapeCollectionRef.
- container: ContainerRef, the page frame.
- flow:   ColumnRef, RowRef.
- grid:   GridRef, equal cells row after row.
- input_group: InputGroupRef, a field and the buttons that act on it.
- line:   LineRef, children that run inline like a paragraph.
- chrome: CardRef, TabsRef, DialogRef, AccordionRef, FormRef, FieldsetRef,
          FieldRef.
- disclosure: CollapsibleRef, PopoverRef, DrawerRef.
- list:   ListRef, string items first, then any child as an item.
- quote:  QuoteRef, a header line over a body, drawn as quoted.
- page:   PageSectionRef (a titled part of a page), NavListRef (a sidebar
          list or a top bar).
- table:  TableRef, a content table of places, t[r, c]; TableRowRef, one row.
- layout: the four layers every container speaks, and the per child maps.
- order:  the ordering ops of Row, Column, a flowing Grid and List.
- columns: the column record both tables take.
"""

from .base import CollectionRef, DictCollectionRef, ListCollectionRef, ShapeCollectionRef
from .chrome import AccordionRef, CardRef, DialogRef, FieldRef, FieldsetRef, FormRef, TabsRef
from .container import ContainerRef
from .disclosure import CollapsibleRef, DrawerRef, PopoverRef
from .flow import ColumnRef, RowRef
from .grid import GridRef
from .input_group import InputGroupRef
from .line import LineRef
from .list import ListRef
from .page import NavListRef, PageSectionRef
from .quote import QuoteRef
from .table import TableRef, TableRowRef


__all__ = [
    "AccordionRef",
    "CardRef",
    "CollapsibleRef",
    "CollectionRef",
    "ColumnRef",
    "ContainerRef",
    "DialogRef",
    "DictCollectionRef",
    "DrawerRef",
    "FieldRef",
    "FieldsetRef",
    "FormRef",
    "GridRef",
    "InputGroupRef",
    "LineRef",
    "ListCollectionRef",
    "ListRef",
    "NavListRef",
    "PageSectionRef",
    "PopoverRef",
    "QuoteRef",
    "RowRef",
    "ShapeCollectionRef",
    "TableRef",
    "TableRowRef",
    "TabsRef",
]
