// The pager's decisions.

import { describe, expect, it } from "vitest";
import { clampPage, pageAt, pageDrawn, pageForKey, pageLabel } from "./pager-model";

describe("pageAt", () => {
	it("rounds the scroll to the nearest page", () => {
		expect(pageAt(0, 375, 5)).toBe(0);
		expect(pageAt(180, 375, 5)).toBe(0);
		expect(pageAt(190, 375, 5)).toBe(1);
		expect(pageAt(750, 375, 5)).toBe(2);
	});

	it("stays within the pages, and on 0 with no size or no pages", () => {
		expect(pageAt(5000, 375, 3)).toBe(2);
		expect(pageAt(-40, 375, 3)).toBe(0);
		expect(pageAt(400, 0, 3)).toBe(0);
		expect(pageAt(400, 375, 0)).toBe(0);
	});
});

describe("clampPage", () => {
	it("holds an index to the pages there are", () => {
		expect(clampPage(7, 3)).toBe(2);
		expect(clampPage(-1, 3)).toBe(0);
		expect(clampPage(1.6, 3)).toBe(1);
		expect(clampPage(Number.NaN, 3)).toBe(0);
		expect(clampPage(2, 0)).toBe(0);
	});
});

describe("pageDrawn", () => {
	it("draws the page in view and one on each side", () => {
		const drawn = [0, 1, 2, 3, 4, 5].filter((i) => pageDrawn(i, [2]));
		expect(drawn).toEqual([1, 2, 3]);
	});

	it("draws around every page in view or on its way", () => {
		const drawn = [0, 1, 2, 3, 4, 5, 6].filter((i) => pageDrawn(i, [0, 5]));
		expect(drawn).toEqual([0, 1, 4, 5, 6]);
	});
});

describe("pageForKey", () => {
	it("steps with the arrows and jumps with Home and End", () => {
		expect(pageForKey("ArrowRight", 1, 4)).toBe(2);
		expect(pageForKey("ArrowLeft", 1, 4)).toBe(0);
		expect(pageForKey("Home", 2, 4)).toBe(0);
		expect(pageForKey("End", 0, 4)).toBe(3);
	});

	it("takes nothing at an edge, nor a key it does not know", () => {
		expect(pageForKey("ArrowRight", 3, 4)).toBeNull();
		expect(pageForKey("ArrowLeft", 0, 4)).toBeNull();
		expect(pageForKey("ArrowDown", 1, 4)).toBeNull();
		expect(pageForKey("ArrowRight", 0, 0)).toBeNull();
	});
});

describe("pageLabel", () => {
	it("says where the page stands", () => {
		expect(pageLabel(1, 5)).toBe("page 2 of 5");
	});
});
