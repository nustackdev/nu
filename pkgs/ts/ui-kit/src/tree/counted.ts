// Keys counted by their users, told upstream only when one turns on or off.
//
// Many parts of a page can want the same thing from the server (a row, a
// feed) at once. Each `hold`s its key while it needs it and lets go when it
// is done; upstream hears of the key once: when it gets its first user
// (`on`) and when it loses its last (`off`). Two users of one key are one
// key there.
//
// What moved gathers for `wait` ms and goes in one `send`, in the order the
// keys first moved since the last flush, so a burst of mounts costs one
// send. A key held and let go inside one wait owes nothing: what goes is
// the change against what upstream was last told, never the steps. A send
// that cannot go out (returns false: no session, nobody listening) keeps
// what it owes for the next flush. `resend` forgets what was told, for a new
// session that heard nothing: every held key goes again as `on`.

import { useEffect } from "react";

/** One key's change: its first user came (`on`), or its last one left. */
export type KeyMove = { key: string; on: boolean };

export type CountedKeys = {
	/** Count one user of `key`. Returns its release, which acts once. */
	hold(key: string): () => void;
	/** How many users `key` has now. */
	users(key: string): number;
	/** Every key with a user, in no set order. */
	held(): string[];
	/** Send what moved now, without waiting. */
	flush(): void;
	/** Forget what was told: every held key goes again as `on`, now. */
	resend(): void;
	/** Forget everything, users included, sending nothing. For tests. */
	reset(): void;
};

/** How long moves gather before they go, in ms, unless told otherwise. */
export const COUNTED_WAIT_MS = 30;

/**
 * Keys counted per user, their moves sent through `send` after `wait` ms.
 * `send` gets the moves in order and says whether they went out; false keeps
 * them owed.
 */
export function countedKeys(
	send: (moves: KeyMove[]) => boolean,
	wait: number = COUNTED_WAIT_MS,
): CountedKeys {
	const counts = new Map<string, number>();
	/** The keys upstream was told are on. */
	const told = new Set<string>();
	/** The keys that moved since the last flush, in the order they first did. */
	const dirty = new Set<string>();
	let timer: ReturnType<typeof setTimeout> | null = null;

	const flush = () => {
		if (timer !== null) clearTimeout(timer);
		timer = null;
		if (!dirty.size) return;
		const moves: KeyMove[] = [];
		for (const key of dirty) {
			const on = (counts.get(key) ?? 0) > 0;
			if (on !== told.has(key)) moves.push({ key, on });
		}
		if (moves.length && !send(moves)) return;
		for (const { key, on } of moves) {
			if (on) told.add(key);
			else told.delete(key);
		}
		dirty.clear();
	};

	const touch = (key: string) => {
		dirty.add(key);
		if (timer === null) timer = setTimeout(flush, wait);
	};

	return {
		hold(key) {
			counts.set(key, (counts.get(key) ?? 0) + 1);
			touch(key);
			let released = false;
			return () => {
				if (released) return;
				released = true;
				const n = (counts.get(key) ?? 0) - 1;
				if (n > 0) counts.set(key, n);
				else counts.delete(key);
				touch(key);
			};
		},
		users: (key) => counts.get(key) ?? 0,
		held: () => [...counts.keys()],
		flush,
		resend() {
			told.clear();
			for (const key of counts.keys()) dirty.add(key);
			flush();
		},
		reset() {
			if (timer !== null) clearTimeout(timer);
			timer = null;
			counts.clear();
			told.clear();
			dirty.clear();
		},
	};
}

/** Hold `key` in `keys` while the caller is mounted and the key is not null. */
export function useHeldKey(keys: CountedKeys, key: string | null | undefined): void {
	useEffect(() => (key ? keys.hold(key) : undefined), [keys, key]);
}
