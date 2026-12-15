// The three scroll pieces on one scroller, in a real browser: a feed of 1000
// items of mixed heights, the newest 100 held at first, older ones prepended
// a batch at a time when the loader asks at the start. Drawn through
// `WindowedList` (its `onLayout` handed the anchor's `correct`) inside a
// scroller or as its own scroll box, and drawn plainly with `itemKeyProps`,
// the same claims hold: `pin()` lands at the
// end and appends keep it there; a person's wheel lets go; climbing to the
// top, each landing keeps the first item in view within a px, each wheel
// moves the view by what was wheeled, the loader asks once per batch and
// never twice; windowed, the mounted items stay within a few viewports.

import { act, useLayoutEffect, useMemo, useState } from "react";
import { createRoot, type Root } from "react-dom/client";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { WindowedList } from "../../components/layout/windowed-list";
import { type ScrollAnchor, useScrollAnchor } from "./anchor";
import { type Edge, useEdgeLoader } from "./edge-loader";
import { itemKeyProps } from "./item";

(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;

const VIEWPORT = 300;
const TOTAL = 1000;
const BATCH = 100;
/** A wheel turn, in px. */
const STEP = 250;

/** Mixed heights, fixed per item: 24 to 132px. */
const heightOf = (n: number) => 24 + ((n * 37) % 7) * 18;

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

/** The items held: `first` up to `last`, oldest first. */
type Span = { first: number; last: number };

/** What the test reads and drives, filled by the mounted feed. */
const feed = {
	asked: [] as Edge[],
	anchor: null as ScrollAnchor | null,
	box: null as HTMLDivElement | null,
	span: { first: 0, last: 0 } as Span,
	setSpan: (_: (s: Span) => Span) => {},
	setGrown: (_: Record<number, number>) => {},
};

/** How the feed draws: `WindowedList` in a scroller, `WindowedList` as its own scroll box, or every item. */
type Draw = "windowed" | "own box" | "plain";

function Feed({ draw }: { draw: Draw }) {
	const [el, setEl] = useState<HTMLDivElement | null>(null);
	const [span, setSpan] = useState<Span>({ first: TOTAL - BATCH, last: TOTAL });
	const [grown, setGrown] = useState<Record<number, number>>({});
	const keys = useMemo(
		() => Array.from({ length: span.last - span.first }, (_, i) => span.first + i),
		[span],
	);
	// As its own scroll box the list is the content too (its first child is a spacer).
	const anchor = useScrollAnchor(el, {
		bottom: true,
		content: draw === "own box" ? el : undefined,
	});
	// At the end from the first frame, before the loader first reads.
	useLayoutEffect(() => {
		if (el) anchor.pin();
	}, [el, anchor.pin]);
	useEdgeLoader(el, {
		startKey: keys[0] ?? null,
		endKey: keys[keys.length - 1] ?? null,
		exhausted: { start: span.first === 0, end: true },
		onNearEdge: (edge) => feed.asked.push(edge),
	});
	feed.anchor = anchor;
	feed.box = el;
	feed.span = span;
	feed.setSpan = setSpan;
	feed.setGrown = setGrown;

	const item = (n: number) => (
		<div data-row={n} style={{ height: grown[n] ?? heightOf(n) }}>
			{n}
		</div>
	);
	if (draw === "own box")
		return (
			<WindowedList
				ref={setEl}
				keys={keys}
				onLayout={anchor.correct}
				style={{ height: VIEWPORT, overflowY: "auto" }}
			>
				{item}
			</WindowedList>
		);
	return (
		<div ref={setEl} style={{ height: VIEWPORT, overflowY: "auto" }}>
			{draw === "windowed" ? (
				// `scroller={null}` is the page: the list waits for its box.
				el && (
					<WindowedList keys={keys} scroller={el} onLayout={anchor.correct}>
						{item}
					</WindowedList>
				)
			) : (
				<div>
					{keys.map((n) => (
						<div key={n} {...itemKeyProps(n)}>
							{item(n)}
						</div>
					))}
				</div>
			)}
		</div>
	);
}

async function mount(draw: Draw) {
	feed.asked = [];
	await act(async () => root.render(<Feed draw={draw} />));
	await frames();
}

const box = () => feed.box as HTMLDivElement;
const fromEnd = () => box().scrollHeight - box().scrollTop - box().clientHeight;
const mounted = () => box().querySelectorAll("[data-key]").length;

/** Where `key`'s item sits below the viewport's top, null when not in the DOM. */
function offsetOf(key: string): number | null {
	const el = box().querySelector(`[data-key="${key}"]`);
	if (!el) return null;
	return el.getBoundingClientRect().top - box().getBoundingClientRect().top;
}

/** The first item starting at or below the viewport's top, and its offset. */
function firstShown(): { key: string; offset: number } {
	const top = box().getBoundingClientRect().top;
	for (const el of box().querySelectorAll<HTMLElement>("[data-key]")) {
		const at = el.getBoundingClientRect().top - top;
		if (at >= -0.5) return { key: el.dataset.key as string, offset: at };
	}
	throw new Error("nothing in view");
}

/** A person turns the wheel over the box, and the view moves up by `px`. */
async function wheelUp(px: number) {
	box().dispatchEvent(new WheelEvent("wheel", { deltaY: -px, bubbles: true }));
	box().scrollTop -= px;
	await frames(2);
}

/** The batch asked for at the start lands: `BATCH` older items above. */
async function landStart() {
	await act(async () => feed.setSpan((s) => ({ ...s, first: Math.max(0, s.first - BATCH) })));
	await frames();
}

async function append(n: number) {
	await act(async () => feed.setSpan((s) => ({ ...s, last: s.last + n })));
	await frames();
}

describe.each<Draw>(["windowed", "own box", "plain"])("composed, %s", (draw) => {
	const windowed = draw !== "plain";
	it("lands at the end with pin() and stays there as items append", async () => {
		await mount(draw);
		await frames(3);
		expect(fromEnd()).toBeLessThanOrEqual(2);
		expect(feed.anchor?.pinned).toBe(true);
		for (let i = 0; i < 5; i++) {
			await append(3);
			expect(fromEnd()).toBeLessThanOrEqual(2);
			expect(feed.anchor?.pinned).toBe(true);
		}
		expect(feed.asked).toEqual([]);
	});

	it("holds the view as an item above it grows and shrinks back", async () => {
		await mount(draw);
		await wheelUp(1000);
		const held = firstShown();
		// The item the top edge cuts, then one wholly above the view.
		for (const above of [Number(held.key) - 1, Number(held.key) - 3]) {
			for (const px of [400, heightOf(above), heightOf(above) + 6, heightOf(above)]) {
				await act(async () => feed.setGrown({ [above]: px }));
				await frames();
				expect(Math.abs((offsetOf(held.key) as number) - held.offset)).toBeLessThanOrEqual(1);
			}
		}
		expect(feed.anchor?.pinned).toBe(false);
	});

	it("climbs to the top: each landing holds the view, one ask per batch", async () => {
		await mount(draw);
		await frames(3);
		expect(feed.anchor?.pinned).toBe(true);

		let landed = 0;
		let most = 0;
		for (let turn = 0; turn < 2000; turn++) {
			if (feed.span.first === 0 && box().scrollTop === 0) break;
			const was = firstShown();
			const top = box().scrollTop;
			await wheelUp(STEP);
			// The person's move, all of it, and nothing else: items measured
			// above are corrected for.
			const now = offsetOf(was.key);
			if (top >= STEP && box().scrollTop > 0 && now !== null)
				expect(Math.abs(now - (was.offset + STEP))).toBeLessThanOrEqual(1);
			most = Math.max(most, mounted());
			// Never more than the one ask in flight.
			expect(feed.asked.length).toBeLessThanOrEqual(landed + 1);
			if (feed.asked.length === landed + 1) {
				const held = firstShown();
				await landStart();
				landed += 1;
				const after = offsetOf(held.key);
				expect(after).not.toBeNull();
				expect(Math.abs((after as number) - held.offset)).toBeLessThanOrEqual(1);
				// The batch landed a batch away: no ask until the next climb.
				expect(feed.asked.length).toBe(landed);
			}
		}

		expect(feed.anchor?.pinned).toBe(false);
		expect(feed.span.first).toBe(0);
		expect(box().scrollTop).toBe(0);
		expect(landed).toBe(TOTAL / BATCH - 1);
		expect(feed.asked).toEqual(Array(landed).fill("start"));
		// At the top with the start exhausted: nothing more is asked.
		await frames(5);
		expect(feed.asked.length).toBe(landed);
		if (windowed) {
			expect(most).toBeGreaterThan(0);
			// The view plus a viewport of overscan on each side, at 24px an item at the least.
			expect(most).toBeLessThanOrEqual(Math.ceil((3 * VIEWPORT) / 24) + 2);
		} else {
			expect(mounted()).toBe(TOTAL);
		}
	}, 60_000);
});
