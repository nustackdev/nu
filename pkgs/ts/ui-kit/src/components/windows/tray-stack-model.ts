// The tray stack's decisions, as plain functions: which trays are in the
// stack and in what order, which windows are open, how the desktop lays them
// out, how big each one is and where it sits. No React. The stack
// (./tray.tsx) only feeds them.
//
// The state is the app's, held wherever it likes (the kit persists nothing):
//
//   mode       how a desktop lays the windows out:
//                bottom  one strip: the open windows side by side in a row,
//                        each right above its item in the bar, as wide, one
//                        height for them all; the bar's row scrolls when
//                        they do not fit
//                side    one panel docked on the right of the stage, full
//                        height; the app moves its body clear of it
//                free    windows anywhere in the layer, the sidebar
//                        included, several, dragged by their header
//   order      the trays in the stack, one bar item each, in the order they
//              came in, oldest first. Opening or raising one never moves it
//   open       the windows open in bottom and free, in raise order: the one
//              in front last. Empty in side
//   side       the panel's tray in side, null when the panel is shut. Null
//              in the other modes
//   front      the tray last brought forward. The phone's screen shows it
//   minimized  the phone's screen closed, the tray bar alone showing
//   sizes      each tray's window size, by id, once someone resizes it. An
//              id with none takes the default, which follows the container.
//              Free takes both axes; bottom only the width (the strip's
//              height is its own)
//   positions  each tray's free place, by id, once someone moves it: pinned
//              to the layer's nearest corner (`TrayPlace`). An id with none
//              takes a cascade from its place in `order`
//   sideWidth  the side panel's width, null for the default
//   bottomHeight
//              the bottom strip's height, one for all its windows, null
//              for the default
//
// Every function takes a state and returns a new one, the same object when
// nothing changes, so a caller can skip a render or a write on identity.
//
// Modes: switching keeps what is open. Into side, the window in front goes
// to the panel and the rest close (the panel holds one); out of side, the
// panel's tray is the one window open.
//
// The cap: opening past it evicts the leftmost tray that is not showing
// (no window open, not the phone's front), then the leftmost that is not the
// one opening. Closing the front brings its right neighbour forward, else
// its left one, the way a browser does.
//
// Geometry (`TrayArea`): every box is in the stack's own px (the layer it
// draws in). Free windows keep to one box, the docked modes (bottom and
// side) to another; the app picks both (the stack's `bounds`), so free
// windows may roam the whole window while docked ones keep to the app's
// main surface. The bar sits in the docked box's bottom right corner.
// Defaults per mode (the app overrides any, `TrayLimitRules`):
//
//   bottom  handles: top, left, right, top-left, top-right. Min 280 x 200.
//           Max width 50% of the box (and never past its margins), height
//           60% of the box.
//           The windows are one strip: each stands on its item in the bar,
//           as wide, so they sit side by side in bar order and never
//           overlap. A side edge sets that window's width (the row grows
//           or shrinks, its neighbours shift along, and it scrolls when it
//           does not fit); the top edge sets the strip's height
//   free    handles: every edge and corner. Min 280 x 200, max its box.
//           Its header always stays inside the box (the body may run off
//           the bottom); pinned to the box's nearest corner, so a resize
//           of the box keeps it where it was parked. A move snaps to the
//           box's edges and to any lines the app adds
//   side    handle: left. Min width 300, max 50% of the box
//
// Precedence on every axis: the room beats the minimum, the minimum beats
// the maximum (px or a share of the box). Sizes and places are stored in px
// and clamped on read, never rewritten, so shrinking the window and growing
// it back gives the same layout.

export type TrayMode = "bottom" | "side" | "free";

export type TraySize = { width: number; height: number };

export type TrayPoint = { x: number; y: number };

/** A corner of the free box a window is pinned to. */
export type TrayCorner = "top-left" | "top-right" | "bottom-left" | "bottom-right";

/**
 * Where a free window is held: `x` off the free box's edge at that corner's
 * side, `y` off its top or bottom edge, px, to the window's own edges. A
 * place with no corner is an older top left in the docked box, read as is.
 */
export type TrayPlace = TrayPoint & { corner?: TrayCorner };

/** A box in the layer's px. */
export type TrayRect = { x: number; y: number; width: number; height: number };

/**
 * Where a stack lays out, in its own px: the box free windows keep to, the
 * box the docked modes (bottom, side) and the bar keep to, and the extra
 * lines a free move snaps to (across: `x`, down: `y`).
 */
export type TrayArea = {
	free: TrayRect;
	docked: TrayRect;
	lines?: { x: readonly number[]; y: readonly number[] };
};

/** One axis's rule: a min, and a max in px and/or as a share of the box (the smaller wins). */
export type TrayAxisRule = { min?: number; max?: number; maxShare?: number };

/** A mode's size rules, per axis. */
export type TrayLimitRule = { width?: TrayAxisRule; height?: TrayAxisRule };

/** Size rules per mode; what is left out takes the default (`TRAY_LIMIT_RULES`). */
export type TrayLimitRules = Partial<Record<TrayMode, TrayLimitRule>>;

/** What a handle may pull a window to: a box its edges stay in, and each axis's min and max. */
export type TrayLimits = {
	left: number;
	top: number;
	right: number;
	bottom: number;
	minWidth: number;
	maxWidth: number;
	minHeight: number;
	maxHeight: number;
	/** The lowest the window's top may go (free: the header stays in the layer). */
	maxTop?: number;
};

export type TrayStackState = {
	/** How a desktop lays the windows out. */
	mode: TrayMode;
	/** The trays in the stack, in bar order: the order they came in, oldest first. */
	order: readonly string[];
	/** The windows open in bottom and free, in raise order (front last). Empty in side. */
	open: readonly string[];
	/** The side panel's tray; null when it is shut, and in the other modes. */
	side: string | null;
	/** The tray last brought forward, one of `order`; the phone's screen shows it. */
	front: string | null;
	/** The phone's screen closed, the tray bar alone showing. */
	minimized: boolean;
	/** Each tray's window size, by id; an id with none takes the default. */
	sizes: Readonly<Record<string, TraySize>>;
	/** Each tray's place in free, by id; an id with none takes a cascade. */
	positions: Readonly<Record<string, TrayPlace>>;
	/** The side panel's width; null for the default. */
	sideWidth: number | null;
	/** The bottom strip's height, shared by its windows; null for the default. */
	bottomHeight: number | null;
};

/** A window's edge or corner a resize pulls. */
export type TrayEdge =
	| "top"
	| "right"
	| "bottom"
	| "left"
	| "top-left"
	| "top-right"
	| "bottom-left"
	| "bottom-right";

/** How many trays a stack holds unless told otherwise. */
export const TRAY_MAX = 3;

/** The gap between the bar and its container's edges, and the room a window keeps off them, px. */
export const TRAY_MARGIN = 20;

/** The bar's thickness: a 28 item, 4 of padding each side and the border, px. */
export const TRAY_BAR = 38;

/** The gap between the bar and a bottom window over it, px. */
export const TRAY_GAP = 8;

/** The side panel's strip on the right that keeps the bar clear of its content, px. */
export const TRAY_SIDE_GUTTER = TRAY_BAR + 2 * TRAY_MARGIN;

/** The side panel's default width, without the gutter, px. */
export const TRAY_SIDE_WIDTH = 420;

/** The side panel's narrowest, while the container has the room, px. */
export const TRAY_SIDE_MIN = 300;

/** The side panel's widest, as a share of the stage's width. */
export const TRAY_SIDE_SHARE = 0.5;

/** A bottom window's widest, as a share of the stage's width. */
export const TRAY_BOTTOM_WIDTH_SHARE = 0.5;

/** A bottom window's tallest, as a share of the stage's height. */
export const TRAY_BOTTOM_SHARE = 0.6;

/** A window header's height: what a free window always keeps inside the layer, px. */
export const TRAY_HEADER = 40;

/** How near a free move comes to a snap line before it lands on it, px. */
export const TRAY_SNAP = 10;

/** How far in from the layer's edges a free window snaps, px. */
export const TRAY_CLEARANCE = 8;

/** The step between two free windows that never moved, px. */
export const TRAY_CASCADE = 28;

/** The smallest a window gets while the container has the room. */
export const TRAY_MIN_SIZE: TraySize = { width: 280, height: 200 };

/** The default width, and the default height's ceiling. */
export const TRAY_DEFAULT_SIZE: TraySize = { width: 380, height: 480 };

/** The default height's share of the container's height. */
export const TRAY_DEFAULT_SHARE = 0.7;

/** How far one arrow key moves a handle or a free window, px. */
export const TRAY_KEY_STEP = 16;

/** How far one arrow key moves them with Shift held, px. */
export const TRAY_KEY_BIG = 64;

const MODES: readonly TrayMode[] = ["bottom", "side", "free"];

function unique(ids: readonly string[]): string[] {
	return [...new Set(ids)];
}

/**
 * A stack state, empty unless told: bottom, nothing open, default sizes. What
 * it is given is made whole: duplicates dropped, `open`, `side` and `front`
 * held to `order`, `open` empty in side and `side` null out of it, a `front`
 * that is not in the stack falls to the last of `order`. Keys it does not
 * know are dropped.
 */
export function trayStackState(init: Partial<TrayStackState> = {}): TrayStackState {
	const order = unique(init.order ?? []);
	const mode = init.mode && MODES.includes(init.mode) ? init.mode : "bottom";
	const inStack = (id: string | null | undefined): id is string => id != null && order.includes(id);
	const open = mode === "side" ? [] : unique(init.open ?? []).filter(inStack);
	const side = mode === "side" && inStack(init.side) ? init.side : null;
	const front = inStack(init.front) ? init.front : (order[order.length - 1] ?? null);
	return {
		mode,
		order,
		open,
		side,
		front,
		minimized: order.length > 0 && init.minimized === true,
		sizes: init.sizes ?? {},
		positions: init.positions ?? {},
		sideWidth: init.sideWidth ?? null,
		bottomHeight: init.bottomHeight ?? null,
	};
}

/** What opening a tray did, beside the new state. */
export type TrayOpened = {
	state: TrayStackState;
	/** Trays pushed out past the cap, in bar order. */
	evicted: string[];
};

function capOf(max: number): number {
	return Number.isFinite(max) ? Math.max(1, Math.trunc(max)) : TRAY_MAX;
}

/** Whether `id`'s window is open, in whatever way the mode shows it. */
export function isTrayOpen(state: TrayStackState, id: string): boolean {
	return state.mode === "side" ? state.side === id : state.open.includes(id);
}

/** `ids` taken out of the stack: the bar, the windows, the panel and the front. */
function without(state: TrayStackState, ids: readonly string[]): TrayStackState {
	if (!ids.some((id) => state.order.includes(id))) return state;
	const order = state.order.filter((x) => !ids.includes(x));
	let front = state.front;
	if (front !== null && ids.includes(front)) {
		// The nearest neighbour that stays, right first.
		const at = state.order.indexOf(front);
		front = null;
		for (let d = 1; d < state.order.length && front === null; d++) {
			const right = state.order[at + d];
			const left = state.order[at - d];
			if (right !== undefined && order.includes(right)) front = right;
			else if (left !== undefined && order.includes(left)) front = left;
		}
	}
	return {
		...state,
		order,
		open: state.open.filter((x) => !ids.includes(x)),
		side: state.side !== null && ids.includes(state.side) ? null : state.side,
		front,
		minimized: order.length === 0 ? false : state.minimized,
	};
}

/**
 * The stack held to `max` trays. The leftmost that is not showing goes
 * first (no window open, not the front, and none open in `before`, the
 * stack an open just changed: in side the panel it took was in view), then
 * of the showing the one raised longest ago, never `keep`. Evicted is empty
 * and the state the same object when it fits.
 */
export function trimTrays(
	state: TrayStackState,
	max: number = TRAY_MAX,
	keep: string | null = null,
	before: TrayStackState = state,
): TrayOpened {
	const cap = capOf(max);
	if (state.order.length <= cap) return { state, evicted: [] };
	const left = [...state.order];
	const evicted: string[] = [];
	const showing = (x: string) => isTrayOpen(state, x) || isTrayOpen(before, x) || x === state.front;
	// Raise order: the window on top, the one in use, goes last.
	const raised = (x: string) => state.open.indexOf(x);
	const oldest = (xs: string[]) =>
		xs.reduce<string | undefined>(
			(a, x) => (a === undefined || raised(x) < raised(a) ? x : a),
			undefined,
		);
	while (left.length > cap) {
		const victim =
			left.find((x) => x !== keep && !showing(x)) ??
			oldest(left.filter((x) => x !== keep)) ??
			left[0];
		left.splice(left.indexOf(victim), 1);
		evicted.push(victim);
	}
	evicted.sort((a, b) => state.order.indexOf(a) - state.order.indexOf(b));
	return { state: without(state, evicted), evicted };
}

/**
 * Open `id`'s window and bring it forward, adding it to the stack (at the
 * bar's end) when it is new. In side it takes the panel. Past `max` the
 * stack evicts (see `trimTrays`), reported so the app can let them go.
 */
export function openTray(state: TrayStackState, id: string, max: number = TRAY_MAX): TrayOpened {
	const added = state.order.includes(id) ? state : { ...state, order: [...state.order, id] };
	const shown = setTrayOpen(added, id, true);
	return trimTrays(shown, max, id, state);
}

/**
 * Open or close `id`'s window, leaving it in the stack. Opened, it comes to
 * the front (in side it takes the panel). An id not in the stack changes
 * nothing: this never adds one.
 */
export function setTrayOpen(state: TrayStackState, id: string, open: boolean): TrayStackState {
	if (!state.order.includes(id)) return state;
	if (state.mode === "side") {
		if (open) {
			if (state.side === id && state.front === id && !state.minimized) return state;
			return { ...state, side: id, front: id, minimized: false };
		}
		return state.side === id ? { ...state, side: null } : state;
	}
	if (open) {
		const top = state.open[state.open.length - 1] === id;
		if (top && state.front === id && !state.minimized) return state;
		return {
			...state,
			open: [...state.open.filter((x) => x !== id), id],
			front: id,
			minimized: false,
		};
	}
	return state.open.includes(id) ? { ...state, open: state.open.filter((x) => x !== id) } : state;
}

/** Open `id`'s window when it is shut, shut it when it is open: a bar item's click. */
export function toggleTray(state: TrayStackState, id: string): TrayStackState {
	return setTrayOpen(state, id, !isTrayOpen(state, id));
}

/**
 * Bring an open window to the top of the others (free draws them in this
 * order) and make it the front. A shut or unknown one changes nothing.
 */
export function raiseTray(state: TrayStackState, id: string): TrayStackState {
	if (!isTrayOpen(state, id)) return state;
	return setTrayOpen(state, id, true);
}

/**
 * Bring `id` forward on the phone: the screen opens on it. The bar order
 * stays. An id not in the stack changes nothing.
 */
export function focusTray(state: TrayStackState, id: string): TrayStackState {
	if (!state.order.includes(id)) return state;
	if (state.front === id && !state.minimized) return state;
	return { ...state, front: id, minimized: false };
}

/**
 * Take `id` out of the stack: its item and its window go. If it was the
 * front, its right neighbour comes forward, else its left one. Its size and
 * place are kept, for when it comes back.
 */
export function closeTray(state: TrayStackState, id: string): TrayStackState {
	return without(state, [id]);
}

/** Empty the stack. Sizes, places, the panel's width and the strip's height are kept. */
export function closeAllTrays(state: TrayStackState): TrayStackState {
	return state.order.length ? without(state, state.order) : state;
}

/**
 * Lay the windows out another way, keeping what is open. Into side, the
 * window in front takes the panel and the rest close; out of it, the
 * panel's tray is the one window open.
 */
export function setTrayMode(state: TrayStackState, mode: TrayMode): TrayStackState {
	if (mode === state.mode || !MODES.includes(mode)) return state;
	if (mode === "side") {
		const side = state.open[state.open.length - 1] ?? null;
		return { ...state, mode, open: [], side, front: side ?? state.front };
	}
	if (state.mode === "side") {
		return { ...state, mode, open: state.side === null ? [] : [state.side], side: null };
	}
	return { ...state, mode };
}

/** Close the phone's screen to the tray bar, or open it again. An empty stack stays open. */
export function setTraysMinimized(state: TrayStackState, minimized: boolean): TrayStackState {
	const next = minimized && state.order.length > 0;
	return next === state.minimized ? state : { ...state, minimized: next };
}

/** Close the phone's screen, or open it, whichever it is not. */
export function toggleTraysMinimized(state: TrayStackState): TrayStackState {
	return setTraysMinimized(state, !state.minimized);
}

function sameSize(a: TraySize | undefined, b: TraySize | null): boolean {
	if (!a || !b) return !a && !b;
	return a.width === b.width && a.height === b.height;
}

/** Give `id`'s window `size`; null goes back to the default. */
export function resizeTray(
	state: TrayStackState,
	id: string,
	size: TraySize | null,
): TrayStackState {
	if (sameSize(state.sizes[id], size)) return state;
	const sizes = { ...state.sizes };
	if (size) sizes[id] = { width: size.width, height: size.height };
	else delete sizes[id];
	return { ...state, sizes };
}

/** Put `id`'s free window at `place`; null goes back to the cascade. */
export function moveTray(
	state: TrayStackState,
	id: string,
	place: TrayPlace | null,
): TrayStackState {
	const was = state.positions[id];
	if (!was && !place) return state;
	if (was && place && was.x === place.x && was.y === place.y && was.corner === place.corner) {
		return state;
	}
	const positions = { ...state.positions };
	if (place) {
		positions[id] = place.corner
			? { corner: place.corner, x: place.x, y: place.y }
			: { x: place.x, y: place.y };
	} else delete positions[id];
	return { ...state, positions };
}

/** Give the side panel `width`; null goes back to the default. */
export function setTraySideWidth(state: TrayStackState, width: number | null): TrayStackState {
	return width === state.sideWidth ? state : { ...state, sideWidth: width };
}

/** Give the bottom strip `height`; null goes back to the default. */
export function setTrayBottomHeight(state: TrayStackState, height: number | null): TrayStackState {
	return height === state.bottomHeight ? state : { ...state, bottomHeight: height };
}

/**
 * The trays the bar shows: in the stack and drawn by the app, in bar order.
 * The cap is not applied here: it is enforced where trays open
 * (`openTray`), the one place it lives, so nothing in the stack is ever
 * hidden without being evicted.
 */
export function shownTrays(state: TrayStackState, drawn: ReadonlySet<string>): string[] {
	return state.order.filter((id) => drawn.has(id));
}

/**
 * The windows a desktop draws open, in raise order (front last): the
 * panel's tray in side, the open ones otherwise, each only when `live`
 * holds it (drawn by the app and not locked).
 */
export function shownWindows(state: TrayStackState, live: ReadonlySet<string>): string[] {
	if (state.mode === "side") {
		return state.side !== null && state.order.includes(state.side) && live.has(state.side)
			? [state.side]
			: [];
	}
	return state.open.filter((id) => state.order.includes(id) && live.has(id));
}

/**
 * The tray the phone's screen shows: `front` when the app draws it, else the
 * nearest drawn neighbour by the close rule (right first), else null.
 */
export function shownFront(state: TrayStackState, drawn: ReadonlySet<string>): string | null {
	const { front, order } = state;
	if (front === null || !order.includes(front)) {
		return [...order].reverse().find((id) => drawn.has(id)) ?? null;
	}
	if (drawn.has(front)) return front;
	const at = order.indexOf(front);
	for (let d = 1; d < order.length; d++) {
		const right = order[at + d];
		if (right !== undefined && drawn.has(right)) return right;
		const left = order[at - d];
		if (left !== undefined && drawn.has(left)) return left;
	}
	return null;
}

/**
 * The trays whose window is live on this device, the ones an app lets run
 * (a live view, a pane): on a desktop the windows drawn open (`shownWindows`),
 * on the phone (`touch`) the front tray alone, its screen open or closed to
 * the tray bar. `live` as for `shownWindows`.
 */
export function runningTrays(
	state: TrayStackState,
	live: ReadonlySet<string>,
	touch: boolean,
): string[] {
	if (!touch) return shownWindows(state, live);
	const front = shownFront(state, live);
	return front === null ? [] : [front];
}

// -- Geometry -------------------------------------------------------------------

/** The bar's offset off the docked box's right and bottom edges, the default for each axis. */
const MARGINS: TrayPoint = { x: TRAY_MARGIN, y: TRAY_MARGIN };

/** The size rules each mode takes unless the app gives its own. */
export const TRAY_LIMIT_RULES: Readonly<Record<TrayMode, TrayLimitRule>> = {
	bottom: {
		width: { min: TRAY_MIN_SIZE.width, maxShare: TRAY_BOTTOM_WIDTH_SHARE },
		height: { min: TRAY_MIN_SIZE.height, maxShare: TRAY_BOTTOM_SHARE },
	},
	side: { width: { min: TRAY_SIDE_MIN, maxShare: TRAY_SIDE_SHARE } },
	free: { width: { min: TRAY_MIN_SIZE.width }, height: { min: TRAY_MIN_SIZE.height } },
};

/** A stack's area where one box, `width` by `height` at the origin, holds every mode (or `docked` the docked ones). */
export function trayArea(width: number, height: number, docked?: TrayRect): TrayArea {
	const free = { x: 0, y: 0, width, height };
	return { free, docked: docked ?? free };
}

function clamp(v: number, lo: number, hi: number): number {
	return Math.min(Math.max(v, lo), hi);
}

/**
 * `value` held between `min` and `max`, rounded. When `max` is under `min`
 * (the room is smaller than the minimum) `max` wins: never a spill.
 */
export function fitTrayAxis(value: number, min: number, max: number): number {
	const v = Number.isFinite(value) ? value : min;
	return Math.round(clamp(v, Math.min(min, max), max));
}

/** The side panel's right edge off the docked box's: the bar's offset, its width and the gap past it. */
function sideRight(m: TrayPoint): number {
	return m.x + TRAY_BAR + TRAY_GAP;
}

/** The line a bottom window rests on: the bar's top less the gap. */
function bottomLine(area: TrayArea, m: TrayPoint): number {
	const d = area.docked;
	return d.y + d.height - (m.y + TRAY_BAR + TRAY_GAP);
}

/** An axis's min and max from its rule over a box `span` long, the room `room` capping the max. */
function axis(rule: TrayAxisRule | undefined, span: number, room: number): [number, number] {
	const min = rule?.min ?? 0;
	let max = room;
	if (rule?.max !== undefined) max = Math.min(max, Math.max(min, rule.max));
	if (rule?.maxShare !== undefined)
		max = Math.min(max, Math.max(min, Math.round(rule.maxShare * span)));
	return [min, Math.max(0, Math.min(max, room))];
}

/**
 * What a window in `mode` may be pulled to in `area`: its box and each
 * axis's min and max, by `rules` over the defaults. The room beats the
 * min, the min beats the max. `rect` is a free window's own, so a body
 * already past the box's bottom is never pulled up by a resize. `margin`
 * is the bar's offset.
 */
export function trayLimits(
	mode: TrayMode,
	area: TrayArea,
	margin: TrayPoint = MARGINS,
	rect?: TrayRect,
	rules: TrayLimitRules = {},
): TrayLimits {
	const rule = rules[mode] ?? TRAY_LIMIT_RULES[mode];
	const d = area.docked;
	if (mode === "free") {
		const f = area.free;
		const [minWidth, maxWidth] = axis(rule.width, f.width, f.width);
		const [minHeight, maxHeight] = axis(rule.height, f.height, f.height);
		const bottom = f.y + f.height;
		return {
			left: f.x,
			top: f.y,
			right: f.x + f.width,
			bottom: rect ? Math.max(bottom, rect.y + rect.height) : bottom,
			minWidth,
			maxWidth,
			minHeight,
			maxHeight,
			maxTop: Math.max(f.y, bottom - TRAY_HEADER),
		};
	}
	if (mode === "bottom") {
		const line = bottomLine(area, margin);
		const [minWidth, maxWidth] = axis(rule.width, d.width, d.width - 2 * margin.x);
		const [minHeight, maxHeight] = axis(rule.height, d.height, line - (d.y + margin.y));
		return {
			left: d.x + margin.x,
			top: line - maxHeight,
			right: d.x + d.width - margin.x,
			bottom: line,
			minWidth,
			maxWidth,
			minHeight,
			maxHeight,
		};
	}
	const right = d.x + d.width - sideRight(margin);
	const [minWidth, maxWidth] = axis(rule.width, d.width, d.width - sideRight(margin) - margin.x);
	return {
		left: right - maxWidth,
		top: d.y + margin.y,
		right,
		bottom: d.y + d.height - margin.y,
		minWidth,
		maxWidth,
		minHeight: 0,
		maxHeight: Math.max(0, d.height - 2 * margin.y),
	};
}

/** A window's size before anyone resizes it: 380 wide, 70% of its box's height up to 480. */
export function defaultTraySize(area: TrayArea, mode: TrayMode = "free"): TraySize {
	const tall = mode === "free" ? area.free.height : area.docked.height;
	return {
		width: TRAY_DEFAULT_SIZE.width,
		height: Math.min(TRAY_DEFAULT_SIZE.height, Math.round(tall * TRAY_DEFAULT_SHARE)),
	};
}

/** `size` held to `limits`, each axis on its own. */
export function clampTraySize(size: TraySize, limits: TrayLimits): TraySize {
	return {
		width: fitTrayAxis(size.width, limits.minWidth, limits.maxWidth),
		height: fitTrayAxis(size.height, limits.minHeight, limits.maxHeight),
	};
}

/**
 * The size `id`'s window draws at in `area`, in the state's mode (bottom or
 * free): the stored one or the default, clamped on read. In bottom the
 * height is the strip's, the same for every window.
 */
export function traySizeIn(
	state: TrayStackState,
	id: string,
	area: TrayArea,
	margin: TrayPoint = MARGINS,
	rules: TrayLimitRules = {},
): TraySize {
	const mode = state.mode === "side" ? "free" : state.mode;
	const fallback = defaultTraySize(area, mode);
	const own = state.sizes[id] ?? fallback;
	const stored =
		mode === "bottom" ? { width: own.width, height: state.bottomHeight ?? fallback.height } : own;
	return clampTraySize(stored, trayLimits(mode, area, margin, undefined, rules));
}

/**
 * Where a free window that never moved sits: where the side panel would
 * (by the docked box's top right, clear of the bar), a cascade step per
 * place in the bar.
 */
export function defaultTrayPlace(
	index: number,
	area: TrayArea,
	margin: TrayPoint = MARGINS,
): TrayPlace {
	const step = Math.max(0, index) * TRAY_CASCADE;
	const { free: f, docked: d } = area;
	return {
		corner: "top-right",
		x: f.x + f.width - (d.x + d.width) + sideRight(margin) + step,
		y: d.y - f.y + margin.y + step,
	};
}

/** Where a window `size` big at `place` sits, before the header rule. */
function fromPlace(place: TrayPlace, size: TraySize, area: TrayArea): TrayPoint {
	const x = Number.isFinite(place.x) ? place.x : 0;
	const y = Number.isFinite(place.y) ? place.y : 0;
	if (!place.corner) return { x: area.docked.x + x, y: area.docked.y + y };
	const f = area.free;
	const right = place.corner.endsWith("right");
	const bottom = place.corner.startsWith("bottom");
	return {
		x: right ? f.x + f.width - x - size.width : f.x + x,
		y: bottom ? f.y + f.height - y - size.height : f.y + y,
	};
}

/**
 * The one placement rule for a free window: wholly inside its box across,
 * its header inside it down (the body may run off the bottom).
 */
function keepHeader(p: TrayPoint, size: TraySize, area: TrayArea): TrayPoint {
	const f = area.free;
	return {
		x: Math.round(clamp(p.x, f.x, Math.max(f.x, f.x + f.width - size.width))),
		y: Math.round(clamp(p.y, f.y, Math.max(f.y, f.y + f.height - TRAY_HEADER))),
	};
}

/** Where `id`'s free window draws in `area`, and how big: stored or cascaded, clamped on read. */
export function trayFreeRect(
	state: TrayStackState,
	id: string,
	area: TrayArea,
	margin: TrayPoint = MARGINS,
	rules: TrayLimitRules = {},
): TrayRect {
	const size = clampTraySize(
		state.sizes[id] ?? defaultTraySize(area, "free"),
		trayLimits("free", area, margin, undefined, rules),
	);
	const index = Math.max(0, state.order.indexOf(id));
	const place = state.positions[id] ?? defaultTrayPlace(index, area, margin);
	const p = keepHeader(fromPlace(place, size, area), size, area);
	return { ...p, ...size };
}

/**
 * The place a free window at `rect` is pinned by: its box's nearest
 * corner, and its distance off that corner's edges. Down, only the part of
 * the body inside the box counts.
 */
export function trayPlaceOf(rect: TrayRect, area: TrayArea): TrayPlace {
	const f = area.free;
	const y = rect.y - f.y;
	const x = rect.x - f.x;
	const seen = Math.max(0, Math.min(rect.height, f.height - y));
	const left = x + rect.width / 2 < f.width / 2;
	const top = y + seen / 2 < f.height / 2;
	return {
		corner: `${top ? "top" : "bottom"}-${left ? "left" : "right"}` as TrayCorner,
		x: Math.round(left ? x : f.width - x - rect.width),
		y: Math.round(top ? y : f.height - y - rect.height),
	};
}

/** The side panel in `area`: docked at the box's right, clear of the bar, full height. */
export function traySideRect(
	state: TrayStackState,
	area: TrayArea,
	margin: TrayPoint = MARGINS,
	rules: TrayLimitRules = {},
): TrayRect {
	const limits = trayLimits("side", area, margin, undefined, rules);
	const width = fitTrayAxis(state.sideWidth ?? TRAY_SIDE_WIDTH, limits.minWidth, limits.maxWidth);
	return { x: limits.right - width, y: limits.top, width, height: limits.maxHeight };
}

/** Which way each axis grows as `edge` moves: +1 with the pointer, -1 against it, 0 not at all. */
export function trayEdgeSigns(edge: TrayEdge): { x: -1 | 0 | 1; y: -1 | 0 | 1 } {
	return {
		x: edge.includes("left") ? -1 : edge.includes("right") ? 1 : 0,
		y: edge.startsWith("top") ? -1 : edge.startsWith("bottom") ? 1 : 0,
	};
}

/**
 * The window after `edge` moved `dx`, `dy` from where it was at `start`,
 * held to `limits`: the far edge stays put, the pulled one stops at the
 * box, the max and the min (the room winning over the min). An edge leaves
 * the other axis as it was.
 */
export function resizeTrayRect(
	start: TrayRect,
	edge: TrayEdge,
	dx: number,
	dy: number,
	limits: TrayLimits,
): TrayRect {
	const s = trayEdgeSigns(edge);
	const minW = Math.min(limits.minWidth, limits.maxWidth);
	const minH = Math.min(limits.minHeight, limits.maxHeight);
	let { x, y, width, height } = start;
	if (s.x === 1) {
		const most = Math.min(limits.right, start.x + limits.maxWidth);
		width = clamp(start.x + start.width + dx, start.x + minW, Math.max(start.x + minW, most)) - x;
	} else if (s.x === -1) {
		const r = start.x + start.width;
		const least = Math.max(limits.left, r - limits.maxWidth);
		x = Math.min(Math.max(start.x + dx, least), r - minW);
		width = r - x;
	}
	if (s.y === 1) {
		const most = Math.min(limits.bottom, start.y + limits.maxHeight);
		height = clamp(start.y + start.height + dy, start.y + minH, Math.max(start.y + minH, most)) - y;
	} else if (s.y === -1) {
		const b = start.y + start.height;
		const least = Math.max(limits.top, b - limits.maxHeight);
		y = Math.min(
			Math.max(start.y + dy, least),
			b - minH,
			limits.maxTop ?? Number.POSITIVE_INFINITY,
		);
		height = b - y;
	}
	return {
		x: Math.round(x),
		y: Math.round(y),
		width: Math.round(width),
		height: Math.round(height),
	};
}

/**
 * A free window at `start` carried `dx`, `dy`: wholly inside its box
 * across, its header inside it down. Within `TRAY_SNAP` of a line it lands
 * on it: the box's edges `TRAY_CLEARANCE` in, and the area's own lines
 * (`lines`) from either side. Nothing else snaps.
 */
export function moveTrayRect(start: TrayRect, dx: number, dy: number, area: TrayArea): TrayRect {
	const f = area.free;
	const w = start.width;
	const h = start.height;
	const xMin = f.x;
	const yMin = f.y;
	const xMax = Math.max(xMin, f.x + f.width - w);
	const yMax = Math.max(yMin, f.y + f.height - TRAY_HEADER);
	let x = clamp(start.x + dx, xMin, xMax);
	let y = clamp(start.y + dy, yMin, yMax);
	const e = TRAY_CLEARANCE;
	const targets = (lo: number, hi: number, span: number, extra: readonly number[]) => {
		const out = [lo + e, hi - e - span];
		for (const at of extra) {
			if (at > lo && at < hi) out.push(at + e, at - e - span);
		}
		return out;
	};
	for (const to of targets(f.x, f.x + f.width, w, area.lines?.x ?? [])) {
		if (to >= xMin && to <= xMax && Math.abs(x - to) < TRAY_SNAP) {
			x = to;
			break;
		}
	}
	for (const to of targets(f.y, f.y + f.height, h, area.lines?.y ?? [])) {
		if (to >= yMin && to <= yMax && Math.abs(y - to) < TRAY_SNAP) {
			y = to;
			break;
		}
	}
	return { x: Math.round(x), y: Math.round(y), width: w, height: h };
}

/** Where an arrow key moves a handle or a window, a big step with Shift; null for a key it does not take. */
export function trayKeyDelta(key: string, big = false): TrayPoint | null {
	const step = big ? TRAY_KEY_BIG : TRAY_KEY_STEP;
	switch (key) {
		case "ArrowLeft":
			return { x: -step, y: 0 };
		case "ArrowRight":
			return { x: step, y: 0 };
		case "ArrowUp":
			return { x: 0, y: -step };
		case "ArrowDown":
			return { x: 0, y: step };
		default:
			return null;
	}
}

// -- Insets ---------------------------------------------------------------------

/**
 * How far the side panel reaches in from the docked box's right edge while
 * it is open: its width and its gutter, else nothing. `live` as for
 * `shownWindows`. What the app does with it is the app's.
 */
export function traySideInset(
	state: TrayStackState,
	area: TrayArea,
	live: ReadonlySet<string>,
	margin: TrayPoint = MARGINS,
	rules: TrayLimitRules = {},
): number {
	if (state.mode !== "side" || shownWindows(state, live).length === 0) return 0;
	return traySideRect(state, area, margin, rules).width + TRAY_BAR + 2 * margin.x;
}

/** How far the tallest of `rects` (the bottom strip's windows) reaches up from the docked box's bottom edge, 0 for none. */
export function trayBottomInset(rects: readonly TrayRect[], area: TrayArea): number {
	const floor = area.docked.y + area.docked.height;
	return rects.reduce((most, r) => Math.max(most, Math.round(floor - r.y)), 0);
}

// -- Focus ----------------------------------------------------------------------

/** Where focus goes after a change: into a tray, onto its bar item or tab, or back out. */
export type TrayFocusMove = { to: "tray" | "item"; id: string } | { to: "back" } | null;

/**
 * Focus after a desktop change, from the windows open before (`was`) and
 * after (`now`, both as `shownWindows` gives them), the stack after it, and
 * the tray that held focus (`held`, null when focus was outside every
 * window). A window that opens takes focus. A window that shut under focus
 * hands it to its bar item; one closed out of the stack to the window in
 * front, else back where focus came from.
 */
export function trayFocusAfter(
	was: readonly string[],
	now: readonly string[],
	order: readonly string[],
	held: string | null,
): TrayFocusMove {
	const added = now.filter((id) => !was.includes(id));
	if (added.length) return { to: "tray", id: added[added.length - 1] };
	if (held === null || now.includes(held) || !was.includes(held)) return null;
	if (order.includes(held)) return { to: "item", id: held };
	const top = now[now.length - 1];
	return top !== undefined ? { to: "tray", id: top } : { to: "back" };
}

/**
 * Focus after a phone change, from the stack before and after it and
 * whether focus was in the stack (or dropped to the page as what held it
 * went). A tray that comes forward or whose screen opens takes it,
 * unless the one in front closed while focus was elsewhere; closing the
 * screen hands it to the front tray's item in the bar; emptying the stack
 * sends it back.
 */
export function trayTouchFocusAfter(
	was: TrayStackState,
	now: TrayStackState,
	lost: boolean,
): TrayFocusMove {
	const a = was.order.length ? was.front : null;
	const b = now.order.length ? now.front : null;
	if (b && !now.minimized) {
		const closed = a !== null && a !== b && !now.order.includes(a);
		if ((b !== a || was.minimized) && (!closed || lost)) return { to: "tray", id: b };
		return null;
	}
	if (b && now.minimized && !was.minimized) return lost ? { to: "item", id: b } : null;
	if (!b && a && lost) return { to: "back" };
	return null;
}
