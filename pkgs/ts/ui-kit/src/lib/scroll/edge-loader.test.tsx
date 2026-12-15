// useEdgeLoader against stubbed scroll metrics: jsdom lays nothing out, so
// each test sets the box's scrollTop, scrollHeight and clientHeight by hand
// and fires `scroll` itself. What is checked is the bookkeeping: near and not
// near, one request in flight per edge, which key frees which edge, the
// exhausted flag, the off switches, and that a free edge reads again.

import { act, useState } from "react";
import { createRoot, type Root } from "react-dom/client";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import {
	type Edge,
	type EdgeLoader,
	type EdgeLoaderOptions,
	edgeDistances,
	useEdgeLoader,
} from "./edge-loader";

(globalThis as unknown as { IS_REACT_ACT_ENVIRONMENT: boolean }).IS_REACT_ACT_ENVIRONMENT = true;

type Metrics = { top: number; height: number; viewport: number };

/** A div whose scroll metrics are whatever the test says. */
function box(metrics: Metrics) {
	const el = document.createElement("div");
	const m = { ...metrics };
	Object.defineProperty(el, "scrollTop", {
		get: () => m.top,
		set: (v: number) => {
			m.top = v;
		},
	});
	Object.defineProperty(el, "scrollHeight", { get: () => m.height });
	Object.defineProperty(el, "clientHeight", { get: () => m.viewport });
	return {
		el,
		/** Move the view (and maybe the content) and tell the box it scrolled. */
		scroll: (next: Partial<Metrics>) => {
			Object.assign(m, next);
			el.dispatchEvent(new Event("scroll"));
		},
		set: (next: Partial<Metrics>) => Object.assign(m, next),
	};
}

const frame = () =>
	act(async () => {
		await new Promise<void>((r) => requestAnimationFrame(() => r()));
	});

describe("edgeDistances", () => {
	it("is zero at the start and the rest at the end, at the top", () => {
		expect(edgeDistances(box({ top: 0, height: 1000, viewport: 200 }).el)).toEqual({
			start: 0,
			end: 800,
		});
	});

	it("splits what is out of view in the middle", () => {
		expect(edgeDistances(box({ top: 300, height: 1000, viewport: 200 }).el)).toEqual({
			start: 300,
			end: 500,
		});
	});

	it("is zero at the end, at the bottom", () => {
		expect(edgeDistances(box({ top: 800, height: 1000, viewport: 200 }).el)).toEqual({
			start: 800,
			end: 0,
		});
	});

	it("is zero at both edges when the content is shorter than the box", () => {
		expect(edgeDistances(box({ top: 0, height: 100, viewport: 200 }).el)).toEqual({
			start: 0,
			end: 0,
		});
	});

	it("never goes below zero on an overscrolled view", () => {
		expect(edgeDistances(box({ top: -40, height: 1000, viewport: 200 }).el)).toEqual({
			start: 0,
			end: 840,
		});
		expect(edgeDistances(box({ top: 850, height: 1000, viewport: 200 }).el)).toEqual({
			start: 850,
			end: 0,
		});
	});
});

describe("useEdgeLoader", () => {
	let host: HTMLDivElement;
	let root: Root;
	let calls: Edge[];
	let loader: EdgeLoader;
	let setOptions: (next: Partial<EdgeLoaderOptions>) => void;
	let setScroller: (el: HTMLElement | null) => void;

	beforeEach(() => {
		host = document.createElement("div");
		document.body.append(host);
		root = createRoot(host);
		calls = [];
	});

	afterEach(() => {
		act(() => root.unmount());
		host.remove();
	});

	function Harness(props: { scroller: HTMLElement | null; options: Partial<EdgeLoaderOptions> }) {
		const [scroller, setEl] = useState(props.scroller);
		const [options, set] = useState<Partial<EdgeLoaderOptions>>(props.options);
		setScroller = setEl;
		setOptions = (next) => set((was) => ({ ...was, ...next }));
		loader = useEdgeLoader(scroller, {
			onNearEdge: (edge) => calls.push(edge),
			startKey: "a",
			endKey: "z",
			...options,
		});
		return null;
	}

	/** Mount on `metrics`, let the first read happen. */
	async function mount(metrics: Metrics, options: Partial<EdgeLoaderOptions> = {}, attach = true) {
		const b = box(metrics);
		act(() => root.render(<Harness scroller={attach ? b.el : null} options={options} />));
		await frame();
		return b;
	}

	const update = async (next: Partial<EdgeLoaderOptions>) => {
		act(() => setOptions(next));
		await frame();
	};

	it("fires start within the threshold and not beyond", async () => {
		const b = await mount({ top: 500, height: 2000, viewport: 200 });
		expect(calls).toEqual([]);
		b.scroll({ top: 201 });
		await frame();
		expect(calls).toEqual([]);
		b.scroll({ top: 200 });
		await frame();
		expect(calls).toEqual(["start"]);
	});

	it("fires end within the threshold and not beyond", async () => {
		const b = await mount({ top: 500, height: 2000, viewport: 200 });
		b.scroll({ top: 1599 });
		await frame();
		expect(calls).toEqual([]);
		b.scroll({ top: 1600 });
		await frame();
		expect(calls).toEqual(["end"]);
	});

	it("fires once on mount when the view starts near an edge", async () => {
		await mount({ top: 0, height: 2000, viewport: 200 });
		expect(calls).toEqual(["start"]);
	});

	it("reads once a frame however many scrolls come in it", async () => {
		const b = await mount({ top: 500, height: 2000, viewport: 200 });
		b.scroll({ top: 100 });
		b.scroll({ top: 400 });
		await frame();
		// The frame read the last position only: far from both edges.
		expect(calls).toEqual([]);
	});

	it("keeps one request in flight: repeated scrolls near the edge fire once", async () => {
		const b = await mount({ top: 500, height: 2000, viewport: 200 });
		for (const top of [150, 100, 50, 0, 0, 30]) {
			b.scroll({ top });
			await frame();
		}
		expect(calls).toEqual(["start"]);
		expect(loader.pending).toEqual({ start: true, end: false });
	});

	it("frees start on a startKey change, not on an endKey change", async () => {
		const b = await mount({ top: 0, height: 2000, viewport: 200 });
		expect(calls).toEqual(["start"]);
		await update({ endKey: "y" });
		b.scroll({ top: 0 });
		await frame();
		expect(calls).toEqual(["start"]);
		expect(loader.pending.start).toBe(true);
		await update({ startKey: "0" });
		expect(calls).toEqual(["start", "start"]);
	});

	it("frees end on an endKey change, not on a startKey change", async () => {
		const b = await mount({ top: 1800, height: 2000, viewport: 200 });
		expect(calls).toEqual(["end"]);
		await update({ startKey: "b" });
		b.scroll({ top: 1800 });
		await frame();
		expect(calls).toEqual(["end"]);
		await update({ endKey: "zz" });
		expect(calls).toEqual(["end", "end"]);
	});

	it("compares keys as strings: 1 and '1' are the same key", async () => {
		await mount({ top: 0, height: 2000, viewport: 200 }, { startKey: 1 });
		expect(calls).toEqual(["start"]);
		await update({ startKey: "1" });
		expect(calls).toEqual(["start"]);
		expect(loader.pending.start).toBe(true);
	});

	it("stays quiet after a landing that leaves the view a batch away", async () => {
		const b = await mount({ top: 0, height: 2000, viewport: 200 });
		expect(calls).toEqual(["start"]);
		// A batch of 1000px lands above and the view is held where it was.
		b.set({ top: 1000, height: 3000 });
		await update({ startKey: "older" });
		expect(calls).toEqual(["start"]);
		expect(loader.pending.start).toBe(false);
		// The person scrolls back up: the next batch is asked for.
		b.scroll({ top: 150 });
		await frame();
		expect(calls).toEqual(["start", "start"]);
	});

	it("re-reads after landing and fires again while the content is still short", async () => {
		const b = await mount({ top: 0, height: 100, viewport: 200 }, { exhausted: { end: true } });
		expect(calls).toEqual(["start"]);
		b.set({ height: 150 });
		await update({ startKey: "a1" });
		expect(calls).toEqual(["start", "start"]);
		b.set({ top: 400, height: 1000 });
		await update({ startKey: "a2" });
		expect(calls).toEqual(["start", "start"]);
	});

	it("never fires at an exhausted edge, and un-exhausting frees it", async () => {
		const b = await mount({ top: 0, height: 100, viewport: 200 }, { exhausted: { start: true } });
		expect(calls).toEqual(["end"]);
		b.scroll({ top: 0 });
		await frame();
		expect(calls).toEqual(["end"]);
		await update({ exhausted: { start: false } });
		expect(calls).toEqual(["end", "start"]);
	});

	it("drops the request in flight when its edge becomes exhausted", async () => {
		await mount({ top: 0, height: 2000, viewport: 200 });
		expect(loader.pending.start).toBe(true);
		await update({ exhausted: { start: true } });
		expect(loader.pending.start).toBe(false);
		expect(calls).toEqual(["start"]);
	});

	it("is inert when off, and starts reading when turned on", async () => {
		const b = await mount({ top: 0, height: 100, viewport: 200 }, { enabled: false });
		b.scroll({ top: 0 });
		await frame();
		expect(calls).toEqual([]);
		expect(loader.pending).toEqual({ start: false, end: false });
		await update({ enabled: true });
		expect(calls).toEqual(["start", "end"]);
	});

	it("is inert with a null scroller, and reads once one comes", async () => {
		const b = await mount({ top: 0, height: 100, viewport: 200 }, {}, false);
		expect(calls).toEqual([]);
		act(() => setScroller(b.el));
		await frame();
		expect(calls).toEqual(["start", "end"]);
	});

	it("stops listening when the scroller goes", async () => {
		const b = await mount({ top: 500, height: 2000, viewport: 200 });
		act(() => setScroller(null));
		b.scroll({ top: 0 });
		await frame();
		expect(calls).toEqual([]);
	});

	it("with threshold 0 fires only at the edge itself", async () => {
		const b = await mount({ top: 500, height: 2000, viewport: 200 }, { threshold: 0 });
		b.scroll({ top: 1 });
		await frame();
		expect(calls).toEqual([]);
		b.scroll({ top: 0 });
		await frame();
		expect(calls).toEqual(["start"]);
	});

	it("with threshold 2 fires two viewports out", async () => {
		const b = await mount({ top: 1000, height: 3000, viewport: 200 }, { threshold: 2 });
		b.scroll({ top: 401 });
		await frame();
		expect(calls).toEqual([]);
		b.scroll({ top: 400 });
		await frame();
		expect(calls).toEqual(["start"]);
	});

	it("asks at both edges of an empty list, once each, until a key appears", async () => {
		const b = await mount({ top: 0, height: 0, viewport: 0 }, { startKey: null, endKey: null });
		expect(calls).toEqual(["start", "end"]);
		b.scroll({ top: 0 });
		await frame();
		expect(calls).toEqual(["start", "end"]);
		b.set({ height: 2000, viewport: 200, top: 1000 });
		await update({ startKey: "a", endKey: "z" });
		expect(calls).toEqual(["start", "end"]);
		expect(loader.pending).toEqual({ start: false, end: false });
	});

	it("does not ask from a box with no height", async () => {
		const b = await mount({ top: 0, height: 0, viewport: 0 });
		b.scroll({ top: 0 });
		await frame();
		expect(calls).toEqual([]);
	});

	it("reflects both edges in pending", async () => {
		const b = await mount({ top: 0, height: 2000, viewport: 200 });
		expect(loader.pending).toEqual({ start: true, end: false });
		b.scroll({ top: 1800 });
		await frame();
		expect(loader.pending).toEqual({ start: true, end: true });
		b.set({ top: 900, height: 2500 });
		await update({ endKey: "zz" });
		expect(loader.pending).toEqual({ start: true, end: false });
		await update({ startKey: "0" });
		expect(loader.pending).toEqual({ start: false, end: false });
	});

	it("calls the latest onNearEdge without re-subscribing", async () => {
		const b = await mount({ top: 500, height: 2000, viewport: 200 });
		const later: Edge[] = [];
		const listen = vi.spyOn(b.el, "addEventListener");
		await update({ onNearEdge: (edge) => later.push(edge) });
		b.scroll({ top: 0 });
		await frame();
		expect(calls).toEqual([]);
		expect(later).toEqual(["start"]);
		expect(listen).not.toHaveBeenCalled();
	});

	it("reads after a child of the scroller is added", async () => {
		const b = await mount({ top: 500, height: 2000, viewport: 200 });
		// Content shrank under the view without a scroll event.
		b.set({ top: 0, height: 150 });
		await act(async () => {
			b.el.append(document.createElement("div"));
		});
		await frame();
		expect(calls).toEqual(["start", "end"]);
	});
});
