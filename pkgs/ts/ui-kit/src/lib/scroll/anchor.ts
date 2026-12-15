// useScrollAnchor: what you look at stays put while the content changes.
//
// The anchor is the first item (`data-key`, ./item.ts) whose top is at or
// below the viewport's top, and its offset from there, noted on every
// scroll. On any layout change in the box (one ResizeObserver on the
// content) the anchor element is found again and `scrollTop` is corrected
// by how far it moved, in the same frame, before paint. It works from the
// DOM, so it needs no windowing and works under it. The scroller gets
// `overflow-anchor: none` while the hook holds it: one mechanism, the same
// in every browser.
//
// `bottom` mode: while the view is at the end it stays at the end. Only a
// person lets go (a wheel, a touch, a key or a held pointer on the box, then
// the view moving up); the browser clamping the view as content shrinks
// does not. Coming back to the end takes hold again.
//
// STUB: the types are the contract; the hook does nothing yet.

/** What the anchor keeps. */
export interface ScrollAnchorOptions {
	/** The element whose size changes are watched. Default: the scroller's first element child. */
	content?: HTMLElement | null;
	/** Keep the end in view while the view is at the end. */
	bottom?: boolean;
	/** Off: nothing is noted, corrected or pinned. Default true. */
	enabled?: boolean;
}

/** What `useScrollAnchor` hands back. Both functions keep their identity across renders. */
export interface ScrollAnchor {
	/** `bottom` mode: the view is held at the end now. Always false otherwise. */
	pinned: boolean;
	/** Correct now: the anchor back where it was noted, or the end while pinned. Idempotent. */
	correct: () => void;
	/** Go to the end and hold it (`bottom` mode); in the default mode go to the end only. */
	pin: () => void;
}

const noop = () => {};

/** Keeps what is in view in `scroller` still as its content changes. */
export function useScrollAnchor(
	_scroller: HTMLElement | null,
	_options: ScrollAnchorOptions = {},
): ScrollAnchor {
	return { pinned: false, correct: noop, pin: noop };
}
