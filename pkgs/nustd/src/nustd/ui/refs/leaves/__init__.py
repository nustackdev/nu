"""Leaf Refs: layer 1 content, inputs and collections. Flat re-exports.

- base:   LeafRef, the abstract base.
- output: server-owned sinks (Heading, Text, Html, Link, Kbd, Shortcut,
          RelativeTime, JsonView, Alert, Badge, StatusDot, StatusPill,
          StatusSquares, EmptyState, Skeleton, Spinner, Progress, Gauge,
          Stat, CalendarHeatmap, Separator, Avatar, Breadcrumb).
- page:   page furniture (Icon, Spacer, PageLink, NavLink).
- data_table:  DataTableRef and its row ops.
- tree:   TreeRef.
- waterfall: WaterfallRef.
- timeline: TimelineRef.
- media:  ImageRef, VideoRef and AudioRef, played with the kit transport, and
          FileRef, any other file as a row.
- choice: SegmentedControl, CheckboxGroup, MultiSelect, Autocomplete.
- input:  tab-owned inputs (Toggle among them), plus MarkdownRef and CodeRef.
- range:  RangeSliderRef, a two-thumb slider.
- color:  ColorPickerRef.
- icon_picker: IconPickerRef, an icon (lucide glyph or emoji) as a stored string.
- inline_edit: InlineEditRef, text that edits in place.
- upload: UploadFile, UploadFiles and the entry UploadedFile, picked files
          read on demand, plus the upload errors from nustd.ui.uploads.
- capture: MicCapture and CameraCapture, takes recorded in the browser and
          read on demand as uploads are.
- chart:  Chart, an ECharts option, and the typed builders over it
          (LineChart, BarChart, PieChart, HeatmapChart, ...).
"""

from nustd.ui.uploads.errors import (
    FileGone,
    NoFile,
    UploadCanceled,
    UploadError,
    UploadFailed,
    UploadNoSpace,
    UploadRefused,
    UploadTooLarge,
)

from .base import LeafRef
from .capture import CameraCaptureRef, MicCaptureRef
from .chart import (
    AreaChart,
    BarChart,
    BoxplotChart,
    CandlestickChart,
    Chart,
    FunnelChart,
    GaugeChart,
    HeatmapChart,
    Histogram,
    LineChart,
    PieChart,
    RadarChart,
    SankeyChart,
    ScatterChart,
    Sparkline,
    SunburstChart,
    TreemapChart,
)
from .choice import (
    AutocompleteRef,
    CheckboxGroupRef,
    MultiSelectRef,
    SegmentedControlRef,
)
from .color import ColorPickerRef
from .data_table import DataTableRef, InsertRow, RemoveRows, SetOrder, SetRow
from .icon_picker import IconPickerRef
from .inline_edit import InlineEditRef
from .input import (
    ButtonRef,
    CheckboxRef,
    CodeRef,
    DatePickerRef,
    InputLeaf,
    InputRef,
    MarkdownRef,
    NumberInputRef,
    RadioGroupRef,
    SelectRef,
    SketchBoardRef,
    SliderRef,
    SwitchRef,
    TagInputRef,
    TextAreaRef,
    ToggleRef,
)
from .media import AudioRef, FileRef, ImageRef, VideoRef
from .output import (
    AlertRef,
    AvatarRef,
    BadgeRef,
    BreadcrumbRef,
    CalendarHeatmapRef,
    EmptyStateRef,
    GaugeRef,
    HeadingRef,
    HtmlRef,
    JsonViewRef,
    KbdRef,
    LinkRef,
    ProgressRef,
    RelativeTimeRef,
    SeparatorRef,
    ShortcutRef,
    SkeletonRef,
    SpinnerRef,
    StatRef,
    StatusDotRef,
    StatusPillRef,
    StatusSquaresRef,
    TextRef,
)
from .page import IconRef, NavLinkRef, PageLinkRef, SpacerRef
from .range import RangeSliderRef
from .time import DateRangePickerRef, DateTimePickerRef, TimePickerRef
from .timeline import TimelineRef
from .tree import TreeRef
from .upload import UploadedFileRef, UploadFileRef, UploadFilesRef
from .waterfall import WaterfallRef


__all__ = [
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
    "Chart",
    "CheckboxGroupRef",
    "CheckboxRef",
    "CodeRef",
    "ColorPickerRef",
    "DataTableRef",
    "DatePickerRef",
    "DateRangePickerRef",
    "DateTimePickerRef",
    "EmptyStateRef",
    "FileGone",
    "FileRef",
    "FunnelChart",
    "GaugeChart",
    "GaugeRef",
    "HeadingRef",
    "HeatmapChart",
    "Histogram",
    "HtmlRef",
    "IconPickerRef",
    "IconRef",
    "ImageRef",
    "InlineEditRef",
    "InputLeaf",
    "InputRef",
    "InsertRow",
    "JsonViewRef",
    "KbdRef",
    "LeafRef",
    "LineChart",
    "LinkRef",
    "MarkdownRef",
    "MicCaptureRef",
    "MultiSelectRef",
    "NavLinkRef",
    "NoFile",
    "NumberInputRef",
    "PageLinkRef",
    "PieChart",
    "ProgressRef",
    "RadarChart",
    "RadioGroupRef",
    "RangeSliderRef",
    "RelativeTimeRef",
    "RemoveRows",
    "SankeyChart",
    "ScatterChart",
    "SegmentedControlRef",
    "SelectRef",
    "SeparatorRef",
    "SetOrder",
    "SetRow",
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
    "TagInputRef",
    "TextAreaRef",
    "TextRef",
    "TimePickerRef",
    "TimelineRef",
    "ToggleRef",
    "TreeRef",
    "TreemapChart",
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
]
