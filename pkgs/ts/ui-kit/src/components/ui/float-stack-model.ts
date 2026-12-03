// The float stack's decisions, as plain functions: which floats are open and
// in what order, which one is in front, whether the stack is shaded to its
// tab bar, which corner it rests in and how big it is. No React. The stack
// (./float.tsx) only feeds them.
//
// The state is the app's, held wherever it likes (the kit persists nothing):
//
//   order      the open floats' ids in tab order: the order they opened in,
//              oldest first. Bringing a float to the front never moves it,
//              so a tab stays where it was put
//   front      the float in front, one of `order`, null when none is open
//   minimized  the window shaded to its tab bar
//   corner     where it rests. A corner, never pixels, so it survives any
//              resize of the window or the container
//   size       the frame's size, one for the whole stack so swapping floats
//              never moves it. Null until someone resizes it: the default
//              then follows the container (`defaultFloatSize`)
//
// Every function takes a state and returns a new one, the same object when
// nothing changes, so a caller can skip a render or a write on identity.
//
// The cap: opening past it evicts the leftmost tab that is neither the one
// opening nor the one in front (with a cap of one, the front goes too).
// Closing the front brings its right neighbour forward, else its left one,
// the way a browser does.
//
// Sizes are clamped to the room the container leaves, a margin on every
// side. A container smaller than the minimum wins over the minimum: the
// frame takes what room there is.

export type FloatCorner = "top-left" | "top-right" | "bottom-left" | "bottom-right";

export type FloatSize = { width: number; height: number };

export type FloatPoint = { x: number; y: number };

export type FloatStackState = {
	/** Open floats in tab order: open order, oldest first. Focus never reorders it. */
	order: readonly string[];
	/** The float in front; one of `order`, or null when empty. */
	front: string | null;
	/** The window shaded to its tab bar. */
	minimized: boolean;
	/** The corner the stack rests in. */
	corner: FloatCorner;
	/** The frame's size; null for the default, which follows the container. */
	size: FloatSize | null;
};

/** How many floats a stack holds unless told otherwise. */
export const FLOAT_MAX = 3;

/** The gap between the stack and its container's edges, px. */
export const FLOAT_MARGIN = 16;

/** The header's height, the tab bar's row, px. Shaded, the frame is this plus its two border pixels. */
export const FLOAT_HEADER = 40;

/** What the touch mini player keeps on screen: the handle zone and the header, px, before the safe area. */
export const FLOAT_TOUCH_BAR = 64;

/** The smallest a frame gets while the container has the room. */
export const FLOAT_MIN_SIZE: FloatSize = { width: 280, height: 200 };

/** The default width, and the default height's ceiling. */
export const FLOAT_DEFAULT_SIZE: FloatSize = { width: 420, height: 560 };

/** The default height's share of the container's height. */
export const FLOAT_DEFAULT_SHARE = 0.7;

/** How far one arrow key moves the resize grip, px. */
export const FLOAT_KEY_STEP = 16;

/**
 * A stack state, empty unless told: in the bottom right corner, default
 * size. A saved state from before `front` existed (order with the front
 * last) reads as is; a `front` that is not open falls to the last of `order`.
 */
export function floatStackState(
	init: Partial<FloatStackState> & { front?: string | null } = {},
): FloatStackState {
	const order = init.order ?? [];
	const asked = init.front;
	const front =
		asked != null && order.includes(asked) ? asked : order.length ? order[order.length - 1] : null;
	return {
		minimized: false,
		corner: "bottom-right",
		size: null,
		...init,
		order,
		front,
	};
}

/** What a change to the stack did, beside the new state. */
export type FloatOpened = {
	state: FloatStackState;
	/** Floats pushed out past the cap, in tab order. */
	evicted: string[];
};

function capOf(max: number): number {
	return Number.isFinite(max) ? Math.max(1, Math.trunc(max)) : FLOAT_MAX;
}

/** The float that comes forward when `id` closes: its right neighbour, else its left, else none. */
function neighbourOf(order: readonly string[], id: string): string | null {
	const at = order.indexOf(id);
	if (at < 0) return null;
	return order[at + 1] ?? order[at - 1] ?? null;
}

/**
 * The stack held to `max` floats: the leftmost go first, never the one in
 * front nor `keep` while anything else can go. Evicted is empty and the
 * state the same object when it already fits.
 */
export function trimFloats(
	state: FloatStackState,
	max: number = FLOAT_MAX,
	keep: string | null = null,
): FloatOpened {
	const cap = capOf(max);
	if (state.order.length <= cap) return { state, evicted: [] };
	const order = [...state.order];
	const evicted: string[] = [];
	while (order.length > cap) {
		const spare = order.find((x) => x !== keep && x !== state.front);
		// With a cap of one, only the protected ones are left: the old front goes.
		const victim = spare ?? order.find((x) => x !== keep) ?? order[0];
		order.splice(order.indexOf(victim), 1);
		evicted.push(victim);
	}
	evicted.sort((a, b) => state.order.indexOf(a) - state.order.indexOf(b));
	const front =
		state.front !== null && order.includes(state.front)
			? state.front
			: (keep ?? order[order.length - 1] ?? null);
	return { state: { ...state, order, front }, evicted };
}

/**
 * Open `id` in front, or bring it there when it is already open, and unfold
 * the stack. A new one lands at the right end of the tabs. Past `max` the
 * leftmost tab that is neither `id` nor the old front is evicted, reported
 * so the app can let it go.
 */
export function openFloat(
	state: FloatStackState,
	id: string,
	max: number = FLOAT_MAX,
): FloatOpened {
	if (state.order.includes(id)) return trimFloats(focusFloat(state, id), max, id);
	const opened = trimFloats({ ...state, order: [...state.order, id] }, max, id);
	return {
		state: { ...opened.state, front: id, minimized: false },
		evicted: opened.evicted,
	};
}

/**
 * Bring an open `id` to the front and unfold the stack. The tab order stays.
 * An id that is not open changes nothing: focusing never opens.
 */
export function focusFloat(state: FloatStackState, id: string): FloatStackState {
	if (!state.order.includes(id)) return state;
	if (state.front === id && !state.minimized) return state;
	return { ...state, front: id, minimized: false };
}

/**
 * Close `id`. If it was in front, its right neighbour comes forward, else its
 * left one. Closing the last one leaves an empty stack, unfolded, so the next
 * float opens in view.
 */
export function closeFloat(state: FloatStackState, id: string): FloatStackState {
	if (!state.order.includes(id)) return state;
	const order = state.order.filter((x) => x !== id);
	const front = state.front === id ? neighbourOf(state.order, id) : state.front;
	return { ...state, order, front, minimized: order.length === 0 ? false : state.minimized };
}

/** Shade the stack to its tab bar, or open it. An empty stack stays open. */
export function setFloatsMinimized(state: FloatStackState, minimized: boolean): FloatStackState {
	const next = minimized && state.order.length > 0;
	return next === state.minimized ? state : { ...state, minimized: next };
}

/** Shade the stack to its tab bar, or open it, whichever it is not. */
export function toggleFloatsMinimized(state: FloatStackState): FloatStackState {
	return setFloatsMinimized(state, !state.minimized);
}

/** Rest the stack in `corner`. */
export function moveFloats(state: FloatStackState, corner: FloatCorner): FloatStackState {
	return corner === state.corner ? state : { ...state, corner };
}

/** Give the stack's frame `size`; null goes back to the default. */
export function resizeFloats(state: FloatStackState, size: FloatSize | null): FloatStackState {
	const was = state.size;
	if (was === size) return state;
	if (was && size && was.width === size.width && was.height === size.height) return state;
	return { ...state, size };
}

/**
 * The ids the stack shows as tabs: open and drawn by the app, in tab order.
 * The cap is not applied here: it is enforced where floats open
 * (`openFloat`), the one place it lives, so nothing open is ever hidden
 * without being evicted.
 */
export function shownFloats(state: FloatStackState, drawn: ReadonlySet<string>): string[] {
	return state.order.filter((id) => drawn.has(id));
}

/**
 * The float the stack draws in front: `front` when the app draws it, else
 * the nearest drawn neighbour by the close rule (right first), else null.
 */
export function shownFront(state: FloatStackState, drawn: ReadonlySet<string>): string | null {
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

// -- Placement ----------------------------------------------------------------

/** Whether the stack sits on the right side of its container. */
export function cornerRight(corner: FloatCorner): boolean {
	return corner === "top-right" || corner === "bottom-right";
}

/** Whether the stack sits along the bottom of its container. */
export function cornerBottom(corner: FloatCorner): boolean {
	return corner === "bottom-left" || corner === "bottom-right";
}

function cornerOf(bottom: boolean, right: boolean): FloatCorner {
	if (bottom) return right ? "bottom-right" : "bottom-left";
	return right ? "top-right" : "top-left";
}

/**
 * The corner nearest `point` (the frame's center where a drag let go), in a
 * container `bounds` big, the point relative to its top left. The quarter
 * the point falls in; the middle line goes right and down.
 */
export function snapFloatCorner(point: FloatPoint, bounds: FloatSize): FloatCorner {
	return cornerOf(point.y >= bounds.height / 2, point.x >= bounds.width / 2);
}

/** The room a container `bounds` big leaves the frame: a margin off every side. */
export function floatRoom(bounds: FloatSize): FloatSize {
	return {
		width: Math.max(0, bounds.width - 2 * FLOAT_MARGIN),
		height: Math.max(0, bounds.height - 2 * FLOAT_MARGIN),
	};
}

function clampAxis(value: number, min: number, room: number): number {
	const v = Number.isFinite(value) ? value : min;
	return Math.round(Math.max(Math.min(min, room), Math.min(v, room)));
}

/**
 * `size` held between the minimum and the room the container leaves. When
 * the room is smaller than the minimum, the room wins: the frame never spills
 * out of its container.
 */
export function clampFloatSize(size: FloatSize, bounds: FloatSize): FloatSize {
	const room = floatRoom(bounds);
	return {
		width: clampAxis(size.width, FLOAT_MIN_SIZE.width, room.width),
		height: clampAxis(size.height, FLOAT_MIN_SIZE.height, room.height),
	};
}

/** The frame's size before anyone resizes it: 420 wide, 70% of the height up to 560. */
export function defaultFloatSize(bounds: FloatSize): FloatSize {
	return clampFloatSize(
		{
			width: FLOAT_DEFAULT_SIZE.width,
			height: Math.min(FLOAT_DEFAULT_SIZE.height, Math.round(bounds.height * FLOAT_DEFAULT_SHARE)),
		},
		bounds,
	);
}

/** The size the frame draws at in a container `bounds` big: the stored one, or the default, clamped. */
export function floatSizeIn(size: FloatSize | null, bounds: FloatSize): FloatSize {
	return size ? clampFloatSize(size, bounds) : defaultFloatSize(bounds);
}

/**
 * The size after the resize grip moved `dx`, `dy` from where it was when the
 * frame was `start`. The grip is on the inner corner, the one facing the
 * container's middle, so it grows the frame toward the middle: a stack on the
 * right grows as the grip goes left, one on the bottom as it goes up.
 */
export function resizeFloatFrom(
	start: FloatSize,
	corner: FloatCorner,
	dx: number,
	dy: number,
	bounds: FloatSize,
): FloatSize {
	return clampFloatSize(
		{
			width: start.width + (cornerRight(corner) ? -dx : dx),
			height: start.height + (cornerBottom(corner) ? -dy : dy),
		},
		bounds,
	);
}

/**
 * The size after one inner edge moved `d` along `axis` (x for the inner
 * vertical edge, y for the inner horizontal one) from where it was when the
 * frame was `start`. The other side keeps its size.
 */
export function resizeFloatAxis(
	start: FloatSize,
	corner: FloatCorner,
	axis: "x" | "y",
	d: number,
	bounds: FloatSize,
): FloatSize {
	return axis === "x"
		? resizeFloatFrom(start, corner, d, 0, bounds)
		: resizeFloatFrom(start, corner, 0, d, bounds);
}

/** Where an arrow key moves the resize grip; null for a key it does not take. */
export function floatKeyDelta(key: string, step: number = FLOAT_KEY_STEP): FloatPoint | null {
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
