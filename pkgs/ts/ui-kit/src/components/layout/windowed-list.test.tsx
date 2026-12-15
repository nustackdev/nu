// WindowedList in jsdom, sizes stubbed: an item's height is its drawn
// child's inline height, a scroll box is VIEWPORT tall. What mounts, the
// spacers, heights kept by key as the keys change, scrollToKey by the sums,
// when `onLayout` runs, and the three kinds of scroller.

import { act, createRef } from "react";
import { createRoot, type Root } from "react-dom/client";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { WindowedList, type WindowedListHandle, type WindowedListProps } from "./windowed-list";

(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;

const VIEWPORT = 300;

let host: HTMLDivElement;
let root: Root;

/** Item boxes, laid out; the scroll boxes a test marks with `data-scroller`, or the list's own. */
const isItem = (el: Element) => el.getAttribute("data-slot") === "windowed-item";
const isBox = (el: Element) =>
	el.hasAttribute("data-scroller") || el.getAttribute("data-slot") === "windowed-list";

beforeEach(() => {
	vi.spyOn(Element.prototype, "getClientRects").mockImplementation(function (this: Element) {
		return (isItem(this) ? [this.getBoundingClientRect()] : []) as unknown as DOMRectList;
	});
	vi.spyOn(Element.prototype, "getBoundingClientRect").mockImplementation(function (this: Element) {
		const child = isItem(this) ? (this.firstElementChild as HTMLElement | null) : null;
		const height = child ? Number.parseFloat(child.style.height) || 0 : 0;
		return new DOMRect(0, 0, 100, height);
	});
	vi.spyOn(HTMLElement.prototype, "clientHeight", "get").mockImplementation(function (
		this: HTMLElement,
	) {
		return isBox(this) ? VIEWPORT : 0;
	});
	vi.spyOn(HTMLElement.prototype, "scrollHeight", "get").mockImplementation(() => 1e9);
	host = document.createElement("div");
	document.body.append(host);
	root = createRoot(host);
});

afterEach(async () => {
	await act(async () => root.unmount());
	host.remove();
	vi.restoreAllMocks();
});

const ks = (from: number, to: number) =>
	Array.from({ length: to - from }, (_, i) => `k${from + i}`);

type Props = Omit<WindowedListProps<string>, "children"> & { height?: (key: string) => number };

function draw({ height = () => 50, ...props }: Props) {
	return act(async () =>
		root.render(
			<WindowedList {...props}>
				{(key) => <div style={{ height: height(key) }}>{key}</div>}
			</WindowedList>,
		),
	);
}

const list = () => host.querySelector<HTMLElement>("[data-slot=windowed-list]") as HTMLElement;
const mounted = () =>
	[...host.querySelectorAll<HTMLElement>("[data-slot=windowed-item]")].map((el) => el.dataset.key);
const spacers = () =>
	[...list().querySelectorAll<HTMLElement>(":scope > [data-slot=windowed-spacer]")].map((el) =>
		Number.parseFloat(el.style.height),
	);

/** A person scrolls `el` to `top`: a wheel turned over it, then the scroll. */
async function scroll(el: HTMLElement | Window, top: number) {
	await act(async () => {
		el.dispatchEvent(new Event("wheel"));
		const box = el instanceof HTMLElement ? el : document.documentElement;
		box.scrollTop = top;
		el.dispatchEvent(new Event("scroll"));
	});
}

describe("WindowedList", () => {
	it("marks each item box with its slot and key, between two hidden spacers", async () => {
		await draw({ keys: ks(0, 3) });
		const kids = [...list().children] as HTMLElement[];
		expect(kids.map((el) => el.dataset.slot)).toEqual([
			"windowed-spacer",
			"windowed-item",
			"windowed-item",
			"windowed-item",
			"windowed-spacer",
		]);
		expect(kids.slice(1, 4).map((el) => el.getAttribute("data-key"))).toEqual(["k0", "k1", "k2"]);
		expect(kids[0].getAttribute("aria-hidden")).toBe("true");
		expect(kids[4].getAttribute("aria-hidden")).toBe("true");
		expect(kids[1].textContent).toBe("k0");
	});

	it("passes each item its index in `keys`", async () => {
		await act(async () =>
			root.render(
				<WindowedList keys={ks(0, 1000)} estimate={50}>
					{(key, i) => <div style={{ height: 50 }}>{`${key}@${i}`}</div>}
				</WindowedList>,
			),
		);
		await scroll(list(), 5000);
		const first = host.querySelector("[data-slot=windowed-item]");
		expect(first?.textContent).toBe(`${first?.getAttribute("data-key")}@94`);
	});

	it("mounts the viewport plus one viewport each side, by default", async () => {
		await draw({ keys: ks(0, 1000), estimate: 50 });
		expect(mounted()).toEqual(ks(0, 12));
		await scroll(list(), 5010);
		// 4710..5610 at 50 each.
		expect(mounted()).toEqual(ks(94, 113));
	});

	it("takes `overscan` in viewports", async () => {
		await draw({ keys: ks(0, 1000), estimate: 50, overscan: 0 });
		await scroll(list(), 5000);
		expect(mounted()).toEqual(ks(100, 106));
		await draw({ keys: ks(0, 1000), estimate: 50, overscan: 2 });
		expect(mounted()).toEqual(ks(88, 118));
	});

	it("mounts a bounded number of 100000 keys", async () => {
		const keys = ks(0, 100_000);
		await draw({ keys, estimate: 50 });
		expect(mounted().length).toBeLessThanOrEqual(3 * (VIEWPORT / 50) + 2);
		await scroll(list(), 50 * 60_000);
		expect(mounted()[0]).toBe("k59994");
		expect(mounted().length).toBeLessThanOrEqual(3 * (VIEWPORT / 50) + 2);
		await scroll(list(), 1e9);
		expect(mounted().at(-1)).toBe("k99999");
	});

	it("sizes the spacers to the sums of what is not mounted", async () => {
		const height = (k: string) => (k === "k95" ? 200 : 50);
		await draw({ keys: ks(0, 1000), estimate: 50, height });
		// Mount k95 once, so it is measured, then leave it above.
		await scroll(list(), 95 * 50);
		expect(mounted()).toContain("k95");
		await scroll(list(), 20_000);
		const first = Number(mounted()[0]?.slice(1));
		const last = Number(mounted().at(-1)?.slice(1));
		expect(first).toBeGreaterThan(95);
		expect(spacers()).toEqual([50 * first + 150, 50 * (999 - last)]);
	});

	it("keeps a measured height after the item unmounts, by key", async () => {
		const handle = createRef<WindowedListHandle>();
		const height = (k: string) => (k === "k1" ? 250 : 50);
		await draw({ keys: ks(0, 1000), estimate: 20, height, handle });
		await scroll(list(), 15_000);
		expect(mounted()).not.toContain("k1");
		expect(mounted()).not.toContain("k2");
		// k2 starts below k0 and k1 as measured, not as estimated.
		await act(async () => handle.current?.scrollToKey("k2"));
		expect(list().scrollTop).toBe(50 + 250);
	});

	it("keeps heights by key as keys are prepended, appended and removed", async () => {
		const handle = createRef<WindowedListHandle>();
		// Every height the estimate but k2's, measured on the first draw.
		const opts = { estimate: 10, height: (k: string) => (k === "k2" ? 200 : 10), handle };
		await draw({ keys: ks(0, 5), ...opts });
		const moved = ["n0", "n1", "k0", "k1", "k3", "k4", ...ks(5, 400), "k2", ...ks(400, 1000)];
		await draw({ keys: moved, ...opts });
		await act(async () => handle.current?.scrollToKey("k400"));
		expect(list().scrollTop).toBe(10 * 401 + 200);
		// Back to the top, so k400 is unmounted again and placed by the sums.
		await scroll(list(), 0);
		await draw({ keys: moved.filter((k) => k !== "n0" && k !== "k0"), ...opts });
		await act(async () => handle.current?.scrollToKey("k400"));
		expect(list().scrollTop).toBe(10 * 399 + 200);
	});

	it("forgets a key's height when it leaves `keys`", async () => {
		const height = (k: string) => (k === "a" ? 200 : 50);
		const opts = { estimate: 50, height, overscan: 0 };
		await draw({ keys: ["a", ...ks(0, 1000)], ...opts });
		await scroll(list(), 20_000);
		expect(mounted()).not.toContain("a");
		const index = () => Number(mounted()[0]?.slice(1)) + 1;
		// Held: "a" counts as measured.
		expect(spacers()[0]).toBe(200 + 50 * (index() - 1));
		await draw({ keys: ks(0, 1000), ...opts });
		// Back after leaving: the estimate, since it never mounted again.
		await draw({ keys: ["a", ...ks(0, 1000)], ...opts });
		expect(spacers()[0]).toBe(50 * index());
	});

	it("says false to scrollToKey for a key it does not hold", async () => {
		const handle = createRef<WindowedListHandle>();
		await draw({ keys: ks(0, 10), handle });
		expect(handle.current?.scrollToKey("nope")).toBe(false);
		expect(list().scrollTop).toBe(0);
	});

	it("scrolls to an unmounted key by the sums and mounts it", async () => {
		const handle = createRef<WindowedListHandle>();
		await draw({ keys: ks(0, 1000), estimate: 40, height: () => 40, handle });
		let done: boolean | undefined;
		await act(async () => {
			done = handle.current?.scrollToKey("k500");
		});
		expect(done).toBe(true);
		expect(list().scrollTop).toBe(500 * 40);
		expect(mounted()).toContain("k500");
	});

	it("aligns scrollToKey at the end and just into view", async () => {
		// The first aim only, by the sums. Every stubbed box sits at top 0, so a
		// settling frame would read a mounted key at the scroll's own top and
		// re-aim from there; the settling is the browser test's.
		vi.spyOn(window, "requestAnimationFrame").mockImplementation(() => 1);
		const handle = createRef<WindowedListHandle>();
		await draw({ keys: ks(0, 1000), estimate: 40, height: () => 40, handle });
		await act(async () => handle.current?.scrollToKey("k500", { align: "end" }));
		expect(list().scrollTop).toBe(501 * 40 - VIEWPORT);
		await act(async () => handle.current?.scrollToKey(9999 as unknown as string));
		await act(async () => handle.current?.scrollToKey("k800", { align: "nearest" }));
		expect(list().scrollTop).toBe(801 * 40 - VIEWPORT);
	});

	it("calls onLayout after a range change and not on a render that changed nothing", async () => {
		const onLayout = vi.fn();
		await draw({ keys: ks(0, 1000), estimate: 50, onLayout, overscan: 0 });
		const mount = onLayout.mock.calls.length;
		expect(mount).toBeGreaterThan(0);
		await draw({ keys: ks(0, 1000), estimate: 50, onLayout, overscan: 0, className: "x" });
		expect(onLayout).toHaveBeenCalledTimes(mount);
		// 10..310 then 20..320 with no overscan: k0 to k6 both times.
		await scroll(list(), 10);
		const moved = onLayout.mock.calls.length;
		expect(moved).toBeGreaterThan(mount);
		await scroll(list(), 20);
		expect(onLayout).toHaveBeenCalledTimes(moved);
		await scroll(list(), 2000);
		expect(onLayout.mock.calls.length).toBeGreaterThan(moved);
	});

	it("keeps the items mounted by key through a prepend, for onLayout to find", async () => {
		const seen: (string | undefined)[][] = [];
		let fix = 0;
		const onLayout = () => {
			seen.push(mounted());
			// What an anchor does: the view down by what came in above.
			if (fix) list().scrollTop += fix;
			fix = 0;
		};
		await draw({ keys: ks(100, 1100), estimate: 50, onLayout });
		await scroll(list(), 5010);
		const before = mounted();
		seen.length = 0;
		fix = 100 * 50;
		await draw({ keys: ks(0, 1100), estimate: 50, onLayout });
		expect(seen[0]).toEqual(before);
		expect(list().scrollTop).toBe(5010 + 5000);
		expect(mounted()).toEqual(before);
	});

	it("mounts what the view shows once read again after a prepend nobody corrects", async () => {
		await draw({ keys: ks(100, 1100), estimate: 50 });
		await scroll(list(), 5010);
		await draw({ keys: ks(0, 1100), estimate: 50 });
		// 4710..5610 at 50 each, in the new keys.
		expect(mounted()).toEqual(ks(94, 113));
	});

	it("calls onLayout when only a spacer moved", async () => {
		const onLayout = vi.fn();
		await draw({ keys: ks(0, 1000), estimate: 50, onLayout, overscan: 0 });
		await scroll(list(), 5000);
		onLayout.mockClear();
		// One more key past the end: the bottom spacer grows, the range holds.
		await draw({ keys: ks(0, 1001), estimate: 50, onLayout, overscan: 0 });
		expect(onLayout).toHaveBeenCalledTimes(1);
	});

	it("scrolls itself with no scroller", async () => {
		await draw({ keys: ks(0, 100) });
		expect(list().className).toContain("overflow-y-auto");
		await scroll(list(), 2000);
		expect(mounted()).toContain("k40");
	});

	it("follows an element scroller", async () => {
		const box = document.createElement("div");
		box.setAttribute("data-scroller", "");
		document.body.append(box);
		try {
			await draw({ keys: ks(0, 1000), estimate: 50, scroller: box });
			expect(list().className).not.toContain("overflow-y-auto");
			await scroll(list(), 2000);
			expect(mounted()).not.toContain("k40");
			await scroll(box, 2000);
			expect(mounted()).toContain("k40");
		} finally {
			box.remove();
		}
	});

	it("follows the page with a null scroller", async () => {
		const page = window.innerHeight;
		try {
			await draw({ keys: ks(0, 1000), estimate: 50, scroller: null, overscan: 0 });
			expect(mounted().length).toBe(Math.ceil(page / 50));
			await scroll(window, 5000);
			expect(mounted()[0]).toBe("k100");
		} finally {
			document.documentElement.scrollTop = 0;
		}
	});

	it("draws nothing but the spacers for no keys", async () => {
		await draw({ keys: [] });
		expect(mounted()).toEqual([]);
		expect(spacers()).toEqual([0, 0]);
	});
});
