// The tray stack's decisions: the stack and its windows per mode, the cap,
// mode switches, sizes and places held to the container, the side panel's
// width and inset, and where focus goes after a change.

import { describe, expect, it } from "vitest";
import {
	clampTrayPoint,
	clampTraySideWidth,
	clampTraySize,
	closeAllTrays,
	closeTray,
	defaultTrayPoint,
	defaultTraySize,
	focusTray,
	isTrayOpen,
	moveTray,
	openTray,
	raiseTray,
	resizeTray,
	resizeTrayBy,
	setTrayMode,
	setTrayOpen,
	setTraySideWidth,
	setTraysMinimized,
	shownFront,
	shownTrays,
	shownWindows,
	TRAY_BAR,
	TRAY_CASCADE,
	TRAY_DEFAULT_SIZE,
	TRAY_GAP,
	TRAY_MARGIN,
	TRAY_MIN_SIZE,
	TRAY_SIDE_GUTTER,
	TRAY_SIDE_KEEP,
	TRAY_SIDE_MIN,
	TRAY_SIDE_WIDTH,
	type TrayStackState,
	toggleTray,
	toggleTraysMinimized,
	trayEdgeSigns,
	trayFocusAfter,
	trayKeyDelta,
	trayPointIn,
	trayRoom,
	traySideInset,
	traySideWidthIn,
	traySizeIn,
	trayStackState,
	trayTouchFocusAfter,
	trimTrays,
} from "./tray-stack-model";

const WIDE = { width: 1440, height: 900 };
const all = (...ids: string[]) => new Set(ids);
const three = (more: Partial<TrayStackState> = {}) =>
	trayStackState({ order: ["a", "b", "c"], open: ["a", "c"], front: "c", ...more });

describe("trayStackState", () => {
	it("starts empty, in bottom, nothing open, default sizes", () => {
		expect(trayStackState()).toEqual({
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
		const s = trayStackState({ order: ["a", "b", "a"], open: ["z", "b", "b"], front: "z" });
		expect(s.order).toEqual(["a", "b"]);
		expect(s.open).toEqual(["b"]);
		expect(s.front).toBe("b");
		expect(trayStackState({ order: ["a", "b"], front: "a" }).front).toBe("a");
		expect(trayStackState({ front: "z" }).front).toBeNull();
	});

	it("keeps open empty in side and side null out of it", () => {
		const side = trayStackState({ mode: "side", order: ["a", "b"], open: ["a"], side: "b" });
		expect(side.open).toEqual([]);
		expect(side.side).toBe("b");
		expect(trayStackState({ mode: "side", order: ["a"], side: "z" }).side).toBeNull();
		expect(trayStackState({ mode: "free", order: ["a"], side: "a" }).side).toBeNull();
	});

	it("falls back to bottom for a mode it does not know, and drops keys it does not know", () => {
		const s = trayStackState({
			mode: "corner" as never,
			order: ["a"],
			...({ corner: "top-left" } as object),
		});
		expect(s.mode).toBe("bottom");
		expect("corner" in s).toBe(false);
	});

	it("is never minimized empty", () => {
		expect(trayStackState({ minimized: true }).minimized).toBe(false);
		expect(trayStackState({ order: ["a"], minimized: true }).minimized).toBe(true);
	});
});

describe("openTray", () => {
	it("adds a new tray at the bar's end, its window open and in front", () => {
		let s = trayStackState();
		s = openTray(s, "a").state;
		s = openTray(s, "b").state;
		expect(s.order).toEqual(["a", "b"]);
		expect(s.open).toEqual(["a", "b"]);
		expect(s.front).toBe("b");
	});

	it("opens a tray already in the stack without moving its item, raising its window", () => {
		const s = openTray(three(), "a").state;
		expect(s.order).toEqual(["a", "b", "c"]);
		expect(s.open).toEqual(["c", "a"]);
		expect(s.front).toBe("a");
		const b = openTray(three(), "b").state;
		expect(b.open).toEqual(["a", "c", "b"]);
	});

	it("takes the panel in side, the one before it shut", () => {
		const s = trayStackState({ mode: "side", order: ["a", "b"], side: "a" });
		const next = openTray(s, "b").state;
		expect(next.side).toBe("b");
		expect(next.open).toEqual([]);
		expect(openTray(s, "c").state.order).toEqual(["a", "b", "c"]);
		expect(openTray(s, "c").state.side).toBe("c");
	});

	it("opens the phone's sheet out of the mini player", () => {
		const s = openTray(three({ minimized: true }), "b").state;
		expect(s.minimized).toBe(false);
		expect(s.front).toBe("b");
	});

	it("returns the same state when the tray is already open in front", () => {
		const s = three();
		expect(openTray(s, "c").state).toBe(s);
	});

	it("evicts the leftmost tray with no window open past the cap", () => {
		const s = three();
		const { state, evicted } = openTray(s, "d");
		expect(evicted).toEqual(["b"]);
		expect(state.order).toEqual(["a", "c", "d"]);
		expect(state.open).toEqual(["a", "c", "d"]);
	});

	it("evicts the leftmost open one when every tray is showing, never the one opening", () => {
		const s = trayStackState({ order: ["a", "b", "c"], open: ["a", "b", "c"] });
		const { state, evicted } = openTray(s, "d");
		expect(evicted).toEqual(["a"]);
		expect(state.order).toEqual(["b", "c", "d"]);
		expect(state.front).toBe("d");
	});

	it("evicts the leftmost shut tray even when the phone's front was on it", () => {
		const s = trayStackState({ order: ["a", "b"], open: [], front: "a" });
		const { state, evicted } = openTray(s, "c", 2);
		expect(evicted).toEqual(["a"]);
		expect(state.order).toEqual(["b", "c"]);
		expect(state.front).toBe("c");
	});

	it("with a cap of one evicts everything else, in bar order", () => {
		const { state, evicted } = openTray(three(), "d", 1);
		expect(evicted).toEqual(["a", "b", "c"]);
		expect(state.order).toEqual(["d"]);
		expect(state.open).toEqual(["d"]);
	});

	it("takes a bad cap as the default", () => {
		expect(openTray(three(), "d", Number.NaN).state.order).toHaveLength(3);
		expect(openTray(three(), "d", 0).state.order).toEqual(["d"]);
	});
});

describe("trimTrays", () => {
	it("is the same state when it fits", () => {
		const s = three();
		expect(trimTrays(s, 3)).toEqual({ state: s, evicted: [] });
		expect(trimTrays(s, 3).state).toBe(s);
	});

	it("drops shut trays first, then open ones, never keep", () => {
		const s = trayStackState({ order: ["a", "b", "c", "d"], open: ["a", "d"], front: "d" });
		expect(trimTrays(s, 2).evicted).toEqual(["b", "c"]);
		expect(trimTrays(s, 1, "a").evicted).toEqual(["b", "c", "d"]);
	});

	it("moves the front to the nearest neighbour left when it is evicted", () => {
		const s = trayStackState({ order: ["a", "b", "c"], open: ["a", "b", "c"], front: "a" });
		const { state } = trimTrays(s, 2, "c");
		expect(state.order).toEqual(["b", "c"]);
		expect(state.front).toBe("b");
	});
});

describe("setTrayOpen and toggleTray", () => {
	it("opens a shut window on top and in front, the bar order kept", () => {
		const s = toggleTray(three(), "b");
		expect(s.open).toEqual(["a", "c", "b"]);
		expect(s.front).toBe("b");
		expect(s.order).toEqual(["a", "b", "c"]);
	});

	it("shuts an open window, the tray staying in the stack and the front kept", () => {
		const s = toggleTray(three(), "c");
		expect(s.open).toEqual(["a"]);
		expect(s.order).toEqual(["a", "b", "c"]);
		expect(s.front).toBe("c");
	});

	it("switches the panel in side, or shuts it when it is the open one", () => {
		const s = trayStackState({ mode: "side", order: ["a", "b"], side: "a" });
		expect(toggleTray(s, "b").side).toBe("b");
		expect(toggleTray(s, "b").front).toBe("b");
		expect(toggleTray(s, "a").side).toBeNull();
		expect(setTrayOpen(s, "b", false)).toBe(s);
	});

	it("never adds a tray, and is the same state when nothing changes", () => {
		const s = three();
		expect(toggleTray(s, "z")).toBe(s);
		expect(setTrayOpen(s, "b", false)).toBe(s);
		expect(setTrayOpen(s, "c", true)).toBe(s);
	});

	it("tells whether a window is open, per mode", () => {
		expect(isTrayOpen(three(), "a")).toBe(true);
		expect(isTrayOpen(three(), "b")).toBe(false);
		const side = trayStackState({ mode: "side", order: ["a", "b"], side: "b" });
		expect(isTrayOpen(side, "b")).toBe(true);
		expect(isTrayOpen(side, "a")).toBe(false);
	});
});

describe("raiseTray", () => {
	it("brings an open window to the top and the front", () => {
		const s = raiseTray(three(), "a");
		expect(s.open).toEqual(["c", "a"]);
		expect(s.front).toBe("a");
	});

	it("does nothing to a shut, unknown or already top window", () => {
		const s = three();
		expect(raiseTray(s, "b")).toBe(s);
		expect(raiseTray(s, "z")).toBe(s);
		expect(raiseTray(s, "c")).toBe(s);
	});
});

describe("focusTray", () => {
	it("brings a tray forward on the phone, out of the mini player, the order kept", () => {
		const s = focusTray(three({ minimized: true }), "a");
		expect(s.front).toBe("a");
		expect(s.minimized).toBe(false);
		expect(s.order).toEqual(["a", "b", "c"]);
		expect(s.open).toEqual(["a", "c"]);
	});

	it("never opens a tray, and is the same state when nothing changes", () => {
		const s = three();
		expect(focusTray(s, "z")).toBe(s);
		expect(focusTray(s, "c")).toBe(s);
	});
});

describe("closeTray and closeAllTrays", () => {
	it("takes a tray out of the bar, its window and the panel", () => {
		const s = closeTray(three(), "a");
		expect(s.order).toEqual(["b", "c"]);
		expect(s.open).toEqual(["c"]);
		const side = closeTray(trayStackState({ mode: "side", order: ["a", "b"], side: "a" }), "a");
		expect(side.side).toBeNull();
	});

	it("brings the right neighbour forward when the front closes, else the left one", () => {
		expect(closeTray(three({ front: "b" }), "b").front).toBe("c");
		expect(closeTray(three({ front: "c" }), "c").front).toBe("b");
		expect(closeTray(three({ front: "a" }), "c").front).toBe("a");
		const one = closeTray(trayStackState({ order: ["a"], minimized: true }), "a");
		expect(one.front).toBeNull();
		expect(one.minimized).toBe(false);
	});

	it("keeps a closed tray's size and place for when it comes back", () => {
		const s = closeTray(
			three({ sizes: { a: { width: 300, height: 300 } }, positions: { a: { x: 5, y: 6 } } }),
			"a",
		);
		expect(s.sizes.a).toEqual({ width: 300, height: 300 });
		expect(s.positions.a).toEqual({ x: 5, y: 6 });
	});

	it("is the same state for a tray not in the stack", () => {
		const s = three();
		expect(closeTray(s, "z")).toBe(s);
	});

	it("empties the stack in one go, keeping sizes and the panel width", () => {
		const s = closeAllTrays(three({ sideWidth: 500, sizes: { a: { width: 300, height: 300 } } }));
		expect(s.order).toEqual([]);
		expect(s.open).toEqual([]);
		expect(s.front).toBeNull();
		expect(s.sideWidth).toBe(500);
		expect(s.sizes.a).toBeDefined();
		const empty = trayStackState();
		expect(closeAllTrays(empty)).toBe(empty);
	});
});

describe("setTrayMode", () => {
	it("keeps the open windows between bottom and free", () => {
		const s = setTrayMode(three(), "free");
		expect(s.mode).toBe("free");
		expect(s.open).toEqual(["a", "c"]);
		expect(setTrayMode(s, "bottom").open).toEqual(["a", "c"]);
	});

	it("into side gives the panel to the window in front, the rest shut", () => {
		const s = setTrayMode(three(), "side");
		expect(s.side).toBe("c");
		expect(s.open).toEqual([]);
		expect(s.front).toBe("c");
		const none = setTrayMode(three({ open: [] }), "side");
		expect(none.side).toBeNull();
		expect(none.front).toBe("c");
	});

	it("out of side opens the panel's tray alone, or nothing", () => {
		const side = trayStackState({ mode: "side", order: ["a", "b"], side: "b" });
		const s = setTrayMode(side, "bottom");
		expect(s.open).toEqual(["b"]);
		expect(s.side).toBeNull();
		const shut = setTrayMode(trayStackState({ mode: "side", order: ["a"] }), "free");
		expect(shut.open).toEqual([]);
	});

	it("is the same state for the same mode or one it does not know", () => {
		const s = three();
		expect(setTrayMode(s, "bottom")).toBe(s);
		expect(setTrayMode(s, "corner" as never)).toBe(s);
	});
});

describe("the phone's mini player", () => {
	it("parks and opens the sheet, never an empty one", () => {
		const s = setTraysMinimized(three(), true);
		expect(s.minimized).toBe(true);
		expect(toggleTraysMinimized(s).minimized).toBe(false);
		const empty = trayStackState();
		expect(setTraysMinimized(empty, true)).toBe(empty);
		expect(setTraysMinimized(s, true)).toBe(s);
	});
});

describe("resizeTray, moveTray and setTraySideWidth", () => {
	it("stores a window's size by id, null for the default", () => {
		let s = resizeTray(three(), "a", { width: 300, height: 250 });
		expect(s.sizes).toEqual({ a: { width: 300, height: 250 } });
		expect(resizeTray(s, "a", { width: 300, height: 250 })).toBe(s);
		s = resizeTray(s, "a", null);
		expect(s.sizes).toEqual({});
		expect(resizeTray(s, "a", null)).toBe(s);
	});

	it("stores a free window's place by id, null for the cascade", () => {
		let s = moveTray(three(), "b", { x: 10, y: 20 });
		expect(s.positions).toEqual({ b: { x: 10, y: 20 } });
		expect(moveTray(s, "b", { x: 10, y: 20 })).toBe(s);
		s = moveTray(s, "b", null);
		expect(s.positions).toEqual({});
		expect(moveTray(s, "b", null)).toBe(s);
	});

	it("stores the panel's width, null for the default", () => {
		const s = setTraySideWidth(three(), 500);
		expect(s.sideWidth).toBe(500);
		expect(setTraySideWidth(s, 500)).toBe(s);
		expect(setTraySideWidth(s, null).sideWidth).toBeNull();
	});
});

describe("shownTrays, shownWindows and shownFront", () => {
	it("shows the bar's trays the app draws, in bar order", () => {
		expect(shownTrays(three(), all("c", "a"))).toEqual(["a", "c"]);
	});

	it("shows the open windows in raise order, only the live ones", () => {
		const s = three({ open: ["c", "a"] });
		expect(shownWindows(s, all("a", "b", "c"))).toEqual(["c", "a"]);
		expect(shownWindows(s, all("a", "b"))).toEqual(["a"]);
	});

	it("shows the panel's tray alone in side, when live", () => {
		const s = trayStackState({ mode: "side", order: ["a", "b"], side: "b" });
		expect(shownWindows(s, all("a", "b"))).toEqual(["b"]);
		expect(shownWindows(s, all("a"))).toEqual([]);
	});

	it("puts the front on the sheet, else its nearest drawn neighbour, right first", () => {
		const s = trayStackState({ order: ["a", "b", "c"], front: "b" });
		expect(shownFront(s, all("a", "b", "c"))).toBe("b");
		expect(shownFront(s, all("a", "c"))).toBe("c");
		expect(shownFront(s, all("a"))).toBe("a");
		expect(shownFront(s, all())).toBeNull();
		expect(shownFront({ ...s, front: null }, all("a", "b"))).toBe("b");
	});
});

describe("sizes", () => {
	it("leaves a margin on every side, and the bar's row in bottom", () => {
		expect(trayRoom(WIDE, "free")).toEqual({
			width: WIDE.width - 2 * TRAY_MARGIN,
			height: WIDE.height - 2 * TRAY_MARGIN,
		});
		expect(trayRoom(WIDE, "bottom")).toEqual({
			width: WIDE.width - 2 * TRAY_MARGIN,
			height: WIDE.height - 2 * TRAY_MARGIN - TRAY_BAR - TRAY_GAP,
		});
		expect(trayRoom({ width: 10, height: 10 })).toEqual({ width: 0, height: 0 });
	});

	it("clamps between the minimum and the room, the room winning when smaller", () => {
		const room = { width: 1000, height: 800 };
		expect(clampTraySize({ width: 100, height: 100 }, room)).toEqual(TRAY_MIN_SIZE);
		expect(clampTraySize({ width: 5000, height: 5000 }, room)).toEqual(room);
		expect(clampTraySize({ width: 500, height: 500 }, { width: 200, height: 150 })).toEqual({
			width: 200,
			height: 150,
		});
		expect(clampTraySize({ width: Number.NaN, height: 300.4 }, room)).toEqual({
			width: TRAY_MIN_SIZE.width,
			height: 300,
		});
	});

	it("defaults to 380 wide and 70% of the height up to 480", () => {
		expect(defaultTraySize(WIDE)).toEqual(TRAY_DEFAULT_SIZE);
		expect(defaultTraySize({ width: 1440, height: 500 })).toEqual({ width: 380, height: 350 });
	});

	it("draws a window at its stored size or the default, clamped for the mode", () => {
		const s = three({ sizes: { a: { width: 2000, height: 2000 } } });
		expect(traySizeIn(s, "a", WIDE)).toEqual(trayRoom(WIDE, "bottom"));
		expect(traySizeIn(setTrayMode(s, "free"), "a", WIDE)).toEqual(trayRoom(WIDE, "free"));
		expect(traySizeIn(s, "b", WIDE)).toEqual(TRAY_DEFAULT_SIZE);
		expect(traySizeIn(s, "a", null)).toEqual({ width: 2000, height: 2000 });
		expect(traySizeIn(s, "b", null)).toEqual(TRAY_DEFAULT_SIZE);
	});

	it("reads which way each edge grows", () => {
		expect(trayEdgeSigns("left")).toEqual({ x: -1, y: 0 });
		expect(trayEdgeSigns("top")).toEqual({ x: 0, y: -1 });
		expect(trayEdgeSigns("top-left")).toEqual({ x: -1, y: -1 });
		expect(trayEdgeSigns("right")).toEqual({ x: 1, y: 0 });
		expect(trayEdgeSigns("bottom")).toEqual({ x: 0, y: 1 });
		expect(trayEdgeSigns("bottom-right")).toEqual({ x: 1, y: 1 });
		expect(trayEdgeSigns("top-right")).toEqual({ x: 1, y: -1 });
		expect(trayEdgeSigns("bottom-left")).toEqual({ x: -1, y: 1 });
	});

	it("grows a bottom window from its left and top edges as they go out", () => {
		const start = { width: 400, height: 400 };
		const room = trayRoom(WIDE, "bottom");
		expect(resizeTrayBy(start, "left", -50, 0, room)).toEqual({ width: 450, height: 400 });
		expect(resizeTrayBy(start, "top", 0, -30, room)).toEqual({ width: 400, height: 430 });
		expect(resizeTrayBy(start, "top-left", 20, 20, room)).toEqual({ width: 380, height: 380 });
	});

	it("grows a free window from its right and bottom edges as they go out", () => {
		const start = { width: 400, height: 400 };
		const room = { width: 1000, height: 800 };
		expect(resizeTrayBy(start, "right", 50, 99, room)).toEqual({ width: 450, height: 400 });
		expect(resizeTrayBy(start, "bottom", 99, 50, room)).toEqual({ width: 400, height: 450 });
		expect(resizeTrayBy(start, "bottom-right", -500, 900, room)).toEqual({
			width: TRAY_MIN_SIZE.width,
			height: 800,
		});
	});

	it("leaves the axis an edge does not pull alone, even past the room", () => {
		const start = { width: 900, height: 400 };
		expect(resizeTrayBy(start, "top", 0, -10, { width: 500, height: 800 })).toEqual({
			width: 900,
			height: 410,
		});
	});

	it("moves a handle by a step per arrow key, nothing for other keys", () => {
		expect(trayKeyDelta("ArrowLeft")).toEqual({ x: -16, y: 0 });
		expect(trayKeyDelta("ArrowRight", 4)).toEqual({ x: 4, y: 0 });
		expect(trayKeyDelta("ArrowUp")).toEqual({ x: 0, y: -16 });
		expect(trayKeyDelta("ArrowDown")).toEqual({ x: 0, y: 16 });
		expect(trayKeyDelta("Enter")).toBeNull();
	});
});

describe("free places", () => {
	const size = { width: 400, height: 300 };

	it("keeps a window wholly inside its container", () => {
		expect(clampTrayPoint({ x: -50, y: -50 }, size, WIDE)).toEqual({ x: 0, y: 0 });
		expect(clampTrayPoint({ x: 5000, y: 5000 }, size, WIDE)).toEqual({
			x: WIDE.width - size.width,
			y: WIDE.height - size.height,
		});
		expect(clampTrayPoint({ x: 100.6, y: 50 }, size, WIDE)).toEqual({ x: 101, y: 50 });
		expect(clampTrayPoint({ x: 50, y: 50 }, size, { width: 200, height: 200 })).toEqual({
			x: 0,
			y: 0,
		});
	});

	it("cascades windows that never moved, a step per place in the bar", () => {
		const first = defaultTrayPoint(0, size, WIDE);
		const third = defaultTrayPoint(2, size, WIDE);
		expect(third.x - first.x).toBe(2 * TRAY_CASCADE);
		expect(third.y - first.y).toBe(2 * TRAY_CASCADE);
		expect(defaultTrayPoint(40, size, WIDE).x).toBe(WIDE.width - size.width);
	});

	it("draws a window at its stored place or the cascade, clamped", () => {
		const s = three({ mode: "free", positions: { a: { x: 9000, y: 10 } } });
		expect(trayPointIn(s, "a", size, WIDE)).toEqual({ x: WIDE.width - size.width, y: 10 });
		expect(trayPointIn(s, "b", size, WIDE)).toEqual(defaultTrayPoint(1, size, WIDE));
		expect(trayPointIn(s, "a", size, null)).toEqual({ x: 9000, y: 10 });
	});
});

describe("the side panel", () => {
	it("holds its width between the minimum and what leaves the gutter and some body", () => {
		const most = WIDE.width - TRAY_SIDE_GUTTER - TRAY_SIDE_KEEP;
		expect(clampTraySideWidth(100, WIDE)).toBe(TRAY_SIDE_MIN);
		expect(clampTraySideWidth(5000, WIDE)).toBe(most);
		expect(clampTraySideWidth(500.4, WIDE)).toBe(500);
		expect(clampTraySideWidth(500, { width: 400, height: 600 })).toBe(
			400 - TRAY_SIDE_GUTTER - TRAY_SIDE_KEEP,
		);
	});

	it("draws at its stored width or the default", () => {
		expect(traySideWidthIn(trayStackState(), WIDE)).toBe(TRAY_SIDE_WIDTH);
		expect(traySideWidthIn(trayStackState({ sideWidth: 600 }), WIDE)).toBe(600);
		expect(traySideWidthIn(trayStackState({ sideWidth: 9000 }), null)).toBe(9000);
	});

	it("asks the app for its width and gutter while open, nothing otherwise", () => {
		const s = trayStackState({ mode: "side", order: ["a"], side: "a", sideWidth: 500 });
		expect(traySideInset(s, WIDE, all("a"))).toBe(500 + TRAY_SIDE_GUTTER);
		expect(traySideInset(s, WIDE, all())).toBe(0);
		expect(traySideInset({ ...s, side: null }, WIDE, all("a"))).toBe(0);
		expect(traySideInset(three(), WIDE, all("a", "b", "c"))).toBe(0);
	});
});

describe("trayFocusAfter", () => {
	it("moves focus into a window that opens, the last one when several do", () => {
		expect(trayFocusAfter([], ["a"], ["a"], null)).toEqual({ to: "tray", id: "a" });
		expect(trayFocusAfter(["a"], ["a", "b", "c"], ["a", "b", "c"], "a")).toEqual({
			to: "tray",
			id: "c",
		});
	});

	it("hands focus to the bar item of a window that shut under it", () => {
		expect(trayFocusAfter(["a", "b"], ["b"], ["a", "b"], "a")).toEqual({ to: "item", id: "a" });
	});

	it("hands it to the window in front when its tray closed, else back", () => {
		expect(trayFocusAfter(["a", "b"], ["b"], ["b"], "a")).toEqual({ to: "tray", id: "b" });
		expect(trayFocusAfter(["a"], [], [], "a")).toEqual({ to: "back" });
	});

	it("moves nothing when focus was outside, or its window is still open", () => {
		expect(trayFocusAfter(["a", "b"], ["b"], ["b"], null)).toBeNull();
		expect(trayFocusAfter(["a", "b"], ["b"], ["b"], "b")).toBeNull();
		expect(trayFocusAfter(["a"], ["a"], ["a"], "a")).toBeNull();
	});
});

describe("trayTouchFocusAfter", () => {
	const s = (more: Partial<TrayStackState>) =>
		trayStackState({ order: ["a", "b", "c"], front: "c", ...more });

	it("moves focus into a tray that comes forward or out of the mini player", () => {
		expect(trayTouchFocusAfter(s({}), s({ front: "a" }), false)).toEqual({
			to: "tray",
			id: "a",
		});
		expect(trayTouchFocusAfter(s({ minimized: true }), s({}), false)).toEqual({
			to: "tray",
			id: "c",
		});
	});

	it("leaves focus outside when the front closed while it was there", () => {
		const after = closeTray(s({}), "c");
		expect(trayTouchFocusAfter(s({}), after, false)).toBeNull();
		expect(trayTouchFocusAfter(s({}), after, true)).toEqual({ to: "tray", id: "b" });
	});

	it("hands focus to the front tab on a park, only when it was in the stack", () => {
		expect(trayTouchFocusAfter(s({}), s({ minimized: true }), true)).toEqual({
			to: "item",
			id: "c",
		});
		expect(trayTouchFocusAfter(s({}), s({ minimized: true }), false)).toBeNull();
	});

	it("sends focus back when the stack empties under it", () => {
		const empty = closeAllTrays(s({}));
		expect(trayTouchFocusAfter(s({}), empty, true)).toEqual({ to: "back" });
		expect(trayTouchFocusAfter(s({}), empty, false)).toBeNull();
	});
});
