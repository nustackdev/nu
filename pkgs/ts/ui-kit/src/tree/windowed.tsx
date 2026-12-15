// WindowedChildren: a node's children drawn as a windowed list.
//
// For a collection that can grow to thousands of children (a feed, a log, a
// result list). The children are `WindowedList`'s keys
// (../components/layout/windowed-list.tsx), so heights are kept per child
// and a child mounts only near the view. Reading the keys costs the whole
// child list per change of the children (`useChildren`); a scroll reads
// nothing from the store. Each child draws in its own `NodeView`, keyed by
// its segment, so a child keeps its state while the window moves past
// others, and its item box carries the segment as `data-key`, which is how
// `useScrollAnchor` finds it.
//
// Column and List draw through `NodeChildren` and stay that way: their per
// child layout (grow, basis, sticky, dividers, list numbering) assumes every
// child is in the box. A type that holds a long collection draws its body
// with this instead.

import type { Path } from "@nustackdev/ui-core";
import type { ComponentType } from "react";
import { WindowedList, type WindowedListProps } from "../components/layout/windowed-list";
import { useChildren } from "./hooks";
import { type CellProps, NodeView } from "./NodeView";

export interface WindowedChildrenProps
	extends Omit<WindowedListProps<string>, "keys" | "children"> {
	path: Path;
	/** What each child is wrapped in, inside its measured box. */
	cell?: ComponentType<CellProps>;
	/** Draw positioned children in index order (see `useChildren`). */
	indexed?: boolean;
}

export function WindowedChildren({
	path,
	cell: Cell,
	indexed = false,
	...rest
}: WindowedChildrenProps) {
	const segments = useChildren(path, indexed);
	return (
		<WindowedList keys={segments} {...rest}>
			{(segment) => {
				const child = [...path, segment];
				const view = <NodeView path={child} />;
				return Cell ? <Cell path={child}>{view}</Cell> : view;
			}}
		</WindowedList>
	);
}
