// The float stack's decisions: the stack and its windows per mode, the cap,
// mode switches, sizes and places held to the container, the side panel's
// width and inset, and where focus goes after a change.

import { describe, expect, it } from "vitest";
import {
	clampFloatPoint,
	clampFloatSideWidth,
	clampFloatSize,
	closeAllFloats,
	closeFloat,
	defaultFloatPoint,
	defaultFloatSize,
	FLOAT_BAR,
	FLOAT_CASCADE,
	FLOAT_DEFAULT_SIZE,
	FLOAT_GAP,
	FLOAT_MARGIN,
	FLOAT_MIN_SIZE,
	FLOAT_SIDE_GUTTER,
	FLOAT_SIDE_KEEP,
	FLOAT_SIDE_MIN,
	FLOAT_SIDE_WIDTH,
	type FloatStackState,
	floatEdgeSigns,
	floatFocusAfter,
	floatKeyDelta,
	floatPointIn,
	floatRoom,
	floatSideInset,
	floatSideWidthIn,
	floatSizeIn,
	floatStackState,
	floatTouchFocusAfter,
	focusFloat,
	isFloatOpen,
	moveFloat,
	openFloat,
	raiseFloat,
	resizeFloat,
	resizeFloatBy,
	setFloatMode,
	setFloatOpen,
	setFloatSideWidth,
	setFloatsMinimized,
	shownFloats,
	shownFront,
	shownWindows,
	toggleFloat,
	toggleFloatsMinimized,
	trimFloats,
} from "./float-stack-model";

const WIDE = { width: 1440, height: 900 };
const all = (...ids: string[]) => new Set(ids);
const three = (more: Partial<FloatStackState> = {}) =>
	floatStackState({ order: ["a", "b", "c"], open: ["a", "c"], front: "c", ...more });

describe("floatStackState", () => {
	it("starts empty, in bottom, nothing open, default sizes", () => {
		expect(floatStackState()).toEqual({
			mode: "bottom",
			order: [],
			open: [],
			side: null,
			front: null,
			minimized: false,
			sizes: {},
			positions: {},
			sideWidth: null,
		});
	});

	it("holds open, side and front to the stack and drops duplicates", () => {
		const s = floatStackState({ order: ["a", "b", "a"], open: ["z", "b", "b"], front: "z" });
		expect(s.order).toEqual(["a", "b"]);
		expect(s.open).toEqual(["b"]);
		expect(s.front).toBe("b");
		expect(floatStackState({ order: ["a", "b"], front: "a" }).front).toBe("a");
		expect(floatStackState({ front: "z" }).front).toBeNull();
	});

	it("keeps open empty in side and side null out of it", () => {
		const side = floatStackState({ mode: "side", order: ["a", "b"], open: ["a"], side: "b" });
		expect(side.open).toEqual([]);
		expect(side.side).toBe("b");
		expect(floatStackState({ mode: "side", order: ["a"], side: "z" }).side).toBeNull();
		expect(floatStackState({ mode: "free", order: ["a"], side: "a" }).side).toBeNull();
	});

	it("falls back to bottom for a mode it does not know, and drops keys it does not know", () => {
		const s = floatStackState({
			mode: "corner" as never,
			order: ["a"],
			...({ corner: "top-left" } as object),
		});
		expect(s.mode).toBe("bottom");
		expect("corner" in s).toBe(false);
	});

	it("is never minimized empty", () => {
		expect(floatStackState({ minimized: true }).minimized).toBe(false);
		expect(floatStackState({ order: ["a"], minimized: true }).minimized).toBe(true);
	});
});

describe("openFloat", () => {
	it("adds a new float at the bar's end, its window open and in front", () => {
		let s = floatStackState();
		s = openFloat(s, "a").state;
		s = openFloat(s, "b").state;
		expect(s.order).toEqual(["a", "b"]);
		expect(s.open).toEqual(["a", "b"]);
		expect(s.front).toBe("b");
	});

	it("opens a float already in the stack without moving its item, raising its window", () => {
		const s = openFloat(three(), "a").state;
		expect(s.order).toEqual(["a", "b", "c"]);
		expect(s.open).toEqual(["c", "a"]);
		expect(s.front).toBe("a");
		const b = openFloat(three(), "b").state;
		expect(b.open).toEqual(["a", "c", "b"]);
	});

	it("takes the panel in side, the one before it shut", () => {
		const s = floatStackState({ mode: "side", order: ["a", "b"], side: "a" });
		const next = openFloat(s, "b").state;
		expect(next.side).toBe("b");
		expect(next.open).toEqual([]);
		expect(openFloat(s, "c").state.order).toEqual(["a", "b", "c"]);
		expect(openFloat(s, "c").state.side).toBe("c");
	});

	it("opens the phone's sheet out of the mini player", () => {
		const s = openFloat(three({ minimized: true }), "b").state;
		expect(s.minimized).toBe(false);
		expect(s.front).toBe("b");
	});

	it("returns the same state when the float is already open in front", () => {
		const s = three();
		expect(openFloat(s, "c").state).toBe(s);
	});

	it("evicts the leftmost float with no window open past the cap", () => {
		const s = three();
		const { state, evicted } = openFloat(s, "d");
		expect(evicted).toEqual(["b"]);
		expect(state.order).toEqual(["a", "c", "d"]);
		expect(state.open).toEqual(["a", "c", "d"]);
	});

	it("evicts the leftmost open one when every float is showing, never the one opening", () => {
		const s = floatStackState({ order: ["a", "b", "c"], open: ["a", "b", "c"] });
		const { state, evicted } = openFloat(s, "d");
		expect(evicted).toEqual(["a"]);
		expect(state.order).toEqual(["b", "c", "d"]);
		expect(state.front).toBe("d");
	});

	it("evicts the leftmost shut float even when the phone's front was on it", () => {
		const s = floatStackState({ order: ["a", "b"], open: [], front: "a" });
		const { state, evicted } = openFloat(s, "c", 2);
		expect(evicted).toEqual(["a"]);
		expect(state.order).toEqual(["b", "c"]);
		expect(state.front).toBe("c");
	});

	it("with a cap of one evicts everything else, in bar order", () => {
		const { state, evicted } = openFloat(three(), "d", 1);
		expect(evicted).toEqual(["a", "b", "c"]);
		expect(state.order).toEqual(["d"]);
		expect(state.open).toEqual(["d"]);
	});

	it("takes a bad cap as the default", () => {
		expect(openFloat(three(), "d", Number.NaN).state.order).toHaveLength(3);
		expect(openFloat(three(), "d", 0).state.order).toEqual(["d"]);
	});
});

describe("trimFloats", () => {
	it("is the same state when it fits", () => {
		const s = three();
		expect(trimFloats(s, 3)).toEqual({ state: s, evicted: [] });
		expect(trimFloats(s, 3).state).toBe(s);
	});

	it("drops shut floats first, then open ones, never keep", () => {
		const s = floatStackState({ order: ["a", "b", "c", "d"], open: ["a", "d"], front: "d" });
		expect(trimFloats(s, 2).evicted).toEqual(["b", "c"]);
		expect(trimFloats(s, 1, "a").evicted).toEqual(["b", "c", "d"]);
	});

	it("moves the front to the nearest neighbour left when it is evicted", () => {
		const s = floatStackState({ order: ["a", "b", "c"], open: ["a", "b", "c"], front: "a" });
		const { state } = trimFloats(s, 2, "c");
		expect(state.order).toEqual(["b", "c"]);
		expect(state.front).toBe("b");
	});
});

describe("setFloatOpen and toggleFloat", () => {
	it("opens a shut window on top and in front, the bar order kept", () => {
		const s = toggleFloat(three(), "b");
		expect(s.open).toEqual(["a", "c", "b"]);
		expect(s.front).toBe("b");
		expect(s.order).toEqual(["a", "b", "c"]);
	});

	it("shuts an open window, the float staying in the stack and the front kept", () => {
		const s = toggleFloat(three(), "c");
		expect(s.open).toEqual(["a"]);
		expect(s.order).toEqual(["a", "b", "c"]);
		expect(s.front).toBe("c");
	});

	it("switches the panel in side, or shuts it when it is the open one", () => {
		const s = floatStackState({ mode: "side", order: ["a", "b"], side: "a" });
		expect(toggleFloat(s, "b").side).toBe("b");
		expect(toggleFloat(s, "b").front).toBe("b");
		expect(toggleFloat(s, "a").side).toBeNull();
		expect(setFloatOpen(s, "b", false)).toBe(s);
	});

	it("never adds a float, and is the same state when nothing changes", () => {
		const s = three();
		expect(toggleFloat(s, "z")).toBe(s);
		expect(setFloatOpen(s, "b", false)).toBe(s);
		expect(setFloatOpen(s, "c", true)).toBe(s);
	});

	it("tells whether a window is open, per mode", () => {
		expect(isFloatOpen(three(), "a")).toBe(true);
		expect(isFloatOpen(three(), "b")).toBe(false);
		const side = floatStackState({ mode: "side", order: ["a", "b"], side: "b" });
		expect(isFloatOpen(side, "b")).toBe(true);
		expect(isFloatOpen(side, "a")).toBe(false);
	});
});

describe("raiseFloat", () => {
	it("brings an open window to the top and the front", () => {
		const s = raiseFloat(three(), "a");
		expect(s.open).toEqual(["c", "a"]);
		expect(s.front).toBe("a");
	});

	it("does nothing to a shut, unknown or already top window", () => {
		const s = three();
		expect(raiseFloat(s, "b")).toBe(s);
		expect(raiseFloat(s, "z")).toBe(s);
		expect(raiseFloat(s, "c")).toBe(s);
	});
});

describe("focusFloat", () => {
	it("brings a float forward on the phone, out of the mini player, the order kept", () => {
		const s = focusFloat(three({ minimized: true }), "a");
		expect(s.front).toBe("a");
		expect(s.minimized).toBe(false);
		expect(s.order).toEqual(["a", "b", "c"]);
		expect(s.open).toEqual(["a", "c"]);
	});

	it("never opens a float, and is the same state when nothing changes", () => {
		const s = three();
		expect(focusFloat(s, "z")).toBe(s);
		expect(focusFloat(s, "c")).toBe(s);
	});
});

describe("closeFloat and closeAllFloats", () => {
	it("takes a float out of the bar, its window and the panel", () => {
		const s = closeFloat(three(), "a");
		expect(s.order).toEqual(["b", "c"]);
		expect(s.open).toEqual(["c"]);
		const side = closeFloat(floatStackState({ mode: "side", order: ["a", "b"], side: "a" }), "a");
		expect(side.side).toBeNull();
	});

	it("brings the right neighbour forward when the front closes, else the left one", () => {
		expect(closeFloat(three({ front: "b" }), "b").front).toBe("c");
		expect(closeFloat(three({ front: "c" }), "c").front).toBe("b");
		expect(closeFloat(three({ front: "a" }), "c").front).toBe("a");
		const one = closeFloat(floatStackState({ order: ["a"], minimized: true }), "a");
		expect(one.front).toBeNull();
		expect(one.minimized).toBe(false);
	});

	it("keeps a closed float's size and place for when it comes back", () => {
		const s = closeFloat(
			three({ sizes: { a: { width: 300, height: 300 } }, positions: { a: { x: 5, y: 6 } } }),
			"a",
		);
		expect(s.sizes.a).toEqual({ width: 300, height: 300 });
		expect(s.positions.a).toEqual({ x: 5, y: 6 });
	});

	it("is the same state for a float not in the stack", () => {
		const s = three();
		expect(closeFloat(s, "z")).toBe(s);
	});

	it("empties the stack in one go, keeping sizes and the panel width", () => {
		const s = closeAllFloats(three({ sideWidth: 500, sizes: { a: { width: 300, height: 300 } } }));
		expect(s.order).toEqual([]);
		expect(s.open).toEqual([]);
		expect(s.front).toBeNull();
		expect(s.sideWidth).toBe(500);
		expect(s.sizes.a).toBeDefined();
		const empty = floatStackState();
		expect(closeAllFloats(empty)).toBe(empty);
	});
});

describe("setFloatMode", () => {
	it("keeps the open windows between bottom and free", () => {
		const s = setFloatMode(three(), "free");
		expect(s.mode).toBe("free");
		expect(s.open).toEqual(["a", "c"]);
		expect(setFloatMode(s, "bottom").open).toEqual(["a", "c"]);
	});

	it("into side gives the panel to the window in front, the rest shut", () => {
		const s = setFloatMode(three(), "side");
		expect(s.side).toBe("c");
		expect(s.open).toEqual([]);
		expect(s.front).toBe("c");
		const none = setFloatMode(three({ open: [] }), "side");
		expect(none.side).toBeNull();
		expect(none.front).toBe("c");
	});

	it("out of side opens the panel's float alone, or nothing", () => {
		const side = floatStackState({ mode: "side", order: ["a", "b"], side: "b" });
		const s = setFloatMode(side, "bottom");
		expect(s.open).toEqual(["b"]);
		expect(s.side).toBeNull();
		const shut = setFloatMode(floatStackState({ mode: "side", order: ["a"] }), "free");
		expect(shut.open).toEqual([]);
	});

	it("is the same state for the same mode or one it does not know", () => {
		const s = three();
		expect(setFloatMode(s, "bottom")).toBe(s);
		expect(setFloatMode(s, "corner" as never)).toBe(s);
	});
});

describe("the phone's mini player", () => {
	it("parks and opens the sheet, never an empty one", () => {
		const s = setFloatsMinimized(three(), true);
		expect(s.minimized).toBe(true);
		expect(toggleFloatsMinimized(s).minimized).toBe(false);
		const empty = floatStackState();
		expect(setFloatsMinimized(empty, true)).toBe(empty);
		expect(setFloatsMinimized(s, true)).toBe(s);
	});
});

describe("resizeFloat, moveFloat and setFloatSideWidth", () => {
	it("stores a window's size by id, null for the default", () => {
		let s = resizeFloat(three(), "a", { width: 300, height: 250 });
		expect(s.sizes).toEqual({ a: { width: 300, height: 250 } });
		expect(resizeFloat(s, "a", { width: 300, height: 250 })).toBe(s);
		s = resizeFloat(s, "a", null);
		expect(s.sizes).toEqual({});
		expect(resizeFloat(s, "a", null)).toBe(s);
	});

	it("stores a free window's place by id, null for the cascade", () => {
		let s = moveFloat(three(), "b", { x: 10, y: 20 });
		expect(s.positions).toEqual({ b: { x: 10, y: 20 } });
		expect(moveFloat(s, "b", { x: 10, y: 20 })).toBe(s);
		s = moveFloat(s, "b", null);
		expect(s.positions).toEqual({});
		expect(moveFloat(s, "b", null)).toBe(s);
	});

	it("stores the panel's width, null for the default", () => {
		const s = setFloatSideWidth(three(), 500);
		expect(s.sideWidth).toBe(500);
		expect(setFloatSideWidth(s, 500)).toBe(s);
		expect(setFloatSideWidth(s, null).sideWidth).toBeNull();
	});
});

describe("shownFloats, shownWindows and shownFront", () => {
	it("shows the bar's floats the app draws, in bar order", () => {
		expect(shownFloats(three(), all("c", "a"))).toEqual(["a", "c"]);
	});

	it("shows the open windows in raise order, only the live ones", () => {
		const s = three({ open: ["c", "a"] });
		expect(shownWindows(s, all("a", "b", "c"))).toEqual(["c", "a"]);
		expect(shownWindows(s, all("a", "b"))).toEqual(["a"]);
	});

	it("shows the panel's float alone in side, when live", () => {
		const s = floatStackState({ mode: "side", order: ["a", "b"], side: "b" });
		expect(shownWindows(s, all("a", "b"))).toEqual(["b"]);
		expect(shownWindows(s, all("a"))).toEqual([]);
	});

	it("puts the front on the sheet, else its nearest drawn neighbour, right first", () => {
		const s = floatStackState({ order: ["a", "b", "c"], front: "b" });
		expect(shownFront(s, all("a", "b", "c"))).toBe("b");
		expect(shownFront(s, all("a", "c"))).toBe("c");
		expect(shownFront(s, all("a"))).toBe("a");
		expect(shownFront(s, all())).toBeNull();
		expect(shownFront({ ...s, front: null }, all("a", "b"))).toBe("b");
	});
});

describe("sizes", () => {
	it("leaves a margin on every side, and the bar's row in bottom", () => {
		expect(floatRoom(WIDE, "free")).toEqual({
			width: WIDE.width - 2 * FLOAT_MARGIN,
			height: WIDE.height - 2 * FLOAT_MARGIN,
		});
		expect(floatRoom(WIDE, "bottom")).toEqual({
			width: WIDE.width - 2 * FLOAT_MARGIN,
			height: WIDE.height - 2 * FLOAT_MARGIN - FLOAT_BAR - FLOAT_GAP,
		});
		expect(floatRoom({ width: 10, height: 10 })).toEqual({ width: 0, height: 0 });
	});

	it("clamps between the minimum and the room, the room winning when smaller", () => {
		const room = { width: 1000, height: 800 };
		expect(clampFloatSize({ width: 100, height: 100 }, room)).toEqual(FLOAT_MIN_SIZE);
		expect(clampFloatSize({ width: 5000, height: 5000 }, room)).toEqual(room);
		expect(clampFloatSize({ width: 500, height: 500 }, { width: 200, height: 150 })).toEqual({
			width: 200,
			height: 150,
		});
		expect(clampFloatSize({ width: Number.NaN, height: 300.4 }, room)).toEqual({
			width: FLOAT_MIN_SIZE.width,
			height: 300,
		});
	});

	it("defaults to 380 wide and 70% of the height up to 480", () => {
		expect(defaultFloatSize(WIDE)).toEqual(FLOAT_DEFAULT_SIZE);
		expect(defaultFloatSize({ width: 1440, height: 500 })).toEqual({ width: 380, height: 350 });
	});

	it("draws a window at its stored size or the default, clamped for the mode", () => {
		const s = three({ sizes: { a: { width: 2000, height: 2000 } } });
		expect(floatSizeIn(s, "a", WIDE)).toEqual(floatRoom(WIDE, "bottom"));
		expect(floatSizeIn(setFloatMode(s, "free"), "a", WIDE)).toEqual(floatRoom(WIDE, "free"));
		expect(floatSizeIn(s, "b", WIDE)).toEqual(FLOAT_DEFAULT_SIZE);
		expect(floatSizeIn(s, "a", null)).toEqual({ width: 2000, height: 2000 });
		expect(floatSizeIn(s, "b", null)).toEqual(FLOAT_DEFAULT_SIZE);
	});

	it("reads which way each edge grows", () => {
		expect(floatEdgeSigns("left")).toEqual({ x: -1, y: 0 });
		expect(floatEdgeSigns("top")).toEqual({ x: 0, y: -1 });
		expect(floatEdgeSigns("top-left")).toEqual({ x: -1, y: -1 });
		expect(floatEdgeSigns("right")).toEqual({ x: 1, y: 0 });
		expect(floatEdgeSigns("bottom")).toEqual({ x: 0, y: 1 });
		expect(floatEdgeSigns("bottom-right")).toEqual({ x: 1, y: 1 });
		expect(floatEdgeSigns("top-right")).toEqual({ x: 1, y: -1 });
		expect(floatEdgeSigns("bottom-left")).toEqual({ x: -1, y: 1 });
	});

	it("grows a bottom window from its left and top edges as they go out", () => {
		const start = { width: 400, height: 400 };
		const room = floatRoom(WIDE, "bottom");
		expect(resizeFloatBy(start, "left", -50, 0, room)).toEqual({ width: 450, height: 400 });
		expect(resizeFloatBy(start, "top", 0, -30, room)).toEqual({ width: 400, height: 430 });
		expect(resizeFloatBy(start, "top-left", 20, 20, room)).toEqual({ width: 380, height: 380 });
	});

	it("grows a free window from its right and bottom edges as they go out", () => {
		const start = { width: 400, height: 400 };
		const room = { width: 1000, height: 800 };
		expect(resizeFloatBy(start, "right", 50, 99, room)).toEqual({ width: 450, height: 400 });
		expect(resizeFloatBy(start, "bottom", 99, 50, room)).toEqual({ width: 400, height: 450 });
		expect(resizeFloatBy(start, "bottom-right", -500, 900, room)).toEqual({
			width: FLOAT_MIN_SIZE.width,
			height: 800,
		});
	});

	it("leaves the axis an edge does not pull alone, even past the room", () => {
		const start = { width: 900, height: 400 };
		expect(resizeFloatBy(start, "top", 0, -10, { width: 500, height: 800 })).toEqual({
			width: 900,
			height: 410,
		});
	});

	it("moves a handle by a step per arrow key, nothing for other keys", () => {
		expect(floatKeyDelta("ArrowLeft")).toEqual({ x: -16, y: 0 });
		expect(floatKeyDelta("ArrowRight", 4)).toEqual({ x: 4, y: 0 });
		expect(floatKeyDelta("ArrowUp")).toEqual({ x: 0, y: -16 });
		expect(floatKeyDelta("ArrowDown")).toEqual({ x: 0, y: 16 });
		expect(floatKeyDelta("Enter")).toBeNull();
	});
});

describe("free places", () => {
	const size = { width: 400, height: 300 };

	it("keeps a window wholly inside its container", () => {
		expect(clampFloatPoint({ x: -50, y: -50 }, size, WIDE)).toEqual({ x: 0, y: 0 });
		expect(clampFloatPoint({ x: 5000, y: 5000 }, size, WIDE)).toEqual({
			x: WIDE.width - size.width,
			y: WIDE.height - size.height,
		});
		expect(clampFloatPoint({ x: 100.6, y: 50 }, size, WIDE)).toEqual({ x: 101, y: 50 });
		expect(clampFloatPoint({ x: 50, y: 50 }, size, { width: 200, height: 200 })).toEqual({
			x: 0,
			y: 0,
		});
	});

	it("cascades windows that never moved, a step per place in the bar", () => {
		const first = defaultFloatPoint(0, size, WIDE);
		const third = defaultFloatPoint(2, size, WIDE);
		expect(third.x - first.x).toBe(2 * FLOAT_CASCADE);
		expect(third.y - first.y).toBe(2 * FLOAT_CASCADE);
		expect(defaultFloatPoint(40, size, WIDE).x).toBe(WIDE.width - size.width);
	});

	it("draws a window at its stored place or the cascade, clamped", () => {
		const s = three({ mode: "free", positions: { a: { x: 9000, y: 10 } } });
		expect(floatPointIn(s, "a", size, WIDE)).toEqual({ x: WIDE.width - size.width, y: 10 });
		expect(floatPointIn(s, "b", size, WIDE)).toEqual(defaultFloatPoint(1, size, WIDE));
		expect(floatPointIn(s, "a", size, null)).toEqual({ x: 9000, y: 10 });
	});
});

describe("the side panel", () => {
	it("holds its width between the minimum and what leaves the gutter and some body", () => {
		const most = WIDE.width - FLOAT_SIDE_GUTTER - FLOAT_SIDE_KEEP;
		expect(clampFloatSideWidth(100, WIDE)).toBe(FLOAT_SIDE_MIN);
		expect(clampFloatSideWidth(5000, WIDE)).toBe(most);
		expect(clampFloatSideWidth(500.4, WIDE)).toBe(500);
		expect(clampFloatSideWidth(500, { width: 400, height: 600 })).toBe(
			400 - FLOAT_SIDE_GUTTER - FLOAT_SIDE_KEEP,
		);
	});

	it("draws at its stored width or the default", () => {
		expect(floatSideWidthIn(floatStackState(), WIDE)).toBe(FLOAT_SIDE_WIDTH);
		expect(floatSideWidthIn(floatStackState({ sideWidth: 600 }), WIDE)).toBe(600);
		expect(floatSideWidthIn(floatStackState({ sideWidth: 9000 }), null)).toBe(9000);
	});

	it("asks the app for its width and gutter while open, nothing otherwise", () => {
		const s = floatStackState({ mode: "side", order: ["a"], side: "a", sideWidth: 500 });
		expect(floatSideInset(s, WIDE, all("a"))).toBe(500 + FLOAT_SIDE_GUTTER);
		expect(floatSideInset(s, WIDE, all())).toBe(0);
		expect(floatSideInset({ ...s, side: null }, WIDE, all("a"))).toBe(0);
		expect(floatSideInset(three(), WIDE, all("a", "b", "c"))).toBe(0);
	});
});

describe("floatFocusAfter", () => {
	it("moves focus into a window that opens, the last one when several do", () => {
		expect(floatFocusAfter([], ["a"], ["a"], null)).toEqual({ to: "float", id: "a" });
		expect(floatFocusAfter(["a"], ["a", "b", "c"], ["a", "b", "c"], "a")).toEqual({
			to: "float",
			id: "c",
		});
	});

	it("hands focus to the bar item of a window that shut under it", () => {
		expect(floatFocusAfter(["a", "b"], ["b"], ["a", "b"], "a")).toEqual({ to: "item", id: "a" });
	});

	it("hands it to the window in front when its float closed, else back", () => {
		expect(floatFocusAfter(["a", "b"], ["b"], ["b"], "a")).toEqual({ to: "float", id: "b" });
		expect(floatFocusAfter(["a"], [], [], "a")).toEqual({ to: "back" });
	});

	it("moves nothing when focus was outside, or its window is still open", () => {
		expect(floatFocusAfter(["a", "b"], ["b"], ["b"], null)).toBeNull();
		expect(floatFocusAfter(["a", "b"], ["b"], ["b"], "b")).toBeNull();
		expect(floatFocusAfter(["a"], ["a"], ["a"], "a")).toBeNull();
	});
});

describe("floatTouchFocusAfter", () => {
	const s = (more: Partial<FloatStackState>) =>
		floatStackState({ order: ["a", "b", "c"], front: "c", ...more });

	it("moves focus into a float that comes forward or out of the mini player", () => {
		expect(floatTouchFocusAfter(s({}), s({ front: "a" }), false)).toEqual({
			to: "float",
			id: "a",
		});
		expect(floatTouchFocusAfter(s({ minimized: true }), s({}), false)).toEqual({
			to: "float",
			id: "c",
		});
	});

	it("leaves focus outside when the front closed while it was there", () => {
		const after = closeFloat(s({}), "c");
		expect(floatTouchFocusAfter(s({}), after, false)).toBeNull();
		expect(floatTouchFocusAfter(s({}), after, true)).toEqual({ to: "float", id: "b" });
	});

	it("hands focus to the front tab on a park, only when it was in the stack", () => {
		expect(floatTouchFocusAfter(s({}), s({ minimized: true }), true)).toEqual({
			to: "item",
			id: "c",
		});
		expect(floatTouchFocusAfter(s({}), s({ minimized: true }), false)).toBeNull();
	});

	it("sends focus back when the stack empties under it", () => {
		const empty = closeAllFloats(s({}));
		expect(floatTouchFocusAfter(s({}), empty, true)).toEqual({ to: "back" });
		expect(floatTouchFocusAfter(s({}), empty, false)).toBeNull();
	});
});
