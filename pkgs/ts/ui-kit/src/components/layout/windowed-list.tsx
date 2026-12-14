// WindowedList primitive: a long list that draws only what is on screen.
//
// Give it how many items there are and how to draw item `i`; it draws the
// ones in view (plus `overscan` on each side) between two spacers that stand
// in for the rest. The cost of a scroll or a render is the window, not the
// list (see lib/window.ts). Knows nothing about what the items are: the
// caller maps an index to a key and a drawing. `Windowed` is the box alone,
// for a caller that reads the window's items itself (the tree's
// `WindowedChildren` reads only the children in the window).
//
// With no `scroller` the list is its own scroll box and needs a height from
// its parent or `className`; with one (a ScrollArea's viewport, a page
// region) it sits inside it and follows its scrolling. `null` follows the
// page.

import type * as React from "react";
import { useState } from "react";
import { cn } from "../../lib/utils";
import { type ListWindow, useWindow } from "../../lib/window";

/** The box a window draws in: how many items, and where it scrolls. */
export interface WindowedProps extends Omit<React.ComponentProps<"div">, "children"> {
	/** How many items there are. */
	count: number;
	/** The element that scrolls. Unset: the list scrolls itself. `null`: the page scrolls. */
	scroller?: HTMLElement | null;
	/** A first guess at an item's height in px, until some are measured. */
	estimateSize?: number;
	/** Items drawn past each edge of the viewport. */
	overscan?: number;
}

/**
 * The scroll box and spacers of a windowed list, drawing what `children`
 * makes of the window between them. Each drawn item puts `measure` on its
 * outer element. A component that reads its items from a store renders
 * one inside `children`, so it reads the window and nothing past it.
 */
export function Windowed({
	count,
	scroller,
	estimateSize,
	overscan,
	className,
	children,
	...rest
}: WindowedProps & { children: (win: ListWindow) => React.ReactNode }) {
	const [list, setList] = useState<HTMLDivElement | null>(null);
	const own = scroller === undefined;
	const win = useWindow({
		count,
		list,
		scroller: own ? list : scroller,
		estimateSize,
		overscan,
	});
	return (
		<div
			ref={setList}
			data-slot="windowed-list"
			className={cn(own && "min-h-0 overflow-y-auto", className)}
			{...rest}
		>
			<div aria-hidden style={{ height: win.before }} />
			{children(win)}
			<div aria-hidden style={{ height: win.after }} />
		</div>
	);
}

/** One drawn item's box: measured, and marked with its place in the list. */
export function WindowedItem({
	index,
	measure,
	children,
}: {
	index: number;
	measure: ListWindow["measure"];
	children: React.ReactNode;
}) {
	return (
		<div ref={measure} data-index={index} data-slot="windowed-item">
			{children}
		</div>
	);
}

export interface WindowedListProps extends WindowedProps {
	/** A stable key for item `index`, so an item keeps its state as the window moves. */
	itemKey: (index: number) => React.Key;
	/** Draws item `index`. */
	renderItem: (index: number) => React.ReactNode;
}

/** A windowed list of items by index: the caller maps an index to a key and a drawing. */
export function WindowedList({ itemKey, renderItem, ...rest }: WindowedListProps) {
	return (
		<Windowed {...rest}>
			{(win) => {
				const items: React.ReactNode[] = [];
				for (let i = win.start; i < win.end; i++) {
					items.push(
						<WindowedItem key={itemKey(i)} index={i} measure={win.measure}>
							{renderItem(i)}
						</WindowedItem>,
					);
				}
				return items;
			}}
		</Windowed>
	);
}
