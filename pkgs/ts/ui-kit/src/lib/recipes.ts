// Element recipes: one look per element.
//
// A table, a list, a heading and a code box each show up in two places: as a
// kit component on a page (`Table`, `List`, `Heading`, `Code`) and as an
// element in a markdown document (the prose schema's `toDOM`, the fence node
// view). Both read their classes from here, so a markdown table and a
// DataTableRef are drawn by the same class list, not by two lists kept in step.
//
// Every value is a full class string written out literally. Tailwind finds
// classes by scanning source text, so a class assembled from fragments at
// run time would never be generated. Joining whole strings is fine; splicing
// parts of one class name is not.
//
// What stays out: spacing between blocks in a document and the reading size
// belong to `Prose`, the density of a page to the component. A recipe is the
// element's own look and nothing about where it sits.

/* ================================= table ================================= */

type TableDensity = "compact" | "default" | "comfortable";

/**
 * Plain `<table>` + `border-separate`, so the rounded frame clips cleanly.
 * Row dividers are cell borders; inside a frame the last row drops its own,
 * the frame already draws that edge.
 */
const table = {
	/** The box around the table: it scrolls sideways when the table is wider. */
	frame: "w-full overflow-x-auto",
	/** The table element itself. text-sm is the row baseline. */
	root: "w-full caption-bottom text-sm text-text-primary border-separate border-spacing-0",
	/**
	 * The outer frame. It draws the bottom edge, so the last row drops its own
	 * divider under it (a header with no rows under it too); a borderless table
	 * keeps that divider as its closing line.
	 */
	framed: [
		"border border-border-default rounded-md overflow-hidden",
		"[&_tr:last-child:not(thead>*)>*]:border-b-0",
		"[&:not(:has(tbody>tr))_thead>tr>*]:border-b-0",
	].join(" "),
	/** No outer frame, for a table inside a Card or Panel that draws one. */
	borderless: "border-0",
	/** The header section. The cells carry the same tint, see `head`. */
	header: "bg-bg-sunken",
	/** The footer section; its first row draws the divider above it. */
	footer: [
		"bg-bg-sunken font-medium [&>tr>*]:bg-bg-sunken",
		"[&>tr:first-child>*]:border-t [&>tr:first-child>*]:border-border-subtle",
	].join(" "),
	/**
	 * A row. Markdown has no `<thead>`: its header row is the first body row,
	 * so the row stays neutral and the header tint lives on the header cell
	 * (opaque, so a header row never shows the hover).
	 *
	 * The kit's one ladder, as on tree rows: stripe half the hover, then hover,
	 * then selected as the press wash. Ink washes, never an opaque fill, so
	 * they read on any ground in both themes. A selected row holds its wash
	 * under the pointer (`hover:` sorts before `data-*`, so selected wins).
	 */
	row: [
		"transition-colors duration-fast ease-out",
		"hover:bg-bg-hover",
		"data-[state=selected]:bg-bg-press",
	].join(" "),
	/** Alternate rows: half the hover, so a hovered stripe still steps up. */
	striped: "even:bg-bg-hover/50",
	/**
	 * A grid row (`DataTable`): the row holding the keyboard focus takes the
	 * hover wash, so the arrows show the row as well as the ringed cell.
	 */
	gridRow: "has-focus-visible:bg-bg-hover",
	/** Row height per density: 24 / 28 / 32. */
	rowHeight: {
		compact: "h-6",
		default: "h-7",
		comfortable: "h-8",
	} satisfies Record<TableDensity, string>,
	/** Cell padding per density, header and body alike. */
	cellPad: {
		compact: "px-2 py-1",
		default: "px-2.5 py-1.5",
		comfortable: "px-3 py-2",
	} satisfies Record<TableDensity, string>,
	/** Header cell: the IDE-flavoured header tier, xs uppercase medium. */
	head: [
		"text-left align-middle whitespace-nowrap bg-bg-sunken",
		"text-text-secondary text-xs font-medium uppercase tracking-wide",
		"border-b border-border-default",
	].join(" "),
	/** Body cell. */
	cell: "align-middle text-sm text-text-primary border-b border-border-subtle",
	caption: "mt-2 text-xs text-text-muted",
	/**
	 * A grid cell (`DataTable`): one tab stop moved by the arrows, so it draws
	 * the kit's inset ring (an outer one would be clipped by the frame).
	 */
	gridCell: [
		"cursor-default",
		"focus-visible:outline-hidden focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-inset",
	].join(" "),
	/**
	 * The editor laid over a cell being edited: it fills the cell edge to edge,
	 * so the row keeps its height and the column its width.
	 */
	editor: "absolute inset-0 flex",
	/** The editor's field: square, borderless, the ring alone marks it. */
	editorField: "h-full rounded-none border-0 bg-bg-surface",
	/** Field padding per density: the cell's own, so the text stays put as the edit opens. */
	editorPad: {
		compact: "px-2",
		default: "px-2.5",
		comfortable: "px-3",
	} satisfies Record<TableDensity, string>,
	/** The drop line a row draws on its top or bottom edge while a drag aims there. */
	dropBefore: "shadow-[inset_0_2px_0_0_var(--accent)]",
	dropAfter: "shadow-[inset_0_-2px_0_0_var(--accent)]",
};

/**
 * The row and column handles (`TableHandles`) a `DataTable` and a markdown
 * table both draw. The host measures a point, the handle sits centred on it:
 * the row handle on the table's left edge level with the row's middle, the
 * column handle on the table's top edge over the column's middle, so each
 * straddles the edge it belongs to. Hidden is `invisible` as well as clear,
 * so a hidden handle is out of the tab order and out of reach of the pointer.
 */
const tableHandle = {
	/**
	 * Both handles: above the cells, fading in and out. Visibility transitions
	 * too, so a handle going hidden stays visible until its fade is done.
	 */
	base: "absolute z-10 transition-[opacity,visibility] duration-fast ease-out",
	/** The row handle: centred on the point at the left edge, level with the row's middle. */
	row: "-translate-x-1/2 -translate-y-1/2",
	/** The column handle: centred on the point at the top edge, over the column's middle. */
	column: "-translate-x-1/2 -translate-y-1/2",
	shown: "opacity-100",
	hidden: "invisible opacity-0",
	/**
	 * Hidden but still a tab stop, while the focus is in the table: Tab from a
	 * clicked cell reaches the handle, which shows the moment it has focus.
	 */
	reachable: "opacity-0 focus-within:opacity-100",
	/**
	 * Faded out where it stood but still under the pointer's reach, so a hand
	 * coming back to that spot brings it back. Not a tab stop (the host sets
	 * that), unless reachable as well.
	 */
	faded: "opacity-0",
};

/* ================================= list ================================== */

/**
 * Markers, indent and item spacing. The text size is the host's: `List` sets
 * the kit's text-base, `Prose` its reading size a step up.
 */
const list = {
	base: [
		"pl-5 text-text-primary",
		"[&>li]:my-0.5 [&>li:first-child]:mt-0 [&>li:last-child]:mb-0",
	].join(" "),
	bullet: "list-disc",
	number: "list-decimal",
};

/* ================================ heading ================================ */

const headingBase = "font-display text-text-primary";

/** The heading sizes, as `Heading` names them. */
const headingSize = {
	display: "text-display font-bold",
	"3xl": "text-3xl font-bold",
	"2xl": "text-2xl font-semibold",
	xl: "text-xl font-semibold",
	lg: "text-lg font-semibold",
};

/**
 * A document heading by level. h1..h4 are `Heading` sizes; h5 and h6 sit
 * below anything a page uses, so they exist only here.
 */
const headingLevel: Record<number, string> = {
	1: [headingBase, headingSize["3xl"]].join(" "),
	2: [headingBase, headingSize["2xl"]].join(" "),
	3: [headingBase, headingSize.xl].join(" "),
	4: [headingBase, headingSize.lg].join(" "),
	5: [headingBase, "text-base font-semibold"].join(" "),
	6: "font-display text-sm font-semibold text-text-secondary uppercase tracking-[0.02em]",
};

const heading = { base: headingBase, size: headingSize, level: headingLevel };

/* ================================= tone ================================== */

/**
 * Text tones, the one ink ladder every tone prop reads: the three text tiers,
 * the accent ink and the status hues. `Text`, `Icon` (plus `inherit`) and the
 * heading node build their tone variants from this, and a node reading a
 * `tone` prop off the wire checks it against the key list.
 */
const TONES = ["primary", "secondary", "muted", "accent", "ok", "warn", "danger", "info"] as const;

type Tone = (typeof TONES)[number];

const tone: Record<Tone, string> = {
	primary: "text-text-primary",
	secondary: "text-text-secondary",
	muted: "text-text-muted",
	accent: "text-accent-text",
	ok: "text-status-ok",
	warn: "text-status-warn",
	danger: "text-status-danger",
	info: "text-status-info",
};

/* ================================= code ================================== */

/** The box a code block sits in: a `Code` block and a markdown fence alike. */
const codeBox =
	"relative w-full overflow-hidden rounded-md bg-bg-sunken border border-border-subtle";

export { codeBox, heading, list, type TableDensity, TONES, type Tone, table, tableHandle, tone };

/* ================================ control ================================ */

/**
 * What every interactive kit control is built from. `base` is the shared
 * start of a control's recipe: the plain cursor, the color transition, and
 * the touch hit area. A control that starts from it accepts 44x44 under a
 * finger in touch mode without asking: the area grows around its look,
 * unseen, so a layout built on desktop never moves (index.css, the hit-area
 * rule). A new control gets it by starting from `base`, not by remembering
 * a class.
 *
 * `hit` is the hit area alone, for a control whose cursor or transition is
 * its own (a slider thumb, an inline edit), or whose hit area belongs on an
 * inner part rather than the root. Same rule, same size. Where two areas
 * overlap, the later control takes the tap.
 *
 * Rows stay out: a kit-owned surface on touch draws its rows at the lg step
 * (44) for real, and a dense desktop list stacked edge to edge would hand
 * each row's edge to its neighbour if every row grew.
 */
const control = {
	hit: "nu-tap",
	base: "cursor-default nu-tap transition-colors duration-fast ease-out",
} as const;

/**
 * The control size scale: xs 20, sm 24, md 32, lg 44, every step on the 4px
 * grid. One ladder for the whole control family (Button, IconButton, Toggle,
 * the field family, tabs, segmented control), so a toolbar or a form row
 * mixing them lines up. The jump from md to lg is bigger on purpose: lg is
 * the roomy size, for touch chrome, a sheet's rows and actions, and the
 * prominent desktop control, not a slightly bigger md.
 *
 * lg equals the touch target (44) by choice, not by link: the hit-area rule
 * in index.css never reads this scale, so lg could move and the rule would
 * not. A kit-owned surface sized for the thumb (a sheet's rows, a picker's
 * cells, the command palette on touch) draws its rows at the lg step.
 */
const controlSize = {
	height: { xs: "h-5", sm: "h-6", md: "h-8", lg: "h-11" },
	minHeight: { xs: "min-h-5", sm: "min-h-6", md: "min-h-8", lg: "min-h-11" },
	width: { xs: "w-5", sm: "w-6", md: "w-8", lg: "w-11" },
	square: { xs: "size-5", sm: "size-6", md: "size-8", lg: "size-11" },
} as const;

/**
 * A one-line field per size: height 24 / 32 / 44, text 12 / 14 / 16, and its
 * side padding. Every one-line field reads it (`Input`, `NumberInput`,
 * `Select` and the triggers built on it, `TagInput` as its floor, as chips
 * wrap it taller, the search lines of the combobox and the command palette),
 * so a form's fields line up whatever they are.
 */
const field = {
	height: { sm: controlSize.height.sm, md: controlSize.height.md, lg: controlSize.height.lg },
	minHeight: {
		sm: controlSize.minHeight.sm,
		md: controlSize.minHeight.md,
		lg: controlSize.minHeight.lg,
	},
	text: { sm: "text-sm", md: "text-lg", lg: "text-xl" },
	padX: { sm: "px-2", md: "px-2.5", lg: "px-3" },
} as const;

export { control, controlSize, field };
