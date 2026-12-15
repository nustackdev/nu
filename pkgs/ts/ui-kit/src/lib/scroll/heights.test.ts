// Heights by key and the sums over them: what a windowed list mounts and
// where each item sits, from measured heights and an estimate for the rest.

import { describe, expect, it } from "vitest";
import { Heights, indexAt, range, tops } from "./heights";

const keys = (n: number) => Array.from({ length: n }, (_, i) => `k${i}`);

describe("Heights", () => {
	it("gives the estimate until a key is measured", () => {
		const h = new Heights(40);
		expect(h.get("a")).toBe(40);
		expect(h.has("a")).toBe(false);
		expect(h.set("a", 25)).toBe(true);
		expect(h.get("a")).toBe(25);
		expect(h.has("a")).toBe(true);
	});

	it("says whether a set changed the height", () => {
		const h = new Heights(40);
		expect(h.set("a", 40)).toBe(true);
		expect(h.set("a", 40)).toBe(false);
		expect(h.set("a", 41)).toBe(true);
	});

	it("compares keys as strings", () => {
		const h = new Heights(40);
		h.set(7, 12);
		expect(h.get("7")).toBe(12);
		expect(h.has("7")).toBe(true);
	});

	it("follows a changed estimate for keys not measured only", () => {
		const h = new Heights(40);
		h.set("a", 10);
		h.estimate = 90;
		expect(h.get("a")).toBe(10);
		expect(h.get("b")).toBe(90);
	});

	it("keeps a height while the key is held, mounted or not", () => {
		const h = new Heights(40);
		h.set("a", 300);
		expect(h.retain(["x", "a", "y"])).toBe(false);
		expect(h.get("a")).toBe(300);
	});

	it("forgets the keys `retain` leaves out", () => {
		const h = new Heights(40);
		h.set("a", 10);
		h.set("b", 20);
		expect(h.retain(["b"])).toBe(true);
		expect(h.has("a")).toBe(false);
		expect(h.get("a")).toBe(40);
		expect(h.get("b")).toBe(20);
		expect(new Heights(40).retain([])).toBe(false);
	});
});

describe("tops", () => {
	it("sums real heights, the estimate where none is measured", () => {
		const h = new Heights(40);
		h.set("k1", 10);
		h.set("k3", 300);
		expect([...tops(keys(4), h)]).toEqual([0, 40, 50, 90, 390]);
	});

	it("is a single zero for an empty list", () => {
		expect([...tops([], new Heights(40))]).toEqual([0]);
	});

	it("adds up again only from `from`, the rest taken from `prev`", () => {
		const h = new Heights(10);
		const ks = keys(5);
		const prev = tops(ks, h);
		h.set("k3", 100);
		// A poisoned prefix shows what was copied: indices up to `from` come from `prev`.
		const marked = Float64Array.from(prev);
		marked[1] = -1;
		const next = tops(ks, h, marked, 3);
		expect([...next]).toEqual([0, -1, 20, 30, 130, 140]);
		expect([...tops(ks, h, prev, 3)]).toEqual([...tops(ks, h)]);
	});

	it("copes with `from` past either list's end", () => {
		const h = new Heights(10);
		const short = tops(keys(2), h);
		expect([...tops(keys(4), h, short, 9)]).toEqual([0, 10, 20, 30, 40]);
		const long = tops(keys(6), h);
		expect([...tops(keys(3), h, long, 9)]).toEqual([0, 10, 20, 30]);
	});
});

describe("indexAt", () => {
	const sums = Float64Array.from([0, 10, 30, 60]);

	it("finds the item a y falls in", () => {
		expect(indexAt(sums, 0)).toBe(0);
		expect(indexAt(sums, 9.5)).toBe(0);
		expect(indexAt(sums, 10)).toBe(1);
		expect(indexAt(sums, 29)).toBe(1);
		expect(indexAt(sums, 30)).toBe(2);
	});

	it("clamps before and past the list", () => {
		expect(indexAt(sums, -5)).toBe(0);
		expect(indexAt(sums, 60)).toBe(2);
		expect(indexAt(sums, 1e9)).toBe(2);
	});

	it("is 0 for an empty list", () => {
		expect(indexAt(Float64Array.from([0]), 50)).toBe(0);
	});

	it("skips zero-height items to the last one starting at y", () => {
		expect(indexAt(Float64Array.from([0, 0, 0, 10]), 0)).toBe(2);
	});
});

describe("range", () => {
	// 100 items of 10px: 1000px.
	const sums = tops(keys(100), new Heights(10));

	it("takes the items overlapping the viewport plus overscan", () => {
		expect(range(sums, 200, 50, 0)).toEqual({ start: 20, end: 25, before: 200, after: 750 });
		expect(range(sums, 200, 50, 50)).toEqual({ start: 15, end: 30, before: 150, after: 700 });
	});

	it("counts an item cut by either edge", () => {
		expect(range(sums, 205, 50, 0)).toEqual({ start: 20, end: 26, before: 200, after: 740 });
	});

	it("clamps the overscan at both ends", () => {
		expect(range(sums, 0, 50, 500)).toEqual({ start: 0, end: 55, before: 0, after: 450 });
		expect(range(sums, 950, 50, 500)).toEqual({ start: 45, end: 100, before: 450, after: 0 });
	});

	it("keeps one item for a zero viewport", () => {
		expect(range(sums, 300, 0, 0)).toEqual({ start: 30, end: 31, before: 300, after: 690 });
	});

	it("keeps the last item past the end", () => {
		expect(range(sums, 5000, 50, 0)).toEqual({ start: 99, end: 100, before: 990, after: 0 });
	});

	it("keeps the first item before the start", () => {
		expect(range(sums, -500, 50, 0)).toEqual({ start: 0, end: 1, before: 0, after: 990 });
	});

	it("takes the one item of a one-item list", () => {
		const one = tops(["only"], new Heights(30));
		expect(range(one, 0, 300, 300)).toEqual({ start: 0, end: 1, before: 0, after: 0 });
	});

	it("is empty for an empty list", () => {
		expect(range(Float64Array.from([0]), 0, 300, 300)).toEqual({
			start: 0,
			end: 0,
			before: 0,
			after: 0,
		});
	});

	it("follows real heights, not an average", () => {
		const h = new Heights(10);
		h.set("k0", 500);
		const s = tops(keys(10), h);
		expect(range(s, 0, 100, 0)).toEqual({ start: 0, end: 1, before: 0, after: 90 });
		expect(range(s, 500, 30, 0)).toEqual({ start: 1, end: 4, before: 500, after: 60 });
	});
});
