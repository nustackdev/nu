// The float stack's decisions.

import { describe, expect, it } from "vitest";
import {
	clampFloatSize,
	closeFloat,
	defaultFloatSize,
	FLOAT_MARGIN,
	FLOAT_MIN_SIZE,
	floatKeyDelta,
	floatRoom,
	floatSizeIn,
	floatStackState,
	focusFloat,
	moveFloats,
	openFloat,
	resizeFloatAxis,
	resizeFloatFrom,
	resizeFloats,
	setFloatsMinimized,
	shownFloats,
	shownFront,
	snapFloatCorner,
	toggleFloatsMinimized,
	trimFloats,
} from "./float-stack-model";

const WIDE = { width: 1440, height: 900 };
const three = () => floatStackState({ order: ["a", "b", "c"], front: "b" });

describe("floatStackState", () => {
	it("starts empty, open, bottom right, default size", () => {
		expect(floatStackState()).toEqual({
			order: [],
			front: null,
			minimized: false,
			corner: "bottom-right",
			size: null,
		});
		expect(floatStackState({ corner: "top-left" }).corner).toBe("top-left");
	});

	it("reads a saved state from before front: the last of order is in front", () => {
		expect(floatStackState({ order: ["a", "b"] }).front).toBe("b");
	});

	it("drops a front that is not open to the last of order", () => {
		expect(floatStackState({ order: ["a", "b"], front: "z" }).front).toBe("b");
		expect(floatStackState({ order: [], front: "z" }).front).toBeNull();
		expect(floatStackState({ order: ["a", "b"], front: "a" }).front).toBe("a");
	});
});

describe("openFloat", () => {
	it("appends a new float and puts it in front", () => {
		let s = floatStackState();
		s = openFloat(s, "a").state;
		s = openFloat(s, "b").state;
		expect(s.order).toEqual(["a", "b"]);
		expect(s.front).toBe("b");
	});

	it("only fronts a float already open, its tab stays put", () => {
		const { state, evicted } = openFloat(three(), "a");
		expect(state.order).toEqual(["a", "b", "c"]);
		expect(state.front).toBe("a");
		expect(evicted).toEqual([]);
	});

	it("evicts the leftmost that is neither the new one nor the old front", () => {
		const { state, evicted } = openFloat(
			floatStackState({ order: ["a", "b", "c"], front: "a" }),
			"d",
			3,
		);
		expect(state.order).toEqual(["a", "c", "d"]);
		expect(state.front).toBe("d");
		expect(evicted).toEqual(["b"]);
	});

	it("evicts as many as a lowered cap asks, reported in tab order", () => {
		const s = floatStackState({ order: ["a", "b", "c", "d"], front: "c" });
		const { state, evicted } = openFloat(s, "e", 2);
		expect(state.order).toEqual(["c", "e"]);
		expect(evicted).toEqual(["a", "b", "d"]);
	});

	it("with a cap of one evicts everything else, the old front too", () => {
		const { state, evicted } = openFloat(three(), "z", 1);
		expect(state.order).toEqual(["z"]);
		expect(state.front).toBe("z");
		expect(evicted).toEqual(["a", "b", "c"]);
	});

	it("unfolds a shaded stack", () => {
		const s = floatStackState({ order: ["a"], minimized: true });
		expect(openFloat(s, "a").state.minimized).toBe(false);
		expect(openFloat(s, "b").state.minimized).toBe(false);
	});

	it("is the same state for the float already in front", () => {
		const s = three();
		expect(openFloat(s, "b").state).toBe(s);
	});
});

describe("trimFloats", () => {
	it("keeps the front, the same state when it fits", () => {
		const s = floatStackState({ order: ["a", "b", "c"], front: "a" });
		expect(trimFloats(s, 3).state).toBe(s);
		expect(trimFloats(s, 1)).toEqual({ state: { ...s, order: ["a"] }, evicted: ["b", "c"] });
	});
});

describe("focusFloat", () => {
	it("sets the front and unfolds, never reordering", () => {
		const s = { ...three(), minimized: true };
		const next = focusFloat(s, "a");
		expect(next.order).toBe(s.order);
		expect(next.front).toBe("a");
		expect(next.minimized).toBe(false);
	});

	it("never opens, and is the same state when nothing moves", () => {
		const s = three();
		expect(focusFloat(s, "z")).toBe(s);
		expect(focusFloat(s, "b")).toBe(s);
	});
});

describe("closeFloat", () => {
	it("closing the front brings its right neighbour forward, else the left", () => {
		expect(closeFloat(three(), "b")).toMatchObject({ order: ["a", "c"], front: "c" });
		const last = floatStackState({ order: ["a", "b", "c"], front: "c" });
		expect(closeFloat(last, "c")).toMatchObject({ order: ["a", "b"], front: "b" });
	});

	it("closing a background float keeps the front", () => {
		expect(closeFloat(three(), "a")).toMatchObject({ order: ["b", "c"], front: "b" });
	});

	it("keeps a shaded stack shaded, opens an emptied one", () => {
		const s = floatStackState({ order: ["a", "b"], minimized: true });
		expect(closeFloat(s, "a").minimized).toBe(true);
		expect(closeFloat(closeFloat(s, "a"), "b")).toMatchObject({
			order: [],
			front: null,
			minimized: false,
		});
	});

	it("is the same state for an id that is not open", () => {
		const s = three();
		expect(closeFloat(s, "z")).toBe(s);
	});
});

describe("minimize", () => {
	it("toggles the shade", () => {
		const s = floatStackState({ order: ["a"] });
		const shaded = toggleFloatsMinimized(s);
		expect(shaded.minimized).toBe(true);
		expect(toggleFloatsMinimized(shaded).minimized).toBe(false);
	});

	it("never shades an empty stack, and is the same state when unchanged", () => {
		const empty = floatStackState();
		expect(toggleFloatsMinimized(empty)).toBe(empty);
		const s = floatStackState({ order: ["a"] });
		expect(setFloatsMinimized(s, false)).toBe(s);
	});
});

describe("moveFloats and resizeFloats", () => {
	it("store the corner and the size, the same state when unchanged", () => {
		const s = floatStackState({ size: { width: 400, height: 500 } });
		expect(moveFloats(s, "top-left").corner).toBe("top-left");
		expect(moveFloats(s, "bottom-right")).toBe(s);
		expect(resizeFloats(s, { width: 400, height: 500 })).toBe(s);
		expect(resizeFloats(s, { width: 380, height: 500 }).size).toEqual({ width: 380, height: 500 });
		expect(resizeFloats(s, null).size).toBeNull();
		const unsized = floatStackState();
		expect(resizeFloats(unsized, null)).toBe(unsized);
	});
});

describe("shownFloats and shownFront", () => {
	it("shows the open floats the app draws, in tab order, with no cap of its own", () => {
		const s = floatStackState({ order: ["a", "b", "c", "d"] });
		expect(shownFloats(s, new Set(["a", "b", "c", "d", "x"]))).toEqual(["a", "b", "c", "d"]);
		expect(shownFloats(s, new Set(["a", "c"]))).toEqual(["a", "c"]);
	});

	it("is the front when drawn, else the nearest drawn neighbour, right first", () => {
		const s = floatStackState({ order: ["a", "b", "c", "d"], front: "b" });
		expect(shownFront(s, new Set(["a", "b", "c"]))).toBe("b");
		expect(shownFront(s, new Set(["a", "c"]))).toBe("c");
		expect(shownFront(s, new Set(["a", "d"]))).toBe("a");
		expect(shownFront(s, new Set(["d"]))).toBe("d");
		expect(shownFront(s, new Set())).toBeNull();
	});
});

describe("snapFloatCorner", () => {
	it("picks the quarter the point lands in", () => {
		expect(snapFloatCorner({ x: 100, y: 100 }, WIDE)).toBe("top-left");
		expect(snapFloatCorner({ x: 1300, y: 100 }, WIDE)).toBe("top-right");
		expect(snapFloatCorner({ x: 100, y: 800 }, WIDE)).toBe("bottom-left");
		expect(snapFloatCorner({ x: 1300, y: 800 }, WIDE)).toBe("bottom-right");
	});

	it("sends the middle lines right and down, and points outside to the nearest", () => {
		expect(snapFloatCorner({ x: 720, y: 450 }, WIDE)).toBe("bottom-right");
		expect(snapFloatCorner({ x: -50, y: -50 }, WIDE)).toBe("top-left");
		expect(snapFloatCorner({ x: 5000, y: 5000 }, WIDE)).toBe("bottom-right");
	});
});

describe("clampFloatSize", () => {
	const roomW = WIDE.width - 2 * FLOAT_MARGIN;
	const roomH = WIDE.height - 2 * FLOAT_MARGIN;

	it("leaves a margin on every side and nothing else", () => {
		expect(floatRoom(WIDE)).toEqual({ width: roomW, height: roomH });
	});

	it("keeps a size that fits", () => {
		expect(clampFloatSize({ width: 500, height: 400 }, WIDE)).toEqual({ width: 500, height: 400 });
	});

	it("holds to the minimum and to the room left", () => {
		expect(clampFloatSize({ width: 10, height: 10 }, WIDE)).toEqual(FLOAT_MIN_SIZE);
		expect(clampFloatSize({ width: 9000, height: 9000 }, WIDE)).toEqual({
			width: roomW,
			height: roomH,
		});
	});

	it("gives a container smaller than the minimum all its room, never less than none", () => {
		expect(clampFloatSize({ width: 420, height: 560 }, { width: 200, height: 150 })).toEqual({
			width: 200 - 2 * FLOAT_MARGIN,
			height: 150 - 2 * FLOAT_MARGIN,
		});
		expect(clampFloatSize({ width: 420, height: 560 }, { width: 0, height: 0 })).toEqual({
			width: 0,
			height: 0,
		});
	});

	it("rounds, and reads junk as the minimum", () => {
		expect(clampFloatSize({ width: 400.6, height: Number.NaN }, WIDE)).toEqual({
			width: 401,
			height: FLOAT_MIN_SIZE.height,
		});
	});
});

describe("defaultFloatSize", () => {
	it("is 420 wide and 70% of the height, at most 560", () => {
		expect(defaultFloatSize(WIDE)).toEqual({ width: 420, height: 560 });
		expect(defaultFloatSize({ width: 1440, height: 600 })).toEqual({ width: 420, height: 420 });
	});

	it("is clamped like any size", () => {
		expect(defaultFloatSize({ width: 300, height: 260 })).toEqual({
			width: 300 - 2 * FLOAT_MARGIN,
			height: FLOAT_MIN_SIZE.height,
		});
		expect(defaultFloatSize({ width: 300, height: 220 }).height).toBe(220 - 2 * FLOAT_MARGIN);
	});

	it("stands in for a size no one stored", () => {
		expect(floatSizeIn(null, WIDE)).toEqual(defaultFloatSize(WIDE));
		expect(floatSizeIn({ width: 9000, height: 300 }, WIDE).width).toBe(
			WIDE.width - 2 * FLOAT_MARGIN,
		);
	});
});

describe("resizeFloatFrom", () => {
	const start = { width: 420, height: 560 };

	it("grows toward the middle from every corner", () => {
		for (const c of ["bottom-right", "bottom-left", "top-right", "top-left"] as const) {
			const dx = c.endsWith("right") ? -30 : 30;
			const dy = c.startsWith("bottom") ? -20 : 20;
			expect(resizeFloatFrom(start, c, dx, dy, WIDE)).toEqual({ width: 450, height: 580 });
		}
	});

	it("shrinks the other way, held to the minimum", () => {
		expect(resizeFloatFrom(start, "bottom-right", 1000, 1000, WIDE)).toEqual(FLOAT_MIN_SIZE);
	});
});

describe("resizeFloatAxis", () => {
	const start = { width: 420, height: 560 };

	it("moves one inner edge, the other side untouched, for every corner", () => {
		for (const c of ["bottom-right", "bottom-left", "top-right", "top-left"] as const) {
			const right = c.endsWith("right");
			const bottom = c.startsWith("bottom");
			expect(resizeFloatAxis(start, c, "x", right ? -40 : 40, WIDE)).toEqual({
				width: 460,
				height: 560,
			});
			expect(resizeFloatAxis(start, c, "y", bottom ? 40 : -40, WIDE)).toEqual({
				width: 420,
				height: 520,
			});
		}
	});
});

describe("floatKeyDelta", () => {
	it("moves the grip a step along the arrow, nothing for other keys", () => {
		expect(floatKeyDelta("ArrowLeft")).toEqual({ x: -16, y: 0 });
		expect(floatKeyDelta("ArrowDown", 8)).toEqual({ x: 0, y: 8 });
		expect(floatKeyDelta("Escape")).toBeNull();
	});
});
