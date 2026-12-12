// The tray stack's decisions: the stack and its windows per mode, the cap,
// mode switches, sizes and places held to the container, the side panel's
// width and inset, and where focus goes after a change.

import { describe, expect, it } from "vitest";
import {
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
	runningTrays,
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
	TRAY_CASCADE,
	TRAY_CLEARANCE,
	TRAY_DEFAULT_SIZE,
	TRAY_GAP,
	TRAY_HEADER,
	TRAY_MARGIN,
	TRAY_MIN_SIZE,
	TRAY_SIDE_GUTTER,
	TRAY_SIDE_MIN,
	TRAY_SIDE_SHARE,
	TRAY_SIDE_WIDTH,
	type TrayCorner,
	type TrayStackState,
	toggleTray,
	toggleTraysMinimized,
	trayArea,
	trayBottomInset,
	trayEdgeSigns,
	trayFocusAfter,
	trayFreeRect,
	trayKeyDelta,
	trayLimits,
	trayPlaceOf,
	traySideInset,
	traySideRect,
	traySizeIn,
	trayStackState,
	trayTouchFocusAfter,
	trimTrays,
} from "./tray-stack-model";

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
			bottomHeight: null,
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
		// An earlier build's per-window bottom offsets are dropped too.
		const old = trayStackState({ order: ["a"], ...({ offsets: { a: 40 } } as object) });
		expect("offsets" in old).toBe(false);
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

	it("opens the phone's screen from the tray bar", () => {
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

	it("in side keeps the tray whose panel the new one takes, evicting a shut one", () => {
		const s = trayStackState({ mode: "side", order: ["a", "b", "c"], side: "a", front: "a" });
		const { state, evicted } = openTray(s, "d");
		expect(evicted).toEqual(["b"]);
		expect(state.order).toEqual(["a", "c", "d"]);
		expect(state.side).toBe("d");
	});

	it("evicts the window raised longest ago when every tray is showing, never the one in front", () => {
		const s = trayStackState({ order: ["a", "b", "c"], open: ["b", "c", "a"], front: "a" });
		const { state, evicted } = openTray(s, "d");
		expect(evicted).toEqual(["b"]);
		expect(state.order).toEqual(["a", "c", "d"]);
		expect(state.open).toEqual(["c", "a", "d"]);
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
	it("brings a tray forward on the phone, its screen open, the order kept", () => {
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

describe("the phone's screen closed to the bar", () => {
	it("closes and opens the screen, never on an empty stack", () => {
		const s = setTraysMinimized(three(), true);
		expect(s.minimized).toBe(true);
		expect(toggleTraysMinimized(s).minimized).toBe(false);
		const empty = trayStackState();
		expect(setTraysMinimized(empty, true)).toBe(empty);
		expect(setTraysMinimized(s, true)).toBe(s);
	});
});

describe("resizeTray, moveTray, setTraySideWidth and setTrayBottomHeight", () => {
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

	it("stores a free window's corner with its place", () => {
		const s = moveTray(three(), "b", { corner: "bottom-right", x: 10, y: 20 });
		expect(s.positions.b).toEqual({ corner: "bottom-right", x: 10, y: 20 });
		expect(moveTray(s, "b", { corner: "bottom-right", x: 10, y: 20 })).toBe(s);
		expect(moveTray(s, "b", { corner: "top-right", x: 10, y: 20 })).not.toBe(s);
	});

	it("stores the panel's width, null for the default", () => {
		const s = setTraySideWidth(three(), 500);
		expect(s.sideWidth).toBe(500);
		expect(setTraySideWidth(s, 500)).toBe(s);
		expect(setTraySideWidth(s, null).sideWidth).toBeNull();
	});

	it("stores the bottom strip's height, null for the default", () => {
		const s = setTrayBottomHeight(three(), 320);
		expect(s.bottomHeight).toBe(320);
		expect(setTrayBottomHeight(s, 320)).toBe(s);
		expect(setTrayBottomHeight(s, null).bottomHeight).toBeNull();
		expect(closeAllTrays(s).bottomHeight).toBe(320);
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

	it("puts the front on the screen, else its nearest drawn neighbour, right first", () => {
		const s = trayStackState({ order: ["a", "b", "c"], front: "b" });
		expect(shownFront(s, all("a", "b", "c"))).toBe("b");
		expect(shownFront(s, all("a", "c"))).toBe("c");
		expect(shownFront(s, all("a"))).toBe("a");
		expect(shownFront(s, all())).toBeNull();
		expect(shownFront({ ...s, front: null }, all("a", "b"))).toBe("b");
	});
});

// Free windows in a 1440 x 900 box, docked ones in a box right of a 260
// strip, which free moves snap to.
const WIN = {
	...trayArea(1440, 900, { x: 260, y: 0, width: 1180, height: 900 }),
	lines: { x: [260], y: [] },
};
const STAGE = WIN.docked;
const M = { x: TRAY_MARGIN, y: TRAY_MARGIN };
const LINE = STAGE.height - (TRAY_MARGIN + TRAY_BAR + TRAY_GAP);

describe("trayLimits per mode", () => {
	it("holds bottom to its box: margins, the bar's line, half its width, 60% of its height", () => {
		const l = trayLimits("bottom", WIN);
		expect(l.left).toBe(STAGE.x + TRAY_MARGIN);
		expect(l.right).toBe(STAGE.x + STAGE.width - TRAY_MARGIN);
		expect(l.bottom).toBe(LINE);
		expect(l.maxWidth).toBe(Math.round(TRAY_BOTTOM_WIDTH_SHARE * STAGE.width));
		expect(l.maxHeight).toBe(Math.round(TRAY_BOTTOM_SHARE * STAGE.height));
		// The room beats the share: a box too narrow for half its width less margins.
		const narrow = trayArea(1000, 900, { x: 0, y: 0, width: 600, height: 900 });
		expect(trayLimits("bottom", narrow).maxWidth).toBe(300);
		// The min beats the share; the room beats the min.
		expect(trayLimits("bottom", trayArea(500, 900)).maxWidth).toBe(TRAY_MIN_SIZE.width);
		expect(trayLimits("bottom", trayArea(300, 900)).maxWidth).toBe(300 - 2 * TRAY_MARGIN);
		// A side pulled out stops at the cap.
		const start = { x: STAGE.x + 700, y: 300, width: 400, height: 300 };
		expect(resizeTrayRect(start, "left", -1000, 0, l).width).toBe(STAGE.width / 2);
		// An app's rule takes the cap off.
		const wide = { bottom: { width: { min: 280 } } };
		expect(trayLimits("bottom", WIN, M, undefined, wide).maxWidth).toBe(
			STAGE.width - 2 * TRAY_MARGIN,
		);
		expect([l.minWidth, l.minHeight]).toEqual([TRAY_MIN_SIZE.width, TRAY_MIN_SIZE.height]);
	});

	it("holds side to half its box, docked clear of the bar", () => {
		const l = trayLimits("side", WIN);
		expect(l.right).toBe(STAGE.x + STAGE.width - (TRAY_MARGIN + TRAY_BAR + TRAY_GAP));
		expect(l.maxWidth).toBe(Math.round(TRAY_SIDE_SHARE * STAGE.width));
		expect(l.minWidth).toBe(TRAY_SIDE_MIN);
		expect(l.maxHeight).toBe(STAGE.height - 2 * TRAY_MARGIN);
	});

	it("holds free to its own box, its header inside", () => {
		const l = trayLimits("free", WIN);
		expect([l.left, l.top, l.right, l.bottom]).toEqual([0, 0, 1440, 900]);
		expect([l.maxWidth, l.maxHeight]).toEqual([1440, 900]);
		expect(l.maxTop).toBe(900 - TRAY_HEADER);
		// A body already past the bottom is never pulled up by a resize.
		expect(trayLimits("free", WIN, M, { x: 0, y: 800, width: 300, height: 300 }).bottom).toBe(1100);
	});

	it("puts the room over the minimum, and the minimum over a share", () => {
		// A short box: 60% is under the minimum, so the minimum wins.
		const short = trayArea(1000, 300);
		expect(trayLimits("bottom", short).maxHeight).toBe(TRAY_MIN_SIZE.height);
		// Shorter still: the room above the bar is under the minimum, so the room wins.
		const tiny = trayArea(1000, 260);
		const room = 260 - (TRAY_MARGIN + TRAY_BAR + TRAY_GAP) - TRAY_MARGIN;
		expect(trayLimits("bottom", tiny).maxHeight).toBe(room);
		// Side: half a narrow box is under 300, so 300; narrower, the room.
		expect(trayLimits("side", trayArea(500, 800)).maxWidth).toBe(TRAY_SIDE_MIN);
		expect(trayLimits("side", trayArea(320, 800)).maxWidth).toBe(
			320 - (TRAY_MARGIN + TRAY_BAR + TRAY_GAP) - TRAY_MARGIN,
		);
	});

	it("takes the app's rules over the defaults: a px max, a share, a min", () => {
		const rules = {
			bottom: { height: { min: 100, max: 300 } },
			side: { width: { min: 200, maxShare: 0.25 } },
		};
		expect(trayLimits("bottom", WIN, M, undefined, rules)).toMatchObject({
			minHeight: 100,
			maxHeight: 300,
		});
		expect(trayLimits("bottom", WIN, M, undefined, rules).minWidth).toBe(0);
		expect(trayLimits("side", WIN, M, undefined, rules)).toMatchObject({
			minWidth: 200,
			maxWidth: Math.round(0.25 * STAGE.width),
		});
		// The min beats a share under it.
		expect(trayLimits("side", trayArea(600, 800), M, undefined, rules).maxWidth).toBe(200);
	});

	it("fits an axis between its min and max, the max winning when under the min", () => {
		expect(fitTrayAxis(100, 280, 900)).toBe(280);
		expect(fitTrayAxis(2000, 280, 900)).toBe(900);
		expect(fitTrayAxis(500, 280, 200)).toBe(200);
		expect(fitTrayAxis(Number.NaN, 280, 900)).toBe(280);
		expect(clampTraySize({ width: 10, height: 5000 }, trayLimits("bottom", WIN))).toEqual({
			width: TRAY_MIN_SIZE.width,
			height: Math.round(TRAY_BOTTOM_SHARE * STAGE.height),
		});
	});
});

describe("sizes", () => {
	it("defaults to 380 wide and 70% of the height up to 480", () => {
		expect(defaultTraySize(WIN)).toEqual(TRAY_DEFAULT_SIZE);
		expect(defaultTraySize(trayArea(800, 400))).toEqual({ width: 380, height: 280 });
	});

	it("clamps a stored size on read, never rewriting it, so growing back restores it", () => {
		const s = trayStackState({
			order: ["a"],
			open: ["a"],
			sizes: { a: { width: 900, height: 700 } },
			bottomHeight: 700,
		});
		const small = trayArea(700, 600);
		// Bottom caps a window at half the box's width, on read.
		expect(traySizeIn(s, "a", small)).toEqual({ width: 350, height: 360 });
		expect(s.sizes.a).toEqual({ width: 900, height: 700 });
		expect(s.bottomHeight).toBe(700);
		expect(traySizeIn(s, "a", WIN)).toEqual({ width: STAGE.width / 2, height: 540 });
		const free = { ...s, mode: "free" as const };
		expect(traySizeIn(free, "a", WIN)).toEqual({ width: 900, height: 700 });
	});

	it("gives the bottom strip one height, each window its own width", () => {
		const s = trayStackState({
			order: ["a", "b", "c"],
			open: ["a", "b"],
			sizes: { a: { width: 500, height: 450 }, b: { width: 300, height: 250 } },
		});
		// No strip height stored: the default, whatever each window's own.
		const tall = defaultTraySize(WIN, "bottom").height;
		expect(traySizeIn(s, "a", WIN)).toEqual({ width: 500, height: tall });
		expect(traySizeIn(s, "b", WIN)).toEqual({ width: 300, height: tall });
		expect(traySizeIn(s, "c", WIN)).toEqual({ width: TRAY_DEFAULT_SIZE.width, height: tall });
		const strip = setTrayBottomHeight(s, 320);
		expect(traySizeIn(strip, "a", WIN)).toEqual({ width: 500, height: 320 });
		expect(traySizeIn(strip, "b", WIN)).toEqual({ width: 300, height: 320 });
		// Free keeps each window's own height.
		const free = { ...strip, mode: "free" as const };
		expect(traySizeIn(free, "a", WIN)).toEqual({ width: 500, height: 450 });
	});

	it("reads which way each edge grows", () => {
		expect(trayEdgeSigns("left")).toEqual({ x: -1, y: 0 });
		expect(trayEdgeSigns("top-right")).toEqual({ x: 1, y: -1 });
		expect(trayEdgeSigns("bottom-left")).toEqual({ x: -1, y: 1 });
	});

	it("moves a handle or a window a step per arrow, a big one with Shift", () => {
		expect(trayKeyDelta("ArrowLeft")).toEqual({ x: -16, y: 0 });
		expect(trayKeyDelta("ArrowDown", true)).toEqual({ x: 0, y: 64 });
		expect(trayKeyDelta("Enter")).toBeNull();
	});
});

describe("resizeTrayRect", () => {
	const free = trayLimits("free", WIN);
	const start = { x: 400, y: 200, width: 400, height: 300 };

	it("keeps the far edge put: a left or top edge moves the window's corner", () => {
		expect(resizeTrayRect(start, "left", -50, 0, free)).toEqual({ ...start, x: 350, width: 450 });
		expect(resizeTrayRect(start, "top-left", -20, -30, free)).toEqual({
			x: 380,
			y: 170,
			width: 420,
			height: 330,
		});
		expect(resizeTrayRect(start, "bottom-right", 40, 30, free)).toEqual({
			...start,
			width: 440,
			height: 330,
		});
		// An edge leaves the other axis alone.
		expect(resizeTrayRect(start, "top", 50, -10, free)).toEqual({ ...start, y: 190, height: 310 });
	});

	it("stops at the min, then at the box", () => {
		expect(resizeTrayRect(start, "right", -500, 0, free).width).toBe(TRAY_MIN_SIZE.width);
		expect(resizeTrayRect(start, "left", 500, 0, free)).toEqual({
			...start,
			x: 800 - TRAY_MIN_SIZE.width,
			width: TRAY_MIN_SIZE.width,
		});
		expect(resizeTrayRect(start, "left", -900, 0, free)).toEqual({ ...start, x: 0, width: 800 });
		expect(resizeTrayRect(start, "right", 2000, 0, free).width).toBe(1440 - 400);
		expect(resizeTrayRect(start, "top", 0, -900, free)).toEqual({ ...start, y: 0, height: 500 });
	});

	it("never takes a free header below the window's bottom", () => {
		const low = { x: 0, y: 800, width: 400, height: 300 };
		const r = resizeTrayRect(low, "top", 0, 200, trayLimits("free", WIN, M, low));
		expect(r.y).toBe(900 - TRAY_HEADER);
	});

	it("holds a bottom window to 60% of the stage and above the bar's line", () => {
		const limits = trayLimits("bottom", WIN);
		const r = { x: 900, y: LINE - 300, width: 400, height: 300 };
		expect(resizeTrayRect(r, "top", 0, -900, limits).height).toBe(limits.maxHeight);
		expect(resizeTrayRect(r, "right", 900, 0, limits).width).toBe(limits.right - 900);
	});
});

describe("free places", () => {
	const free = (more: Partial<TrayStackState> = {}) =>
		trayStackState({ mode: "free", order: ["a", "b"], open: ["a", "b"], ...more });
	const size = { a: { width: 400, height: 300 } };

	it("cascades windows that never moved from where the side panel would sit", () => {
		const a = trayFreeRect(free({ sizes: size }), "a", WIN);
		expect(a).toEqual({
			x: 1440 - (TRAY_MARGIN + TRAY_BAR + TRAY_GAP) - 400,
			y: TRAY_MARGIN,
			width: 400,
			height: 300,
		});
		const b = trayFreeRect(free(), "b", WIN);
		expect(b.y).toBe(TRAY_MARGIN + TRAY_CASCADE);
		expect(defaultTrayPlace(1, WIN).corner).toBe("top-right");
	});

	it("reads a place by its corner", () => {
		const at = (corner: TrayCorner) =>
			trayFreeRect(free({ sizes: size, positions: { a: { corner, x: 30, y: 40 } } }), "a", WIN);
		expect(at("top-left")).toMatchObject({ x: 30, y: 40 });
		expect(at("top-right")).toMatchObject({ x: 1440 - 30 - 400, y: 40 });
		expect(at("bottom-left")).toMatchObject({ x: 30, y: 900 - 40 - 300 });
		expect(at("bottom-right")).toMatchObject({ x: 1440 - 30 - 400, y: 900 - 40 - 300 });
	});

	it("reads a place with no corner as the older top left in the docked box", () => {
		const r = trayFreeRect(free({ sizes: size, positions: { a: { x: 100, y: 50 } } }), "a", WIN);
		expect(r).toMatchObject({ x: STAGE.x + 100, y: 50 });
	});

	it("keeps it pinned to its corner as the window resizes", () => {
		const s = free({ sizes: size, positions: { a: { corner: "top-right", x: 30, y: 40 } } });
		expect(trayFreeRect(s, "a", trayArea(1000, 700)).x).toBe(1000 - 30 - 400);
		expect(trayFreeRect(s, "a", WIN).x).toBe(1440 - 30 - 400);
		// The docked box moving leaves a free window where it is.
		const folded = trayArea(1440, 900, { x: 48, y: 0, width: 1392, height: 900 });
		expect(trayFreeRect(s, "a", folded).x).toBe(1440 - 30 - 400);
	});

	it("keeps it wholly inside across and its header inside down, clamped on read", () => {
		const far = free({ sizes: size, positions: { a: { corner: "top-left", x: 5000, y: 5000 } } });
		expect(trayFreeRect(far, "a", WIN)).toMatchObject({ x: 1440 - 400, y: 900 - TRAY_HEADER });
		expect(far.positions.a).toEqual({ corner: "top-left", x: 5000, y: 5000 });
		const big = free({ sizes: { a: { width: 3000, height: 2000 } } });
		expect(trayFreeRect(big, "a", WIN)).toEqual({ x: 0, y: TRAY_MARGIN, width: 1440, height: 900 });
	});

	it("pins a window to its nearest corner, down by the part inside the window", () => {
		expect(trayPlaceOf({ x: 100, y: 100, width: 400, height: 300 }, WIN)).toEqual({
			corner: "top-left",
			x: 100,
			y: 100,
		});
		expect(trayPlaceOf({ x: 1000, y: 500, width: 400, height: 300 }, WIN)).toEqual({
			corner: "bottom-right",
			x: 40,
			y: 100,
		});
		// Mostly off the bottom: the header's part decides, and it is low.
		expect(trayPlaceOf({ x: 100, y: 700, width: 400, height: 600 }, WIN).corner).toBe(
			"bottom-left",
		);
	});

	it("moves with the header inside, snapping to the box's edges and the app's lines", () => {
		const r = { x: 400, y: 200, width: 400, height: 300 };
		expect(moveTrayRect(r, 50, 30, WIN)).toEqual({ ...r, x: 450, y: 230 });
		const edge = moveTrayRect(r, -395, -195, WIN);
		expect(edge).toMatchObject({ x: TRAY_CLEARANCE, y: TRAY_CLEARANCE });
		// The app's line, from its right and from its left.
		expect(moveTrayRect(r, STAGE.x + 4 - 400, 0, WIN).x).toBe(STAGE.x + TRAY_CLEARANCE);
		const narrow = { ...r, width: 200 };
		expect(moveTrayRect(narrow, STAGE.x - TRAY_CLEARANCE - 200 + 4 - 400, 0, WIN).x).toBe(
			STAGE.x - TRAY_CLEARANCE - 200,
		);
		// The right edge, and nothing past the snap distance.
		expect(moveTrayRect(r, 1440 - 400 - 400 - 12, 0, WIN).x).toBe(1440 - TRAY_CLEARANCE - 400);
		expect(moveTrayRect(r, 100, 0, WIN).x).toBe(500);
		// Off the bottom: the header stays in.
		expect(moveTrayRect(r, 0, 2000, WIN).y).toBe(900 - TRAY_HEADER);
		expect(moveTrayRect(r, -2000, 0, WIN).x).toBe(TRAY_CLEARANCE);
	});
});

describe("bottom inset", () => {
	it("reports the tallest window's reach up from the docked box's bottom", () => {
		const r = (h: number) => ({ x: 900, y: LINE - h, width: 300, height: h });
		expect(trayBottomInset([r(300), r(250)], WIN)).toBe(300 + TRAY_GAP + TRAY_BAR + TRAY_MARGIN);
		expect(trayBottomInset([], WIN)).toBe(0);
	});
});

describe("the side panel", () => {
	it("docks right of its box at its stored width or the default, clamped on read", () => {
		const s = trayStackState({ mode: "side", order: ["a"], side: "a" });
		const r = traySideRect(s, WIN);
		expect(r.width).toBe(TRAY_SIDE_WIDTH);
		expect(r.x + r.width).toBe(1440 - (TRAY_MARGIN + TRAY_BAR + TRAY_GAP));
		expect(r).toMatchObject({ y: TRAY_MARGIN, height: 900 - 2 * TRAY_MARGIN });
		const wide = { ...s, sideWidth: 1000 };
		expect(traySideRect(wide, WIN).width).toBe(STAGE.width / 2);
		expect(traySideRect(setTraySideWidth(s, 100), WIN).width).toBe(TRAY_SIDE_MIN);
	});

	it("asks the app for its width and gutter while open, nothing otherwise", () => {
		const s = trayStackState({ mode: "side", order: ["a"], side: "a", sideWidth: 400 });
		expect(traySideInset(s, WIN, all("a"))).toBe(400 + TRAY_SIDE_GUTTER);
		expect(traySideInset(s, WIN, all())).toBe(0);
		expect(traySideInset({ ...s, side: null }, WIN, all("a"))).toBe(0);
		expect(traySideInset(setTrayMode(s, "free"), WIN, all("a"))).toBe(0);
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

describe("runningTrays", () => {
	it("is the windows drawn open on a desktop", () => {
		expect(runningTrays(three(), all("a", "b", "c"), false)).toEqual(["a", "c"]);
		expect(runningTrays(three(), all("a", "b"), false)).toEqual(["a"]);
	});

	it("is the front tray alone on the phone, its screen open or not", () => {
		expect(runningTrays(three(), all("a", "b", "c"), true)).toEqual(["c"]);
		expect(runningTrays(three({ minimized: true }), all("a", "b", "c"), true)).toEqual(["c"]);
		expect(runningTrays(three(), all("a", "b"), true)).toEqual(["b"]);
		expect(runningTrays(trayStackState(), all(), true)).toEqual([]);
	});
});

describe("trayTouchFocusAfter", () => {
	const s = (more: Partial<TrayStackState>) =>
		trayStackState({ order: ["a", "b", "c"], front: "c", ...more });

	it("moves focus into a tray that comes forward or whose screen opens", () => {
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

	it("hands focus to the front tab when the screen closes, only when it was in the stack", () => {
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
