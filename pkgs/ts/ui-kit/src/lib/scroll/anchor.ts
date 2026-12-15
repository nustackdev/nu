// useScrollAnchor: what you look at stays put while the content changes.
//
// The anchor is the first item (`data-key`, ./item.ts) whose top is at or
// below the viewport's top, and its offset from there. An item cut by the
// top edge is passed over: it growing must not move what is read below it.
// On any layout change in the box (one ResizeObserver on the content and the
// scroller, and the content's children put in or taken out) the anchor
// element is found again and `scrollTop` is corrected by how far it moved,
// in the same frame, before paint. It works from the DOM,
// so it needs no windowing and works under it. The scroller gets
// `overflow-anchor: none` while the hook holds it: one mechanism, the same in
// every browser.
//
// A scroll keeps the anchor and shifts its offset by as much as the view
// moved, then corrects and notes afresh. A change that landed in the DOM
// before the scroll event is read is so corrected first, never taken for
// where the person put the view.
//
// `bottom` mode: while the view is at the end it stays at the end. Only a
// person lets go (a wheel, a touch, a key or a held pointer on the box, then
// the view moving up); the browser clamping the view as content shrinks
// does not. Coming back to the end takes hold again.

import { useCallback, useLayoutEffect, useMemo, useState } from "react";
import { ITEM_KEY_ATTR } from "./item";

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

/** The view is at the end when this close to it, in px. */
export const AT_END_PX = 2;

/** A scroll this soon after a person's wheel, touch or key on the box is theirs, in ms. */
export const INTENT_MS = 1000;

/** A move smaller than this is rounding, not a move, in px. */
const EPSILON_PX = 0.01;

/** The inputs that mark a person's hand on the box. */
const INPUTS = ["wheel", "touchmove", "keydown", "pointerdown"] as const;

const SELECTOR = `[${ITEM_KEY_ATTR}]`;

const now = () => (typeof performance === "undefined" ? Date.now() : performance.now());

/** An item of `content`: no item of `content` holds it. */
function outermost(el: Element, content: HTMLElement): boolean {
	const up = el.parentElement?.closest(SELECTOR);
	return !up || up === content || !content.contains(up);
}

/** The items of `content`, in document order. */
function itemsOf(content: HTMLElement): HTMLElement[] {
	const out: HTMLElement[] = [];
	for (const el of content.querySelectorAll<HTMLElement>(SELECTOR))
		if (outermost(el, content)) out.push(el);
	return out;
}

/** The item of `key` in `content`, or null. */
function itemOf(content: HTMLElement, key: string): HTMLElement | null {
	for (const el of content.querySelectorAll<HTMLElement>(SELECTOR))
		if (el.getAttribute(ITEM_KEY_ATTR) === key && outermost(el, content)) return el;
	return null;
}

/**
 * The index of the first item whose top is at or below `top`, by binary
 * search over items in document order; `items.length` when none is.
 */
function firstFrom(items: HTMLElement[], top: number): number {
	let lo = 0;
	let hi = items.length;
	while (lo < hi) {
		const mid = (lo + hi) >> 1;
		if (items[mid].getBoundingClientRect().top >= top - EPSILON_PX) hi = mid;
		else lo = mid + 1;
	}
	return lo;
}

/** The anchor: an item's key and how far below the viewport's top it starts. */
type Noted = { key: string; offset: number };

/**
 * One scroller's anchor, kept outside React: the noted item, the pin and the
 * person's last input. The hook hands it the scroller and the mode; the
 * scroll, the resize observer and the caller ask it to correct.
 */
class Keeper {
	scroller: HTMLElement | null = null;
	content: HTMLElement | null = null;
	bottom = false;
	anchor: Noted | null = null;
	pinned = false;
	/** The scrollTop last read or written. */
	lastTop = 0;
	/** When a person last wheeled, touched, keyed or pressed on the box. */
	intent = Number.NEGATIVE_INFINITY;
	/** A pointer is held down on the box. */
	held = false;

	private readonly report: (pinned: boolean) => void;

	constructor(report: (pinned: boolean) => void) {
		this.report = report;
	}

	/** The viewport's top on screen: the scroller's padding box. */
	viewTop(): number {
		const el = this.scroller as HTMLElement;
		return el.getBoundingClientRect().top + el.clientTop;
	}

	maxTop(): number {
		const el = this.scroller as HTMLElement;
		return Math.max(0, el.scrollHeight - el.clientHeight);
	}

	atEnd(): boolean {
		return !!this.scroller && this.maxTop() - this.scroller.scrollTop <= AT_END_PX;
	}

	setPinned(pinned: boolean): void {
		if (this.pinned === pinned) return;
		this.pinned = pinned;
		this.report(pinned);
	}

	setTop(top: number): void {
		const el = this.scroller as HTMLElement;
		el.scrollTop = Math.max(0, Math.min(top, this.maxTop()));
		this.lastTop = el.scrollTop;
	}

	/**
	 * Note the anchor: the first item starting at or below the viewport's
	 * top, if it starts in view; else the item cut by the top edge (one item
	 * taller than the view). The same item within a pixel of `prev` keeps
	 * `prev`'s offset, so a scroll rounded to a device pixel never adds up
	 * over many corrections.
	 */
	note(prev: Noted | null = null): void {
		const content = this.content;
		if (!this.scroller || !content) {
			this.anchor = null;
			return;
		}
		const items = itemsOf(content);
		const top = this.viewTop();
		let i = firstFrom(items, top);
		// None starts in view: the one cut by the top edge fills it.
		const below = top + this.scroller.clientHeight;
		if (i === items.length || (i > 0 && items[i].getBoundingClientRect().top >= below)) i -= 1;
		if (i < 0) {
			this.anchor = null;
			return;
		}
		const el = items[i];
		const key = el.getAttribute(ITEM_KEY_ATTR) as string;
		const offset = el.getBoundingClientRect().top - top;
		this.anchor =
			prev && prev.key === key && Math.abs(prev.offset - offset) < 1 ? prev : { key, offset };
	}

	/**
	 * The end while pinned, else the anchor back to its offset; then noted
	 * afresh. A scroll whose event is still to come (another listener on the
	 * box ran first and asked for this) is taken in first, as that event
	 * would, so it is never undone.
	 */
	correct(): void {
		if (!this.scroller) return;
		this.seen();
		if (this.bottom && this.pinned) {
			if (this.maxTop() - this.scroller.scrollTop > EPSILON_PX) this.setTop(this.maxTop());
			this.note();
			return;
		}
		const was = this.anchor;
		const el = was && this.content ? itemOf(this.content, was.key) : null;
		if (was && el) {
			const moved = el.getBoundingClientRect().top - this.viewTop() - was.offset;
			if (Math.abs(moved) > EPSILON_PX) this.setTop(this.scroller.scrollTop + moved);
		}
		this.note(el ? was : null);
	}

	/** A scroll since the last read or write: the anchor shifted by the move, the pin taken or let go. */
	seen(): void {
		const el = this.scroller;
		if (!el) return;
		const top = el.scrollTop;
		if (top === this.lastTop) return;
		const up = top < this.lastTop;
		if (this.anchor)
			this.anchor = { ...this.anchor, offset: this.anchor.offset - (top - this.lastTop) };
		this.lastTop = top;
		if (this.bottom) {
			if (this.atEnd()) this.setPinned(true);
			else if (up && this.person()) this.setPinned(false);
		}
	}

	/** One scroll event. */
	scrolled(): void {
		this.seen();
		this.correct();
	}

	/** A person's hand is on the box now. */
	person(): boolean {
		return this.held || now() - this.intent < INTENT_MS;
	}

	pin(): void {
		if (!this.scroller) return;
		this.setTop(this.maxTop());
		if (this.bottom) this.setPinned(true);
		this.note();
	}

	setBottom(bottom: boolean): void {
		this.bottom = bottom;
		if (!bottom) this.setPinned(false);
		else if (this.scroller && this.atEnd()) this.setPinned(true);
	}

	/** Take `scroller`: listen, observe, turn the browser's anchoring off. Returns the release. */
	hold(scroller: HTMLElement, content: HTMLElement | null): () => void {
		this.scroller = scroller;
		this.content = content;
		this.lastTop = scroller.scrollTop;
		this.intent = Number.NEGATIVE_INFINITY;
		this.held = false;
		const was = scroller.style.overflowAnchor;
		scroller.style.overflowAnchor = "none";
		if (this.bottom && this.atEnd()) this.setPinned(true);
		this.note();

		const onScroll = () => this.scrolled();
		const onInput = (e: Event) => {
			this.intent = now();
			if (e.type === "pointerdown") this.held = true;
		};
		const onRelease = () => {
			this.held = false;
		};
		scroller.addEventListener("scroll", onScroll, { passive: true });
		for (const type of INPUTS) scroller.addEventListener(type, onInput, { passive: true });
		window.addEventListener("pointerup", onRelease, true);
		window.addEventListener("pointercancel", onRelease, true);

		const seen =
			typeof ResizeObserver === "undefined" ? null : new ResizeObserver(() => this.correct());
		if (content) seen?.observe(content);
		seen?.observe(scroller);
		// Items put in and taken out at once can leave the content's size as
		// it was: the change in its children is corrected all the same.
		const swapped =
			typeof MutationObserver === "undefined" || !content
				? null
				: new MutationObserver(() => this.correct());
		swapped?.observe(content as HTMLElement, { childList: true });

		return () => {
			seen?.disconnect();
			swapped?.disconnect();
			scroller.removeEventListener("scroll", onScroll);
			for (const type of INPUTS) scroller.removeEventListener(type, onInput);
			window.removeEventListener("pointerup", onRelease, true);
			window.removeEventListener("pointercancel", onRelease, true);
			scroller.style.overflowAnchor = was;
			this.scroller = null;
			this.content = null;
			this.anchor = null;
			this.setPinned(false);
		};
	}
}

/** Keeps what is in view in `scroller` still as its content changes. */
export function useScrollAnchor(
	scroller: HTMLElement | null,
	options: ScrollAnchorOptions = {},
): ScrollAnchor {
	const { content, bottom = false, enabled = true } = options;
	const [pinned, setPinned] = useState(false);
	const [keeper] = useState(() => new Keeper(setPinned));

	useLayoutEffect(() => keeper.setBottom(bottom), [keeper, bottom]);

	useLayoutEffect(() => {
		if (!scroller || !enabled) return;
		const box =
			content === undefined ? (scroller.firstElementChild as HTMLElement | null) : content;
		return keeper.hold(scroller, box);
	}, [keeper, scroller, content, enabled]);

	const correct = useCallback(() => keeper.correct(), [keeper]);
	const pin = useCallback(() => keeper.pin(), [keeper]);
	const held = pinned && enabled && !!scroller;
	return useMemo(() => ({ pinned: held, correct, pin }), [held, correct, pin]);
}
