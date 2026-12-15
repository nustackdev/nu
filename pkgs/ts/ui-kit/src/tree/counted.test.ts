// Counted keys: what goes upstream is each key's turn on or off, never its users.

import { OPS, type TreeFrame } from "@nustackdev/ui-core";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { COUNTED_WAIT_MS, countedKeys, type KeyMove } from "./counted";
import { emitEach } from "./emit";
import { tree } from "./store";

let sent: KeyMove[][] = [];
let open = true;
const keys = countedKeys((moves) => {
	if (!open) return false;
	sent.push(moves);
	return true;
});
const wait = () => vi.advanceTimersByTime(COUNTED_WAIT_MS + 1);

beforeEach(() => {
	vi.useFakeTimers();
	sent = [];
	open = true;
	keys.reset();
});

afterEach(() => {
	vi.useRealTimers();
});

describe("countedKeys", () => {
	it("tells a key on at its first user and off at its last, once each", () => {
		const one = keys.hold("a");
		const two = keys.hold("a");
		wait();
		expect(sent).toEqual([[{ key: "a", on: true }]]);
		one();
		wait();
		expect(sent).toHaveLength(1);
		two();
		wait();
		expect(sent).toEqual([[{ key: "a", on: true }], [{ key: "a", on: false }]]);
	});

	it("gathers a burst in one send, in the order the keys moved", () => {
		keys.hold("b");
		keys.hold("a");
		keys.hold("c");
		expect(sent).toEqual([]);
		wait();
		expect(sent).toEqual([
			[
				{ key: "b", on: true },
				{ key: "a", on: true },
				{ key: "c", on: true },
			],
		]);
	});

	it("owes nothing for a key held and let go inside one wait", () => {
		keys.hold("a")();
		wait();
		expect(sent).toEqual([]);
	});

	it("releases once however often the release is called", () => {
		const one = keys.hold("a");
		keys.hold("a");
		one();
		one();
		expect(keys.users("a")).toBe(1);
	});

	it("keeps what a refused send owes for the next flush", () => {
		open = false;
		keys.hold("a");
		wait();
		expect(sent).toEqual([]);
		open = true;
		keys.flush();
		expect(sent).toEqual([[{ key: "a", on: true }]]);
	});

	it("tells every held key again on a resend", () => {
		keys.hold("a");
		keys.hold("b")();
		keys.hold("c");
		wait();
		sent = [];
		keys.resend();
		expect(sent).toEqual([
			[
				{ key: "a", on: true },
				{ key: "c", on: true },
			],
		]);
	});
});

describe("emitEach", () => {
	let frames: TreeFrame[] = [];
	beforeEach(() => {
		frames = [];
		tree.setSender((f) => frames.push(f));
		tree.setWatchAll(false);
	});
	afterEach(() => {
		tree.setSender(null);
		tree.unwatchAll();
		tree.setWatchAll(true);
	});

	it("sends every event in one frame, and nothing while unwatched", () => {
		emitEach(["s"], "watch", [{ key: "a" }, { key: "b" }]);
		expect(frames).toEqual([]);
		tree.watch(["s"], "watch");
		emitEach(["s"], "watch", [{ key: "a" }, { key: "b" }]);
		expect(frames).toEqual([
			{
				op: OPS.batch,
				ref: [],
				payload: [
					[["s"], { key: "a", event: "watch" }],
					[["s"], { key: "b", event: "watch" }],
				],
			},
		]);
	});
});
