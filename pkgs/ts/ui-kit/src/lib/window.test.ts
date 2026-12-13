import { describe, expect, it } from "vitest";
import { windowRange } from "./window";

describe("windowRange", () => {
	it("draws the items in view plus the overscan, and spaces for the rest", () => {
		expect(windowRange(1000, 400, 200, 40, 2)).toEqual({
			start: 8,
			end: 17,
			before: 320,
			after: 983 * 40,
		});
	});

	it("clamps at both ends", () => {
		expect(windowRange(5, 0, 1000, 40, 3)).toEqual({ start: 0, end: 5, before: 0, after: 0 });
		expect(windowRange(10, 10_000, 200, 40, 2)).toEqual({
			start: 10,
			end: 10,
			before: 400,
			after: 0,
		});
	});

	it("draws nothing for an empty list or an unknown size", () => {
		expect(windowRange(0, 0, 500, 40, 2)).toEqual({ start: 0, end: 0, before: 0, after: 0 });
		expect(windowRange(10, 0, 500, 0, 2)).toEqual({ start: 0, end: 0, before: 0, after: 0 });
	});

	it("costs the same far down a long list", () => {
		const far = windowRange(1_000_000, 39_000_000, 400, 40, 4);
		expect(far.end - far.start).toBe(18);
		expect(far.before + (far.end - far.start) * 40 + far.after).toBe(40_000_000);
	});
});
