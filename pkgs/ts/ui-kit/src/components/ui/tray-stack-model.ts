// The tray stack's decisions, as plain functions: which trays are in the
// stack and in what order, which windows are open, how the desktop lays them
// out, how big each one is and where it sits. No React. The stack
// (./tray.tsx) only feeds them.
//
// The state is the app's, held wherever it likes (the kit persists nothing):
//
//   mode       how a desktop lays the windows out:
//                bottom  each open window right above its item in the bar,
//                        several side by side
//                side    one panel over the right of the container, full
//                        height; the app pads its body by its width
//                free    windows anywhere, several, dragged by their header
//   order      the trays in the stack, one bar item each, in the order they
//              came in, oldest first. Opening or raising one never moves it
//   open       the windows open in bottom and free, in raise order: the one
//              in front last. Empty in side
//   side       the panel's tray in side, null when the panel is shut. Null
//              in the other modes
//   front      the tray last brought forward. The phone's sheet shows it
//   minimized  the phone's sheet parked as the mini player
//   sizes      each tray's window size, by id, once someone resizes it. An
//              id with none takes the default, which follows the container
//   positions  each tray's top left in free, by id, once someone drags it.
//              An id with none takes a cascade from its place in `order`
//   sideWidth  the side panel's width, null for the default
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
// Sizes and places are clamped to the room the container leaves: a margin
// on every side, and in bottom the bar's row too. A container smaller than
// the minimum wins over the minimum: the window takes what room there is.
// A free window is kept wholly inside its container.

export type TrayMode = "bottom" | "side" | "free";

export type TraySize = { width: number; height: number };

export type TrayPoint = { x: number; y: number };

export type TrayStackState = {
	/** How a desktop lays the windows out. */
	mode: TrayMode;
	/** The trays in the stack, in bar order: the order they came in, oldest first. */
	order: readonly string[];
	/** The windows open in bottom and free, in raise order (front last). Empty in side. */
	open: readonly string[];
	/** The side panel's tray; null when it is shut, and in the other modes. */
	side: string | null;
	/** The tray last brought forward, one of `order`; the phone's sheet shows it. */
	front: string | null;
	/** The phone's sheet parked as the mini player. */
	minimized: boolean;
	/** Each tray's window size, by id; an id with none takes the default. */
	sizes: Readonly<Record<string, TraySize>>;
	/** Each tray's top left in free, by id; an id with none takes a cascade. */
	positions: Readonly<Record<string, TrayPoint>>;
	/** The side panel's width; null for the default. */
	sideWidth: number | null;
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

/** What the side panel always leaves of the body on its left, px. */
export const TRAY_SIDE_KEEP = 240;

/** The step between two free windows that never moved, px. */
export const TRAY_CASCADE = 28;

/** What the touch mini player keeps on screen: the handle zone and the header, px, before the safe area. */
export const TRAY_TOUCH_BAR = 64;

/** The smallest a window gets while the container has the room. */
export const TRAY_MIN_SIZE: TraySize = { width: 280, height: 200 };

/** The default width, and the default height's ceiling. */
export const TRAY_DEFAULT_SIZE: TraySize = { width: 380, height: 480 };

/** The default height's share of the container's height. */
export const TRAY_DEFAULT_SHARE = 0.7;

/** How far one arrow key moves a resize handle, px. */
export const TRAY_KEY_STEP = 16;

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
 * first (no window open, not the front), then the leftmost that is not
 * `keep`. Evicted is empty and the state the same object when it fits.
 */
export function trimTrays(
	state: TrayStackState,
	max: number = TRAY_MAX,
	keep: string | null = null,
): TrayOpened {
	const cap = capOf(max);
	if (state.order.length <= cap) return { state, evicted: [] };
	const left = [...state.order];
	const evicted: string[] = [];
	const showing = (x: string) => isTrayOpen(state, x) || x === state.front;
	while (left.length > cap) {
		const victim =
			left.find((x) => x !== keep && !showing(x)) ?? left.find((x) => x !== keep) ?? left[0];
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
	return trimTrays(shown, max, id);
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
 * Bring `id` forward on the phone: the sheet shows it, out of the mini
 * player. The bar order stays. An id not in the stack changes nothing.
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

/** Empty the stack. Sizes, places and the panel's width are kept. */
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

/** Park the phone's sheet as the mini player, or open it. An empty stack stays open. */
export function setTraysMinimized(state: TrayStackState, minimized: boolean): TrayStackState {
	const next = minimized && state.order.length > 0;
	return next === state.minimized ? state : { ...state, minimized: next };
}

/** Park the phone's sheet, or open it, whichever it is not. */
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

/** Put `id`'s free window's top left at `point`; null goes back to the cascade. */
export function moveTray(
	state: TrayStackState,
	id: string,
	point: TrayPoint | null,
): TrayStackState {
	const was = state.positions[id];
	if (!was && !point) return state;
	if (was && point && was.x === point.x && was.y === point.y) return state;
	const positions = { ...state.positions };
	if (point) positions[id] = { x: point.x, y: point.y };
	else delete positions[id];
	return { ...state, positions };
}

/** Give the side panel `width`; null goes back to the default. */
export function setTraySideWidth(state: TrayStackState, width: number | null): TrayStackState {
	return width === state.sideWidth ? state : { ...state, sideWidth: width };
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
 * The tray the phone's sheet shows: `front` when the app draws it, else the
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

// -- Sizes ----------------------------------------------------------------------

/**
 * The room a container `bounds` big leaves a window in `mode`: a margin off
 * every side, and in bottom the bar's row and its gap under the window too.
 */
export function trayRoom(bounds: TraySize, mode: TrayMode = "free"): TraySize {
	const below = mode === "bottom" ? TRAY_BAR + TRAY_GAP : 0;
	return {
		width: Math.max(0, bounds.width - 2 * TRAY_MARGIN),
		height: Math.max(0, bounds.height - 2 * TRAY_MARGIN - below),
	};
}

function clampAxis(value: number, min: number, room: number): number {
	const v = Number.isFinite(value) ? value : min;
	return Math.round(Math.max(Math.min(min, room), Math.min(v, room)));
}

/**
 * `size` held between the minimum and `room`. When the room is smaller than
 * the minimum, the room wins: a window never spills out of its container.
 */
export function clampTraySize(size: TraySize, room: TraySize): TraySize {
	return {
		width: clampAxis(size.width, TRAY_MIN_SIZE.width, room.width),
		height: clampAxis(size.height, TRAY_MIN_SIZE.height, room.height),
	};
}

/** A window's size before anyone resizes it: 380 wide, 70% of the height up to 480, in the room. */
export function defaultTraySize(bounds: TraySize, mode: TrayMode = "free"): TraySize {
	return clampTraySize(
		{
			width: TRAY_DEFAULT_SIZE.width,
			height: Math.min(TRAY_DEFAULT_SIZE.height, Math.round(bounds.height * TRAY_DEFAULT_SHARE)),
		},
		trayRoom(bounds, mode),
	);
}

/**
 * The size `id`'s window draws at in a container `bounds` big, in the
 * state's mode: the stored one or the default, clamped. Unmeasured (null
 * bounds) the stored one or the default stands as is.
 */
export function traySizeIn(state: TrayStackState, id: string, bounds: TraySize | null): TraySize {
	const stored = state.sizes[id];
	if (!bounds) return stored ?? TRAY_DEFAULT_SIZE;
	return stored
		? clampTraySize(stored, trayRoom(bounds, state.mode))
		: defaultTraySize(bounds, state.mode);
}

/** Which way each axis grows as `edge` moves: +1 with the pointer, -1 against it, 0 not at all. */
export function trayEdgeSigns(edge: TrayEdge): { x: -1 | 0 | 1; y: -1 | 0 | 1 } {
	return {
		x: edge.includes("left") ? -1 : edge.includes("right") ? 1 : 0,
		y: edge.startsWith("top") ? -1 : edge.startsWith("bottom") ? 1 : 0,
	};
}

/**
 * The size after `edge` moved `dx`, `dy` from where it was when the window
 * was `start`, held to `room`. A left or top edge grows the window as it
 * goes left or up; a right or bottom one as it goes right or down. An edge
 * leaves the other axis as it was.
 */
export function resizeTrayBy(
	start: TraySize,
	edge: TrayEdge,
	dx: number,
	dy: number,
	room: TraySize,
): TraySize {
	const s = trayEdgeSigns(edge);
	return clampTraySize(
		{ width: start.width + s.x * dx, height: start.height + s.y * dy },
		{
			// An axis the edge does not pull keeps what it had, even past the room.
			width: s.x ? room.width : Math.max(room.width, start.width),
			height: s.y ? room.height : Math.max(room.height, start.height),
		},
	);
}

/** Where an arrow key moves a resize handle; null for a key it does not take. */
export function trayKeyDelta(key: string, step: number = TRAY_KEY_STEP): TrayPoint | null {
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

// -- Free places ----------------------------------------------------------------

/**
 * `point` held so a window `size` big stays wholly inside a container
 * `bounds` big. A window bigger than the container sits at its top left.
 */
export function clampTrayPoint(point: TrayPoint, size: TraySize, bounds: TraySize): TrayPoint {
	const axis = (v: number, span: number, room: number) =>
		Math.round(Math.max(0, Math.min(Number.isFinite(v) ? v : 0, room - span)));
	return {
		x: axis(point.x, size.width, bounds.width),
		y: axis(point.y, size.height, bounds.height),
	};
}

/**
 * Where a free window that never moved sits: a cascade down and right from
 * the top left, a step per place in the bar, kept inside the container.
 */
export function defaultTrayPoint(index: number, size: TraySize, bounds: TraySize): TrayPoint {
	const step = Math.max(0, index) * TRAY_CASCADE;
	return clampTrayPoint({ x: TRAY_MARGIN * 2 + step, y: TRAY_MARGIN + step }, size, bounds);
}

/** Where `id`'s free window draws, `size` big, in a container `bounds` big. */
export function trayPointIn(
	state: TrayStackState,
	id: string,
	size: TraySize,
	bounds: TraySize | null,
): TrayPoint {
	const stored = state.positions[id];
	const index = Math.max(0, state.order.indexOf(id));
	if (!bounds) return stored ?? { x: TRAY_MARGIN * 2 + index * TRAY_CASCADE, y: TRAY_MARGIN };
	return stored ? clampTrayPoint(stored, size, bounds) : defaultTrayPoint(index, size, bounds);
}

// -- The side panel ---------------------------------------------------------------

/**
 * `width` held for the side panel in a container `bounds` wide: no
 * narrower than its minimum, and leaving the gutter and some body on its
 * left. A narrow container wins over the minimum.
 */
export function clampTraySideWidth(width: number, bounds: TraySize): number {
	const most = Math.max(0, bounds.width - TRAY_SIDE_GUTTER - TRAY_SIDE_KEEP);
	return clampAxis(width, TRAY_SIDE_MIN, most);
}

/** The side panel's width, without the gutter, in a container `bounds` big. */
export function traySideWidthIn(state: TrayStackState, bounds: TraySize | null): number {
	const w = state.sideWidth ?? TRAY_SIDE_WIDTH;
	return bounds ? clampTraySideWidth(w, bounds) : w;
}

/**
 * How far the app pads its body on the right so it can scroll what is under
 * the side panel into view: the panel's width and its gutter while it is
 * open, else nothing. `live` as for `shownWindows`.
 */
export function traySideInset(
	state: TrayStackState,
	bounds: TraySize | null,
	live: ReadonlySet<string>,
): number {
	if (shownWindows(state, live).length === 0 || state.mode !== "side") return 0;
	return traySideWidthIn(state, bounds) + TRAY_SIDE_GUTTER;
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
 * went). A tray that comes forward or out of the mini player takes it,
 * unless the one in front closed while focus was elsewhere; parking the
 * sheet hands it to the front tab; emptying the stack sends it back.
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
