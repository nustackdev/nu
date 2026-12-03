// The touch gestures' decisions: when a press has moved off, which way a drag
// runs, how far a surface follows it, and when a released swipe dismisses.

import { describe, expect, it } from "vitest";
import { dragAxis, pressMoved, swipeDismisses, swipeOffset } from "./gestures";
import { LONG_PRESS_SLOP } from "./touch";

describe("pressMoved", () => {
	it("holds within the slop and moves off past it", () => {
		expect(pressMoved({ x: 0, y: 0 }, { x: 6, y: 6 })).toBe(false);
		expect(pressMoved({ x: 0, y: 0 }, { x: LONG_PRESS_SLOP + 1, y: 0 })).toBe(true);
	});
});

describe("dragAxis", () => {
	it("waits for the slop, then takes the larger move", () => {
		expect(dragAxis(4, 3)).toBeNull();
		expect(dragAxis(-30, 8)).toBe("x");
		expect(dragAxis(5, -30)).toBe("y");
	});
});

describe("swipeOffset", () => {
	it("follows the drag toward the edge only, along its axis", () => {
		expect(swipeOffset("left", -40, 12)).toBe(-40);
		expect(swipeOffset("left", 40, 0)).toBe(0);
		expect(swipeOffset("right", 40, 0)).toBe(40);
		expect(swipeOffset("bottom", 30, 80)).toBe(80);
		expect(swipeOffset("top", 0, 80)).toBe(0);
	});
});

describe("swipeDismisses", () => {
	it("dismisses past a third of the size, or on a flick", () => {
		expect(swipeDismisses("left", -150, 0, 0, 375)).toBe(true);
		expect(swipeDismisses("left", -60, 0, 0, 375)).toBe(false);
		expect(swipeDismisses("left", -60, 0, -0.9, 375)).toBe(true);
		expect(swipeDismisses("bottom", 0, 300, 0, 800)).toBe(true);
		expect(swipeDismisses("right", 60, 0, 0.9, 375)).toBe(true);
	});

	it("never dismisses away from the edge", () => {
		expect(swipeDismisses("left", 120, 0, 1, 375)).toBe(false);
		expect(swipeDismisses("left", 0, 0, -2, 375)).toBe(false);
		expect(swipeDismisses("top", 0, 200, 0, 375)).toBe(false);
	});

	it("measures the distance on the caller's own, when given", () => {
		expect(swipeDismisses("top", 0, -80, 0, 700)).toBe(false);
		expect(swipeDismisses("top", 0, -80, 0, 700, 64)).toBe(true);
		expect(swipeDismisses("top", 0, -40, 0, 700, 64)).toBe(false);
	});

	it("reads only its own axis", () => {
		expect(swipeDismisses("left", 0, -300, 0, 375)).toBe(false);
	});
});
