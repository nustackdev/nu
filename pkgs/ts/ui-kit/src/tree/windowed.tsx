// WindowedChildren: a node's children drawn as a windowed list.
//
// For a collection that can grow to thousands of children (a feed, a log, a
// result list). The count is read with `useChildCount` and the drawn keys
// with `useChildWindow`, so neither a scroll nor a change of the children
// ever reads the whole child list: with a keyed order both cost the window.
// Each child draws in its own `NodeView`, keyed by its segment, so a child
// keeps its state while the window moves past others.
//
// Column and List draw through `NodeChildren` and stay that way: their per
// child layout (grow, basis, sticky, dividers, list numbering) assumes every
// child is in the box. A type that holds a long collection draws its body
// with this instead.

import type { Path } from "@nustackdev/ui-core";
import type { ComponentType } from "react";
import { Windowed, WindowedItem, type WindowedProps } from "../components/layout/windowed-list";
import type { ListWindow } from "../lib/window";
import { useChildCount, useChildWindow } from "./hooks";
import { type CellProps, NodeView } from "./NodeView";

export interface WindowedChildrenProps extends Omit<WindowedProps, "count"> {
	path: Path;
	/** What each child is wrapped in, inside its measured box. */
	cell?: ComponentType<CellProps>;
	/** Draw positioned children in index order (see `useChildren`). */
	indexed?: boolean;
}

export function WindowedChildren({ path, cell, indexed = false, ...rest }: WindowedChildrenProps) {
	const count = useChildCount(path);
	return (
		<Windowed count={count} {...rest}>
			{(win) => <ChildWindow path={path} win={win} cell={cell} indexed={indexed} />}
		</Windowed>
	);
}

// Its own component so the window read redraws with the window, not the box.
function ChildWindow({
	path,
	win,
	cell: Cell,
	indexed,
}: {
	path: Path;
	win: ListWindow;
	cell?: ComponentType<CellProps>;
	indexed: boolean;
}) {
	const segments = useChildWindow(path, win.start, win.end, indexed);
	return segments.map((segment, i) => {
		const child = [...path, segment];
		const view = <NodeView path={child} />;
		return (
			<WindowedItem key={segment} index={win.start + i} measure={win.measure}>
				{Cell ? <Cell path={child}>{view}</Cell> : view}
			</WindowedItem>
		);
	});
}
