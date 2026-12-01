// Pager: full-width pages you swipe through (ViewPager, a paged scroll view).
// Each page scrolls up and down inside itself; the pager moves sideways.
//
//   <Pager index={i} onIndexChange={setI} locked={editing} label="Desk">
//     {panes.map((p) => <PagerPage key={p.id}>…</PagerPage>)}
//   </Pager>
//
// The paging is the browser's own sideways scroll with snapping, one page a
// snap, so the swipe has the platform's own feel and fling. The browser
// locks a drag to the axis it starts on, so reading down a page never turns
// it and a swipe never scrolls the page.
//
// Controlled: `index` is the page on screen and `onIndexChange` hears where a
// swipe settles (on `scrollend`, or once the scroll has been still a moment
// where that event is missing). `onIndexPreview` hears the page the scroll
// stands nearest while it still moves, each time that changes, for a live
// "2/5" that follows the finger. A new `index` slides its page on screen, at
// once the first time. A turned phone or a resized pane keeps the page it
// was on (only a new width moves pages; the browser bars coming and going
// change the height).
//
// Pages are drawn lazily: the page in view and one on each side, around the
// settled page, the one the scroll passes and the one asked for
// (./pager-model.ts). The rest keep their place as an empty box, so a long
// pager stays cheap. Only the settled page is live: the others are inert,
// out of the tab order and away from a screen reader.
//
// `locked` holds it on its page (a mode owns the screen): no swipe, no keys.
// There is no indicator by default, the app says where you are (an AppBar
// subtitle, "2/5"); `indicator="dots"` draws dots under the pages.
//
// Keyboard and screen reader: the pager is a labelled region, each page a
// group named "page n of m". The scroller takes focus, and on it the arrows
// step a page, Home and End go to the ends; a key inside a page is the
// page's own.
//
// Design refs:
//   language/mobile.md  §layout (one screen at a time on the phone)
//   motion.md           smooth scroll, none under reduced motion

import type * as React from "react";
import {
	Children,
	isValidElement,
	useCallback,
	useEffect,
	useLayoutEffect,
	useRef,
	useState,
} from "react";

import { cn } from "../../lib/utils";
import { clampPage, pageAt, pageDrawn, pageForKey, pageLabel } from "./pager-model";

/** How long a scroll stays still before its page counts as settled, where `scrollend` is missing. */
const SETTLE_MS = 120;

function reducedMotion(): boolean {
	return (
		typeof window !== "undefined" &&
		typeof window.matchMedia === "function" &&
		window.matchMedia("(prefers-reduced-motion: reduce)").matches
	);
}

export interface PagerProps
	extends Omit<React.HTMLAttributes<HTMLElement>, "onChange" | "onKeyDown"> {
	/** Keys on the scroller, before the pager's own. */
	onKeyDown?: React.KeyboardEventHandler<HTMLDivElement>;
	/** The page on screen. */
	index: number;
	/** Where a swipe or a key settled. */
	onIndexChange: (index: number) => void;
	/** The page the scroll stands nearest while it moves, each time that changes. */
	onIndexPreview?: (index: number) => void;
	/** Hold on the page: no swipe, no keys. */
	locked?: boolean;
	/** The pager's accessible name. */
	label: string;
	/** Dots under the pages. None by default. */
	indicator?: "dots";
}

function Pager({
	index,
	onIndexChange,
	onIndexPreview,
	locked = false,
	label,
	indicator,
	className,
	children,
	onKeyDown: onKeyDownProp,
	...props
}: PagerProps) {
	const pages = Children.toArray(children).filter(isValidElement);
	const count = pages.length;
	const want = clampPage(index, count);

	const scroller = useRef<HTMLDivElement | null>(null);
	// The page the scroll stands on now, live while a swipe moves.
	const [live, setLive] = useState(want);
	// The page the scroll last came to rest on.
	const [settled, setSettled] = useState(want);
	const latest = useRef({ want, count, onIndexChange, onIndexPreview });
	latest.current = { want, count, onIndexChange, onIndexPreview };
	const settledRef = useRef(settled);
	settledRef.current = settled;
	const drawn = useRef(false);

	const scrollTo = useCallback((at: number, smooth: boolean) => {
		const el = scroller.current;
		if (!el || typeof el.scrollTo !== "function") return;
		const left = at * el.clientWidth;
		if (Math.abs(el.scrollLeft - left) < 1) return;
		el.scrollTo({ left, behavior: smooth && !reducedMotion() ? "smooth" : "instant" });
	}, []);

	// The page asked for on screen: at once the first time, then sliding over.
	useLayoutEffect(() => {
		scrollTo(want, drawn.current);
		drawn.current = true;
		setSettled(want);
	}, [want, scrollTo]);

	// The swipe: live as it moves, reported where it settles.
	useEffect(() => {
		const el = scroller.current;
		if (!el) return;
		let timer = 0;
		// The page last previewed, so a preview is heard once a page.
		let previewed = -1;
		const at = () => pageAt(el.scrollLeft, el.clientWidth, latest.current.count);
		const preview = (page: number) => {
			setLive(page);
			if (page === previewed) return;
			previewed = page;
			latest.current.onIndexPreview?.(page);
		};
		const settle = () => {
			window.clearTimeout(timer);
			const page = at();
			preview(page);
			setSettled(page);
			if (page !== latest.current.want) latest.current.onIndexChange(page);
		};
		const onScroll = () => {
			preview(at());
			window.clearTimeout(timer);
			timer = window.setTimeout(settle, SETTLE_MS);
		};
		el.addEventListener("scroll", onScroll, { passive: true });
		el.addEventListener("scrollend", settle);
		return () => {
			window.clearTimeout(timer);
			el.removeEventListener("scroll", onScroll);
			el.removeEventListener("scrollend", settle);
		};
	}, []);

	// A turned phone or a resized pane: the page it was on stays on screen.
	useEffect(() => {
		const el = scroller.current;
		if (!el || typeof ResizeObserver === "undefined") return;
		let width = el.clientWidth;
		const keep = new ResizeObserver(() => {
			if (el.clientWidth === width) return;
			width = el.clientWidth;
			scrollTo(settledRef.current, false);
		});
		keep.observe(el);
		return () => keep.disconnect();
	}, [scrollTo]);

	const onKeyDown = (e: React.KeyboardEvent<HTMLDivElement>) => {
		onKeyDownProp?.(e);
		if (e.defaultPrevented || locked || e.target !== e.currentTarget) return;
		if (e.altKey || e.ctrlKey || e.metaKey || e.shiftKey) return;
		const next = pageForKey(e.key, want, count);
		if (next === null) return;
		e.preventDefault();
		onIndexChange(next);
	};

	const near = [want, live, settled];

	return (
		<section
			aria-label={label}
			data-slot="pager"
			data-locked={locked ? "true" : undefined}
			className={cn("relative flex min-h-0 min-w-0 flex-1 flex-col", className)}
			{...props}
		>
			{/* biome-ignore lint/a11y/noStaticElementInteractions: the scroller owns its arrow keys, a focusable surface */}
			<div
				ref={scroller}
				// biome-ignore lint/a11y/noNoninteractiveTabindex: a scroller takes focus so the keys can page it.
				tabIndex={0}
				data-slot="pager-scroller"
				onKeyDown={onKeyDown}
				className={cn(
					"flex min-h-0 min-w-0 flex-1 snap-x snap-mandatory overflow-y-hidden overscroll-x-contain",
					"scrollbar-none outline-hidden",
					"focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-inset",
					locked ? "overflow-x-hidden" : "overflow-x-auto",
				)}
			>
				{pages.map((page, i) => (
					// biome-ignore lint/a11y/useSemanticElements: a page named "page n of m", not a form section with a legend.
					<div
						key={page.key ?? i}
						role="group"
						aria-label={pageLabel(i, count)}
						data-slot="pager-frame"
						data-page={i}
						inert={i !== settled}
						className="flex h-full w-full min-w-0 shrink-0 snap-start snap-always"
					>
						{pageDrawn(i, near) ? page : null}
					</div>
				))}
			</div>
			{indicator === "dots" && count > 1 ? (
				<div
					aria-hidden="true"
					data-slot="pager-dots"
					className="flex shrink-0 items-center justify-center gap-1.5 py-2"
				>
					{pages.map((page, i) => (
						<span
							key={page.key ?? i}
							data-current={i === live ? "true" : undefined}
							className={cn(
								"size-1.5 rounded-full transition-colors duration-fast ease-out",
								i === live ? "bg-text-primary" : "bg-border-strong",
							)}
						/>
					))}
				</div>
			) : null}
		</section>
	);
}

/** One page: the pager's full width and height, scrolling up and down inside itself. */
function PagerPage({ className, ...props }: React.HTMLAttributes<HTMLDivElement>) {
	return (
		<div
			data-slot="pager-page"
			className={cn(
				"flex min-h-0 min-w-0 flex-1 flex-col overflow-x-hidden overflow-y-auto overscroll-y-contain",
				className,
			)}
			{...props}
		/>
	);
}

export { Pager, PagerPage };
