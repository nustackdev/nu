// Windowing for long lists: draw only the items on screen, plus a margin.
//
// The list stands in for the items it does not draw with a spacer above and
// one below. Where an item sits is worked out from one size per item, the
// mean of the items drawn so far, so a scroll costs the same for 10 items
// and for 100000: the window is O(1) to place and O(W) to draw. Items of
// uneven height shift a little as the mean settles; nothing is ever summed
// over the whole list.
//
// `windowRange` is the math, pure. `useWindow` follows a scroller and
// measures what it draws; `WindowedList` (components/layout) is the box.

import { useCallback, useEffect, useLayoutEffect, useRef, useState } from "react";

/** The items to draw, `start` up to `end`, and the room the rest take above and below. */
export type WindowRange = { start: number; end: number; before: number; after: number };

/**
 * Which of `count` items of `size` px each show in a viewport `viewport` px
 * tall whose top is `offset` px down the list, with `overscan` more on each
 * side.
 */
export function windowRange(
	count: number,
	offset: number,
	viewport: number,
	size: number,
	overscan: number,
): WindowRange {
	if (count <= 0 || size <= 0) return { start: 0, end: 0, before: 0, after: 0 };
	const first = Math.floor(Math.max(0, offset) / size);
	const last = Math.ceil((Math.max(0, offset) + Math.max(0, viewport)) / size);
	const start = Math.min(count, Math.max(0, first - overscan));
	const end = Math.min(count, Math.max(start, last + overscan));
	return { start, end, before: start * size, after: (count - end) * size };
}

export type WindowOptions = {
	/** How many items the list has. */
	count: number;
	/** The list's own element: where the items start. */
	list: HTMLElement | null;
	/** The element that scrolls; null scrolls the page. */
	scroller: HTMLElement | null;
	/** A first guess at an item's height in px, until some are measured. */
	estimateSize?: number;
	/** Items drawn past each edge of the viewport. */
	overscan?: number;
};

export type ListWindow = WindowRange & {
	/** Ref for each drawn item: its height feeds the size the window places items by. */
	measure: (el: HTMLElement | null) => void;
};

const DEFAULT_SIZE = 40;
const DEFAULT_OVERSCAN = 4;

/** The window of a list inside `scroller`, kept in step with scrolling and resizing. */
export function useWindow({
	count,
	list,
	scroller,
	estimateSize = DEFAULT_SIZE,
	overscan = DEFAULT_OVERSCAN,
}: WindowOptions): ListWindow {
	const [view, setView] = useState({ offset: 0, viewport: 0 });
	const [size, setSize] = useState(estimateSize);

	// Where the viewport sits over the list. Read on scroll and resize, once a frame.
	useLayoutEffect(() => {
		if (!list) return;
		let frame = 0;
		const read = () => {
			frame = 0;
			const top = list.getBoundingClientRect().top;
			const next =
				scroller === list
					? { offset: list.scrollTop, viewport: list.clientHeight }
					: scroller
						? {
								offset: scroller.getBoundingClientRect().top - top,
								viewport: scroller.clientHeight,
							}
						: { offset: -top, viewport: window.innerHeight };
			setView((prev) =>
				prev.offset === next.offset && prev.viewport === next.viewport ? prev : next,
			);
		};
		const schedule = () => {
			if (!frame) frame = requestAnimationFrame(read);
		};
		read();
		const target: HTMLElement | Window = scroller ?? window;
		target.addEventListener("scroll", schedule, { passive: true });
		const resize = typeof ResizeObserver === "undefined" ? null : new ResizeObserver(schedule);
		if (scroller) resize?.observe(scroller);
		else window.addEventListener("resize", schedule);
		return () => {
			if (frame) cancelAnimationFrame(frame);
			target.removeEventListener("scroll", schedule);
			if (!scroller) window.removeEventListener("resize", schedule);
			resize?.disconnect();
		};
	}, [list, scroller]);

	// The heights of the items drawn now; their mean is the size items are placed by.
	const heights = useRef(new Map<Element, number>());
	const observer = useRef<ResizeObserver | null>(null);
	const settle = useCallback(() => {
		const all = [...heights.current.values()].filter((h) => h > 0);
		if (!all.length) return;
		const mean = all.reduce((a, b) => a + b, 0) / all.length;
		setSize((prev) => (Math.abs(prev - mean) < 0.5 ? prev : mean));
	}, []);
	useEffect(() => {
		if (typeof ResizeObserver === "undefined") return;
		const seen = new ResizeObserver((entries) => {
			for (const entry of entries) {
				heights.current.set(
					entry.target,
					entry.borderBoxSize?.[0]?.blockSize ?? entry.contentRect.height,
				);
			}
			settle();
		});
		observer.current = seen;
		for (const el of heights.current.keys()) seen.observe(el);
		return () => {
			seen.disconnect();
			observer.current = null;
		};
	}, [settle]);

	// One ref per drawn item, kept by element: an item keeps its element
	// while its index moves (an insert above the window), so the index it
	// mounted at says nothing about it later.
	const drawn = useRef(new Set<Element>());
	const measure = useCallback((el: HTMLElement | null) => {
		if (!el || drawn.current.has(el)) return;
		heights.current.set(el, el.offsetHeight);
		observer.current?.observe(el);
		drawn.current.add(el);
	}, []);

	const range = windowRange(count, view.offset, view.viewport, size, overscan);

	// Forget the items that left the page, so the mean is over what is drawn.
	useEffect(() => {
		for (const el of drawn.current) {
			if (el.isConnected) continue;
			observer.current?.unobserve(el);
			heights.current.delete(el);
			drawn.current.delete(el);
		}
	});

	return { ...range, measure };
}
