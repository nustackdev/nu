// WindowedList in a real browser, where heights and scrolling are real: an
// item growing and shrinking moves the sums and the spacers, the mounted
// count stays near the viewport through a whole scroll, scrollToKey lands a
// key never mounted at its align once measured, the list never scrolls on
// its own, and a list placed below other content inside a scroller or on the
// page reads its own offset.

import { act } from "react";
import { createRoot, type Root } from "react-dom/client";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { WindowedList, type WindowedListHandle, type WindowedListProps } from "./windowed-list";

(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;

const VIEWPORT = 300;

let host: HTMLDivElement;
let root: Root;
let css: HTMLStyleElement;

beforeEach(() => {
	css = document.createElement("style");
	css.textContent = "html,body{margin:0}";
	document.head.append(css);
	host = document.createElement("div");
	document.body.append(host);
	root = createRoot(host);
});

afterEach(async () => {
	await act(async () => root.unmount());
	host.remove();
	css.remove();
	window.scrollTo(0, 0);
});

const ks = (from: number, to: number) =>
	Array.from({ length: to - from }, (_, i) => `k${from + i}`);

/** Let `n` frames pass: scroll events, resize observers and the commits they cause. */
const frames = (n = 3) =>
	act(async () => {
		for (let i = 0; i < n; i++) await new Promise<void>((r) => requestAnimationFrame(() => r()));
	});

type Props = Omit<WindowedListProps<string>, "children"> & { height: (key: string) => number };

function Items({ height, ...props }: Props) {
	return (
		// The kit's classes are not loaded here: the scroll box's overflow is inline.
		<WindowedList style={{ height: VIEWPORT, overflowY: "auto" }} {...props}>
			{(key) => (
				<div data-row={key} style={{ height: height(key) }}>
					{key}
				</div>
			)}
		</WindowedList>
	);
}

async function draw(node: React.ReactNode) {
	await act(async () => root.render(node));
	await frames();
}

const list = () => host.querySelector<HTMLElement>("[data-slot=windowed-list]") as HTMLElement;
const mounted = () =>
	[...host.querySelectorAll<HTMLElement>("[data-slot=windowed-item]")].map(
		(el) => el.dataset.key ?? "",
	);
const spacers = () =>
	[...list().querySelectorAll<HTMLElement>(":scope > [data-slot=windowed-spacer]")].map(
		(el) => el.getBoundingClientRect().height,
	);
const row = (key: string) => host.querySelector<HTMLElement>(`[data-row="${key}"]`);

/** Where `key`'s item sits below `box`'s top edge, null when not mounted. */
function offsetOf(key: string, box: HTMLElement = list()): number | null {
	const el = host.querySelector(`[data-slot=windowed-item][data-key="${key}"]`);
	if (!el) return null;
	return el.getBoundingClientRect().top - box.getBoundingClientRect().top - box.clientTop;
}

const near = (a: number | null, b: number) => a !== null && Math.abs(a - b) < 1;

async function scrollTo(el: HTMLElement, top: number) {
	await act(async () => {
		el.scrollTop = top;
	});
	await frames();
}

/** A height per key that differs, 20 to 140, fixed for a key. */
const mixed = (key: string) => 20 + ((Number(key.slice(1)) * 37) % 121);

describe("WindowedList in a browser", () => {
	it("moves the spacers and sums as an item grows 10 to 300 and back", async () => {
		await draw(<Items keys={ks(0, 200)} estimate={10} height={() => 10} overscan={0} />);
		const total = () => list().scrollHeight;
		expect(total()).toBe(2000);
		const k5 = row("k5") as HTMLElement;
		await act(async () => {
			k5.style.height = "300px";
		});
		await frames();
		expect(total()).toBe(2290);
		// Scroll past it: the top spacer holds its 300.
		await scrollTo(list(), 1000);
		expect(mounted()).not.toContain("k5");
		const first = Number(mounted()[0].slice(1));
		expect(spacers()[0]).toBe(10 * first + 290);
		await scrollTo(list(), 0);
		await act(async () => {
			(row("k5") as HTMLElement).style.height = "10px";
		});
		await frames();
		expect(total()).toBe(2000);
	});

	it("keeps the mounted count within the viewport plus overscan through a whole scroll", async () => {
		await draw(<Items keys={ks(0, 400)} estimate={50} height={mixed} />);
		const box = list();
		let most = 0;
		for (let top = 0; top < box.scrollHeight; top += 700) {
			await scrollTo(box, top);
			const shown = mounted();
			most = Math.max(most, shown.length);
			// Every mounted item overlaps the view plus a viewport on each side.
			for (const key of shown) {
				const at = offsetOf(key) as number;
				expect(at + mixed(key)).toBeGreaterThan(-VIEWPORT - 1);
				expect(at).toBeLessThan(2 * VIEWPORT + 1);
			}
			// And the viewport itself is covered.
			expect(offsetOf(shown[0]) as number).toBeLessThanOrEqual(0);
		}
		// 900px of items 20 to 140 tall.
		expect(most).toBeLessThanOrEqual(900 / 20 + 2);
	});

	it("lands scrollToKey on a key never mounted, at its align, once measured", async () => {
		const handle: { current: WindowedListHandle | null } = { current: null };
		// The estimate is far off, so the sums are wrong until the items near the key are measured.
		await draw(<Items keys={ks(0, 2000)} estimate={10} height={mixed} handle={handle} />);
		for (const [key, align] of [
			["k1500", "start"],
			["k700", "end"],
			["k1800", "nearest"],
			["k20", "start"],
		] as const) {
			expect(mounted()).not.toContain(key);
			await act(async () => {
				expect(handle.current?.scrollToKey(key, { align })).toBe(true);
			});
			await frames(10);
			const at = offsetOf(key);
			if (align === "start") expect(near(at, 0)).toBe(true);
			else expect(near(at, VIEWPORT - mixed(key))).toBe(true);
		}
	});

	it("lands a smooth scrollToKey too", async () => {
		const handle: { current: WindowedListHandle | null } = { current: null };
		await draw(<Items keys={ks(0, 500)} estimate={10} height={mixed} handle={handle} />);
		await act(async () => {
			handle.current?.scrollToKey("k300", { smooth: true });
		});
		await frames(90);
		expect(near(offsetOf("k300"), 0)).toBe(true);
	});

	it("lets a settling scrollToKey go when a person takes the scroll", async () => {
		const handle: { current: WindowedListHandle | null } = { current: null };
		await draw(<Items keys={ks(0, 2000)} estimate={10} height={mixed} handle={handle} />);
		await act(async () => {
			handle.current?.scrollToKey("k1500");
			list().dispatchEvent(new WheelEvent("wheel", { bubbles: true }));
			list().scrollTop = 500;
		});
		await frames(10);
		expect(near(list().scrollTop, 500)).toBe(true);
	});

	it("never scrolls on its own when heights change", async () => {
		// The browser's own anchoring is off, so any move would be the list's.
		const style = { height: VIEWPORT, overflowY: "auto", overflowAnchor: "none" } as const;
		await draw(<Items keys={ks(0, 500)} estimate={40} height={mixed} style={style} />);
		await scrollTo(list(), 3000);
		const before = list().scrollTop;
		const shown = mounted();
		await act(async () => {
			for (const key of shown) (row(key) as HTMLElement).style.height = "77px";
		});
		await frames(5);
		expect(list().scrollTop).toBe(before);
		await draw(<Items keys={["new", ...ks(0, 500)]} estimate={40} height={mixed} style={style} />);
		expect(list().scrollTop).toBe(before);
	});

	it("reads its own offset below other content in an element scroller", async () => {
		const handle: { current: WindowedListHandle | null } = { current: null };
		let box: HTMLDivElement | null = null;
		function Framed() {
			return (
				<div
					ref={(el) => {
						box = el;
					}}
					style={{ height: VIEWPORT, overflowY: "auto" }}
				>
					<div style={{ height: 500 }}>header</div>
					{box && (
						<Items
							keys={ks(0, 1000)}
							estimate={50}
							height={() => 50}
							overscan={0}
							scroller={box}
							handle={handle}
							style={{}}
						/>
					)}
				</div>
			);
		}
		await draw(<Framed />);
		await draw(<Framed />);
		const scroller = box as unknown as HTMLDivElement;
		// Only the header in view: one item waits below.
		expect(mounted()).toEqual(["k0"]);
		// 10px into k100: k100 to k106 overlap the view (a scroll lands on device pixels).
		await scrollTo(scroller, 500 + 50 * 100 + 10);
		expect(mounted()).toEqual(ks(100, 107));
		await act(async () => {
			handle.current?.scrollToKey("k400");
		});
		await frames();
		expect(near(offsetOf("k400", scroller), 0)).toBe(true);
	});

	it("follows the page with a null scroller", async () => {
		await draw(
			<div>
				<div style={{ height: 200 }}>header</div>
				<WindowedList keys={ks(0, 1000)} estimate={50} overscan={0} scroller={null}>
					{(key) => <div style={{ height: 50 }}>{key}</div>}
				</WindowedList>
			</div>,
		);
		const vh = window.innerHeight;
		expect(mounted().length).toBe(Math.ceil((vh - 200) / 50));
		await act(async () => window.scrollTo(0, 200 + 50 * 300 + 10));
		await frames();
		const y = window.scrollY - 200;
		expect(mounted()).toEqual(ks(300, Math.ceil((y + vh) / 50)));
	});
});
