// WindowedList primitive: a long list that draws only what is on screen.
//
// Give it how many items there are and how to draw item `i`; it draws the
// ones in view (plus `overscan` on each side) between two spacers that stand
// in for the rest. The cost of a scroll or a render is the window, not the
// list (see lib/window.ts). Knows nothing about what the items are: the
// caller maps an index to a key and a drawing.
//
// With no `scroller` the list is its own scroll box and needs a height from
// its parent or `className`; with one (a ScrollArea's viewport, a page
// region) it sits inside it and follows its scrolling. `null` follows the
// page.

import type * as React from "react";
import { useState } from "react";
import { cn } from "../../lib/utils";
import { useWindow } from "../../lib/window";

export interface WindowedListProps extends Omit<React.ComponentProps<"div">, "children"> {
	/** How many items there are. */
	count: number;
	/** A stable key for item `index`, so an item keeps its state as the window moves. */
	itemKey: (index: number) => React.Key;
	/** Draws item `index`. */
	renderItem: (index: number) => React.ReactNode;
	/** The element that scrolls. Unset: the list scrolls itself. `null`: the page scrolls. */
	scroller?: HTMLElement | null;
	/** A first guess at an item's height in px, until some are measured. */
	estimateSize?: number;
	/** Items drawn past each edge of the viewport. */
	overscan?: number;
}

export function WindowedList({
	count,
	itemKey,
	renderItem,
	scroller,
	estimateSize,
	overscan,
	className,
	...rest
}: WindowedListProps) {
	const [list, setList] = useState<HTMLDivElement | null>(null);
	const own = scroller === undefined;
	const win = useWindow({
		count,
		list,
		scroller: own ? list : scroller,
		estimateSize,
		overscan,
	});
	const items: React.ReactNode[] = [];
	for (let i = win.start; i < win.end; i++) {
		items.push(
			<div key={itemKey(i)} ref={win.measure} data-index={i} data-slot="windowed-item">
				{renderItem(i)}
			</div>,
		);
	}
	return (
		<div
			ref={setList}
			data-slot="windowed-list"
			className={cn(own && "min-h-0 overflow-y-auto", className)}
			{...rest}
		>
			<div aria-hidden style={{ height: win.before }} />
			{items}
			<div aria-hidden style={{ height: win.after }} />
		</div>
	);
}
