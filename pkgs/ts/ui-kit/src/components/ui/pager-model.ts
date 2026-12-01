// The pager's decisions, as plain functions: which page a scroll stands on,
// which pages are drawn, what a key does, what a page is called. The pager
// (./pager.tsx) only feeds them.

/** The page a pager scrolled to `left` stands on, each page `width` wide, `count` pages. */
export function pageAt(left: number, width: number, count: number): number {
	if (count <= 0 || width <= 0) return 0;
	return clampPage(Math.round(left / width), count);
}

/** `index` held to the pages there are; 0 when there are none. */
export function clampPage(index: number, count: number): number {
	if (count <= 0 || !Number.isFinite(index)) return 0;
	return Math.min(count - 1, Math.max(0, Math.trunc(index)));
}

/** How many pages on each side of one in view are drawn. */
export const PAGER_REACH = 1;

/**
 * Whether page `i` is drawn: within PAGER_REACH of any page that is in view
 * or on its way (the settled one, the one the scroll passes, the one asked
 * for). The rest are their empty box, holding their place in the scroll.
 */
export function pageDrawn(i: number, near: readonly number[]): boolean {
	return near.some((at) => Math.abs(i - at) <= PAGER_REACH);
}

/** Where a key moves a pager on `index` of `count` pages; null for a key it does not take. */
export function pageForKey(key: string, index: number, count: number): number | null {
	if (count <= 0) return null;
	let next: number;
	switch (key) {
		case "ArrowRight":
			next = index + 1;
			break;
		case "ArrowLeft":
			next = index - 1;
			break;
		case "Home":
			next = 0;
			break;
		case "End":
			next = count - 1;
			break;
		default:
			return null;
	}
	next = clampPage(next, count);
	return next === index ? null : next;
}

/** A page's accessible name: "page 2 of 5". */
export function pageLabel(i: number, count: number): string {
	return `page ${i + 1} of ${count}`;
}
