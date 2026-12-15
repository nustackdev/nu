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
// The distances are read at most once a frame: on `scroll`, on a size change
// of the scroller or of anything it holds directly, and after a key or an
// exhausted flag changes. An empty list (a null key) is near at that edge
// whatever its geometry says. A box with no height (hidden, not laid out)
// is near nowhere else: no distance means anything there.
//
// It knows nothing of windowing or anchoring: it reads the box and the two
// keys, nothing more.

import type * as React from "react";
import { useEffect, useRef, useState } from "react";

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

const EDGES: readonly Edge[] = ["start", "end"];
const IDLE: Readonly<Record<Edge, boolean>> = { start: false, end: false };

/** How far, in px, the view is from each edge of `scroller`'s content. */
export function edgeDistances(scroller: HTMLElement): Record<Edge, number> {
	const top = scroller.scrollTop;
	return {
		start: Math.max(0, top),
		end: Math.max(0, scroller.scrollHeight - top - scroller.clientHeight),
	};
}

/** Keys compare as strings, as the item marker writes them (./item.ts). */
const keyOf = (key: React.Key | null): string | null => (key == null ? null : String(key));

/** A state update to what is in flight now, keeping the old object when nothing changed. */
const mirror =
	(now: Record<Edge, boolean>) =>
	(was: Readonly<Record<Edge, boolean>>): Readonly<Record<Edge, boolean>> =>
		was.start === now.start && was.end === now.end ? was : { ...now };

/** Asks for more at whichever edge of `scroller` the view comes near. */
export function useEdgeLoader(
	scroller: HTMLElement | null,
	options: EdgeLoaderOptions,
): EdgeLoader {
	const { onNearEdge, threshold = 1, enabled = true } = options;
	const startKey = keyOf(options.startKey);
	const endKey = keyOf(options.endKey);
	const startDone = options.exhausted?.start === true;
	const endDone = options.exhausted?.end === true;

	const [pending, setPending] = useState<Readonly<Record<Edge, boolean>>>(IDLE);
	// The truth the frame reads; `pending` above mirrors it for render.
	const inFlight = useRef<Record<Edge, boolean>>({ start: false, end: false });
	const call = useRef(onNearEdge);
	call.current = onNearEdge;
	// What a read needs, fresh at every render, so the listeners never re-subscribe for it.
	const state = useRef({ threshold, startKey, endKey, startDone, endDone });
	state.current = { threshold, startKey, endKey, startDone, endDone };
	// Asks for a read on the next frame; set while subscribed.
	const schedule = useRef<() => void>(() => {});

	// Free an edge whose batch landed or which ran out, then read again.
	const landed = useRef({ startKey, endKey, startDone, endDone });
	useEffect(() => {
		const was = landed.current;
		landed.current = { startKey, endKey, startDone, endDone };
		let freed = false;
		if (was.startKey !== startKey || was.startDone !== startDone) {
			freed ||= inFlight.current.start;
			inFlight.current.start = false;
		}
		if (was.endKey !== endKey || was.endDone !== endDone) {
			freed ||= inFlight.current.end;
			inFlight.current.end = false;
		}
		if (freed) setPending(mirror(inFlight.current));
		schedule.current();
	}, [startKey, endKey, startDone, endDone]);

	// Watch the box: a read once a frame on scroll and on a size change.
	useEffect(() => {
		if (!scroller || !enabled) return;
		const el = scroller;

		const read = () => {
			const s = state.current;
			const viewport = el.clientHeight;
			const far = edgeDistances(el);
			const near = s.threshold * viewport;
			let fired = false;
			for (const edge of EDGES) {
				const key = edge === "start" ? s.startKey : s.endKey;
				const done = edge === "start" ? s.startDone : s.endDone;
				if (inFlight.current[edge] || done) continue;
				const close = key === null || (viewport > 0 && far[edge] <= near);
				if (!close) continue;
				inFlight.current[edge] = true;
				fired = true;
				call.current(edge);
			}
			if (fired) setPending(mirror(inFlight.current));
		};

		let frame = 0;
		const next = () => {
			if (frame) return;
			frame = requestAnimationFrame(() => {
				frame = 0;
				read();
			});
		};
		schedule.current = next;

		// The scroller and what it holds directly: content growing changes one of them.
		const sizes = typeof ResizeObserver === "undefined" ? null : new ResizeObserver(next);
		const observe = () => {
			if (!sizes) return;
			sizes.disconnect();
			sizes.observe(el);
			for (const child of Array.from(el.children)) sizes.observe(child);
		};
		const children =
			typeof MutationObserver === "undefined"
				? null
				: new MutationObserver(() => {
						observe();
						next();
					});
		observe();
		children?.observe(el, { childList: true });
		el.addEventListener("scroll", next, { passive: true });
		next();

		return () => {
			schedule.current = () => {};
			if (frame) cancelAnimationFrame(frame);
			el.removeEventListener("scroll", next);
			sizes?.disconnect();
			children?.disconnect();
		};
	}, [scroller, enabled]);

	return { pending };
}
