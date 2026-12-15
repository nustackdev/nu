// useScrollAnchor in a real browser, over a plain list (no windowing), each
// row marked with `itemKeyProps`: rows put in above, a row above growing,
// a row below growing, the row cut by the top edge growing, all with what is
// read held within a px; `bottom` mode held at the end as rows are appended,
// as the viewport shrinks and as the content shrinks at the end, and let go
// only by a person's hand. The rows opt out of the browser's own anchoring,
// so a pass here is the hook's doing.

import { act, useState } from "react";
import { createRoot, type Root } from "react-dom/client";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { type ScrollAnchor, useScrollAnchor } from "./anchor";
import { itemKeyProps } from "./item";

(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;

const VIEWPORT = 300;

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

type Row = { key: string; height: number };

const rows = (from: number, to: number, height = 50): Row[] =>
	Array.from({ length: to - from }, (_, i) => ({ key: `k${from + i}`, height }));

type Draw = { rows: Row[]; bottom?: boolean; viewport?: number };

let anchor: ScrollAnchor;
let box: HTMLDivElement;

function List({ rows, bottom, viewport = VIEWPORT }: Draw) {
	const [el, setEl] = useState<HTMLDivElement | null>(null);
	anchor = useScrollAnchor(el, { bottom });
	return (
		<div ref={setEl} data-testid="box" style={{ height: viewport, overflowY: "auto" }}>
			{/* no candidates for the browser's own anchoring: what holds is the hook */}
			<div style={{ overflowAnchor: "none" }}>
				{rows.map((row) => (
					<div key={row.key} {...itemKeyProps(row.key)} style={{ height: row.height }}>
						{row.key}
					</div>
				))}
			</div>
		</div>
	);
}

async function draw(props: Draw) {
	await act(async () => root.render(<List {...props} />));
	box = host.querySelector<HTMLDivElement>("[data-testid=box]") as HTMLDivElement;
	await frames();
}

/** Where `key`'s row sits below the viewport's top. */
function offsetOf(key: string): number {
	const el = box.querySelector<HTMLElement>(`[data-key="${key}"]`) as HTMLElement;
	return el.getBoundingClientRect().top - box.getBoundingClientRect().top;
}

/** The first row starting in view and its offset, read off the layout. */
function firstShown(): { key: string; offset: number } {
	const top = box.getBoundingClientRect().top;
	for (const el of box.querySelectorAll<HTMLElement>("[data-key]")) {
		const y = el.getBoundingClientRect().top - top;
		if (y >= -0.5) return { key: el.dataset.key ?? "", offset: y };
	}
	throw new Error("nothing shown");
}

/** Within a px: the browser lands a scroll on its device pixels. */
const near = (a: number, b: number) => Math.abs(a - b) < 1;

/** The view moves to `top` (no hand on the box), then the frames pass. */
async function scrollTo(top: number) {
	box.scrollTop = top;
	await frames();
}

/** A person turns the wheel over the box, then the view moves to `top`. */
async function wheelTo(top: number) {
	box.dispatchEvent(new WheelEvent("wheel", { bubbles: true }));
	box.scrollTop = top;
	await frames();
}

const gap = () => box.scrollHeight - box.scrollTop - box.clientHeight;

describe("held in place", () => {
	it("keeps the anchor within a px as rows are put in above, batch after batch", async () => {
		let list = rows(100, 200);
		await draw({ rows: list });
		await scrollTo(1234);
		const before = firstShown();
		for (let b = 0; b < 5; b++) {
			list = [...rows(80 - b * 20, 100 - b * 20, 30 + b * 7), ...list];
			await draw({ rows: list });
			const now = firstShown();
			expect(now.key).toBe(before.key);
			expect(near(now.offset, before.offset)).toBe(true);
		}
	});

	it("keeps the anchor as a row above grows from 10px to 300px and back", async () => {
		const list = rows(0, 60);
		list[3] = { key: "k3", height: 10 };
		await draw({ rows: list });
		await scrollTo(800);
		const before = firstShown();
		for (const h of [300, 10, 120, 10]) {
			list[3] = { key: "k3", height: h };
			await draw({ rows: [...list] });
			expect(firstShown().key).toBe(before.key);
			expect(near(firstShown().offset, before.offset)).toBe(true);
		}
	});

	it("moves nothing when a row below the view grows", async () => {
		const list = rows(0, 60);
		await draw({ rows: list });
		await scrollTo(800);
		const top = box.scrollTop;
		const before = firstShown();
		list[40] = { key: "k40", height: 400 };
		await draw({ rows: [...list] });
		expect(box.scrollTop).toBe(top);
		expect(firstShown()).toEqual(before);
	});

	it("moves nothing visible when the row cut by the top edge grows", async () => {
		const list = rows(0, 60);
		await draw({ rows: list });
		await scrollTo(820); // k16 cut by 20px, k17 at 30
		expect(near(offsetOf("k17"), 30)).toBe(true);
		list[16] = { key: "k16", height: 250 };
		await draw({ rows: [...list] });
		expect(near(offsetOf("k17"), 30)).toBe(true);
		list[16] = { key: "k16", height: 20 };
		await draw({ rows: [...list] });
		expect(near(offsetOf("k17"), 30)).toBe(true);
	});

	it("keeps the anchor when rows go in above and out below in one commit", async () => {
		let list = rows(100, 200);
		await draw({ rows: list });
		await scrollTo(2000);
		const before = firstShown();
		list = [...rows(90, 100), ...list.slice(0, -10)];
		await draw({ rows: list });
		expect(firstShown().key).toBe(before.key);
		expect(near(firstShown().offset, before.offset)).toBe(true);
	});

	it("leaves the browser's own anchoring off", async () => {
		await draw({ rows: rows(0, 10) });
		expect(getComputedStyle(box).overflowAnchor).toBe("none");
	});
});

describe("bottom", () => {
	it("stays at the end as rows are appended", async () => {
		let list = rows(0, 30);
		await draw({ rows: list, bottom: true });
		act(() => anchor.pin());
		await frames();
		expect(anchor.pinned).toBe(true);
		for (let b = 0; b < 5; b++) {
			list = [...list, ...rows(30 + b * 3, 33 + b * 3, 40 + b * 30)];
			await draw({ rows: list, bottom: true });
			expect(gap()).toBeLessThanOrEqual(1);
			expect(anchor.pinned).toBe(true);
		}
	});

	it("stays at the end as the last row grows", async () => {
		const list = rows(0, 30);
		await draw({ rows: list, bottom: true });
		act(() => anchor.pin());
		for (const h of [120, 400, 900]) {
			list[29] = { key: "k29", height: h };
			await draw({ rows: [...list], bottom: true });
			expect(gap()).toBeLessThanOrEqual(1);
		}
	});

	it("stays at the end as the viewport shrinks and grows", async () => {
		const list = rows(0, 30);
		await draw({ rows: list, bottom: true });
		act(() => anchor.pin());
		for (const viewport of [200, 120, 260, 300]) {
			await draw({ rows: list, bottom: true, viewport });
			expect(gap()).toBeLessThanOrEqual(1);
			expect(anchor.pinned).toBe(true);
		}
	});

	it("stays pinned as the content shrinks at the end", async () => {
		let list = rows(0, 30);
		await draw({ rows: list, bottom: true });
		act(() => anchor.pin());
		await frames();
		list = list.slice(0, -4);
		await draw({ rows: list, bottom: true });
		expect(anchor.pinned).toBe(true);
		list = [...list, ...rows(40, 42)];
		await draw({ rows: list, bottom: true });
		expect(gap()).toBeLessThanOrEqual(1);
	});

	it("is pinned from the start when the list fits", async () => {
		let list = rows(0, 2);
		await draw({ rows: list, bottom: true });
		expect(anchor.pinned).toBe(true);
		list = [...list, ...rows(2, 30)];
		await draw({ rows: list, bottom: true });
		expect(gap()).toBeLessThanOrEqual(1);
	});

	it("lets go on a person's scroll up, holds the anchor, and pins again at the end", async () => {
		let list = rows(0, 30);
		await draw({ rows: list, bottom: true });
		act(() => anchor.pin());
		await frames();
		await wheelTo(400);
		expect(anchor.pinned).toBe(false);
		const before = firstShown();
		list = [...rows(-5, 0), ...list, ...rows(30, 35)];
		await draw({ rows: list, bottom: true });
		expect(firstShown().key).toBe(before.key);
		expect(near(firstShown().offset, before.offset)).toBe(true);

		await wheelTo(box.scrollHeight);
		expect(anchor.pinned).toBe(true);
		list = [...list, ...rows(35, 40)];
		await draw({ rows: list, bottom: true });
		expect(gap()).toBeLessThanOrEqual(1);
	});

	it("does not let go on a scroll up with no hand on the box", async () => {
		const list = rows(0, 30);
		await draw({ rows: list, bottom: true });
		act(() => anchor.pin());
		await frames();
		await scrollTo(400);
		expect(anchor.pinned).toBe(true);
		expect(gap()).toBeLessThanOrEqual(1);
	});
});
