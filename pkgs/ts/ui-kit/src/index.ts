// Public entry for @nustackdev/ui-kit.
//
// The kit ships these surfaces:
//   - `.`        : components that work on desktop and phone, grouped below by
//                  family (the same groups as src/components/<group>), plus
//                  the tree store bindings and the shared lib hooks
//   - `./touch`  : touch-only parts (the bottom sheet, Screen, Pager, phone chrome)
//   - `./tree`   : the tree store bindings, registry and NodeView
//   - `./nodes`  : every node type the kit registers (import for the side effect)
//
// Tokens live in ./index.css, the Tailwind theme, `scrollbar-none` and
// `scrollbar-thin` in ./theme.css. Both compile into dist/styles.css, which
// consumers import separately as `@nustackdev/ui-kit/styles`.

// actions

export { Button, buttonVariants } from "./components/actions/button";
export { CopyButton } from "./components/actions/copy-button";
export { IconButton, iconButtonVariants } from "./components/actions/icon-button";
export { Toggle, toggleVariants } from "./components/actions/toggle";

// inputs

export {
	Field,
	FieldContext,
	FieldError,
	FieldHelp,
	type FieldProps,
	type FieldState,
	Label,
	type LabelProps,
	useFieldControl,
} from "./components/inputs/field";
export { InlineEdit, type InlineEditProps } from "./components/inputs/inline-edit";
export { Input, inputVariants } from "./components/inputs/input";
export {
	InputAffix,
	type InputAffixProps,
	PasswordInput,
	type PasswordInputProps,
	SearchInput,
	type SearchInputProps,
} from "./components/inputs/input-affix";
export { InputGroup } from "./components/inputs/input-group";
export { NumberInput, numberInputVariants } from "./components/inputs/number-input";
export { TagInput, tagInputVariants } from "./components/inputs/tag-input";
export { TextArea, textAreaVariants } from "./components/inputs/text-area";

// choice

export { Autocomplete, type AutocompleteProps } from "./components/choice/autocomplete";
export { Checkbox, checkboxVariants } from "./components/choice/checkbox";
export { CheckboxGroup, type CheckboxGroupProps } from "./components/choice/checkbox-group";
export {
	Combobox,
	ComboboxContent,
	ComboboxEmpty,
	ComboboxGroup,
	ComboboxInput,
	ComboboxItem,
	ComboboxList,
	ComboboxTrigger,
} from "./components/choice/combobox";
export { MultiSelect, type MultiSelectProps } from "./components/choice/multi-select";
export { type ChoiceOption, toggleOption } from "./components/choice/option";
export {
	RadioGroup,
	RadioGroupItem,
	radioGroupItemVariants,
} from "./components/choice/radio-group";
export {
	SegmentedControl,
	SegmentedControlItem,
	type SegmentedControlItemProps,
	type SegmentedControlProps,
	segmentedControlVariants,
	segmentedItemVariants,
} from "./components/choice/segmented-control";
export {
	Select,
	SelectContent,
	SelectGroup,
	SelectItem,
	SelectLabel,
	SelectSeparator,
	SelectTrigger,
	SelectValue,
} from "./components/choice/select";
export { Switch, switchVariants } from "./components/choice/switch";

// pickers

export { ColorPicker, type ColorPickerProps } from "./components/pickers/color-picker";
export { DatePicker, type DatePickerProps } from "./components/pickers/date-picker";
export {
	DateRangePicker,
	type DateRangePickerProps,
} from "./components/pickers/date-range-picker";
export {
	DateTimePicker,
	type DateTimePickerProps,
} from "./components/pickers/date-time-picker";
export {
	IconPicker,
	IconPickerContent,
	type IconPickerContentProps,
	IconPickerField,
	type IconPickerFieldProps,
	type IconPickerProps,
} from "./components/pickers/icon-picker";
export type { IconKind } from "./components/pickers/icon-picker-model";
export {
	Slider,
	type SliderMark,
	type SliderProps,
	type SliderRange,
	sliderVariants,
} from "./components/pickers/slider";
export { TimePicker, type TimePickerProps } from "./components/pickers/time-picker";

// capture

export {
	FileInput,
	type FileInputFile,
	type FileInputProps,
	fileInputFrameVariants,
	fileInputVariants,
} from "./components/capture/file-input";
export { FileRow, type FileRowProps, type FileState } from "./components/capture/file-row";
export { SketchBoard, type SketchBoardProps } from "./components/capture/sketch-board";
export type {
	SketchControl,
	SketchDefaults,
	SketchElement,
	SketchPoint,
	SketchTool,
} from "./components/capture/sketch-board-model";

// content

export { Code, type CodeProps } from "./components/content/code";
export { Heading, headingVariants } from "./components/content/heading";
export { Html, type HtmlProps } from "./components/content/html";
export { JsonView } from "./components/content/json-view";
export { Kbd, type KbdProps, kbdVariants } from "./components/content/kbd";
export {
	List,
	ListItem,
	type ListProps,
	type ListVariant,
	listVariants,
} from "./components/content/list";
export { Markdown, type MarkdownProps } from "./components/content/markdown";
export { Quote, QuoteContent, QuoteHeader } from "./components/content/quote";
export {
	formatAbsolute,
	formatRelativeTime,
	RelativeTime,
	type RelativeTimeMode,
	type RelativeTimeProps,
} from "./components/content/relative-time";
export { Shortcut, type ShortcutProps } from "./components/content/shortcut";
export { Text, textVariants } from "./components/content/text";

// status

export {
	Alert,
	AlertDescription,
	AlertIcon,
	AlertTitle,
	alertVariants,
} from "./components/status/alert";
export { Badge, badgeVariants } from "./components/status/badge";
export { ErrorBoundary } from "./components/status/ErrorBoundary";
export { EmptyState, emptyStateVariants } from "./components/status/empty-state";
export { Gauge, gaugeVariants } from "./components/status/gauge";
export { Progress, progressVariants } from "./components/status/progress";
export { Skeleton, type SkeletonProps } from "./components/status/skeleton";
export { Spinner, spinnerVariants } from "./components/status/spinner";
export { Stat, StatDelta, StatLabel, StatValue } from "./components/status/stat";
export { StatusDot, statusDotVariants } from "./components/status/status-dot";
export { StatusPill, statusPillVariants } from "./components/status/status-pill";
export {
	type StatusSquareCounts,
	StatusSquares,
	type StatusSquaresProps,
	type StatusSquaresTotal,
	type StatusSquareTone,
} from "./components/status/status-squares";
export {
	dismissToast,
	Toast,
	type ToastAction,
	type ToastEntry,
	Toaster,
	type ToasterProps,
	type ToastOptions,
	type ToastProps,
	type ToastTone,
	toast,
	useToasts,
} from "./components/status/toast";
export { STATUS_TONES, type StatusTone } from "./components/status/tone";

// data

export {
	CalendarHeatmap,
	type CalendarHeatmapProps,
	type CalendarHeatmapTone,
} from "./components/data/calendar-heatmap";
export type {
	CalendarHeatmapValue,
	CalendarHeatmapValues,
	CalendarHeatmapWeekStart,
} from "./components/data/calendar-heatmap-model";
export {
	Chart,
	type ChartClick,
	type ChartHandle,
	type ChartOption,
	type ChartProps,
} from "./components/data/chart";
export {
	DataTable,
	type DataTableColumn,
	type DataTableEdit,
	type DataTableHandle,
	type DataTableKind,
	type DataTableProps,
	type DataTableRow,
	type DataTableSort,
} from "./components/data/data-table";
export {
	Table,
	TableBody,
	TableCaption,
	TableCell,
	TableFooter,
	TableHead,
	TableHeader,
	TableRow,
	tableVariants,
} from "./components/data/table";
export {
	Timeline,
	type TimelineAxis,
	type TimelineItem,
	type TimelineLane,
	type TimelineLayout,
	TimelineLegend,
	type TimelineLegendProps,
	type TimelineMark,
	type TimelineProps,
	type TimelineTone,
} from "./components/data/timeline";
export {
	Tree,
	type TreeHandle,
	TreeItem,
	type TreeItemProps,
	type TreeItemState,
	type TreeProps,
} from "./components/data/tree";
export type { TreeMove, TreeRow, TreeSource } from "./components/data/tree-model";
export { Waterfall, type WaterfallProps } from "./components/data/waterfall";
export type { WaterfallSpan, WaterfallTone } from "./components/data/waterfall-model";

// layout

export {
	Accordion,
	AccordionContent,
	AccordionItem,
	AccordionTrigger,
} from "./components/layout/accordion";
export {
	Card,
	CardAction,
	CardContent,
	CardDescription,
	CardFooter,
	CardHeader,
	type CardHeaderProps,
	CardTitle,
	cardVariants,
} from "./components/layout/card";
export {
	Collapsible,
	CollapsibleContent,
	CollapsibleTrigger,
} from "./components/layout/collapsible";
export { Container, type ContainerProps, type PageWidth } from "./components/layout/container";
export {
	Grid,
	type GridProps,
} from "./components/layout/grid";
export { Line, type LineProps } from "./components/layout/line";
export {
	ResizableHandle,
	type ResizableHandleProps,
	type ResizableOrientation,
	type ResizableOverflow,
	ResizablePanel,
	ResizablePanelGroup,
	type ResizablePanelGroupHandle,
	type ResizablePanelGroupProps,
	type ResizablePanelProps,
	type ResizableSize,
} from "./components/layout/resizable";
export {
	ScrollArea,
	type ScrollAreaOrientation,
	type ScrollAreaProps,
} from "./components/layout/scroll-area";
export { Section, sectionVariants } from "./components/layout/section";
export { Separator } from "./components/layout/separator";
export {
	type ScrollToKeyOptions,
	WindowedList,
	type WindowedListHandle,
	type WindowedListProps,
} from "./components/layout/windowed-list";

// nav

export type { BreadcrumbItemProps } from "./components/nav/breadcrumb";
export {
	Breadcrumb,
	BreadcrumbEllipsis,
	BreadcrumbItem,
	BreadcrumbLink,
	BreadcrumbList,
	BreadcrumbPage,
	BreadcrumbSeparator,
} from "./components/nav/breadcrumb";
export { NavLink, navLinkVariants } from "./components/nav/nav-link";
export { PageLink, type PageLinkProps, pageLinkVariants } from "./components/nav/page-link";
export {
	Tabs,
	TabsContent,
	TabsList,
	TabsTrigger,
	tabsListVariants,
} from "./components/nav/tabs";

// media

export { Audio, type AudioProps } from "./components/media/audio";
export { Avatar, AvatarFallback, AvatarImage } from "./components/media/avatar";
export { File, type FileProps } from "./components/media/file";
export {
	Icon,
	type IconProps,
	type IconSize,
	type IconSource,
	type IconTone,
	iconFrameVariants,
	iconVariants,
} from "./components/media/icon";
export {
	formatIcon,
	GRICON_PREFIX,
	type IconValue,
	normalizeIcon,
	parseIcon,
} from "./components/media/icon-value";
export { Image } from "./components/media/image";
export { ImageViewer, type ImageViewerProps } from "./components/media/image-viewer";
export {
	MediaControls,
	type MediaControlsProps,
	MediaFullscreenButton,
	MediaPlayButton,
	MediaRate,
	MediaTime,
	MediaVolume,
	Scrubber,
	type ScrubberProps,
	type ScrubTrackState,
} from "./components/media/media-controls";
export { Video, type VideoProps } from "./components/media/video";

// overlays
//
// Tier 1 of the overlay hierarchy: both devices, one API, each knows its
// phone form (`./touch` holds what they turn into).
//   anchored  Popover, DropdownMenu, ContextMenu, Tooltip (`overflow` mode)
//   modal     Dialog, CommandPalette
//   edge      Drawer
// The parts behind them (surface, menu rows, behavior) stay internal, in
// components/overlays/parts. The recipes out are for a hand-built list (a
// slash menu over an editor) that cannot be a menu or a palette:
// `commandSurfaceClasses` for its panel, `menuItemVariants` (size `command`)
// for its rows and `menuLabelVariants` for its group labels.

export {
	CommandEmpty,
	CommandGroup,
	CommandInput,
	CommandItem,
	CommandList,
	CommandPalette,
	CommandSeparator,
	CommandShortcut,
	commandSurfaceClasses,
	useCommandPaletteHotkey,
} from "./components/overlays/command-palette";
export {
	ContextMenu,
	ContextMenuCheckboxItem,
	ContextMenuContent,
	type ContextMenuContentProps,
	ContextMenuDetail,
	ContextMenuDetails,
	ContextMenuGroup,
	ContextMenuItem,
	ContextMenuLabel,
	type ContextMenuProps,
	ContextMenuRadioGroup,
	ContextMenuRadioItem,
	ContextMenuSeparator,
	ContextMenuShortcut,
	ContextMenuSub,
	ContextMenuSubContent,
	ContextMenuSubTrigger,
	ContextMenuTrigger,
} from "./components/overlays/context-menu";
export {
	Dialog,
	DialogClose,
	DialogContent,
	type DialogContentProps,
	DialogDescription,
	DialogFooter,
	DialogHeader,
	type DialogProps,
	DialogTitle,
	DialogTitleBox,
	DialogTrigger,
} from "./components/overlays/dialog";
export {
	Drawer,
	DrawerClose,
	DrawerContent,
	type DrawerContentProps,
	DrawerDescription,
	DrawerFooter,
	DrawerHeader,
	type DrawerProps,
	type DrawerSide,
	DrawerTitle,
	DrawerTitleBox,
	DrawerTrigger,
} from "./components/overlays/drawer";
export {
	DropdownMenu,
	DropdownMenuCheckboxItem,
	DropdownMenuContent,
	type DropdownMenuContentProps,
	DropdownMenuDetail,
	DropdownMenuDetails,
	DropdownMenuGroup,
	DropdownMenuItem,
	DropdownMenuLabel,
	type DropdownMenuProps,
	DropdownMenuRadioGroup,
	DropdownMenuRadioItem,
	DropdownMenuSeparator,
	DropdownMenuShortcut,
	DropdownMenuSub,
	DropdownMenuSubContent,
	DropdownMenuSubTrigger,
	DropdownMenuTrigger,
} from "./components/overlays/dropdown-menu";
export {
	type MenuItemVariantProps,
	menuItemVariants,
	menuLabelVariants,
} from "./components/overlays/parts/menu";
export {
	Popover,
	PopoverAnchor,
	PopoverArrow,
	PopoverClose,
	PopoverContent,
	type PopoverContentProps,
	type PopoverProps,
	PopoverTrigger,
} from "./components/overlays/popover";
export {
	Tooltip,
	TooltipContent,
	type TooltipProps,
	TooltipProvider,
	TooltipTrigger,
} from "./components/overlays/tooltip";

// windows
//
// Tray: persistent windows, not an overlay. On a desktop a bar and windows
// laid out by mode; on a phone a bar above the BottomBar whose items open a
// tray as a Screen. Only the front tray is live on a phone (`runningTrays`).

export {
	Tray,
	TrayActions,
	type TrayBounds,
	type TrayChange,
	TrayClose,
	TrayContent,
	type TrayDrag,
	type TrayDrop,
	TrayHeader,
	type TrayHeaderProps,
	TrayMenu,
	type TrayMenuProps,
	type TrayProps,
	type TraySnap,
	TrayStack,
	type TrayStackActions,
	type TrayStackProps,
	type UseTrayStackOptions,
	useTrayStack,
} from "./components/windows/tray";
// The tray stack state and the actions an app runs on it.
export {
	closeAllTrays,
	closeTray,
	focusTray,
	isTrayOpen,
	openTray,
	raiseTray,
	runningTrays,
	setTrayMode,
	setTrayOpen,
	setTraysMinimized,
	shownFront,
	shownTrays,
	shownWindows,
	type TrayCorner,
	type TrayMode,
	type TrayOpened,
	type TrayPlace,
	type TrayRect,
	type TraySize,
	type TrayStackState,
	toggleTray,
	toggleTraysMinimized,
	trayStackState,
	trimTrays,
} from "./components/windows/tray-stack-model";

// lib: hooks, formatters and helpers shared by apps

export {
	type AnchorProps,
	type AnchorTarget,
	sameOrigin,
} from "./lib/anchor";
export { registerChartMap } from "./lib/chart/load";
export { mergeOption } from "./lib/chart/option";
export { type ChartFit, type ChartTokens, chartTheme, readChartTokens } from "./lib/chart/theme";
export { copyText } from "./lib/clipboard";
export { loadLanguage } from "./lib/code/languages";
export { kitHighlight, kitTheme } from "./lib/code/theme";
export { formatBytes, formatCount, formatFullCount } from "./lib/count";
export { useAfter, useSkeletonDelay } from "./lib/delay";
export { acceptHint, accepts, mimeGlyph, mimeLabel, srcFileName } from "./lib/file";
export {
	type LongPressOptions,
	type LongPressProps,
	type SwipeDismissOptions,
	type SwipeEdge,
	useLongPress,
	useSwipeDismiss,
} from "./lib/gestures";
export { griconSvg } from "./lib/gricon";
export { ICON_NAMES, iconFor, isIconName } from "./lib/icons";
export type { KeyBindings, KeyScope } from "./lib/keyboard";
export { useKeyScope } from "./lib/keyboard";
export type {
	Cut,
	FocusAt,
	IntentListener,
	LeaveDir,
	MarkdownHandle,
	MarkdownIntent,
} from "./lib/markdown/handle";
export type { Markdown as MarkdownCodec, Parsed, SourceMap } from "./lib/markdown/markdown";
export { createMarkdown, markdown } from "./lib/markdown/markdown";
export { placeholder as prosePlaceholder, proseInputRules } from "./lib/markdown/rules";
export type { ProseClasses, ProseSchema } from "./lib/markdown/schema";
export { createProseSchema, proseRecipes, proseSchema, safeUrl } from "./lib/markdown/schema";
export { formatTime, type MediaCommand } from "./lib/media/model";
export {
	type MediaApi,
	type MediaKeyOptions,
	type MediaSnapshot,
	useMedia,
	useMediaKeys,
} from "./lib/media/use-media";
export { controlSize } from "./lib/recipes";
export {
	CLICK_SLOP,
	type DragAxis,
	readStored,
	SIDEBAR_WIDTH,
	splitHandleClasses,
	trackDrag,
	writeStored,
} from "./lib/resize";
export {
	ROVING_KEY,
	type RovingFocus,
	type RovingOptions,
	useRovingFocus,
} from "./lib/roving";
export { SAVE_DELAY, useLeaveGuard } from "./lib/save";
export {
	type ScrollAnchor,
	type ScrollAnchorOptions,
	useScrollAnchor,
} from "./lib/scroll/anchor";
export {
	type Edge,
	type EdgeLoader,
	type EdgeLoaderOptions,
	edgeDistances,
	useEdgeLoader,
} from "./lib/scroll/edge-loader";
export { ITEM_KEY_ATTR, itemKeyProps } from "./lib/scroll/item";
export { formatShortcut, isMac, keyLabel, keySpoken, type Platform } from "./lib/shortcut";
export { useStacked } from "./lib/stack";
export { TouchProvider, touchDevice, useTouch } from "./lib/touch";
export type {
	PieceOptions,
	Transfer,
	TransferCode,
	TransferResult,
} from "./lib/transfer";
export { cn, ringClasses } from "./lib/utils";
export {
	type ListWindow,
	useWindow,
	type WindowOptions,
	type WindowRange,
	windowRange,
} from "./lib/window";

// nodes and the tree store

export { nodeEntries } from "./nodes";
export type {
	MarkdownEntry,
	MarkdownListener,
	MarkdownRegistration,
} from "./nodes/content/markdown";
export { markdownAt, registerMarkdown, subscribeMarkdown } from "./nodes/content/markdown";
export type { LensColumnsProps } from "./nodes/data/lens/columns";
export { LensColumns } from "./nodes/data/lens/columns";
export type { Column as LensColumn, Entry as LensEntry } from "./nodes/data/lens/types";
export * from "./tree";
