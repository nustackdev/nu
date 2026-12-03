// A row that may run past its edge sideways: a tab list, a float stack's
// tab bar. The row scrolls (with no scrollbar, its own CSS's job) once it
// does, and keeps the active child in view.
//
// Measured, not a breakpoint: `scrollWidth` counts the overflow whether or
// not the row scrolls yet, so the answer never feeds back on itself. It is
// kept current as the row, a child or the set of children changes size. The
// active child (`[data-state="active"]`) is centred the first time the row
// runs over, and again whenever `active` changes while it does.

import type * as React from "react";
import { useCallback, useLayoutEffect, useRef, useState } from "react";

/**
 * A callback ref for the row (handing the node on to `forwarded`), and
 * whether its children run past its edge.
 */
export function useOverflowX(
	forwarded?: React.Ref<HTMLDivElement>,
	active?: unknown,
): { ref: (node: HTMLDivElement | null) => void; over: boolean } {
	const [el, setEl] = useState<HTMLDivElement | null>(null);
	const [over, setOver] = useState(false);
	const fwd = useRef(forwarded);
	fwd.current = forwarded;
	const ref = useCallback((node: HTMLDivElement | null) => {
		setEl(node);
		const r = fwd.current;
		if (typeof r === "function") r(node);
		else if (r) (r as React.RefObject<HTMLDivElement | null>).current = node;
	}, []);
	useLayoutEffect(() => {
		if (!el || typeof ResizeObserver === "undefined") return;
		const measure = () => setOver(el.scrollWidth > el.clientWidth + 1);
		const sizes = new ResizeObserver(measure);
		const watch = () => {
			sizes.disconnect();
			sizes.observe(el);
			for (const child of el.children) sizes.observe(child);
			measure();
		};
		watch();
		const children = new MutationObserver(watch);
		children.observe(el, { childList: true });
		return () => {
			sizes.disconnect();
			children.disconnect();
		};
	}, [el]);
	// biome-ignore lint/correctness/useExhaustiveDependencies: `active` is the trigger, read through the DOM
	useLayoutEffect(() => {
		const current = over ? el?.querySelector<HTMLElement>('[data-state="active"]') : null;
		if (!el || !current) return;
		// By hand: scrollIntoView would scroll the page too.
		const box = el.getBoundingClientRect();
		const child = current.getBoundingClientRect();
		el.scrollLeft += child.left - box.left - (box.width - child.width) / 2;
	}, [el, over, active]);
	return { ref, over };
}
