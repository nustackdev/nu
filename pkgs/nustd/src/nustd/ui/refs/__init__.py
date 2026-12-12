"""nustd.ui Refs: layer 1, the widget kit as Refs.

Refs express any UI alone. A container Ref built with ``parent_ref=`` and
``props=`` is a whole container, and the address is a term, so computed keys
under one parent repeat a child as many times as there are keys::

    card = CardRef("card", parent_ref=page, props={"title": "Hosts"})
    row = RowRef(nu.Str("r") + nu.str(i), parent_ref=card)
    TextRef("name", parent_ref=row).set(name)

The Shapes in ``nustd.ui.shapes`` are layer 2, a declarative DSL over the
container Refs, and draw nothing a Ref could not.

Layout under ``refs/``:

- collections/: open-ended children, optional chrome. ``CollectionRef``
  (base, the counterpart of ``LeafRef``); container (``ContainerRef``, the page frame); flow (``ColumnRef``, ``RowRef``); grid (``GridRef``); line
  (``LineRef``); chrome (``CardRef``, ``TabsRef``, ``DialogRef``, ``AccordionRef``, ``FormRef``,
  ``FieldsetRef``, ``FieldRef``); disclosure (``CollapsibleRef``,
  ``PopoverRef``, ``DrawerRef``); page (``PageSectionRef``, ``NavListRef``);
  quote (``QuoteRef``); table (``TableRef``, a content table of places, ``t[r, c]``, and its
  ``TableRowRef``); and ``ListRef``, whose items are its plain strings and
  then any child node.
- leaves/: one thing drawn from props, never children. ``LeafRef`` (base);
  output (``HeadingRef``, ``TextRef``, ``LinkRef``,
  ``BadgeRef``, ``StatusDotRef``, ``KbdRef``, ``ShortcutRef``, ``AlertRef``,
  ``SeparatorRef``, ``EmptyStateRef``, ``StatRef``, ``ProgressRef``,
  ``GaugeRef``, ``JsonViewRef``); media (``ImageRef``, ``VideoRef``,
  ``AudioRef``, ``FileRef``);
  display (``AvatarRef``, ``BreadcrumbRef``, ``SkeletonRef``, ``SpinnerRef``,
  ``StatusPillRef``);
  page (``IconRef``, ``SpacerRef``, ``PageLinkRef``, ``NavLinkRef``);
  data_table (``DataTableRef`` and its row ops); tree (``TreeRef``); input (tab-owned:
  ``ButtonRef``, ``InputRef``, ``ToggleRef``, ..., plus ``MarkdownRef`` and
  ``CodeRef``, read-only by default and editable on request); and chart
  (``Chart``, one ECharts option, and typed builders over it: ``LineChart``,
  ``BarChart``, ``PieChart``, ``HeatmapChart``, ``Sparkline``, ...).
- structural.py: top-level leaves bound to non-render browser APIs (the
  page's History, ``document.title``). ``HistoryRef``, ``TitleRef``. ``encode_query`` / ``decode_query`` spell a query
  string the way the browser does.

Something is a container only when its children are open-ended user
composition. Fixed known parts are props on a leaf: a button's label and
icon are props, not children. Building a Ref with ``parent_ref=`` a leaf
raises ``TypeError``.

All names are re-exported flat here, so ``nustd.ui.refs.TextRef`` works
whichever module a widget actually lives in. The Shapes are re-exported too
(``nustd.ui.refs.Row`` has always worked). That is the one layering
exception, and it is why this module imports ``collections`` and ``leaves``
before ``nustd.ui.shapes``: the Shapes build on the container Refs, and
nothing under ``refs/`` imports a Shape.

Two conventions hold across the kit.

`_wire_type`: every Ref here declares the browser component it renders as.
It is an ordinary inherited ClassVar, so ``class Label(TextRef)`` reports
``TextRef`` without anyone walking anything, and an out-of-tree Ref that
ships its own component just declares its own. Shapes declare none: they
take their Ref's, so ``class Toolbar(Row)`` reports ``Row`` by way of
``RowRef``. The two abstract bases declare an empty one and never reach the
wire.

`set()`: a Ref with a single semantically primary value exposes `set()`
for it -- `TextRef.set(text)`, `SliderRef.set(n)`, `StatRef.set(value)` --
with the rest of what it can drive on `set_*` kwargs or `set_*` methods.
Having a primary value is the whole test, and most containers fail it:
Row, Column, Card, Fieldset and Tabs wrap their children and carry nothing
of their own, so they get no `set()`. Dialog has one anyway, and is not an
exception to the rule so much as the rule biting: open vs closed is the
thing a modal carries. ``ListRef.set(items)`` replaces its plain string
items, the value a string list carries.
"""

from __future__ import annotations

from nustd.ui.core import Ref, Section, SectionRef

from .collections import (
    AccordionRef,
    CardRef,
    CollapsibleRef,
    CollectionRef,
    ColumnRef,
    ContainerRef,
    DialogRef,
    DictCollectionRef,
    DrawerRef,
    FieldRef,
    FieldsetRef,
    FormRef,
    GridRef,
    InputGroupRef,
    LineRef,
    ListCollectionRef,
    ListRef,
    NavListRef,
    PageSectionRef,
    PopoverRef,
    QuoteRef,
    RowRef,
    ShapeCollectionRef,
    TableRef,
    TableRowRef,
    TabsRef,
)
from .collections.layout import SetChild
from .collections.order import (
    InsertItem,
    KeepItems,
    MoveItem,
    OrderItems,
    RemoveItem,
    TruncateItems,
)
from .leaves import (
    AlertRef,
    AreaChart,
    AudioRef,
    AutocompleteRef,
    AvatarRef,
    BadgeRef,
    BarChart,
    BoxplotChart,
    BreadcrumbRef,
    ButtonRef,
    CalendarHeatmapRef,
    CameraCaptureRef,
    CandlestickChart,
    Chart,
    CheckboxGroupRef,
    CheckboxRef,
    CodeRef,
    ColorPickerRef,
    DataTableRef,
    DatePickerRef,
    DateRangePickerRef,
    DateTimePickerRef,
    EmptyStateRef,
    FileGone,
    FileRef,
    FunnelChart,
    GaugeChart,
    GaugeRef,
    HeadingRef,
    HeatmapChart,
    Histogram,
    HtmlRef,
    IconPickerRef,
    IconRef,
    ImageRef,
    InlineEditRef,
    InputLeaf,
    InputRef,
    InsertRow,
    JsonViewRef,
    KbdRef,
    LeafRef,
    LineChart,
    LinkRef,
    MarkdownRef,
    MicCaptureRef,
    MultiSelectRef,
    NavLinkRef,
    NoFile,
    NumberInputRef,
    PageLinkRef,
    PieChart,
    ProgressRef,
    RadarChart,
    RadioGroupRef,
    RangeSliderRef,
    RelativeTimeRef,
    RemoveRows,
    SankeyChart,
    ScatterChart,
    SegmentedControlRef,
    SelectRef,
    SeparatorRef,
    SetOrder,
    SetRow,
    ShortcutRef,
    SkeletonRef,
    SketchBoardRef,
    SliderRef,
    SpacerRef,
    Sparkline,
    SpinnerRef,
    StatRef,
    StatusDotRef,
    StatusPillRef,
    StatusSquaresRef,
    SunburstChart,
    SwitchRef,
    TagInputRef,
    TextAreaRef,
    TextRef,
    TimelineRef,
    TimePickerRef,
    ToggleRef,
    TreemapChart,
    TreeRef,
    UploadCanceled,
    UploadedFileRef,
    UploadError,
    UploadFailed,
    UploadFileRef,
    UploadFilesRef,
    UploadNoSpace,
    UploadRefused,
    UploadTooLarge,
    VideoRef,
    WaterfallRef,
)
from .query import decode_query, encode_query
from .structural import (
    HistoryRef,
    PathChanged,
    ReadEntry,
    RoutePath,
    TitleRef,
    trim_slash,
)


# isort: split
# Layer 2 last, after every Ref it builds on (see the module docstring).
from nustd.ui.shapes import (
    Accordion,
    Card,
    Collapsible,
    Column,
    Container,
    Dialog,
    Drawer,
    Field,
    Fieldset,
    Form,
    Grid,
    InputGroup,
    Line,
    List,
    NavList,
    PageSection,
    Popover,
    Quote,
    Row,
    Tabs,
)


__all__ = [
    "Accordion",
    "AccordionRef",
    "AlertRef",
    "AreaChart",
    "AudioRef",
    "AutocompleteRef",
    "AvatarRef",
    "BadgeRef",
    "BarChart",
    "BoxplotChart",
    "BreadcrumbRef",
    "ButtonRef",
    "CalendarHeatmapRef",
    "CameraCaptureRef",
    "CandlestickChart",
    "Card",
    "CardRef",
    "Chart",
    "CheckboxGroupRef",
    "CheckboxRef",
    "CodeRef",
    "Collapsible",
    "CollapsibleRef",
    "CollectionRef",
    "ColorPickerRef",
    "Column",
    "ColumnRef",
    "Container",
    "ContainerRef",
    "DataTableRef",
    "DatePickerRef",
    "DateRangePickerRef",
    "DateTimePickerRef",
    "Dialog",
    "DialogRef",
    "DictCollectionRef",
    "Drawer",
    "DrawerRef",
    "EmptyStateRef",
    "Field",
    "FieldRef",
    "Fieldset",
    "FieldsetRef",
    "FileGone",
    "FileRef",
    "Form",
    "FormRef",
    "FunnelChart",
    "GaugeChart",
    "GaugeRef",
    "Grid",
    "GridRef",
    "HeadingRef",
    "HeatmapChart",
    "Histogram",
    "HistoryRef",
    "HtmlRef",
    "IconPickerRef",
    "IconRef",
    "ImageRef",
    "InlineEditRef",
    "InputGroup",
    "InputGroupRef",
    "InputLeaf",
    "InputRef",
    "InsertItem",
    "InsertRow",
    "JsonViewRef",
    "KbdRef",
    "KeepItems",
    "LeafRef",
    "Line",
    "LineChart",
    "LineRef",
    "LinkRef",
    "List",
    "ListCollectionRef",
    "ListRef",
    "MarkdownRef",
    "MicCaptureRef",
    "MoveItem",
    "MultiSelectRef",
    "NavLinkRef",
    "NavList",
    "NavListRef",
    "NoFile",
    "NumberInputRef",
    "OrderItems",
    "PageLinkRef",
    "PageSection",
    "PageSectionRef",
    "PathChanged",
    "PieChart",
    "Popover",
    "PopoverRef",
    "ProgressRef",
    "Quote",
    "QuoteRef",
    "RadarChart",
    "RadioGroupRef",
    "RangeSliderRef",
    "ReadEntry",
    "Ref",
    "RelativeTimeRef",
    "RemoveItem",
    "RemoveRows",
    "RoutePath",
    "Row",
    "RowRef",
    "SankeyChart",
    "ScatterChart",
    "Section",
    "SectionRef",
    "SegmentedControlRef",
    "SelectRef",
    "SeparatorRef",
    "SetChild",
    "SetOrder",
    "SetRow",
    "ShapeCollectionRef",
    "ShortcutRef",
    "SkeletonRef",
    "SketchBoardRef",
    "SliderRef",
    "SpacerRef",
    "Sparkline",
    "SpinnerRef",
    "StatRef",
    "StatusDotRef",
    "StatusPillRef",
    "StatusSquaresRef",
    "SunburstChart",
    "SwitchRef",
    "TableRef",
    "TableRowRef",
    "Tabs",
    "TabsRef",
    "TagInputRef",
    "TextAreaRef",
    "TextRef",
    "TimePickerRef",
    "TimelineRef",
    "TitleRef",
    "ToggleRef",
    "TreeRef",
    "TreemapChart",
    "TruncateItems",
    "UploadCanceled",
    "UploadError",
    "UploadFailed",
    "UploadFileRef",
    "UploadFilesRef",
    "UploadNoSpace",
    "UploadRefused",
    "UploadTooLarge",
    "UploadedFileRef",
    "VideoRef",
    "WaterfallRef",
    "decode_query",
    "encode_query",
    "trim_slash",
]
