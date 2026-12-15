// Windowed: the index based window box, kept only for the tree's
// `WindowedChildren` (../../tree/windowed.tsx) until it moves onto
// `WindowedList` (./windowed-list.tsx). Gone once nothing reads it.
//
// It draws the items in view (plus `overscan` on each side) between two
// spacers that stand in for the rest, placed by the mean measured size
// (see lib/window.ts). With no `scroller` the box scrolls itself; `null`
// follows the page.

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
