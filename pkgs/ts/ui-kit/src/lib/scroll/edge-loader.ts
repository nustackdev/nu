// useEdgeLoader: ask for more when the view comes near an edge.
//
// Fires `onNearEdge("start" | "end")` when the view is within `threshold`
// viewports of that edge of the scroller's content. One request in flight
// per edge: the edge is free again when its key changes (`startKey`,
// `endKey`: the batch landed) or when it is exhausted. On a free edge the
// distance is read again on the next frame, so a list shorter than the
// threshold keeps filling until it is not. A batch that lands anchored
// (./anchor.ts) leaves the view a batch away from the edge, so the loader
// stays quiet until the person scrolls again.
//
// STUB: the types are the contract; the hook does nothing yet.

import type * as React from "react";

/** An edge of a scroller's content: its top or its bottom. */
export type Edge = "start" | "end";

export interface EdgeLoaderOptions {
	/** Asked once per batch, per edge. */
	onNearEdge: (edge: Edge) => void;
	/** The first key held. Its change frees the start edge. */
	startKey: React.Key | null;
	/** The last key held. Its change frees the end edge. */
	endKey: React.Key | null;
	/** How near counts as near, in viewports. Default 1. */
	threshold?: number;
	/** An exhausted edge never asks; turned back off it is free. */
	exhausted?: Readonly<Partial<Record<Edge, boolean>>>;
	/** Off: never asks. Default true. */
	enabled?: boolean;
}

/** What `useEdgeLoader` hands back. */
export interface EdgeLoader {
	/** Whether each edge has a request in flight. */
	pending: Readonly<Record<Edge, boolean>>;
}

/** How far, in px, the view is from each edge of `scroller`'s content. */
export function edgeDistances(scroller: HTMLElement): Record<Edge, number> {
	const top = scroller.scrollTop;
	return {
		start: Math.max(0, top),
		end: Math.max(0, scroller.scrollHeight - top - scroller.clientHeight),
	};
}

const IDLE: EdgeLoader = { pending: { start: false, end: false } };

/** Asks for more at whichever edge of `scroller` the view comes near. */
export function useEdgeLoader(
	_scroller: HTMLElement | null,
	_options: EdgeLoaderOptions,
): EdgeLoader {
	return IDLE;
}
