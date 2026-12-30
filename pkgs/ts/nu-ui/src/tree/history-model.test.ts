// History's decisions: the back trail and marks.

import { describe, expect, it } from "vitest";
import {
	MARKS_KEY,
	markOf,
	marksOf,
	startTrail,
	stepTrail,
	type Trail,
	trailHasBack,
	withMark,
	withoutMarks,
} from "./history-model";

const at = (url: string, state: unknown = null) => ({ url, state });
const push = (t: Trail, url: string, state?: unknown) => stepTrail(t, "push", at(url, state));
const pop = (t: Trail, url: string, state?: unknown) => stepTrail(t, "pop", at(url, state));

describe("the back trail", () => {
	it("has no back on a fresh load, one after a push", () => {
		const t = startTrail(at("/a"));
		expect(trailHasBack(t)).toBe(false);
		expect(trailHasBack(push(t, "/b"))).toBe(true);
	});

	it("steps back and forward along what it saw", () => {
		let t = push(push(startTrail(at("/a")), "/b"), "/c");
		t = pop(t, "/b");
		expect(t.at).toBe(1);
		t = pop(t, "/a");
		expect(trailHasBack(t)).toBe(false);
		t = pop(t, "/b");
		expect(t.at).toBe(1);
	});

	it("tells entries apart by their state, marks among them", () => {
		let t = push(startTrail(at("/a")), "/a", withMark(null, "sidebar", true));
		expect(trailHasBack(t)).toBe(true);
		t = pop(t, "/a");
		expect(trailHasBack(t)).toBe(false);
	});

	it("keeps where it stands on a replace, drops what was ahead on a push", () => {
		let t = push(push(startTrail(at("/a")), "/b"), "/c");
		t = pop(t, "/b");
		t = push(t, "/d");
		expect(t.stops.map((s) => s.url)).toEqual(["/a", "/b", "/d"]);
		t = stepTrail(t, "replace", at("/e"));
		expect(t.stops.map((s) => s.url)).toEqual(["/a", "/b", "/e"]);
		expect(t.at).toBe(2);
	});

	it("starts over on a pop it cannot place", () => {
		const t = pop(push(startTrail(at("/a")), "/b"), "/z");
		expect(trailHasBack(t)).toBe(false);
		expect(t.stops.map((s) => s.url)).toEqual(["/z"]);
	});
});

describe("marks", () => {
	it("sets and reads a mark beside the rest of the state", () => {
		const s = withMark({ layout: [1, 2] }, "sidebar", true);
		expect(s).toEqual({ layout: [1, 2], [MARKS_KEY]: { sidebar: true } });
		expect(markOf(s, "sidebar")).toBe(true);
		expect(markOf(s, "editing")).toBeUndefined();
		const both = withMark(s, "editing", "p1");
		expect(marksOf(both)).toEqual({ sidebar: true, editing: "p1" });
	});

	it("drops a mark, and the whole state when nothing is left", () => {
		const s = withMark(withMark(null, "a", true), "b", 2);
		expect(withMark(s, "a", null)).toEqual({ [MARKS_KEY]: { b: 2 } });
		expect(withMark(withMark(s, "a", null), "b", undefined)).toBeNull();
		expect(withMark({ x: 1, [MARKS_KEY]: { a: true } }, "a", null)).toEqual({ x: 1 });
	});

	it("reads nothing from a state with no room for marks", () => {
		expect(marksOf(null)).toEqual({});
		expect(marksOf([1])).toEqual({});
		expect(marksOf({ [MARKS_KEY]: "junk" })).toEqual({});
		expect(withMark("text", "a", true)).toEqual({ [MARKS_KEY]: { a: true } });
	});

	it("drops every mark and keeps the rest", () => {
		expect(withoutMarks({ x: 1, [MARKS_KEY]: { a: true, b: 2 } })).toEqual({ x: 1 });
		expect(withoutMarks({ [MARKS_KEY]: { a: true } })).toBeNull();
		const plain = { x: 1 };
		expect(withoutMarks(plain)).toBe(plain);
		expect(withoutMarks(undefined)).toBeNull();
	});
});
