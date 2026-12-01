// Waiting without flashing.
//
// Something that lands quickly should never show a placeholder for a frame
// and then snap to the real thing. So a placeholder waits: nothing at first,
// the placeholder only once the wait has run past SKELETON_DELAY_MS. While it
// waits it still takes its room, so nothing moves when it shows.
//
// One exception. When one skeleton goes and another comes straight after it
// (a page's skeleton handing over to a pane's as the first data lands), the
// second shows at once, or the handover would blink through the blank wait.
// Every waiting skeleton that showed notes when it left; one that mounts
// within HANDOFF_MS of that skips its wait.

import { useEffect, useState } from "react";

/** How long a load may take before its skeleton stands in. */
export const SKELETON_DELAY_MS = 300;

/** How soon after one skeleton leaves the next one skips its wait. */
export const HANDOFF_MS = 150;

let skeletonLeft = Number.NEGATIVE_INFINITY;

/** Whether a skeleton mounting at `now` takes over from one that left at `left`. */
export function isHandoff(now: number, left: number): boolean {
	return now - left < HANDOFF_MS;
}

/** True once `active` has held for `ms` without a break. False while it is off. */
export function useAfter(active: boolean, ms: number): boolean {
	const [done, setDone] = useState(false);
	useEffect(() => {
		setDone(false);
		if (!active || ms <= 0) return;
		const timer = setTimeout(() => setDone(true), ms);
		return () => clearTimeout(timer);
	}, [active, ms]);
	return active && (ms <= 0 || done);
}

/**
 * Whether a skeleton mounted now may show yet: after `ms` (SKELETON_DELAY_MS
 * by default), or at once when it takes over from another. A skeleton drawn
 * from many pieces asks once, for all of them.
 */
export function useSkeletonDelay(ms: number = SKELETON_DELAY_MS): boolean {
	const [handoff] = useState(() => isHandoff(performance.now(), skeletonLeft));
	const shown = useAfter(!handoff, ms) || handoff;
	useEffect(() => {
		if (!shown) return;
		return () => {
			skeletonLeft = performance.now();
		};
	}, [shown]);
	return shown;
}
