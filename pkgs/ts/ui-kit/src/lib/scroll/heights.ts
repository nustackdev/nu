// Scroll heights: the math of a windowed list, kept by key.
//
// Every item is known by its key, and so is its height: measured while it is
// mounted, kept after it leaves (off screen it cannot change, so its last
// height holds), `estimate` for a key never measured. Where an item sits is
// the sum of the heights before it, nothing averaged, so an item mounted
// again lands where it was. Keys are compared as strings, like the item
// marker (./item.ts).
//
// Pure, no React, no DOM. `WindowedList`
// (../../components/layout/windowed-list.tsx) measures, mounts and draws.

import type { Key } from "react";

/** The items to mount, `start` up to `end`, and the room the rest take above and below. */
export type Range = { start: number; end: number; before: number; after: number };

/** Heights in px by key: measured ones, and `estimate` for the rest. */
export class Heights {
	/** The height of a key never measured. */
	estimate: number;
	private readonly measured = new Map<string, number>();

	constructor(estimate: number) {
		this.estimate = estimate;
	}

	/** The height of `key`: measured, else `estimate`. */
	get(key: Key): number {
		return this.measured.get(String(key)) ?? this.estimate;
	}

	/** Whether `key` has been measured. */
	has(key: Key): boolean {
		return this.measured.has(String(key));
	}

	/** Note `key` measured at `px`. True when that changed its height. */
	set(key: Key, px: number): boolean {
		const k = String(key);
		if (this.measured.get(k) === px) return false;
		this.measured.set(k, px);
		return true;
	}

	/** Forget every key not in `keys`. True when one was forgotten. */
	retain(keys: readonly Key[]): boolean {
		if (!this.measured.size) return false;
		const keep = new Set(keys.map(String));
		let dropped = false;
		for (const k of this.measured.keys()) {
			if (keep.has(k)) continue;
			this.measured.delete(k);
			dropped = true;
		}
		return dropped;
	}
}

/**
 * Where each of `keys` starts: `tops[i]` is the sum of the heights before
 * item `i`, `tops[keys.length]` the whole list's. Given `prev`, the sums of
 * a list whose keys and heights match these before `from`, the sums up to
 * `from` are taken from it and only the rest is added up again. O(n - from).
 */
export function tops(
	keys: readonly Key[],
	heights: Heights,
	prev?: Float64Array,
	from = 0,
): Float64Array {
	const n = keys.length;
	const out = new Float64Array(n + 1);
	let i = 0;
	if (prev && from > 0) {
		i = Math.min(from, n, prev.length - 1);
		out.set(prev.subarray(0, i + 1));
	}
	let at = out[i];
	for (; i < n; i++) {
		out[i] = at;
		at += heights.get(keys[i]);
	}
	out[n] = at;
	return out;
}

/**
 * The item `y` px down the list falls in: the last `i` with `tops[i] <= y`,
 * clamped to the list (0 before it, the last item past it, 0 for an empty
 * list). O(log n).
 */
export function indexAt(sums: Float64Array, y: number): number {
	const n = sums.length - 1;
	if (n <= 0) return 0;
	let lo = 0;
	let hi = n - 1;
	while (lo < hi) {
		const mid = (lo + hi + 1) >> 1;
		if (sums[mid] <= y) lo = mid;
		else hi = mid - 1;
	}
	return lo;
}

/**
 * The items overlapping `[offset - overscan, offset + viewport + overscan]`,
 * in px down the list, and the room the items left out take above and below.
 * An item touching the span's edge only does not overlap it. Past the end
 * the last item stays, so a list never mounts nothing while it holds keys.
 */
export function range(
	sums: Float64Array,
	offset: number,
	viewport: number,
	overscan: number,
): Range {
	const n = sums.length - 1;
	if (n <= 0) return { start: 0, end: 0, before: 0, after: 0 };
	const total = sums[n];
	const from = Math.max(0, offset - Math.max(0, overscan));
	const to = Math.max(from, offset + Math.max(0, viewport) + Math.max(0, overscan));
	let start: number;
	let end: number;
	if (from >= total) {
		start = n - 1;
		end = n;
	} else {
		// The last item starting at or above `from` ends below it.
		start = indexAt(sums, from);
		end = Math.max(start + 1, lowerBound(sums, to, start + 1, n));
	}
	return { start, end, before: sums[start], after: total - sums[end] };
}

/** The first `i` in `[lo, hi]` with `sums[i] >= y`, `hi` when none. */
function lowerBound(sums: Float64Array, y: number, lo: number, hi: number): number {
	while (lo < hi) {
		const mid = (lo + hi) >> 1;
		if (sums[mid] < y) lo = mid + 1;
		else hi = mid;
	}
	return lo;
}
