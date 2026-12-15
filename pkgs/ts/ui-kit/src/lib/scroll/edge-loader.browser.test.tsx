// useEdgeLoader in a real browser, where scrolling and heights are real: a
// list that prepends a batch on `start`, its view held in place by a plain
// scroll offset fix, asks once per batch while the view climbs to the top,
// never twice for one batch, and stops once the start is exhausted. A batch
// that lands too small to leave the near zone is asked for again at once.

import { act, useLayoutEffect, useRef, useState } from "react";
import { createRoot, type Root } from "react-dom/client";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { type Edge, useEdgeLoader } from "./edge-loader";
import { itemKeyProps } from "./item";

(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;

const VIEWPORT = 300;
const ROW = 50;

let host: HTMLDivElement;
let root: Root;

beforeEach(() => {
	host = document.createElement("div");
	document.body.append(host);
	root = createRoot(host);
});

afterEach(async () => {
	await act(async () => root.unmount());
	host.remove();
});

const frames = (n = 3) =>
	act(async () => {
		for (let i = 0; i < n; i++) await new Promise<void>((r) => requestAnimationFrame(() => r()));
	});

type Feed = {
	/** Keys held at first, oldest first. */
	initial: number;
	/** Keys per batch. */
	batch: number;
	/** Batches there are before the start runs out. */
	batches: number;
	/** Where the view starts, in px from the top, before the loader first reads. */
	top: number;
};

function mountFeed({ initial, batch, batches, top }: Feed) {
	const asked: Edge[] = [];
	let scroller: HTMLDivElement | null = null;

	function Feed() {
		const [el, setEl] = useState<HTMLDivElement | null>(null);
		const [first, setFirst] = useState(0);
		const [served, setServed] = useState(0);
		const keys = Array.from({ length: initial + served * batch }, (_, i) => first + i);
		// Rows added above since the last commit: the view moves down by them.
		const added = useRef(0);

		// The view's first place, set before the loader's first read.
		useLayoutEffect(() => {
			if (el) el.scrollTop = top;
		}, [el]);

		useLayoutEffect(() => {
			if (el && added.current) el.scrollTop += added.current * ROW;
			added.current = 0;
		});

		const loader = useEdgeLoader(el, {
			startKey: keys[0] ?? null,
			endKey: keys[keys.length - 1] ?? null,
			exhausted: { start: served >= batches, end: true },
			onNearEdge: (edge) => {
				asked.push(edge);
				if (edge !== "start") return;
				// The batch lands a little later, as a reply from a server would.
				setTimeout(() => {
					added.current += batch;
					setFirst((f) => f - batch);
					setServed((s) => s + 1);
				}, 5);
			},
		});

		return (
			<div
				ref={(node) => {
					scroller = node;
					setEl(node);
				}}
				data-pending={loader.pending.start ? "start" : ""}
				style={{ height: VIEWPORT, overflowY: "auto", overflowAnchor: "none" }}
			>
				<div>
					{keys.map((key) => (
						<div key={key} {...itemKeyProps(key)} style={{ height: ROW }}>
							{key}
						</div>
					))}
				</div>
			</div>
		);
	}

	return {
		asked,
		render: async () => {
			await act(async () => root.render(<Feed />));
			await frames();
		},
		get el() {
			if (!scroller) throw new Error("not mounted");
			return scroller;
		},
		/** Let a batch in flight land and the loader read once more. */
		settle: async () => {
			await act(async () => new Promise((r) => setTimeout(r, 20)));
			await frames();
		},
		keyAtTop(): string | undefined {
			const box = this.el.getBoundingClientRect();
			for (const item of this.el.querySelectorAll<HTMLElement>("[data-key]")) {
				if (item.getBoundingClientRect().bottom > box.top) return item.dataset.key;
			}
			return undefined;
		},
	};
}

describe("useEdgeLoader in a real scroll box", () => {
	it("asks once per batch while scrolling to the top, and stops when exhausted", async () => {
		// Start at the bottom: far from the start.
		const feed = mountFeed({ initial: 40, batch: 20, batches: 3, top: 40 * ROW });
		await feed.render();
		expect(feed.asked).toEqual([]);

		// Climb to the top a row at a time, letting each batch land.
		for (let step = 0; step < 400 && feed.el.scrollTop > 0; step++) {
			feed.el.scrollTop -= ROW;
			await frames(1);
			await feed.settle();
		}
		expect(feed.asked).toEqual(["start", "start", "start"]);
		expect(feed.el.querySelectorAll("[data-key]")).toHaveLength(40 + 3 * 20);
		expect(feed.el.firstElementChild?.firstElementChild?.getAttribute("data-key")).toBe("-60");

		// At the top, exhausted: more scrolling asks nothing.
		for (let i = 0; i < 5; i++) {
			feed.el.scrollTop = 0;
			feed.el.dispatchEvent(new Event("scroll"));
			await frames();
		}
		expect(feed.asked).toEqual(["start", "start", "start"]);
		expect(feed.el.dataset.pending).toBe("");
	});

	it("keeps the view on the same row when a batch lands above", async () => {
		const feed = mountFeed({ initial: 40, batch: 20, batches: 1, top: 2 * ROW });
		await feed.render();
		const before = feed.keyAtTop();
		expect(feed.asked).toEqual(["start"]);
		await feed.settle();
		// The batch landed a batch away from the start: no second ask.
		expect(feed.keyAtTop()).toBe(before);
		expect(Math.abs(feed.el.scrollTop - 22 * ROW)).toBeLessThanOrEqual(1);
		expect(feed.asked).toEqual(["start"]);
	});

	it("asks again at once while a landed batch still leaves the view near the start", async () => {
		// Batches of 2 rows (100px) never leave the 300px near zone from the top.
		const feed = mountFeed({ initial: 40, batch: 2, batches: 4, top: 0 });
		await feed.render();
		for (let i = 0; i < 6; i++) await feed.settle();
		expect(feed.asked).toEqual(["start", "start", "start", "start"]);
		expect(feed.el.querySelectorAll("[data-key]")).toHaveLength(40 + 4 * 2);
	});
});
