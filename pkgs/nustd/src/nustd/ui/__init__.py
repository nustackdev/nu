"""nustd.ui -- component fabric.

Layout under ``src/nustd/ui/``:

- ``lens/``   -- the Shape lens: ``LensRef``, the walk that turns a Shape and
                 a cursor into columns, and ``browse`` to assemble the two.
- ``table/``  -- ``sync``: a ``DataTableRef`` kept equal to a kv store, live
                 across tabs, and ``Row``, the stored row it reads.
- ``core/``   -- host-independent UI fabric: ``Ref``, ``Section`` /
                 ``SectionRef``, abstract ``Session`` / ``Subscription``,
                 wire ``Frame`` + interactions (``Send`` / ``Write`` /
                 ``Append`` / ``Remove`` / ``Init`` / ``Hide`` / ``Display`` /
                 ``Changed``). Reusable by any host.
- ``refs/``   -- layer 1, the widget kit as Refs: ``collections/`` (Column,
                 Row, Card, Table, ...: open-ended children) and ``leaves/``
                 (Text, Button, DataTable, charts, ...: drawn from props, no
                 children).
                 Any UI can be built from these alone. Depends only on core.
- ``shapes/`` -- layer 2, a declarative DSL over the container Refs: one
                 ``Section`` per container (``Row``, ``Card``, ...) that points
                 ``_ref_cls`` at its Ref and adds named child slots.
- ``uploads/`` -- the program side of a picked file: each tab's view, the
                 reads and commands the upload refs hand out, their errors.
- ``hosting/`` -- what a host (nudle, nuspace's web) wires around the
                 program: the upload area, its intake route, the per-tab
                 view. The only part of ``nustd.ui`` that knows a ws server,
                 imported by the host, never by this package.
- ``flows.py`` -- the terms a program is framed by: ``boot`` (start the
                 tab's tree over, bring the given Refs up in order) and
                 ``route`` (run the branch the page's pathname names).
- ``nudle/``  -- the browser host: the ``serve`` preset that assembles a
                 whole tree, and the config route for the browser's launch
                 ping. It decides nothing about what shows: the program
                 draws everything, pages and navs included.

The uvicorn lifecycle, the book of live connections and the per-connection
fold live in ``nustd.ws_server``, which knows nothing about ui.

The browser half is not in this package. It lives in the repo's npm workspace
at ``pkgs/ts`` (``ui-core``, ``ui-kit``, and the ``nudle`` Vite app), and its
compiled bundle ships as the separate ``nudle`` wheel.

The public entry is ``nustd.ui`` itself: the core fabric, the widget kit, the
Shapes, the program flows and the nudle host names are re-exported flat, so one ``import nustd.ui`` reaches
everything a UI program spells. The lens is the exception and stays whole
behind ``nustd.ui.lens``, ``LensRef`` included: it is a subsystem rather than
a widget, and a surface split between two names is worse than one more dot.

**The host half loads on first use.** Building Refs and serving them are two
different jobs and only one of them needs a web server: ``nudle`` reaches
starlette through its routes and the server that boots uvicorn, and that was
most of what ``import nustd.ui`` cost. Plenty of processes only ever build Refs. The
case that made this worth doing is a worker drawing on a connection it holds
a proxy to: it pays the import on every launch and serves nothing, ever. So
``nudle`` and ``serve`` come through ``__getattr__`` below, and naming either
loads the host with its server, which is what somebody naming them is asking
for.
"""

from __future__ import annotations

import importlib
from typing import TYPE_CHECKING

from . import core, flows, lens, refs, shapes, table, uploads
from .core import (
    ACTION,
    ANY,
    CHANGE,
    CLICK,
    DISMISS,
    EVENT,
    INPUT,
    SELECT,
    SUBMIT,
    Changes,
    Emits,
    Frame,
    ItemRef,
    Moves,
    Readable,
    Ref,
    Section,
    SectionRef,
    Session,
    Submits,
    Subscription,
    WsSession,
    events,
)
from .core.interactions import (
    Append,
    Changed,
    Clear,
    Display,
    Hide,
    Init,
    ReadField,
    Remove,
    Send,
    Write,
)
from .flows import boot, route
from .refs import (
    Accordion,
    AccordionRef,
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
    Card,
    CardRef,
    Chart,
    CheckboxGroupRef,
    CheckboxRef,
    CodeRef,
    Collapsible,
    CollapsibleRef,
    CollectionRef,
    ColorPickerRef,
    Column,
    ColumnRef,
    Container,
    ContainerRef,
    DataTableRef,
    DatePickerRef,
    DateRangePickerRef,
    DateTimePickerRef,
    Dialog,
    DialogRef,
    DictCollectionRef,
    Drawer,
    DrawerRef,
    EmptyStateRef,
    Field,
    FieldRef,
    Fieldset,
    FieldsetRef,
    FileGone,
    FileRef,
    Form,
    FormRef,
    FunnelChart,
    GaugeChart,
    GaugeRef,
    Grid,
    GridRef,
    HeadingRef,
    HeatmapChart,
    Histogram,
    HistoryRef,
    HtmlRef,
    IconPickerRef,
    IconRef,
    ImageRef,
    InlineEditRef,
    InputGroup,
    InputGroupRef,
    InputLeaf,
    InputRef,
    InsertItem,
    InsertRow,
    JsonViewRef,
    KbdRef,
    KeepItems,
    LeafRef,
    Line,
    LineChart,
    LineRef,
    LinkRef,
    List,
    ListCollectionRef,
    ListRef,
    MarkdownRef,
    MicCaptureRef,
    MoveItem,
    MultiSelectRef,
    NavLinkRef,
    NavList,
    NavListRef,
    NoFile,
    NumberInputRef,
    OrderItems,
    PageLinkRef,
    PageSection,
    PageSectionRef,
    PieChart,
    Popover,
    PopoverRef,
    ProgressRef,
    Quote,
    QuoteRef,
    RadarChart,
    RadioGroupRef,
    RangeSliderRef,
    RelativeTimeRef,
    RemoveItem,
    RemoveRows,
    Row,
    RowRef,
    SankeyChart,
    ScatterChart,
    SegmentedControlRef,
    SelectRef,
    SeparatorRef,
    SetChild,
    SetOrder,
    SetRow,
    ShapeCollectionRef,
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
    TableRef,
    TableRowRef,
    Tabs,
    TabsRef,
    TagInputRef,
    TextAreaRef,
    TextRef,
    TimelineRef,
    TimePickerRef,
    TitleRef,
    ToggleRef,
    TreemapChart,
    TreeRef,
    TruncateItems,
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
    decode_query,
    encode_query,
)


# The host half, handed to IDEs and type-checkers as the real thing, so
# ``nustd.ui.serve`` resolves statically with completion and go-to-definition
# despite never being bound at import time.
if TYPE_CHECKING:
    from . import nudle
    from .nudle import serve


#: Every name the host half contributes, and the module each one is in.
#: ``nudle`` maps to itself: the package is one of the names.
_LAZY = {
    "nudle": ".nudle",
    "serve": ".nudle",
}


def __getattr__(name: str) -> object:
    """One host name, imported by the first access that asks for it.

    Cached into the module's own globals on the way out, so the import and
    this lookup are both paid once. Anything not the host's is the ordinary
    ``AttributeError``, unchanged.
    """
    where = _LAZY.get(name)
    if where is None:
        msg = f"module {__name__!r} has no attribute {name!r}"
        raise AttributeError(msg)
    module = importlib.import_module(where, __name__)
    value = module if name == "nudle" else getattr(module, name)
    globals()[name] = value
    return value


def __dir__() -> list[str]:
    """Everything reachable here, whether or not it has been loaded yet."""
    return sorted({*globals(), *_LAZY})


__all__ = [
    "ACTION",
    "ANY",
    "CHANGE",
    "CLICK",
    "DISMISS",
    "EVENT",
    "INPUT",
    "SELECT",
    "SUBMIT",
    "Accordion",
    "AccordionRef",
    "AlertRef",
    "Append",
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
    "Changed",
    "Changes",
    "Chart",
    "CheckboxGroupRef",
    "CheckboxRef",
    "Clear",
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
    "Display",
    "Drawer",
    "DrawerRef",
    "Emits",
    "EmptyStateRef",
    "Field",
    "FieldRef",
    "Fieldset",
    "FieldsetRef",
    "FileGone",
    "FileRef",
    "Form",
    "FormRef",
    "Frame",
    "FunnelChart",
    "GaugeChart",
    "GaugeRef",
    "Grid",
    "GridRef",
    "HeadingRef",
    "HeatmapChart",
    "Hide",
    "Histogram",
    "HistoryRef",
    "HtmlRef",
    "IconPickerRef",
    "IconRef",
    "ImageRef",
    "Init",
    "InlineEditRef",
    "InputGroup",
    "InputGroupRef",
    "InputLeaf",
    "InputRef",
    "InsertItem",
    "InsertRow",
    "ItemRef",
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
    "Moves",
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
    "PieChart",
    "Popover",
    "PopoverRef",
    "ProgressRef",
    "Quote",
    "QuoteRef",
    "RadarChart",
    "RadioGroupRef",
    "RangeSliderRef",
    "ReadField",
    "Readable",
    "Ref",
    "RelativeTimeRef",
    "Remove",
    "RemoveItem",
    "RemoveRows",
    "Row",
    "RowRef",
    "SankeyChart",
    "ScatterChart",
    "Section",
    "SectionRef",
    "SegmentedControlRef",
    "SelectRef",
    "Send",
    "SeparatorRef",
    "Session",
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
    "Submits",
    "Subscription",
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
    "Write",
    "WsSession",
    "boot",
    "core",
    "decode_query",
    "encode_query",
    "events",
    "flows",
    "lens",
    "nudle",
    "refs",
    "route",
    "serve",
    "shapes",
    "table",
    "uploads",
]
