// WindowedList primitive: a long list that mounts only what is near the view.
//
// Give it the keys, in order, and how to draw the item of a key. Heights are
// kept per key (../../lib/scroll/heights.ts): measured while an item is
// mounted (every change of its border box), kept after it leaves, `estimate`
// for a key never mounted. Where an item sits is the sum of the heights
// before it. Mounted are the items overlapping the viewport plus `overscan`
// viewports on each side, in normal flow between two spacers that stand in
// for the rest. A gap between items goes inside each item (padding), so a
// measured height holds it.
//
// Each item sits in a box marked with its key (`data-key`,
// ../../lib/scroll/item.ts), which is how `useScrollAnchor` finds it. It
// knows nothing about loading or anchoring, and never moves the scroll on
// its own: compose `useScrollAnchor` and `useEdgeLoader` on the same
// scroller, and hand the anchor's `correct` to `onLayout` so a range change
// or a height measured gets its pass in the same frame. A change of `keys`
// keeps the items mounted before mounted, by key, until the view is read
// again, so an anchor still finds its item after a prepend. Only
// `scrollToKey` scrolls.
//
// With no `scroller` the list is its own scroll box and needs a height from
// its parent or `className`; its element (`ref`) is then the scroller and
// the content an anchor takes. With one it sits inside it and follows its
// scrolling. `null`: the page scrolls, so an owner holding its scroller in
// state draws the list once that is set.
//
// Opt in where a list is long: an item scrolled out is unmounted, and what
// its DOM held (focus, a selection, an input's text) goes with it.

import type * as React from "react";
import {
	useCallback,
	useImperativeHandle,
	useLayoutEffect,
	useMemo,
	useRef,
	useState,
} from "react";
import { flushSync } from "react-dom";
import { Heights, type Range, range, tops } from "../../lib/scroll/heights";
import { itemKeyProps } from "../../lib/scroll/item";
import { cn } from "../../lib/utils";

/** Where `scrollToKey` puts the item: at the viewport's top (default), its bottom, or just into view. */
export type ScrollToKeyOptions = { align?: "start" | "end" | "nearest"; smooth?: boolean };

/** What a WindowedList hands its owner through `handle`. */
export interface WindowedListHandle {
	/** Bring `key` into view, mounted or not. False when the list holds no such key. */
	scrollToKey: (key: React.Key, options?: ScrollToKeyOptions) => boolean;
}

export interface WindowedListProps<K extends React.Key = React.Key>
	extends Omit<React.ComponentProps<"div">, "children"> {
	/** The items, in order, by key. */
	keys: readonly K[];
	/** Draws the item of `key`, at `index` in `keys`. */
	children: (key: K, index: number) => React.ReactNode;
	/** The height in px of an item never mounted. Default 40. */
	estimate?: number;
	/** How much past the viewport is mounted, in viewports, on each side. Default 1. */
	overscan?: number;
	/** The element that scrolls. Unset: the list scrolls itself. `null`: the page scrolls. */
	scroller?: HTMLElement | null;
	/** Filled with the list's handle. */
	handle?: React.Ref<WindowedListHandle>;
	/** Called in a layout effect after a commit that moved the mounted range or a spacer, or measured a height. */
	onLayout?: () => void;
}

const DEFAULT_ESTIMATE = 40;
const DEFAULT_OVERSCAN = 1;

/** A `scrollToKey` re-aims for at most this long while the items around its key are measured. */
const SETTLE_MS = 1500;

/** A person's hand on the scroller: a `scrollToKey` still settling lets go. */
const INPUTS = ["wheel", "touchstart", "pointerdown", "keydown"] as const;

/** The element that scrolls, and whether it is the page's. */
type Box = { el: HTMLElement; page: boolean };

/** How far down the list the viewport's top is, and the viewport's height, in px. */
type View = { offset: number; viewport: number };

/** A `scrollToKey` settling: re-aimed each frame until its item is mounted, measured and still. */
type Chase = {
	key: string;
	align: NonNullable<ScrollToKeyOptions["align"]>;
	until: number;
	smooth: boolean;
	/** The scroll a frame ago, to tell a smooth scroll still travelling. */
	last: number;
	/** Frames in a row the aim held. */
	still: number;
};

/** An element laid out at all: `display: none`, a detached node and jsdom have no boxes. */
const laidOut = (el: Element) => el.getClientRects().length > 0;

const now = () => performance.now();

/** The first index where `a` and `b` hold different keys, or the shorter length. */
function firstDiff(a: readonly React.Key[], b: readonly React.Key[]): number {
	if (a === b) return a.length;
	const n = Math.min(a.length, b.length);
	for (let i = 0; i < n; i++) if (String(a[i]) !== String(b[i])) return i;
	return n;
}

const sameRange = (a: Range, b: Range) =>
	a.start === b.start && a.end === b.end && a.before === b.before && a.after === b.after;

/** One mounted item's box, known to the list by its key while it is mounted. */
function Item({
	itemKey,
	track,
	children,
}: {
	itemKey: React.Key;
	track: (key: string, el: HTMLElement | null) => void;
	children: React.ReactNode;
}) {
	const ref = useRef<HTMLDivElement>(null);
	useLayoutEffect(() => {
		const key = String(itemKey);
		track(key, ref.current);
		return () => track(key, null);
	}, [itemKey, track]);
	return (
		<div ref={ref} data-slot="windowed-item" {...itemKeyProps(itemKey)}>
			{children}
		</div>
	);
}

/** A list of items by key that mounts only those near the view. */
export function WindowedList<K extends React.Key>({
	keys,
	children,
	estimate = DEFAULT_ESTIMATE,
	overscan = DEFAULT_OVERSCAN,
	scroller,
	handle,
	onLayout,
	className,
	ref,
	...rest
}: WindowedListProps<K>) {
	const own = scroller === undefined;
	const list = useRef<HTMLDivElement | null>(null);
	// The list's element, for the owner too: with no `scroller` it is the
	// scroll box the anchor and the loader take.
	const setList = useCallback(
		(node: HTMLDivElement | null) => {
			list.current = node;
			if (typeof ref === "function") ref(node);
			else if (ref) ref.current = node;
		},
		[ref],
	);
	const head = useRef<HTMLDivElement>(null);
	const [heights] = useState(() => new Heights(estimate));
	const [state, setState] = useState<{ view: View; version: number }>({
		view: { offset: 0, viewport: 0 },
		version: 0,
	});

	// The sums, added up again only from the first index whose key or
	// height changed since the last ones.
	const cache = useRef<{ keys: readonly K[]; estimate: number; sums: Float64Array } | null>(null);
	const dirty = useRef(0);
	// How far the items mounted moved down the list as `keys` changed since
	// `view` was read: the range follows them by key until the view is read
	// again, so an item mounted before a prepend is still mounted after it.
	const moved = useRef<{ view: View; px: number }>({ view: state.view, px: 0 });
	const mountedRange = useRef<Range | null>(null);
	const index = useMemo(() => new Map(keys.map((k, i) => [String(k), i])), [keys]);
	// biome-ignore lint/correctness/useExhaustiveDependencies: `version` marks heights measured since.
	const sums = useMemo(() => {
		const prev = cache.current;
		if (prev?.keys !== keys) heights.retain(keys);
		heights.estimate = estimate;
		const from =
			prev && prev.estimate === estimate ? Math.min(dirty.current, firstDiff(prev.keys, keys)) : 0;
		const next = tops(keys, heights, prev?.sums, from);
		const was = mountedRange.current?.start ?? 0;
		if (prev && prev.keys !== keys && was < prev.keys.length) {
			const at = index.get(String(prev.keys[was]));
			if (at !== undefined) {
				const px = moved.current.view === state.view ? moved.current.px : 0;
				moved.current = { view: state.view, px: px + next[at] - prev.sums[was] };
			}
		}
		cache.current = { keys, estimate, sums: next };
		dirty.current = Number.POSITIVE_INFINITY;
		return next;
	}, [keys, estimate, heights, state.version]);

	const view = state.view;
	const offset = view.offset + (moved.current.view === view ? moved.current.px : 0);
	const shown = range(sums, offset, view.viewport, Math.max(0, overscan) * view.viewport);
	mountedRange.current = shown;

	// What the handlers outside React read: the latest render's.
	const live = useRef({ index, sums, shown, overscan, onLayout });
	live.current = { index, sums, shown, overscan, onLayout };

	const mounted = useRef(new Map<string, HTMLElement>()).current;
	const fresh = useRef(new Set<string>()).current;
	const observer = useRef<ResizeObserver | null>(null);
	const chase = useRef<Chase | null>(null);
	const frame = useRef(0);

	const boxOf = useCallback((): Box | null => {
		if (scroller === undefined) return list.current ? { el: list.current, page: false } : null;
		if (scroller) return { el: scroller, page: false };
		if (typeof document === "undefined") return null;
		return {
			el: (document.scrollingElement ?? document.documentElement) as HTMLElement,
			page: true,
		};
	}, [scroller]);

	/** Where the list starts in the scroller's content, which no scroll moves. */
	const listTop = useCallback((box: Box): number => {
		const at = head.current;
		if (!at || !laidOut(at)) return 0;
		const origin = box.page ? 0 : box.el.getBoundingClientRect().top + box.el.clientTop;
		return at.getBoundingClientRect().top - origin + box.el.scrollTop;
	}, []);

	const readView = useCallback((): View | null => {
		const box = boxOf();
		if (!box) return null;
		const viewport = box.page ? window.innerHeight : box.el.clientHeight;
		return { offset: box.el.scrollTop - listTop(box), viewport };
	}, [boxOf, listTop]);

	/** Measure `which` of the mounted items. True when a height changed. */
	const measure = useCallback(
		(which: Iterable<string>): boolean => {
			let changed = false;
			for (const key of which) {
				const el = mounted.get(key);
				if (!el || !laidOut(el)) continue;
				if (!heights.set(key, el.getBoundingClientRect().height)) continue;
				changed = true;
				const i = live.current.index.get(key);
				if (i !== undefined) dirty.current = Math.min(dirty.current, i);
			}
			return changed;
		},
		[heights, mounted],
	);

	/**
	 * Read the view and render again when a height changed or the range it
	 * gives is not the one mounted. `sync` commits before the frame paints,
	 * for a scroll or a resize the browser delivered outside React.
	 */
	const refresh = useCallback(
		(changed: boolean, sync: boolean) => {
			const v = readView();
			if (!v) return;
			const { sums, shown, overscan } = live.current;
			if (!changed) {
				const next = range(sums, v.offset, v.viewport, Math.max(0, overscan) * v.viewport);
				if (next.start === shown.start && next.end === shown.end) return;
			}
			const update = () =>
				setState((s) => ({ view: v, version: changed ? s.version + 1 : s.version }));
			if (sync) flushSync(update);
			else update();
		},
		[readView],
	);

	const track = useCallback(
		(key: string, el: HTMLElement | null) => {
			const was = mounted.get(key);
			if (was) observer.current?.unobserve(was);
			if (el) {
				mounted.set(key, el);
				fresh.add(key);
				observer.current?.observe(el);
			} else {
				mounted.delete(key);
				fresh.delete(key);
			}
		},
		[fresh, mounted],
	);

	/** Where `key`'s item starts in the scroller's content, and its height. */
	const placeOf = useCallback(
		(box: Box, key: string): { top: number; height: number } | null => {
			const el = mounted.get(key);
			if (el && laidOut(el)) {
				const r = el.getBoundingClientRect();
				const origin = box.page ? 0 : box.el.getBoundingClientRect().top + box.el.clientTop;
				return { top: r.top - origin + box.el.scrollTop, height: r.height };
			}
			const i = live.current.index.get(key);
			if (i === undefined) return null;
			return { top: listTop(box) + live.current.sums[i], height: heights.get(key) };
		},
		[heights, listTop, mounted],
	);

	/** Where the scroll goes to put `key` at `align`, clamped to what the scroller can reach. */
	const aim = useCallback(
		(box: Box, key: string, align: Chase["align"]): number | null => {
			const place = placeOf(box, key);
			if (!place) return null;
			const viewport = box.page ? window.innerHeight : box.el.clientHeight;
			const top = box.el.scrollTop;
			const end = place.top + place.height - viewport;
			let want = top;
			if (align === "start") want = place.top;
			else if (align === "end") want = end;
			else if (place.top < top) want = place.top;
			else if (place.top + place.height > top + viewport) want = Math.min(end, place.top);
			return Math.max(0, Math.min(want, box.el.scrollHeight - viewport));
		},
		[placeOf],
	);

	/** One frame of a `scrollToKey` settling. */
	const step = useCallback(() => {
		frame.current = 0;
		const c = chase.current;
		const box = boxOf();
		if (!c || !box || now() > c.until || !live.current.index.has(c.key)) {
			chase.current = null;
			return;
		}
		const top = box.el.scrollTop;
		if (c.smooth && top !== c.last) {
			c.last = top;
		} else {
			c.smooth = false;
			const want = aim(box, c.key, c.align);
			if (want === null) {
				chase.current = null;
				return;
			}
			if (Math.abs(want - top) > 1) {
				box.el.scrollTop = want;
				c.still = 0;
			} else if (mounted.has(c.key) && heights.has(c.key) && ++c.still >= 2) {
				chase.current = null;
				return;
			}
		}
		frame.current = requestAnimationFrame(step);
	}, [aim, boxOf, heights, mounted]);

	useImperativeHandle(
		handle,
		() => ({
			scrollToKey: (key, { align = "start", smooth = false } = {}) => {
				const k = String(key);
				const box = boxOf();
				if (!box || !live.current.index.has(k)) return false;
				const want = aim(box, k, align);
				if (want === null) return false;
				chase.current = {
					key: k,
					align,
					until: now() + SETTLE_MS,
					smooth,
					last: Number.NaN,
					still: 0,
				};
				if (smooth && typeof box.el.scrollTo === "function")
					box.el.scrollTo({ top: want, behavior: "smooth" });
				else box.el.scrollTop = want;
				refresh(false, false);
				if (!frame.current) frame.current = requestAnimationFrame(step);
				return true;
			},
		}),
		[aim, boxOf, refresh, step],
	);

	// The scroller: its scrolls, its size, the items' sizes, a person's hand.
	useLayoutEffect(() => {
		const box = boxOf();
		if (!box) return;
		const target: HTMLElement | Window = box.page ? window : box.el;
		const onScroll = () => refresh(false, true);
		const onResize = () => refresh(false, true);
		const letGo = () => {
			chase.current = null;
		};
		const ro =
			typeof ResizeObserver === "undefined"
				? null
				: new ResizeObserver((entries) => {
						const keys: string[] = [];
						for (const e of entries) {
							const key = (e.target as HTMLElement).dataset?.key;
							if (key !== undefined && mounted.get(key) === e.target) keys.push(key);
						}
						refresh(measure(keys), true);
					});
		observer.current = ro;
		if (ro) {
			for (const el of mounted.values()) ro.observe(el);
			if (!box.page) ro.observe(box.el);
		}
		target.addEventListener("scroll", onScroll, { passive: true });
		if (box.page) window.addEventListener("resize", onResize);
		for (const e of INPUTS) target.addEventListener(e, letGo, { passive: true });
		refresh(false, false);
		return () => {
			ro?.disconnect();
			observer.current = null;
			target.removeEventListener("scroll", onScroll);
			if (box.page) window.removeEventListener("resize", onResize);
			for (const e of INPUTS) target.removeEventListener(e, letGo);
		};
	}, [boxOf, measure, mounted, refresh]);

	useLayoutEffect(
		() => () => {
			if (frame.current) cancelAnimationFrame(frame.current);
			frame.current = 0;
			chase.current = null;
		},
		[],
	);

	// After every commit: tell the owner when the range, a spacer or a
	// height moved, then measure what just mounted and read the view again.
	// A change from either renders once more before paint.
	const laid = useRef<{ range: Range; version: number } | null>(null);
	useLayoutEffect(() => {
		const was = laid.current;
		laid.current = { range: shown, version: state.version };
		if (!was || was.version !== state.version || !sameRange(was.range, shown))
			live.current.onLayout?.();
		const changed = fresh.size > 0 && measure(fresh);
		fresh.clear();
		refresh(changed, false);
	});

	return (
		<div
			ref={setList}
			data-slot="windowed-list"
			className={cn(own && "min-h-0 overflow-y-auto", className)}
			{...rest}
		>
			<div ref={head} aria-hidden data-slot="windowed-spacer" style={{ height: shown.before }} />
			{keys.slice(shown.start, shown.end).map((key, j) => (
				<Item key={key} itemKey={key} track={track}>
					{children(key, shown.start + j)}
				</Item>
			))}
			<div aria-hidden data-slot="windowed-spacer" style={{ height: shown.after }} />
		</div>
	);
}
