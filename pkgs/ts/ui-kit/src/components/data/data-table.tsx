// DataTable: a table you can work in. One tab stop, arrows between cells,
// edits in place, rows that select, sort, insert, delete and move.
//
// Design refs:
//   a11y.md        §4 grid pattern (role grid / row / gridcell / columnheader,
//                  aria-selected, aria-sort, aria-readonly), roving tabindex
//   primitives.md  §Table (built on the Table family and its recipes)
//
// ## The split
//
// The kit owns how a grid behaves, the host owns what it means. The rows are
// the host's, and so is every bit of state that outlives a render: the sort
// (`sort`) and the selection (`selected`). The kit reports intents and never
// acts on them:
//
//   onSort(column, direction)   a header click, or Enter / Space on one
//   onSelect(keys)              the whole next selection
//   onActivate(key, index, e)   a row click, or Enter on a cell that does not edit
//   onEdit(edit)                a cell's new value, typed by its column's kind
//   onAdd(index)                "a new row at index"; the host decides what is in it
//   onDelete(keys)              these rows, please
//   onMove(key, index)          this row to there (index counts rows without it)
//   onColumnAdd(index)          "a new column at index"; the host decides what it is
//   onColumnDelete(key)         this column, please
//   onColumnRename(key, label)  this header text instead
//   onColumnMove(key, index)    this column to there (index counts columns without it)
//   onColumnKind(key, kind)     values of this column read as another kind
//   onColumnAlign(key, align)   this column lines up another way
//
// Every feature is on only when its callback is given; with none the table
// reads. An edit is a request: the cell shows the old value until the host
// hands back rows that carry the new one, and a host that refuses changes
// nothing. So a server confirms every edit and the grid never runs ahead of it.
// Columns are the same: the table never changes them, a rename keeps the old
// label until the host hands back columns with the new one.
//
// ## Keyboard
//
// Cells are one roving tab stop (`useRovingFocus` over cell keys); the header
// row joins the grid when some column sorts or any column request is on. F2 on
// a header renames it (Enter too, on one that does not sort): Enter commits,
// Escape cancels, both back on the header. Arrows move a cell, Home / End to
// the row's ends, Ctrl/Cmd + Home / End to the grid's, PageUp / PageDown ten
// rows. Enter or F2 edits a cell that edits (a bool flips, a select opens),
// Enter elsewhere activates. While editing: Enter commits, Escape cancels, both
// back on the cell; Tab / Shift+Tab commit and edit the next / previous text,
// number or select cell, wrapping rows. Space flips an editable bool, else
// selects the row (multi: toggles it); Shift + Up / Down extends a multi
// selection, Ctrl/Cmd + A takes every row. Delete / Backspace deletes the
// selection when the focused row is in it, else that row. Alt + Up / Down
// moves the row. Shift+F10 or the Menu key opens the focused row's menu,
// Alt+Shift+F10 its column's (on a header both open the column's); Escape
// closes it, back on the cell. Tab out of a cell that is not editing goes to
// the row handle, then the column handle, then "Add row", then out.
//
// ## Mouse
//
// A click focuses the cell, selects (Shift for a range, Cmd/Ctrl to toggle)
// and activates; a double click edits; a bool's checkbox flips on a click; a
// sortable header sorts. The handles (`TableHandles`) follow the cell under
// the pointer and show while it is over the table; working from the keyboard
// they stand on the focused cell instead, wherever the pointer rests (a click
// focuses a cell too, but does not hold the handles there). The row handle on the left edge opens the row's menu
// (insert above / below, move up / down, delete), the column handle on the
// top edge the column's (insert left / right, move left / right, sort,
// rename, type, align, delete: what is on); a handle with nothing to offer
// is not drawn. Right-click is the second way in: on a cell "Edit cell", then
// the row's menu; on a header the column's menu; the same items from the
// same builders. Once the host answers a column insert, delete or move, the
// focus goes to the new column, the column now where the deleted one was, or
// the moved one. A table always keeps one column: delete is greyed out on the
// last one. With `onMove` rows
// also drag, a line marking where the drop lands. "Add row" sits under the
// table when `onAdd` is given.
//
// ## Touch and narrow
//
// Narrow is width, so it holds on a desktop column as on a phone: a table
// wider than its box scrolls sideways with its first column pinned (the kit
// Table does that), and the header sticks to the top of a table given a
// height of its own (a `className` that bounds it), the rows scrolling under.
//
// Touch (../../lib/touch.ts) changes how it is worked, not how it looks.
// There is no pointer to follow: the handles stand on the tapped cell, a ⋯
// each, and open their menus as bottom sheets. A tap works as a click: it
// focuses the cell, selects its row (one row, multi or not) and activates.
// A second tap on the focused cell edits it, as a phone spreadsheet does (a
// bool flips). A tap on a header sorts, or renames one that does not sort.
// Long-press is right-click: on a cell the row's menu, on a header the
// column's, as a sheet. Rows do not drag (the menu moves them). There being
// no Shift or Cmd to hold, a multi selection is a mode: "Select rows" in the
// row's menu starts it, a tap then toggles its row, and "Done" under the
// table (or untoggling the last row) ends it and clears the selection.
//
// ## Out of scope
//
// Virtualization, pagination, merged cells, column resize, range selection of
// cells, clipboard, type-to-edit, optimistic edits, and sorting or filtering
// in the browser: the host sorts, the grid shows what it is handed.

import { ChevronDown, ChevronUp, ListChecks, Pencil, Plus, SquareCheck } from "lucide-react";
import type * as React from "react";
import {
	useCallback,
	useEffect,
	useImperativeHandle,
	useLayoutEffect,
	useMemo,
	useRef,
	useState,
} from "react";
import { pressMoved } from "../../lib/gestures";
import { watchKeyboardUse } from "../../lib/modality";
import { table } from "../../lib/recipes";
import { ROVING_KEY, useRovingFocus } from "../../lib/roving";
import { LONG_PRESS_MS, useTouch } from "../../lib/touch";
import { cn } from "../../lib/utils";
import { Button } from "../actions/button";
import { Checkbox } from "../choice/checkbox";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "../choice/select";
import { InlineEdit } from "../inputs/inline-edit";
import { ContextMenu, ContextMenuContent, ContextMenuTrigger } from "../overlays/context-menu";
import { EmptyState } from "../status/empty-state";
import {
	type CellPos,
	cellKey,
	cellText,
	clickSelection,
	type DataTableKind,
	defaultAlign,
	deleteTargets,
	dropEdge,
	dropIndex,
	type GridDims,
	navigate,
	nextDirection,
	nextEditable,
	parseNumber,
	selectRange,
	spaceSelection,
	stepIndex,
} from "./data-table-model";
import {
	COLUMN_ALIGN,
	COLUMN_JUSTIFY,
	type ColumnAlign,
	ColumnBox,
	type ColumnLayout,
	columnCellStyle,
	columnHeadStyle,
	Table,
	TableBody,
	TableCell,
	TableHead,
	TableHeader,
	TableRow,
	useHiddenColumns,
} from "./table";
import {
	columnMenu,
	rowMenu,
	TABLE_HANDLE_LEAVE_DELAY,
	type TableHandleKind,
	TableHandles,
	type TableHandlesHandle,
	TableMenuContextItems,
	type TableMenuItem,
	TableTouchMenu,
	tableMenuKey,
	tableMenuText,
} from "./table-handles";

export type { DataTableKind } from "./data-table-model";

export type DataTableColumn = ColumnLayout & {
	/** Stable id; sort and edit events name it. */
	key: string;
	/** Header text, the key when not given. */
	label?: string;
	/** How values show and edit. "text" by default. */
	kind?: DataTableKind;
	/** The choices of a "select" column. */
	options?: readonly string[];
	/** True by default when the table takes edits (`onEdit`). */
	editable?: boolean;
	/** End for number, center for bool, start otherwise, unless given. */
	align?: ColumnAlign;
	/** True by default when the table sorts (`onSort`). */
	sortable?: boolean;
};

/** One row: a stable key, and its values by column index. */
export type DataTableRow = { key: string; cells: readonly unknown[] };

export type DataTableSort = { column: string; direction: "asc" | "desc" } | null;

export type DataTableEdit = {
	key: string;
	index: number;
	column: string;
	value: unknown;
	previous: unknown;
};

export type DataTableHandle = {
	/** Move keyboard focus to a body cell. */
	focusCell: (rowKey: string, columnKey: string) => void;
};

export type DataTableProps = {
	"aria-label": string;
	columns: readonly DataTableColumn[];
	rows: readonly DataTableRow[];
	density?: "compact" | "default" | "comfortable";
	/** "default" framed, "borderless", "striped" framed with alternate rows tinted. */
	variant?: "default" | "borderless" | "striped";
	sort?: DataTableSort;
	onSort?: (column: string, direction: "asc" | "desc") => void;
	/** "none" by default. */
	selection?: "none" | "single" | "multi";
	/** Selected row keys. */
	selected?: readonly string[];
	/** The whole next selection. */
	onSelect?: (keys: string[]) => void;
	/** A row click, or Enter on a cell that does not edit. */
	onActivate?: (key: string, index: number, e: React.KeyboardEvent | React.MouseEvent) => void;
	onEdit?: (edit: DataTableEdit) => void;
	/** A new row at `index`; the host decides what is in it. */
	onAdd?: (index: number) => void;
	onDelete?: (keys: string[]) => void;
	/** Row `key` to `index`, counted among the rows without it. */
	onMove?: (key: string, index: number) => void;
	/** A new column at `index`; the host decides what it is. */
	onColumnAdd?: (index: number) => void;
	onColumnDelete?: (key: string) => void;
	/** The header text typed in place; the old one shows until the host confirms. */
	onColumnRename?: (key: string, label: string) => void;
	/** Column `key` to `index`, counted among the columns without it. */
	onColumnMove?: (key: string, index: number) => void;
	onColumnKind?: (key: string, kind: DataTableKind) => void;
	onColumnAlign?: (key: string, align: ColumnAlign) => void;
	/** Draws a cell that is not being edited; return undefined for the default look. */
	renderCell?: (value: unknown, column: DataTableColumn, row: DataTableRow) => React.ReactNode;
	/** What the body shows with no rows. */
	empty?: React.ReactNode;
	className?: string;
	ref?: React.Ref<DataTableHandle>;
};

/** A column with its defaults filled in. */
type Col = DataTableColumn & {
	kind: DataTableKind;
	label: string;
	editable: boolean;
	sortable: boolean;
	align: ColumnAlign;
};

/** What the focus should land on once the host's rows come back. */
type Pending = {
	row: string;
	col: string;
	index: number;
	/** What was asked: a delete is answered once the row is gone, a move once it sits at `index`. */
	ask?: "delete" | "move";
	/** Where the column was, for when it is gone by the time the focus comes back. */
	colIndex?: number;
};

/** What the focus should land on once the host's columns come back. */
type ColumnPending = {
	ask: "add" | "delete" | "move";
	/** The row whose cell takes the focus; null for the header. */
	row: string | null;
	/** The column asked about (add: none). */
	col: string;
	/** add: where; delete: where it was; move: where it goes. */
	index: number;
	/** add: the column keys before, so the new one stands out. */
	before: readonly string[];
};

const ALIGN = COLUMN_ALIGN;
const FLEX_ALIGN = COLUMN_JUSTIFY;

/** A cell by keys, as the handles stand for it: a null row is the header. */
type Spot = { row: string | null; col: string };

/** A cell's spot from its roving key (`cellKey` is JSON of the pair). */
function spotOf(key: string | null): Spot | null {
	if (key === null) return null;
	const [row, col] = JSON.parse(key) as [string | null, string];
	return { row, col };
}

/** A control inside a cell handles its own click; the cell leaves it alone. */
function onControl(e: React.SyntheticEvent): boolean {
	return (e.target as HTMLElement).closest("button, input, a, [role=checkbox]") !== null;
}

export function DataTable({
	"aria-label": label,
	columns,
	rows,
	density = "default",
	variant = "default",
	sort = null,
	onSort,
	selection = "none",
	selected = [],
	onSelect,
	onActivate,
	onEdit,
	onAdd,
	onDelete,
	onMove,
	onColumnAdd,
	onColumnDelete,
	onColumnRename,
	onColumnMove,
	onColumnKind,
	onColumnAlign,
	renderCell,
	empty,
	className,
	ref,
}: DataTableProps) {
	const touch = useTouch();
	const cols = useMemo<Col[]>(
		() =>
			columns.map((c) => {
				const kind = c.kind ?? "text";
				const choices = kind !== "select" || (c.options?.length ?? 0) > 0;
				return {
					...c,
					kind,
					label: c.label ?? c.key,
					editable: onEdit !== undefined && (c.editable ?? true) && choices,
					sortable: onSort !== undefined && (c.sortable ?? true),
					align: c.align ?? defaultAlign(kind),
				};
			}),
		[columns, onEdit, onSort],
	);
	const order = useMemo(() => rows.map((r) => r.key), [rows]);
	const columnOps =
		onColumnAdd !== undefined ||
		onColumnDelete !== undefined ||
		onColumnRename !== undefined ||
		onColumnMove !== undefined ||
		onColumnKind !== undefined ||
		onColumnAlign !== undefined;
	// Held by content, not by `cols`: a host passing new callbacks every render
	// recomputes `cols`, and the column effects below are about keys changing.
	const colSig = JSON.stringify(cols.map((c) => c.key));
	const colKeys = useMemo(() => JSON.parse(colSig) as string[], [colSig]);
	const header = columnOps || cols.some((c) => c.sortable);
	const dims: GridDims = { rows: rows.length, cols: cols.length, header };
	const multi = selection === "multi";
	const selecting = selection !== "none" && onSelect !== undefined;

	const keys = useMemo(() => {
		const out: string[] = [];
		if (header) for (const c of cols) out.push(cellKey(null, c.key));
		for (const r of rows) for (const c of cols) out.push(cellKey(r.key, c.key));
		return out;
	}, [header, cols, rows]);
	const firstSelected = rows.find((r) => selected.includes(r.key));
	const { containerRef, tabKey, setActiveKey, focusKey } = useRovingFocus(
		keys,
		firstSelected && cols[0] ? cellKey(firstSelected.key, cols[0].key) : null,
	);

	const [editing, setEditing] = useState<{ row: string; col: string } | null>(null);
	const editingRef = useRef(editing);
	editingRef.current = editing;
	const anchor = useRef<string | null>(null);
	const pending = useRef<Pending | null>(null);
	const addButton = useRef<HTMLButtonElement | null>(null);
	// Set by a cell that has a menu to offer, read by the body: a right-click
	// anywhere else (the empty state) opens no menu, not an empty one.
	const menuOffered = useRef(false);
	// The cell a right-click opened the menu on, by keys: rows may change under it.
	const [menuAt, setMenuAt] = useState<Pending | null>(null);
	const menuTarget = useRef<Pending | null>(null);
	// "Edit cell" waits for the menu to close: an editor opened under the
	// menu would lose its focus to the menu's trap and commit at once.
	const editAfterMenu = useRef(false);
	const [drag, setDrag] = useState<string | null>(null);
	const [aim, setAim] = useState<{ key: string; edge: "before" | "after" } | null>(null);

	// The handles: the cell under the pointer, whether the focus is in the
	// table, and the cell a handle's menu was opened on (held while it is open,
	// so the pointer wandering off does not move what the menu acts on).
	const box = useRef<HTMLDivElement | null>(null);
	// The same box as state, so the columns that hide below a width can measure it.
	const [frame, setFrame] = useState<HTMLDivElement | null>(null);
	const boxRef = useCallback((el: HTMLDivElement | null) => {
		box.current = el;
		setFrame(el);
	}, []);
	const hidden = useHiddenColumns(frame, cols);
	const handles = useRef<TableHandlesHandle | null>(null);
	const [hover, setHover] = useState<Spot | null>(null);
	// Where the pointer last was over a cell: the handles fade out there, not
	// on some other cell, once it leaves.
	const lastHover = useRef<Spot | null>(null);
	if (hover) lastHover.current = hover;
	const [focusIn, setFocusIn] = useState(false);
	// Working from the keyboard: then, and only then, the handles show on the
	// focused cell when the pointer is not over the table.
	const [keyboard, setKeyboard] = useState(false);
	const [handleAt, setHandleAt] = useState<Spot | null>(null);
	// With its row's index then, so a delete puts the focus where the row was.
	const handleTarget = useRef<(Spot & { index: number; colIndex: number }) | null>(null);
	// A shortcut asks for a menu: opened once the handles stand on the focused cell.
	const [shortcut, setShortcut] = useState<TableHandleKind | null>(null);
	// When a shortcut last opened a menu: the browser's own context menu event
	// that the same key may send right after opens nothing.
	const shortcutAt = useRef(0);
	// Touch: the sheet a long-press opened, and when, so the tap that ends the
	// press is no click.
	const [sheet, setSheet] = useState<"cell" | "head" | null>(null);
	const pressedAt = useRef(0);
	// Touch: what held the focus when the finger came down, so a tap knows it
	// is the second one on the focused cell; and whether rows are being picked.
	const tapFrom = useRef<Element | null>(null);
	const [picking, setPicking] = useState(false);

	// Columns: the header being renamed, a rename asked for from a menu (it
	// waits for the menu to close, as "Edit cell" does), the header a
	// right-click opened its menu on, and where the focus goes once a column
	// request is answered.
	const [renaming, setRenaming] = useState<string | null>(null);
	const renameAfterMenu = useRef<string | null>(null);
	const [headMenuAt, setHeadMenuAt] = useState<{ col: string; row: string | null } | null>(null);
	const headMenuOffered = useRef(false);
	const colPending = useRef<ColumnPending | null>(null);
	// Where a column answer that came while its menu was still open wants the
	// focus: the menu puts it there as it closes, instead of back where it was.
	const colDest = useRef<string | null>(null);
	// The header a right-click opened its menu on, by keys, for the focus to come back to.
	const headTarget = useRef<(Spot & { colIndex: number }) | null>(null);

	const focusCell = useCallback(
		(rowKey: string, columnKey: string) => focusKey(cellKey(rowKey, columnKey)),
		[focusKey],
	);
	useImperativeHandle(ref, () => ({ focusCell }), [focusCell]);

	const focusAt = useCallback(
		(at: CellPos) => {
			const c = cols[at.col];
			if (!c) return;
			if (at.row < 0) focusKey(cellKey(null, c.key));
			else {
				const r = rows[at.row];
				if (r) focusKey(cellKey(r.key, c.key));
			}
		},
		[cols, rows, focusKey],
	);

	/** Focus a row's cell, or what now sits where the row was when it is gone. */
	const restore = useCallback(
		(p: Pending) => {
			const at = cols.findIndex((c) => c.key === p.col);
			const col = at >= 0 ? at : Math.max(0, Math.min(p.colIndex ?? 0, cols.length - 1));
			const still = order.indexOf(p.row);
			if (still >= 0) focusAt({ row: still, col });
			else if (rows.length > 0) focusAt({ row: Math.min(p.index, rows.length - 1), col });
			else if (header) focusAt({ row: -1, col });
			else if (addButton.current) addButton.current.focus();
			else
				containerRef.current?.querySelector<HTMLElement>("[data-slot=data-table-empty]")?.focus();
		},
		[cols, order, rows.length, header, focusAt, containerRef],
	);

	// A delete or a move takes the focused cell's row out of the DOM, or moves
	// it, and the focus with it. Once the host's rows come back, put the focus
	// on the moved row, or on what now sits where the deleted one was; unless
	// the focus has gone somewhere else meanwhile (a menu puts it back itself).
	useLayoutEffect(() => {
		const was = editingRef.current;
		if (was && !order.includes(was.row)) setEditing(null);
		const p = pending.current;
		if (!p) return;
		pending.current = null;
		// Rows that do not answer the request (it was refused, and these came
		// from something else) leave the focus alone.
		const answered = p.ask === "delete" ? !order.includes(p.row) : order.indexOf(p.row) === p.index;
		if (!answered) return;
		const active = document.activeElement;
		const box = containerRef.current;
		if (active && active !== document.body && box && !box.contains(active)) return;
		restore(p);
	}, [rows]);

	// Columns come back from the host the same way: an edit, a rename or a
	// menu on a column that went away ends; a request answered puts the focus
	// on the new column, the one now where the deleted one was, or the moved one.
	useLayoutEffect(() => {
		const was = editingRef.current;
		if (was && !colKeys.includes(was.col)) setEditing(null);
		if (renaming !== null && !colKeys.includes(renaming)) setRenaming(null);
		const p = colPending.current;
		if (!p) return;
		colPending.current = null;
		let to = -1;
		if (p.ask === "move") to = colKeys.indexOf(p.col) === p.index ? p.index : -1;
		else if (p.ask === "delete") {
			to = colKeys.includes(p.col) ? -1 : Math.min(p.index, colKeys.length - 1);
		} else to = colKeys.findIndex((k) => !p.before.includes(k));
		const col = colKeys[to];
		if (col === undefined) return;
		let dest: string;
		if (p.row !== null && order.includes(p.row)) dest = cellKey(p.row, col);
		else if (header) dest = cellKey(null, col);
		else if (rows[0]) dest = cellKey(rows[0].key, col);
		else return;
		if (handleTarget.current || headTarget.current) {
			colDest.current = dest;
			return;
		}
		const active = document.activeElement;
		const box = containerRef.current;
		if (active && active !== document.body && box && !box.contains(active)) return;
		focusKey(dest);
	}, [colKeys]);

	// --- Intents ---------------------------------------------------------------

	const emitEdit = useCallback(
		(index: number, col: Col, value: unknown) => {
			const row = rows[index];
			if (!row || !onEdit) return;
			const previous = row.cells[cols.indexOf(col)];
			if (value === previous) return;
			onEdit({ key: row.key, index, column: col.key, value, previous });
		},
		[rows, cols, onEdit],
	);

	/** Start editing a cell: an editor for text, number and select, a flip for bool. */
	const startEdit = useCallback(
		(at: CellPos) => {
			const col = cols[at.col];
			const row = rows[at.row];
			if (!col?.editable || !row) return;
			if (col.kind === "bool") {
				emitEdit(at.row, col, row.cells[at.col] !== true);
				return;
			}
			setEditing({ row: row.key, col: col.key });
		},
		[cols, rows, emitEdit],
	);

	/** End the edit in flight, focus back on its cell or not. */
	const endEdit = useCallback(
		(refocus: boolean) => {
			const was = editingRef.current;
			setEditing(null);
			if (refocus && was) focusCell(was.row, was.col);
		},
		[focusCell],
	);

	/** A typed value from an editor, as the column's kind; undefined is no edit. */
	const typed = (col: Col, text: string, previous: unknown): unknown => {
		if (col.kind === "number") {
			const n = parseNumber(text);
			return n === null ? undefined : n;
		}
		return text === cellText(previous) ? undefined : text;
	};

	const commitText = (at: CellPos, text: string) => {
		const col = cols[at.col];
		const row = rows[at.row];
		if (!col || !row) return;
		const value = typed(col, text, row.cells[at.col]);
		if (value !== undefined) emitEdit(at.row, col, value);
	};

	/** Tab out of an editor: commit, then edit the next text, number or select cell. */
	const tabOn = (at: CellPos, text: string, back: boolean) => {
		commitText(at, text);
		tabFrom(at, back);
	};

	/** Edit the next / previous text, number or select cell; at the end, back on this one. */
	const tabFrom = (at: CellPos, back: boolean) => {
		const next = nextEditable(at, back, dims, (_row, c) => {
			const col = cols[c];
			return !!col?.editable && col.kind !== "bool";
		});
		const row = next ? rows[next.row] : undefined;
		const col = next ? cols[next.col] : undefined;
		if (!row || !col) {
			endEdit(true);
			return;
		}
		setActiveKey(cellKey(row.key, col.key));
		setEditing({ row: row.key, col: col.key });
	};

	const select = useCallback(
		(keys: string[]) => {
			if (selecting) onSelect?.(keys);
		},
		[selecting, onSelect],
	);

	const remove = (index: number, colKey: string) => {
		const row = rows[index];
		if (!row || !onDelete) return;
		pending.current = { row: row.key, col: colKey, index, ask: "delete" };
		onDelete(deleteTargets(selected, row.key));
	};

	const step = (index: number, colKey: string, delta: -1 | 1) => {
		const row = rows[index];
		if (!row || !onMove) return;
		const to = stepIndex(order, row.key, delta);
		if (to === null) return;
		pending.current = { row: row.key, col: colKey, index: to, ask: "move" };
		onMove(row.key, to);
	};

	const sortBy = (col: Col) => {
		if (col.sortable) onSort?.(col.key, nextDirection(sort, col.key));
	};

	// --- Menus -----------------------------------------------------------------

	/** The row menu for row `r`, built from the row features that are on. */
	const rowItems = (r: number, colKey: string): TableMenuItem[] => {
		const row = rows[r];
		if (!row) return [];
		const n = deleteTargets(selected, row.key).length;
		return rowMenu({
			insertAbove: onAdd && (() => onAdd(r)),
			insertBelow: onAdd && (() => onAdd(r + 1)),
			moveUp: onMove && { run: () => step(r, colKey, -1), disabled: r === 0 },
			moveDown: onMove && { run: () => step(r, colKey, 1), disabled: r === rows.length - 1 },
			remove: onDelete && (() => remove(r, colKey)),
			removeLabel: n > 1 ? tableMenuText.deleteRows(n) : undefined,
		});
	};

	/** Ask a column request, the focus to follow once the host answers it. */
	const askColumn = (p: ColumnPending, run: () => void) => {
		pending.current = null;
		colDest.current = null;
		colPending.current = p;
		run();
	};

	/**
	 * The column menu for column `c`, built from the column features that are
	 * on; `row` is the row whose cell the focus comes back to (null: the header).
	 */
	const columnItems = (c: number, row: string | null): TableMenuItem[] => {
		const col = cols[c];
		if (!col) return [];
		const ask = (what: Omit<ColumnPending, "row" | "before">, run: () => void) => () =>
			askColumn({ ...what, row, before: colKeys }, run);
		const step = (delta: -1 | 1) => {
			const to = stepIndex(colKeys, col.key, delta);
			return {
				disabled: to === null,
				run: ask({ ask: "move", col: col.key, index: to ?? c }, () => {
					if (to !== null) onColumnMove?.(col.key, to);
				}),
			};
		};
		return columnMenu({
			insertLeft: onColumnAdd && ask({ ask: "add", col: "", index: c }, () => onColumnAdd(c)),
			insertRight:
				onColumnAdd && ask({ ask: "add", col: "", index: c + 1 }, () => onColumnAdd(c + 1)),
			moveLeft: onColumnMove && step(-1),
			moveRight: onColumnMove && step(1),
			sort:
				col.sortable && onSort
					? {
							ascending: () => onSort(col.key, "asc"),
							descending: () => onSort(col.key, "desc"),
						}
					: undefined,
			rename:
				onColumnRename &&
				(() => {
					renameAfterMenu.current = col.key;
				}),
			kind: onColumnKind && {
				value: col.kind,
				onValueChange: (kind) => {
					if (kind !== col.kind) onColumnKind(col.key, kind);
				},
			},
			align: onColumnAlign && {
				value: col.align,
				onValueChange: (align) => {
					if (align !== col.align) onColumnAlign(col.key, align);
				},
			},
			// A table always keeps one column.
			remove: onColumnDelete && {
				disabled: cols.length <= 1,
				run: ask({ ask: "delete", col: col.key, index: c }, () => onColumnDelete(col.key)),
			},
		});
	};

	/** After a column menu closed: the rename it asked for, if any. */
	const renameAfter = () => {
		const key = renameAfterMenu.current;
		renameAfterMenu.current = null;
		if (key !== null && colKeys.includes(key)) setRenaming(key);
	};

	/** End a rename, the focus back on the header (or not, on a blur). */
	const endRename = (key: string, refocus: boolean) => {
		setRenaming(null);
		if (refocus && header) focusKey(cellKey(null, key));
	};

	/** Open a handle's menu from the keyboard, on the focused cell. */
	const openByKey = (which: TableHandleKind) => {
		setHover(null);
		setKeyboard(true);
		setShortcut(which);
	};

	// Once the render with the hover dropped is in, the handles stand on the
	// focused cell: open there.
	useLayoutEffect(() => {
		if (!shortcut) return;
		setShortcut(null);
		// Armed only when a menu did open: else a right-click right after is its own.
		if (handles.current?.open(shortcut)) shortcutAt.current = Date.now();
	}, [shortcut]);

	// --- Keyboard ------------------------------------------------------------

	const onHeadKeyDown = (e: React.KeyboardEvent, c: number) => {
		const col = cols[c];
		if (!col) return;
		// The keyboard has moved on: an answer still out leaves the focus alone.
		colPending.current = null;
		// A header has no row: both shortcuts open its column's menu.
		if (tableMenuKey(e)) {
			e.preventDefault();
			openByKey("column");
			return;
		}
		const mod = e.ctrlKey || e.metaKey;
		if (e.altKey || e.shiftKey || (mod && e.key !== "Home" && e.key !== "End")) return;
		const to = navigate(e.key, mod, { row: -1, col: c }, dims);
		if (to) {
			e.preventDefault();
			focusAt(to);
			return;
		}
		if ((e.key === "Enter" || e.key === " ") && col.sortable) {
			e.preventDefault();
			sortBy(col);
		} else if ((e.key === "F2" || e.key === "Enter") && onColumnRename) {
			e.preventDefault();
			setRenaming(col.key);
		}
	};

	const onCellKeyDown = (e: React.KeyboardEvent, r: number, c: number) => {
		const row = rows[r];
		const col = cols[c];
		if (!row || !col) return;
		pending.current = null;
		colPending.current = null;
		const menu = tableMenuKey(e);
		if (menu) {
			e.preventDefault();
			openByKey(menu);
			return;
		}
		const mod = e.ctrlKey || e.metaKey;
		const at = { row: r, col: c };

		// Cmd/Ctrl takes Home, End and A; any other chord (Cmd+Left is the
		// browser's Back on a Mac) passes through untouched.
		if (mod) {
			if (e.altKey || e.shiftKey) return;
			if (e.key === "Home" || e.key === "End") {
				const to = navigate(e.key, true, at, dims);
				if (to) {
					e.preventDefault();
					focusAt(to);
				}
			} else if ((e.key === "a" || e.key === "A") && multi && selecting) {
				e.preventDefault();
				select([...order]);
			}
			return;
		}

		if (e.altKey) {
			if ((e.key === "ArrowUp" || e.key === "ArrowDown") && onMove) {
				e.preventDefault();
				step(r, col.key, e.key === "ArrowUp" ? -1 : 1);
			}
			return;
		}
		if (e.shiftKey && multi && (e.key === "ArrowUp" || e.key === "ArrowDown")) {
			e.preventDefault();
			const to = navigate(e.key, false, at, { ...dims, header: false });
			const target = to ? rows[to.row] : undefined;
			if (!to || !target) return;
			if (anchor.current === null || !order.includes(anchor.current)) anchor.current = row.key;
			focusAt(to);
			select(selectRange(order, anchor.current, target.key));
			return;
		}
		const to = e.shiftKey ? null : navigate(e.key, false, at, dims);
		if (to) {
			e.preventDefault();
			focusAt(to);
			return;
		}
		switch (e.key) {
			case "Enter":
			case "F2":
				if (col.editable) {
					e.preventDefault();
					startEdit(at);
				} else if (e.key === "Enter" && onActivate) {
					e.preventDefault();
					onActivate(row.key, r, e);
				}
				break;
			case " ":
				if (col.editable && col.kind === "bool") {
					e.preventDefault();
					startEdit(at);
				} else if (selecting) {
					e.preventDefault();
					anchor.current = row.key;
					select(spaceSelection(selection, selected, row.key));
				}
				break;
			case "Delete":
			case "Backspace":
				if (onDelete) {
					e.preventDefault();
					remove(r, col.key);
				}
				break;
			default:
				break;
		}
	};

	// --- Mouse ---------------------------------------------------------------

	const onCellClick = (e: React.MouseEvent<HTMLElement>, r: number, c: number) => {
		const row = rows[r];
		if (!row) return;
		pending.current = null;
		colPending.current = null;
		// Keep the keyboard on the cell, so the arrows work next.
		const el = e.currentTarget;
		const again = touch && tapFrom.current === el;
		tapFrom.current = null;
		if (!el.contains(document.activeElement)) el.focus({ preventScroll: true });
		if (onControl(e)) return;
		if (Date.now() - pressedAt.current < 700) return;
		// Touch: a second tap on the focused cell edits it; a finger has no
		// double click to ask for it.
		if (again && !picking && cols[c]?.editable) {
			startEdit({ row: r, col: c });
			return;
		}
		if (selecting) {
			const range = e.shiftKey && multi;
			const toggle = (touch ? picking : e.metaKey || e.ctrlKey) && multi;
			const next = clickSelection(selection, selected, order, row.key, anchor.current, {
				range,
				toggle,
			});
			// A click that changes nothing (a second click of a double click, or a
			// click on the row already selected) asks for nothing.
			const same = next.length === selected.length && next.every((k) => selected.includes(k));
			if (!same) select(next);
			if (!range || anchor.current === null || !order.includes(anchor.current)) {
				anchor.current = row.key;
			}
			// Untoggling the last picked row ends the picking.
			if (touch && picking && next.length === 0) setPicking(false);
		}
		// While picking, a tap only toggles.
		if (touch && picking) return;
		onActivate?.(row.key, r, e);
	};

	/** The right-click menu: edit the cell ("Select rows" on touch), then the row's menu. */
	const menuItems = (at: CellPos): TableMenuItem[] | null => {
		const col = cols[at.col];
		const row = rows[at.row];
		if (!col || !row) return null;
		const items: TableMenuItem[] = [];
		// Touch: a multi selection starts here, there being no modifier to hold.
		if (touch && multi && selecting && !picking) {
			items.push({
				type: "item",
				id: "select",
				label: tableMenuText.selectRows,
				icon: ListChecks,
				onSelect: () => setPicking(true),
			});
		}
		// Touch: a second tap edits, so the long-press sheet leaves it out.
		if (col.editable && !touch) {
			const bool = col.kind === "bool";
			items.push({
				type: "item",
				id: "edit",
				label: bool ? "Toggle" : "Edit cell",
				icon: bool ? SquareCheck : Pencil,
				onSelect: () => {
					if (bool) startEdit(at);
					else editAfterMenu.current = true;
				},
			});
		}
		const more = rowItems(at.row, col.key);
		if (items.length > 0 && more.length > 0)
			items.push({ type: "separator", id: "edit-separator" });
		items.push(...more);
		return items.length ? items : null;
	};

	const onCellContextMenu = (e: React.MouseEvent<HTMLElement>, r: number, c: number) => {
		// The context menu event a menu shortcut sends after it: the shortcut's
		// own menu is open already, so this one opens nothing.
		if (Date.now() - shortcutAt.current < 1000) {
			pending.current = null;
			return;
		}
		if (openCellMenu(e.currentTarget, r, c)) menuOffered.current = true;
	};

	/** A cell's menu, on that cell: false when it has nothing to offer. */
	const openCellMenu = (el: HTMLElement, r: number, c: number): boolean => {
		const row = rows[r];
		const col = cols[c];
		if (!row || !col) return false;
		pending.current = null;
		// Nothing to offer (on touch, a table whose cells only edit): no menu.
		if (!menuItems({ row: r, col: c })?.length) return false;
		el.focus({ preventScroll: true });
		if (selecting && !selected.includes(row.key)) {
			anchor.current = row.key;
			select(clickSelection(selection, selected, order, row.key, null));
		}
		menuTarget.current = { row: row.key, col: col.key, index: r };
		editAfterMenu.current = false;
		setMenuAt(menuTarget.current);
		return true;
	};

	// --- Drag ----------------------------------------------------------------

	const dragProps = (
		key: string,
	): React.HTMLAttributes<HTMLTableRowElement> & {
		draggable?: boolean;
	} => {
		// No drag on touch: a held finger is a long-press, and the menu moves rows.
		if (!onMove || touch || editing?.row === key) return {};
		return {
			draggable: true,
			onDragStart: (e) => {
				e.dataTransfer.effectAllowed = "move";
				e.dataTransfer.setData("text/plain", key);
				pending.current = null;
				setDrag(key);
			},
			onDragEnd: () => {
				setDrag(null);
				setAim(null);
			},
			onDragOver: (e) => {
				if (!drag || drag === key) {
					if (aim) setAim(null);
					return;
				}
				e.preventDefault();
				e.dataTransfer.dropEffect = "move";
				const box = e.currentTarget.getBoundingClientRect();
				const edge = dropEdge(box.top, box.height, e.clientY);
				if (aim?.key !== key || aim.edge !== edge) setAim({ key, edge });
			},
			onDragLeave: (e) => {
				if (!e.currentTarget.contains(e.relatedTarget as Node | null) && aim?.key === key) {
					setAim(null);
				}
			},
			onDrop: (e) => {
				if (!drag) return;
				e.preventDefault();
				const box = e.currentTarget.getBoundingClientRect();
				const to = dropIndex(order, drag, key, dropEdge(box.top, box.height, e.clientY));
				setDrag(null);
				setAim(null);
				if (to !== null) onMove(drag, to);
			},
		};
	};

	// Drop the drag marks if the rows change under a drag.
	useEffect(() => {
		if (drag && !order.includes(drag)) setDrag(null);
	}, [order, drag]);

	// --- Cells ---------------------------------------------------------------

	/** A row's name for a control's label: its first cell's text, or its key. */
	const rowName = (row: DataTableRow) => {
		const first = cols[0]?.kind === "bool" ? "" : cellText(row.cells[0]);
		return first !== "" ? first : row.key;
	};

	const display = (value: unknown, col: Col, row: DataTableRow, r: number): React.ReactNode => {
		const custom = renderCell?.(value, col, row);
		if (custom !== undefined) return custom;
		if (col.kind === "bool") {
			return (
				<Checkbox
					checked={value === true}
					disabled={!col.editable}
					tabIndex={-1}
					aria-label={`${col.label}, ${rowName(row)}`}
					className="align-middle disabled:cursor-default"
					// No focus on a press: the cell keeps it, and the arrows with it.
					onMouseDown={(e) => e.preventDefault()}
					onCheckedChange={() => emitEdit(r, col, value !== true)}
				/>
			);
		}
		return cellText(value);
	};

	const editor = (value: unknown, col: Col, at: CellPos, rowKey: string, label: string) => {
		if (col.kind === "select") {
			const current = cellText(value);
			return (
				<Select
					open
					// Controlled even when empty: "" is Radix's "nothing picked". Left
					// undefined, the Select runs uncontrolled and reports a pick an effect
					// later, by when closing the list has ended the edit and unmounted it,
					// so a fresh row's empty cell could never be set.
					value={current}
					onValueChange={(v) => {
						emitEdit(at.row, col, v);
					}}
					onOpenChange={(open) => {
						if (!open) endEdit(false);
					}}
				>
					<SelectTrigger
						size="sm"
						variant="ghost"
						tabIndex={-1}
						aria-label={label}
						className={cn(table.editor, table.editorField, table.editorPad[density], "w-full")}
					>
						<SelectValue />
					</SelectTrigger>
					<SelectContent
						// Radix keeps Tab inside an open list; here it moves the edit on, as
						// it does from a text editor. A pick was already sent; leaving is no edit.
						onKeyDown={(e) => {
							if (e.key !== "Tab") return;
							e.preventDefault();
							e.stopPropagation();
							tabFrom(at, e.shiftKey);
						}}
						// The list is gone by now, and the trigger with it: back to the cell.
						onCloseAutoFocus={(e) => {
							e.preventDefault();
							if (!editingRef.current) restore({ row: rowKey, col: col.key, index: at.row });
						}}
					>
						{(col.options ?? [])
							.filter((o) => o !== "")
							.map((o) => (
								<SelectItem key={o} value={o}>
									{o}
								</SelectItem>
							))}
					</SelectContent>
				</Select>
			);
		}
		return (
			<div className={table.editor}>
				<InlineEdit
					initial={cellText(value)}
					label={label}
					inputMode={col.kind === "number" ? "decimal" : undefined}
					className={cn(
						table.editorField,
						table.editorPad[density],
						col.kind === "number" && "tabular-nums",
						ALIGN[col.align],
					)}
					onCommit={(text, how) => {
						commitText(at, text);
						endEdit(how === "enter");
					}}
					onCancel={() => endEdit(true)}
					onTab={(text, back) => tabOn(at, text, back)}
				/>
			</div>
		);
	};

	const hasMenu =
		onAdd !== undefined ||
		onMove !== undefined ||
		onDelete !== undefined ||
		// Touch: a second tap edits, so editing alone puts nothing in the menu;
		// picking rows does.
		(!touch && cols.some((c) => c.editable)) ||
		(touch && multi && selecting);

	const body = (
		<TableBody
			onContextMenu={
				hasMenu
					? (e) => {
							// Runs before the menu's own handler: no cell offered one, so no menu.
							if (!menuOffered.current) e.preventDefault();
							menuOffered.current = false;
						}
					: undefined
			}
		>
			{rows.length === 0 ? (
				<TableRow role="row" aria-rowindex={2} className="hover:bg-transparent">
					<TableCell
						role="gridcell"
						data-slot="data-table-empty"
						colSpan={Math.max(1, cols.length)}
						// With no header in the grid and no rows, the grid keeps its one
						// tab stop here.
						tabIndex={header ? undefined : 0}
						className={cn("p-0", table.gridCell)}
					>
						{empty ?? <EmptyState size="sm">No rows</EmptyState>}
					</TableCell>
				</TableRow>
			) : null}
			{rows.map((row, r) => {
				const isSelected = selected.includes(row.key);
				const aimed = aim?.key === row.key ? aim.edge : null;
				return (
					<TableRow
						key={row.key}
						role="row"
						data-row={row.key}
						aria-rowindex={r + 2}
						aria-selected={selection !== "none" ? isSelected : undefined}
						selected={isSelected}
						className={cn(table.gridRow, drag === row.key && "opacity-50")}
						{...dragProps(row.key)}
					>
						{cols.map((col, c) => {
							const key = cellKey(row.key, col.key);
							const value = row.cells[c];
							const isEditing = editing?.row === row.key && editing.col === col.key;
							return (
								<TableCell
									key={col.key}
									role="gridcell"
									tabIndex={key === tabKey ? 0 : -1}
									{...{ [ROVING_KEY]: key }}
									aria-readonly={col.editable ? undefined : true}
									data-editing={isEditing || undefined}
									style={columnCellStyle(hidden.has(c))}
									className={cn(
										table.gridCell,
										ALIGN[col.align],
										col.kind === "number" && "tabular-nums",
										isEditing && "relative",
										multi && "select-none",
										aimed === "before" && table.dropBefore,
										aimed === "after" && table.dropAfter,
									)}
									onFocus={(e) => {
										if (e.target === e.currentTarget) setActiveKey(key);
									}}
									onKeyDown={(e) => {
										if (e.target === e.currentTarget) onCellKeyDown(e, r, c);
									}}
									onClick={(e) => onCellClick(e, r, c)}
									onDoubleClick={(e) => {
										if (!onControl(e) && col.kind !== "bool") startEdit({ row: r, col: c });
									}}
									onContextMenu={
										touch
											? (e) => e.preventDefault()
											: hasMenu
												? (e) => onCellContextMenu(e, r, c)
												: undefined
									}
								>
									{isEditing ? (
										<>
											{/* Holds the column's width while the editor lies over the cell. */}
											<span aria-hidden="true" className="invisible">
												{cellText(value) || " "}
											</span>
											{editor(value, col, { row: r, col: c }, row.key, `Edit ${col.label}`)}
										</>
									) : (
										<ColumnBox col={col} title={cellText(value)}>
											{display(value, col, row, r)}
										</ColumnBox>
									)}
								</TableCell>
							);
						})}
					</TableRow>
				);
			})}
		</TableBody>
	);

	// --- Header --------------------------------------------------------------

	const hasColumnMenu = cols.some((_, c) => columnItems(c, null).length > 0);

	const onHeadContextMenu = (e: React.MouseEvent<HTMLElement>, c: number) => {
		if (Date.now() - shortcutAt.current < 1000) return;
		if (openHeadMenu(e.currentTarget, c)) headMenuOffered.current = true;
	};

	/** A header's column menu, on that header: false when it has nothing to offer. */
	const openHeadMenu = (el: HTMLElement, c: number): boolean => {
		const col = cols[c];
		if (!col) return false;
		if (columnItems(c, null).length === 0) return false;
		if (header) el.focus({ preventScroll: true });
		colDest.current = null;
		renameAfterMenu.current = null;
		headTarget.current = { row: null, col: col.key, colIndex: c };
		setHeadMenuAt({ col: col.key, row: null });
		return true;
	};

	const head = (
		<TableHeader
			onContextMenu={
				hasColumnMenu
					? (e) => {
							// Runs before the menu's own handler: no header offered one, so no menu.
							if (!headMenuOffered.current) e.preventDefault();
							headMenuOffered.current = false;
						}
					: undefined
			}
		>
			<TableRow role="row" aria-rowindex={1}>
				{cols.map((col, c) => {
					const active = sort?.column === col.key ? sort.direction : null;
					const key = cellKey(null, col.key);
					return (
						<TableHead
							key={col.key}
							role="columnheader"
							style={columnHeadStyle(col, hidden.has(c))}
							aria-sort={
								col.sortable
									? active === "asc"
										? "ascending"
										: active === "desc"
											? "descending"
											: "none"
									: undefined
							}
							{...(header
								? {
										tabIndex: key === tabKey ? 0 : -1,
										[ROVING_KEY]: key,
										onFocus: () => setActiveKey(key),
										onKeyDown: (e: React.KeyboardEvent) => onHeadKeyDown(e, c),
									}
								: {})}
							onClick={
								header
									? (e: React.MouseEvent<HTMLElement>) => {
											if (renaming === col.key) return;
											colPending.current = null;
											e.currentTarget.focus({ preventScroll: true });
											if (Date.now() - pressedAt.current < 700) return;
											// Touch: a tap renames a header that does not sort, as Enter does.
											if (touch && !col.sortable && onColumnRename) setRenaming(col.key);
											else sortBy(col);
										}
									: undefined
							}
							onContextMenu={
								touch
									? (e: React.MouseEvent<HTMLElement>) => e.preventDefault()
									: hasColumnMenu
										? (e: React.MouseEvent<HTMLElement>) => onHeadContextMenu(e, c)
										: undefined
							}
							className={cn(
								// Sticks while rows scroll under it, when the table has a height to
								// scroll in; sticky holds the rename editor as \`relative\` would.
								"sticky top-0",
								c === 0 ? "z-[3]" : "z-[2]",
								ALIGN[col.align],
								header && table.gridCell,
								col.sortable && "cursor-default select-none hover:text-text-primary",
								active && "text-text-primary",
							)}
						>
							<span className={cn("inline-flex items-center gap-1", FLEX_ALIGN[col.align])}>
								{col.label}
								{active === "asc" ? <ChevronUp aria-hidden="true" className="size-3.5" /> : null}
								{active === "desc" ? <ChevronDown aria-hidden="true" className="size-3.5" /> : null}
							</span>
							{renaming === col.key ? (
								<div className={table.editor}>
									<InlineEdit
										initial={col.label}
										label={`Rename ${col.label}`}
										className={cn(
											table.editorField,
											table.editorPad[density],
											"normal-case tracking-normal",
											ALIGN[col.align],
										)}
										onCommit={(text, how) => {
											if (text !== col.label) onColumnRename?.(col.key, text);
											endRename(col.key, how === "enter");
										}}
										onCancel={() => endRename(col.key, true)}
									/>
								</div>
							) : null}
						</TableHead>
					);
				})}
			</TableRow>
		</TableHeader>
	);

	// --- Handles -------------------------------------------------------------

	// What the handles stand for: the cell a menu is open on, else the one
	// under the pointer, else the focused one. Where they stand is one thing,
	// whether they show another: see `visible` below.
	// On touch nothing hovers: the tapped (focused) cell, always.
	const spot = touch
		? (handleAt ?? spotOf(tabKey))
		: (handleAt ?? hover ?? (keyboard ? spotOf(tabKey) : lastHover.current) ?? spotOf(tabKey));
	const spotRow = spot?.row != null ? order.indexOf(spot.row) : -1;
	const spotCol = spot ? cols.findIndex((c) => c.key === spot.col) : -1;
	const handleRow = spotRow >= 0 ? rows[spotRow] : undefined;
	const handleCol = spotCol >= 0 ? cols[spotCol] : undefined;

	const pointerOver = (e: PointerEvent) => {
		// A tap sends pointer events too; on touch the handles follow the focus alone.
		if (handleAt || drag || touch) return;
		const target = e.target as Element;
		const td = target.closest?.("td, th") as HTMLTableCellElement | null;
		if (!td || !box.current?.contains(td)) {
			// Back on a handle that had faded where it stood: it stands for that cell again.
			if (!hover && lastHover.current && target.closest?.("[data-table-handle]")) {
				setHover(lastHover.current);
			}
			return;
		}
		const tr = td.parentElement as HTMLElement | null;
		const col = cols[td.cellIndex];
		if (!tr || !col) return;
		const row = tr.dataset.row ?? null;
		// The empty state's row stands for no row and no column.
		if (row === null && !tr.closest("thead")) return;
		if (hover?.row !== row || hover.col !== col.key) setHover({ row, col: col.key });
	};
	const onPointer = useRef(pointerOver);
	onPointer.current = pointerOver;

	// Listened for natively: the boxes are layout, not controls, and the menus
	// portalled out of them are none of their business. The pointer counts
	// over the table and its handles; the focus anywhere in the component, so
	// Shift+Tab back from "Add row" finds the handles there.
	useEffect(() => {
		const el = box.current;
		const all = containerRef.current;
		if (!el || !all) return;
		let leaving: number | null = null;
		const stay = () => {
			if (leaving !== null) window.clearTimeout(leaving);
			leaving = null;
		};
		const over = (e: PointerEvent) => {
			stay();
			onPointer.current(e);
		};
		// Not at once: see TABLE_HANDLE_LEAVE_DELAY.
		const leave = () => {
			stay();
			leaving = window.setTimeout(() => {
				leaving = null;
				setHover(null);
			}, TABLE_HANDLE_LEAVE_DELAY);
		};
		const focusin = () => setFocusIn(true);
		const focusout = (e: FocusEvent) => {
			if (!all.contains(e.relatedTarget as Node | null)) setFocusIn(false);
		};
		el.addEventListener("pointerover", over);
		el.addEventListener("pointerleave", leave);
		all.addEventListener("focusin", focusin);
		all.addEventListener("focusout", focusout);
		const unwatch = watchKeyboardUse(all, setKeyboard);
		return () => {
			stay();
			unwatch();
			el.removeEventListener("pointerover", over);
			el.removeEventListener("pointerleave", leave);
			all.removeEventListener("focusin", focusin);
			all.removeEventListener("focusout", focusout);
		};
	}, [containerRef]);

	/** Back to a cell, or where its row (or column) was when it is gone. */
	const backTo = (at: Spot & { index: number; colIndex: number }) => {
		if (at.row !== null) {
			restore({ row: at.row, col: at.col, index: at.index, colIndex: at.colIndex });
		} else if (header) {
			const c = colKeys.includes(at.col)
				? at.col
				: colKeys[Math.min(at.colIndex, colKeys.length - 1)];
			if (c !== undefined) focusKey(cellKey(null, c));
		} else if (tabKey) focusKey(tabKey);
	};

	/** Back to the cell a handle's menu was opened on, or where its row was. */
	const backFromHandle = () => {
		const at = handleTarget.current;
		handleTarget.current = null;
		if (!at) return;
		// A column answer that came back while the menu was open already put the focus.
		const dest = colDest.current;
		colDest.current = null;
		if (dest !== null) focusKey(dest);
		else backTo(at);
		renameAfter();
	};

	/** After a header's menu closed: back on the header (or where the focus was sent), then a rename. */
	const afterHeadMenu = (e: Event) => {
		e.preventDefault();
		const at = headTarget.current;
		headTarget.current = null;
		if (!at) return;
		const dest = colDest.current;
		colDest.current = null;
		if (dest !== null) focusKey(dest);
		else backTo({ ...at, index: 0 });
		renameAfter();
	};

	/**
	 * After a cell's menu closed: back to the cell, or where its row was if a
	 * delete or a move took it away; then the edit "Edit cell" asked for.
	 */
	const afterCellMenu = (e: Event) => {
		e.preventDefault();
		const at = menuTarget.current;
		if (!at) return;
		restore(at);
		if (editAfterMenu.current) {
			editAfterMenu.current = false;
			const row = order.indexOf(at.row);
			const col = cols.findIndex((c) => c.key === at.col);
			if (row >= 0 && col >= 0) startEdit({ row, col });
		}
	};

	/** The cell menu's items for where it was opened, while that row is still there. */
	const cellMenuItems = (): TableMenuItem[] =>
		menuAt && order.includes(menuAt.row)
			? (menuItems({
					row: order.indexOf(menuAt.row),
					col: Math.max(
						0,
						cols.findIndex((c) => c.key === menuAt.col),
					),
				}) ?? [])
			: [];

	/** The header menu's items for the column it was opened on, while it is still there. */
	const headMenuItems = (): TableMenuItem[] =>
		headMenuAt && colKeys.includes(headMenuAt.col)
			? columnItems(colKeys.indexOf(headMenuAt.col), headMenuAt.row)
			: [];

	// Touch: a finger held still on a cell or a header opens its menu as a
	// sheet. Listened for on the box, as the handles' pointer is; a drift, a
	// lift or the browser taking the gesture for a scroll calls it off.
	const longPress = (cell: HTMLTableCellElement) => {
		const tr = cell.parentElement as HTMLElement | null;
		if (!tr) return;
		const c = cell.cellIndex;
		let opened = false;
		if (tr.closest("thead")) opened = hasColumnMenu && openHeadMenu(cell, c);
		else {
			const r = tr.dataset.row ? order.indexOf(tr.dataset.row) : -1;
			opened = r >= 0 && hasMenu && openCellMenu(cell, r, c);
		}
		if (!opened) return;
		pressedAt.current = Date.now();
		setSheet(tr.closest("thead") ? "head" : "cell");
	};
	const onLongPress = useRef(longPress);
	onLongPress.current = longPress;

	useEffect(() => {
		const el = box.current;
		if (!touch || !el) return;
		let timer: number | null = null;
		let start: { x: number; y: number } | null = null;
		const cancel = () => {
			if (timer !== null) window.clearTimeout(timer);
			timer = null;
			start = null;
		};
		const down = (e: PointerEvent) => {
			tapFrom.current = document.activeElement;
			cancel();
			if (e.pointerType === "mouse" || !e.isPrimary) return;
			const target = e.target as Element;
			// An editor open in the cell keeps the finger for its own text.
			if (target.closest?.("input, textarea, [contenteditable=true]")) return;
			const cell = target.closest?.("td, th") as HTMLTableCellElement | null;
			if (!cell || !el.contains(cell)) return;
			start = { x: e.clientX, y: e.clientY };
			timer = window.setTimeout(() => {
				timer = null;
				start = null;
				onLongPress.current(cell);
			}, LONG_PRESS_MS);
		};
		const move = (e: PointerEvent) => {
			if (start && pressMoved(start, { x: e.clientX, y: e.clientY })) {
				cancel();
			}
		};
		el.addEventListener("pointerdown", down);
		el.addEventListener("pointermove", move);
		el.addEventListener("pointerup", cancel);
		el.addEventListener("pointercancel", cancel);
		return () => {
			cancel();
			el.removeEventListener("pointerdown", down);
			el.removeEventListener("pointermove", move);
			el.removeEventListener("pointerup", cancel);
			el.removeEventListener("pointercancel", cancel);
		};
	}, [touch]);

	// What the long-press sheets act on: the cell's row, the header's column.
	const menuRow = menuAt ? rows[order.indexOf(menuAt.row)] : undefined;
	const headCol = headMenuAt ? cols[colKeys.indexOf(headMenuAt.col)] : undefined;

	const handleEls = (
		<TableHandles
			ref={handles}
			row={() =>
				handleRow
					? ([...(box.current?.querySelectorAll<HTMLElement>("tbody > tr[data-row]") ?? [])].find(
							(tr) => tr.dataset.row === handleRow.key,
						) ?? null)
					: null
			}
			column={() =>
				handleCol
					? (box.current?.querySelectorAll<HTMLElement>("thead > tr > th")[spotCol] ?? null)
					: null
			}
			scroller={() => box.current?.querySelector<HTMLElement>(":scope > div") ?? null}
			// Read when the menu opens; drawn whenever a row feature is on, hidden
			// while no row is active (the header, say), so the tab order holds still.
			rowItems={
				onAdd || onMove || onDelete
					? () => (handleRow && handleCol ? rowItems(spotRow, handleCol.key) : [])
					: []
			}
			columnItems={handleCol ? columnItems(spotCol, spot?.row ?? null) : []}
			rowLabel={
				handleRow ? tableMenuText.rowHandle(rowName(handleRow)) : tableMenuText.rowHandleIdle
			}
			rowTitle={handleRow ? rowName(handleRow) : undefined}
			columnTitle={handleCol?.label}
			columnLabel={
				handleCol ? tableMenuText.columnHandle(handleCol.label) : tableMenuText.columnHandleIdle
			}
			// Under the pointer, or on the focused cell while working from the
			// keyboard. A click focuses a cell too, but the handles do not stay
			// on it once the pointer leaves the table.
			// On touch: on the tapped cell while the focus is in the table.
			visible={touch ? focusIn : hover !== null || (focusIn && keyboard)}
			reachable={focusIn}
			onOpenChange={(which) => {
				if (which) {
					pending.current = null;
					handleTarget.current = spot && {
						...spot,
						index: Math.max(0, spotRow),
						colIndex: Math.max(0, spotCol),
					};
					setHandleAt(spot);
				} else setHandleAt(null);
			}}
			onCloseAutoFocus={(e) => {
				e.preventDefault();
				backFromHandle();
			}}
		/>
	);

	return (
		<div
			ref={containerRef}
			data-slot="data-table"
			className={cn("flex min-w-0 flex-col items-start gap-1.5", className)}
		>
			{/* The box the handles sit in: outside the sideways scroll, so they are not
			    clipped. A column, so a table given a height scrolls its rows in its frame. */}
			<div
				ref={boxRef}
				className={cn(
					"relative flex min-h-0 w-full flex-col [&>[data-slot=table-frame]]:min-h-0",
					// A held finger opens the menu, not the text selection and its callout.
					touch && "select-none [-webkit-touch-callout:none]",
				)}
			>
				<Table
					role="grid"
					aria-label={label}
					aria-rowcount={Math.max(1, rows.length) + 1}
					aria-multiselectable={multi ? true : undefined}
					variant={variant}
					density={density}
					// Clipped, not hidden: a hidden overflow makes the table its own
					// scroller, and the sticky header would stick to nothing.
					className="overflow-clip"
				>
					{hasColumnMenu && !touch ? (
						<ContextMenu
							onOpenChange={(open) => {
								if (!open) setHeadMenuAt(null);
							}}
						>
							<ContextMenuTrigger asChild>{head}</ContextMenuTrigger>
							<ContextMenuContent className="min-w-48" onCloseAutoFocus={afterHeadMenu}>
								<TableMenuContextItems items={headMenuItems()} />
							</ContextMenuContent>
						</ContextMenu>
					) : (
						head
					)}
					{hasMenu && !touch ? (
						<ContextMenu
							onOpenChange={(open) => {
								if (!open) setMenuAt(null);
							}}
						>
							<ContextMenuTrigger asChild>{body}</ContextMenuTrigger>
							<ContextMenuContent className="min-w-48" onCloseAutoFocus={afterCellMenu}>
								<TableMenuContextItems items={cellMenuItems()} />
							</ContextMenuContent>
						</ContextMenu>
					) : (
						body
					)}
				</Table>
				{handleEls}
				{touch ? (
					<>
						<TableTouchMenu
							open={sheet === "cell"}
							onOpenChange={(open) => {
								if (!open) setSheet(null);
							}}
							items={cellMenuItems()}
							title={menuRow ? rowName(menuRow) : undefined}
							label={tableMenuText.rowHandle(menuRow ? rowName(menuRow) : "")}
							onCloseAutoFocus={afterCellMenu}
						/>
						<TableTouchMenu
							open={sheet === "head"}
							onOpenChange={(open) => {
								if (!open) setSheet(null);
							}}
							items={headMenuItems()}
							title={headCol?.label}
							label={tableMenuText.columnHandle(headCol?.label ?? "")}
							onCloseAutoFocus={afterHeadMenu}
						/>
					</>
				) : null}
			</div>
			{touch && picking ? (
				// Picking rows: how many, and the way out. Sticks to the bottom of a
				// long page so the way out stays in reach.
				<div
					data-slot="data-table-picking"
					className="sticky bottom-0 z-[4] flex w-full items-center justify-between gap-2 bg-bg-surface py-1"
				>
					<span className="text-sm text-text-secondary tabular-nums" aria-live="polite">
						{tableMenuText.rowsSelected(selected.length)}
					</span>
					<Button
						variant="secondary"
						size="sm"
						onClick={() => {
							setPicking(false);
							select([]);
						}}
					>
						{tableMenuText.doneSelecting}
					</Button>
				</div>
			) : null}
			{onAdd ? (
				<Button
					ref={addButton}
					variant="ghost"
					size="sm"
					onClick={() => {
						pending.current = null;
						onAdd(rows.length);
					}}
				>
					<Plus />
					Add row
				</Button>
			) : null}
		</div>
	);
}
