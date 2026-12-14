// The watch table: what the server listens to, per path. Plain frames in,
// `isWatched` out; no React, no socket.

import { describe, expect, it, vi } from "vitest";
import { createTreeStore, OPS, type TreeFrame } from "./tree";

function frame(op: string, ref: string[], payload?: unknown): TreeFrame {
	return { op, ref, payload };
}

describe("watch", () => {
	it("watches nothing until the server asks", () => {
		const store = createTreeStore();
		expect(store.isWatched(["s"], "change")).toBe(false);
	});

	it("watches one event on one path", () => {
		const store = createTreeStore();
		store.dispatch(frame(OPS.watch, ["p", "s"], { event: "change" }));
		expect(store.isWatched(["p", "s"], "change")).toBe(true);
		expect(store.isWatched(["p", "s"], "input")).toBe(false);
		expect(store.isWatched(["p"], "change")).toBe(false);
		expect(store.isWatched(["p", "t"], "change")).toBe(false);
	});

	it("takes * as every event", () => {
		const store = createTreeStore();
		store.dispatch(frame(OPS.watch, ["t"], { event: "*" }));
		expect(store.isWatched(["t"], "select")).toBe(true);
		expect(store.isWatched(["t"], "toggle")).toBe(true);
	});

	it("unwatch stops that event only", () => {
		const store = createTreeStore();
		store.dispatch(frame(OPS.watch, ["s"], { event: "change" }));
		store.dispatch(frame(OPS.watch, ["s"], { event: "input" }));
		store.dispatch(frame(OPS.unwatch, ["s"], { event: "change" }));
		expect(store.isWatched(["s"], "change")).toBe(false);
		expect(store.isWatched(["s"], "input")).toBe(true);
		store.dispatch(frame(OPS.unwatch, ["s"], { event: "input" }));
		expect(store.isWatched(["s"], "input")).toBe(false);
	});

	it("lands before the node is drawn and creates nothing", () => {
		const store = createTreeStore();
		store.dispatch(frame(OPS.watch, ["page", "s"], { event: "change" }));
		expect(store.getIn(["page"])).toBeNull();
		store.write([
			["page", "Page"],
			["s", "Slider"],
		]);
		expect(store.isWatched(["page", "s"], "change")).toBe(true);
	});

	it("survives a remove and a clear of the node", () => {
		const store = createTreeStore();
		store.write([["s", "Slider"]]);
		store.dispatch(frame(OPS.watch, ["s"], { event: "change" }));
		store.dispatch(frame(OPS.remove, ["s"]));
		expect(store.isWatched(["s"], "change")).toBe(true);
		store.dispatch(frame(OPS.remove, []));
		expect(store.isWatched(["s"], "change")).toBe(true);
	});

	it("keeps segments apart that a joined key would merge", () => {
		const store = createTreeStore();
		store.dispatch(frame(OPS.watch, ["a.b"], { event: "change" }));
		expect(store.isWatched(["a", "b"], "change")).toBe(false);
	});

	it("unwatchAll forgets every watch", () => {
		const store = createTreeStore();
		store.dispatch(frame(OPS.watch, ["s"], { event: "*" }));
		store.unwatchAll();
		expect(store.isWatched(["s"], "change")).toBe(false);
	});

	it("setWatchAll counts every event as watched", () => {
		const store = createTreeStore();
		store.setWatchAll(true);
		expect(store.isWatched(["any"], "input")).toBe(true);
		store.setWatchAll(false);
		expect(store.isWatched(["any"], "input")).toBe(false);
	});

	it("reports a watch that names no event, and sends nothing", () => {
		const onError = vi.fn();
		const send = vi.fn();
		const store = createTreeStore({ onError, send });
		store.dispatch(frame(OPS.watch, ["s"], null));
		expect(onError).toHaveBeenCalledOnce();
		expect(send).not.toHaveBeenCalled();
		expect(store.isWatched(["s"], "change")).toBe(false);
	});
});
