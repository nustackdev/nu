// Public entry for @nustackdev/ui-kit.
//
// The kit ships these surfaces:
//   - tree        : the tree store bindings, registry and NodeView
//   - nodes       : every node type the kit registers (import for the side effect)
//   - components  : primitives (Badge, Card, Switch, ...) and shared shell bits
//   - lib/utils   : the `cn()` helper and the shared focus-ring variant map
//
// Tokens live in ./index.css, the Tailwind theme, `scrollbar-none` and
// `scrollbar-thin` in ./theme.css. Both compile into dist/styles.css, which
// consumers import separately as `@nustackdev/ui-kit/styles`.

export { ErrorBoundary } from "./components/ErrorBoundary";
export {
	Accordion,
	AccordionContent,
	AccordionItem,
	AccordionTrigger,
} from "./components/ui/accordion";
export {
	Alert,
	AlertDescription,
	AlertIcon,
	AlertTitle,
	alertVariants,
} from "./components/ui/alert";
export {
	AppBar,
	AppBarAction,
	type AppBarActionProps,
	AppBarBack,
	type AppBarBackProps,
	type AppBarProps,
} from "./components/ui/app-bar";
export { AppFrame, AppFrameBody, type AppFrameProps } from "./components/ui/app-frame";
export { Audio, type AudioProps } from "./components/ui/audio";
export { Autocomplete, type AutocompleteProps } from "./components/ui/autocomplete";
export { Avatar, AvatarFallback, AvatarImage } from "./components/ui/avatar";
export { Badge, badgeVariants } from "./components/ui/badge";
export {
	BottomBar,
	BottomBarItem,
	type BottomBarItemProps,
	type BottomBarProps,
} from "./components/ui/bottom-bar";
export {
	BottomSheet,
	BottomSheetClose,
	BottomSheetContent,
	type BottomSheetContentProps,
	BottomSheetDescription,
	BottomSheetFooter,
	BottomSheetHeader,
	BottomSheetItem,
	type BottomSheetItemProps,
	BottomSheetSeparator,
	BottomSheetTitle,
	BottomSheetTrigger,
	bottomSheetItemVariants,
} from "./components/ui/bottom-sheet";
export type { BreadcrumbItemProps } from "./components/ui/breadcrumb";
export {
	Breadcrumb,
	BreadcrumbEllipsis,
	BreadcrumbItem,
	BreadcrumbLink,
	BreadcrumbList,
	BreadcrumbPage,
	BreadcrumbSeparator,
} from "./components/ui/breadcrumb";
export { Button, buttonVariants } from "./components/ui/button";
export type {
	CalendarHeatmapProps,
	CalendarHeatmapTone,
} from "./components/ui/calendar-heatmap";
export { CalendarHeatmap } from "./components/ui/calendar-heatmap";
export type {
	CalendarHeatmapValue,
	CalendarHeatmapValues,
	CalendarHeatmapWeekStart,
} from "./components/ui/calendar-heatmap-model";
export {
	Card,
	CardAction,
	CardContent,
	CardDescription,
	CardFooter,
	CardHeader,
	CardTitle,
	cardVariants,
} from "./components/ui/card";
export {
	Chart,
	type ChartClick,
	type ChartHandle,
	type ChartOption,
	type ChartProps,
} from "./components/ui/chart";
export { Checkbox, checkboxVariants } from "./components/ui/checkbox";
export {
	CheckboxGroup,
	type CheckboxGroupProps,
	type ChoiceOption,
	toggleOption,
} from "./components/ui/checkbox-group";
export type { CodeProps } from "./components/ui/code";
export { Code } from "./components/ui/code";
export {
	Collapsible,
	CollapsibleContent,
	CollapsibleTrigger,
} from "./components/ui/collapsible";
export {
	ColorPicker,
	type ColorPickerProps,
	hexToHsv,
	hsvToHex,
	normalizeHex,
} from "./components/ui/color-picker";
export {
	Combobox,
	ComboboxContent,
	ComboboxEmpty,
	ComboboxGroup,
	ComboboxInput,
	ComboboxItem,
	ComboboxList,
	ComboboxTrigger,
	comboboxItemClass,
} from "./components/ui/combobox";
export {
	CommandEmpty,
	CommandGroup,
	CommandInput,
	CommandItem,
	CommandList,
	CommandPalette,
	CommandSeparator,
	CommandShortcut,
	commandHeadingClasses,
	commandItemClasses,
	commandSurfaceClasses,
	useCommandPaletteHotkey,
} from "./components/ui/command-palette";
export {
	Container,
	type ContainerProps,
	PAGE_WIDTH_CLASSES,
	type PageWidth,
} from "./components/ui/container";
export {
	ContextMenu,
	ContextMenuCheckboxItem,
	ContextMenuContent,
	ContextMenuGroup,
	ContextMenuItem,
	ContextMenuLabel,
	ContextMenuRadioGroup,
	ContextMenuRadioItem,
	ContextMenuSeparator,
	ContextMenuShortcut,
	ContextMenuSub,
	ContextMenuSubContent,
	ContextMenuSubTrigger,
	ContextMenuTrigger,
} from "./components/ui/context-menu";
export {
	DataTable,
	type DataTableColumn,
	type DataTableEdit,
	type DataTableHandle,
	type DataTableKind,
	type DataTableProps,
	type DataTableRow,
	type DataTableSort,
} from "./components/ui/data-table";
export {
	DatePicker,
	type DatePickerProps,
	DateRangePicker,
	type DateRangePickerProps,
} from "./components/ui/date-picker";
export {
	Dialog,
	DialogClose,
	DialogContent,
	DialogDescription,
	DialogFooter,
	DialogHeader,
	DialogOverlay,
	DialogTitle,
	DialogTitleBox,
	DialogTrigger,
	dialogContentVariants,
} from "./components/ui/dialog";
export {
	DropdownMenu,
	DropdownMenuCheckboxItem,
	DropdownMenuContent,
	DropdownMenuDetail,
	DropdownMenuDetails,
	DropdownMenuGroup,
	DropdownMenuItem,
	DropdownMenuLabel,
	DropdownMenuRadioGroup,
	DropdownMenuRadioItem,
	DropdownMenuSeparator,
	DropdownMenuShortcut,
	DropdownMenuSub,
	DropdownMenuSubContent,
	DropdownMenuSubTrigger,
	DropdownMenuTrigger,
	menuContentClasses,
	menuDetailsClasses,
	menuItemClasses,
	menuItemDangerClasses,
	menuSeparatorClasses,
	menuShortcutClasses,
} from "./components/ui/dropdown-menu";
export { EmptyState, emptyStateVariants } from "./components/ui/empty-state";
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
} from "./components/ui/field";
export {
	File,
	type FileProps,
	fileGlyph,
	fileName,
	fileType,
} from "./components/ui/file";
export {
	accepts,
	FileInput,
	type FileInputFile,
	type FileInputProps,
	FileRow,
	type FileRowProps,
	type FileState,
	fileFrameVariants,
	fileHint,
	fileInputVariants,
} from "./components/ui/file-input";
export { Gauge, gaugeVariants } from "./components/ui/gauge";
export {
	Grid,
	type GridProps,
	gridSpan,
	trackCount,
	useTrackCount,
} from "./components/ui/grid";
export { Heading, headingVariants } from "./components/ui/heading";
export { Html, type HtmlProps } from "./components/ui/html";
export {
	frameVariants as iconFrameVariants,
	hasIcon,
	Icon,
	type IconProps,
	type IconSize,
	type IconSource,
	type IconTone,
	iconVariants,
} from "./components/ui/icon";
export { IconButton, iconButtonVariants } from "./components/ui/icon-button";
export { ICON_PACK, type IconPackEntry, type IconPackGroup } from "./components/ui/icon-pack";
export {
	ICON_PICKER_COLUMNS,
	IconPicker,
	IconPickerContent,
	type IconPickerContentProps,
	IconPickerField,
	type IconPickerFieldProps,
	type IconPickerProps,
} from "./components/ui/icon-picker";
export {
	type Emoji,
	type EmojiGroup,
	type IconKind,
	loadEmoji,
	RECENT_ICONS_KEY,
} from "./components/ui/icon-picker-model";
export {
	EMOJI_PREFIX,
	formatIcon,
	GRICON_PREFIX,
	type IconValue,
	LUCIDE_PREFIX,
	normalizeIcon,
	parseIcon,
} from "./components/ui/icon-value";
export { Image } from "./components/ui/image";
export { ImageViewer, type ImageViewerProps } from "./components/ui/image-viewer";
export { InlineEdit, type InlineEditProps } from "./components/ui/inline-edit";
export { Input, inputVariants } from "./components/ui/input";
export {
	InputAffix,
	type InputAffixProps,
	PasswordInput,
	type PasswordInputProps,
	SearchInput,
	type SearchInputProps,
} from "./components/ui/input-affix";
export { InputGroup } from "./components/ui/input-group";
export { JsonView } from "./components/ui/json-view";
export { Kbd, type KbdProps, kbdVariants } from "./components/ui/kbd";
export { Line, type LineProps } from "./components/ui/line";
export {
	List,
	ListItem,
	type ListProps,
	type ListVariant,
	listVariants,
} from "./components/ui/list";
export type { MarkdownProps } from "./components/ui/markdown";
export { Markdown } from "./components/ui/markdown";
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
} from "./components/ui/media-controls";
export { MultiSelect, type MultiSelectProps } from "./components/ui/multi-select";
export { NavLink, navLinkVariants } from "./components/ui/nav-link";
export { NumberInput, numberInputVariants } from "./components/ui/number-input";
export type { OverflowTooltipProps } from "./components/ui/overflow-tooltip";
export { OverflowTooltip } from "./components/ui/overflow-tooltip";
export { PageLink, type PageLinkProps, pageLinkVariants } from "./components/ui/page-link";
export { Pager, PagerPage, type PagerProps } from "./components/ui/pager";
export {
	Panel,
	PanelContent,
	PanelDescription,
	PanelFooter,
	PanelHeader,
	PanelTitle,
	panelVariants,
} from "./components/ui/panel";
export {
	Popover,
	PopoverAnchor,
	PopoverArrow,
	PopoverClose,
	PopoverContent,
	PopoverTrigger,
} from "./components/ui/popover";
export { Progress, progressVariants } from "./components/ui/progress";
export { Prose } from "./components/ui/prose";
export { Quote, QuoteContent, QuoteHeader } from "./components/ui/quote";
export {
	RadioGroup,
	RadioGroupItem,
	radioGroupItemVariants,
} from "./components/ui/radio-group";
export {
	RangeSlider,
	type RangeSliderProps,
	type SliderMark,
	type SliderRange,
	stepDecimals,
} from "./components/ui/range-slider";
export {
	formatAbsolute,
	formatRelativeTime,
	RELATIVE_TIME_MODES,
	RelativeTime,
	type RelativeTimeMode,
	type RelativeTimeProps,
} from "./components/ui/relative-time";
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
} from "./components/ui/resizable";
export {
	ScrollArea,
	type ScrollAreaOrientation,
	type ScrollAreaProps,
} from "./components/ui/scroll-area";
export { Section, sectionVariants } from "./components/ui/section";
export {
	SegmentedControl,
	SegmentedControlItem,
	type SegmentedControlItemProps,
	type SegmentedControlProps,
	segmentedControlVariants,
	segmentedItemVariants,
} from "./components/ui/segmented-control";
export {
	Select,
	SelectContent,
	SelectGroup,
	SelectItem,
	SelectLabel,
	SelectSeparator,
	SelectTrigger,
	SelectValue,
} from "./components/ui/select";
export { Separator } from "./components/ui/separator";
export {
	Sheet,
	SheetClose,
	SheetContent,
	SheetDescription,
	SheetFooter,
	SheetHeader,
	type SheetProps,
	SheetTitle,
	SheetTitleBox,
	SheetTrigger,
	type SheetVariant,
	sheetContentVariants,
} from "./components/ui/sheet";
export { Shortcut, type ShortcutProps } from "./components/ui/shortcut";
export { Skeleton, type SkeletonProps } from "./components/ui/skeleton";
export { SketchBoard, type SketchBoardProps } from "./components/ui/sketch-board";
export {
	normalizeElements as normalizeSketchElements,
	SKETCH_CONTROLS,
	SKETCH_FILLS,
	SKETCH_SIZES,
	SKETCH_STROKES,
	SKETCH_TOOLS,
	type SketchControl,
	type SketchDefaults,
	type SketchElement,
	type SketchPoint,
	type SketchTool,
	sketchColor,
} from "./components/ui/sketch-board-model";
export { Slider, sliderVariants } from "./components/ui/slider";
export { Spinner, spinnerVariants } from "./components/ui/spinner";
export { Stat, StatDelta, StatLabel, StatValue } from "./components/ui/stat";
export { StatusDot, statusDotVariants } from "./components/ui/status-dot";
export { StatusPill, statusPillVariants } from "./components/ui/status-pill";
export {
	STATUS_SQUARE_TONES,
	type StatusSquareCounts,
	StatusSquares,
	type StatusSquaresProps,
	type StatusSquaresTotal,
	type StatusSquareTone,
} from "./components/ui/status-squares";
export { Switch, switchVariants } from "./components/ui/switch";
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
} from "./components/ui/table";
export {
	type ColumnAlign,
	type ColumnKind,
	type ColumnMenuActions,
	columnMenu,
	type RowMenuActions,
	rowMenu,
	type TableAction,
	type TableAnchor,
	type TableChoice,
	type TableHandleKind,
	TableHandles,
	type TableHandlesHandle,
	type TableHandlesProps,
	TableMenuContextItems,
	TableMenuDropdownItems,
	type TableMenuItem,
	type TableMenuItems,
	tableMenuKey,
	tableMenuKeys,
	tableMenuText,
} from "./components/ui/table-handles";
export {
	Tabs,
	TabsContent,
	TabsList,
	TabsTrigger,
	tabsListVariants,
} from "./components/ui/tabs";
export { TagInput, tagInputVariants } from "./components/ui/tag-input";
export { Text, textVariants } from "./components/ui/text";
export { TextArea, textAreaVariants } from "./components/ui/text-area";
export {
	DateTimePicker,
	type DateTimePickerProps,
	TimePicker,
	type TimePickerProps,
} from "./components/ui/time-picker";
export {
	capItems,
	formatDuration,
	formatLength,
	layoutItems,
	TIMELINE_TONES,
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
	timelineTicks,
} from "./components/ui/timeline";
export {
	dismissToast,
	TOAST_DANGER_DURATION,
	TOAST_DURATION,
	TOAST_EXIT,
	TOAST_LIMIT,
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
} from "./components/ui/toast";
export { Toggle, toggleVariants } from "./components/ui/toggle";
export {
	Tooltip,
	TooltipContent,
	TooltipProvider,
	TooltipTrigger,
} from "./components/ui/tooltip";
export {
	TRAY_MODES,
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
	TrayMinimize,
	type TrayProps,
	type TraySnap,
	TrayStack,
	type TrayStackActions,
	type TrayStackProps,
	type UseTrayStackOptions,
	useTrayStack,
} from "./components/ui/tray";
export {
	clampTraySize,
	closeAllTrays,
	closeTray,
	defaultTrayPlace,
	defaultTraySize,
	fitTrayAxis,
	focusTray,
	isTrayOpen,
	moveTray,
	moveTrayRect,
	openTray,
	raiseTray,
	resizeTray,
	resizeTrayRect,
	setTrayBottomHeight,
	setTrayMode,
	setTrayOpen,
	setTraySideWidth,
	setTraysMinimized,
	shownFront,
	shownTrays,
	shownWindows,
	TRAY_BAR,
	TRAY_BOTTOM_SHARE,
	TRAY_BOTTOM_WIDTH_SHARE,
	TRAY_DEFAULT_SIZE,
	TRAY_HEADER,
	TRAY_LIMIT_RULES,
	TRAY_MARGIN,
	TRAY_MAX,
	TRAY_MIN_SIZE,
	TRAY_SIDE_GUTTER,
	TRAY_SIDE_MIN,
	TRAY_SIDE_SHARE,
	TRAY_SIDE_WIDTH,
	TRAY_TOUCH_BAR,
	type TrayArea,
	type TrayAxisRule,
	type TrayCorner,
	type TrayEdge,
	type TrayLimitRule,
	type TrayLimitRules,
	type TrayLimits,
	type TrayMode,
	type TrayOpened,
	type TrayPlace,
	type TrayPoint,
	type TrayRect,
	type TraySize,
	type TrayStackState,
	toggleTray,
	toggleTraysMinimized,
	trayArea,
	trayBottomInset,
	trayFreeRect,
	trayLimits,
	trayPlaceOf,
	traySideInset,
	traySideRect,
	traySizeIn,
	trayStackState,
	trimTrays,
} from "./components/ui/tray-stack-model";
export {
	Tree,
	type TreeHandle,
	TreeItem,
	type TreeItemProps,
	type TreeItemState,
	type TreeProps,
} from "./components/ui/tree";
export type { TreeMove, TreeRow, TreeSource } from "./components/ui/tree-model";
export { Video, type VideoProps } from "./components/ui/video";
export { Waterfall, type WaterfallProps } from "./components/ui/waterfall";
export {
	formatSpanTime,
	WATERFALL_TONES,
	type WaterfallSpan,
	type WaterfallTone,
	waterfallRows,
	waterfallTicks,
	waterfallWindow,
} from "./components/ui/waterfall-model";
export {
	type AnchorProps,
	type AnchorTarget,
	anchorProps,
	crossHost,
	normTarget,
	resolveHref,
	sameOrigin,
} from "./lib/anchor";
export { registerChartMap } from "./lib/chart/load";
export { mergeOption } from "./lib/chart/option";
export { type ChartFit, type ChartTokens, chartTheme, readChartTokens } from "./lib/chart/theme";
export { copyText } from "./lib/clipboard";
export { loadLanguage } from "./lib/code/languages";
export { kitHighlight, kitTheme } from "./lib/code/theme";
export { formatBytes, formatCount, formatFullCount } from "./lib/count";
export { SKELETON_DELAY_MS, useAfter, useSkeletonDelay } from "./lib/delay";
// Keeping floating content inside the window, for a host's own popper.
export {
	FLOAT_EDGE,
	floatColumn,
	floatFit,
	floatList,
	floatPlacement,
	floatScroll,
	floatScrollRows,
} from "./lib/floating";
export {
	dragAxis,
	type LongPressOptions,
	type LongPressProps,
	pressMoved,
	SWIPE_FLICK,
	SWIPE_SHARE,
	type SwipeDismissOptions,
	type SwipeEdge,
	swipeDismisses,
	swipeOffset,
	useLongPress,
	useSwipeDismiss,
} from "./lib/gestures";
export { GRICON_CONFIG, griconSvg } from "./lib/gricon";
export { ICON_NAMES, iconFor, isIconName } from "./lib/icons";
export type { KeyBindings, KeyScope } from "./lib/keyboard";
export { useKeyScope } from "./lib/keyboard";
export type { ProseEditorProps } from "./lib/markdown/editor";
export { ProseEditor } from "./lib/markdown/editor";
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
export {
	clampTime,
	computePeaks,
	formatRate,
	formatTime,
	fractionOf,
	keyCommand,
	type MediaCommand,
	RATES,
	resamplePeaks,
	spokenTime,
	timeAt,
} from "./lib/media/model";
export { loadPeaks, PEAK_BUCKETS } from "./lib/media/peaks";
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
export { formatShortcut, isMac, keyLabel, keySpoken, type Platform } from "./lib/shortcut";
export { STACK_WIDTH, useStacked } from "./lib/stack";
export {
	LONG_PRESS_MS,
	LONG_PRESS_SLOP,
	TOUCH_ATTR,
	TOUCH_QUERY,
	TouchProvider,
	touchDevice,
	useTouch,
} from "./lib/touch";
export {
	PIECE,
	type PieceOptions,
	postBlob,
	postFile,
	type Transfer,
	type TransferCode,
	type TransferResult,
} from "./lib/transfer";
export { cn, ringVariants } from "./lib/utils";
export { nodeEntries } from "./nodes";
export {
	type Commit,
	type Control,
	EVENTS,
	FormContext,
	type FormState,
	gather,
	isEnter,
	requestFormSubmit,
	resetInput,
	resetUnder,
	useCommit,
	useControl,
	useForm,
	valueWrite,
} from "./nodes/input/control";
export type {
	MarkdownEntry,
	MarkdownListener,
	MarkdownRegistration,
} from "./nodes/input/markdown";
export { markdownAt, registerMarkdown, subscribeMarkdown } from "./nodes/input/markdown";
export type { LensColumnsProps } from "./nodes/output/lens/columns";
export { LensColumns } from "./nodes/output/lens/columns";
export type { Column as LensColumn, Entry as LensEntry } from "./nodes/output/lens/types";
export * from "./tree";
