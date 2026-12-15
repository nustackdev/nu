// WindowedList primitive: a long list that mounts only what is near the view.
//
// Give it the keys, in order, and how to draw the item of a key. Heights are
// kept per key: measured while an item is mounted (every change of its
// size), kept after it leaves, `estimate` for a key never mounted. Where an
// item sits is the sum of the heights before it. Mounted are the items
// overlapping the viewport plus `overscan` viewports on each side, in
// normal flow between two spacers that stand in for the rest. A gap between
// items goes inside each item (padding), so a measured height holds it.
//
// Each item sits in a box marked with its key (`data-key`,
// ../../lib/scroll/item.ts), which is how `useScrollAnchor` finds it. It
// knows nothing about loading or anchoring: compose `useScrollAnchor` and
// `useEdgeLoader` on the same scroller, and hand the anchor's `correct` to
// `onLayout` so a range change gets its pass in the same frame.
//
// With no `scroller` the list is its own scroll box and needs a height from
// its parent or `className`; with one it sits inside it and follows its
// scrolling. `null`: the page scrolls.
//
// STUB: draws every key plainly; the types are the contract.

import type * as React from "react";
import { useImperativeHandle, useRef } from "react";
import { itemKeyProps } from "../../lib/scroll/item";
import { cn } from "../../lib/utils";

/** Where `scrollToKey` puts the item: at the viewport's top, its bottom, or just into view. */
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
	/** Called in a layout effect after a commit that moved the mounted range or a spacer. */
	onLayout?: () => void;
}

/** A list of items by key that mounts only those near the view. */
export function WindowedList<K extends React.Key>({
	keys,
	children,
	estimate: _estimate,
	overscan: _overscan,
	scroller,
	handle,
	onLayout: _onLayout,
	className,
	...rest
}: WindowedListProps<K>) {
	const box = useRef<HTMLDivElement | null>(null);
	useImperativeHandle(
		handle,
		() => ({
			scrollToKey: (key, options = {}) => {
				const el = box.current?.querySelector<HTMLElement>(
					`[data-key="${CSS.escape(String(key))}"]`,
				);
				if (!el) return false;
				el.scrollIntoView?.({
					block: options.align ?? "nearest",
					behavior: options.smooth ? "smooth" : "auto",
				});
				return true;
			},
		}),
		[],
	);
	return (
		<div
			ref={box}
			data-slot="windowed-list"
			className={cn(scroller === undefined && "min-h-0 overflow-y-auto", className)}
			{...rest}
		>
			{keys.map((key, i) => (
				<div key={key} data-slot="windowed-item" {...itemKeyProps(key)}>
					{children(key, i)}
				</div>
			))}
		</div>
	);
}
