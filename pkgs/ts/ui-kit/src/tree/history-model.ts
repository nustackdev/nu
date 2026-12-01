// History's decisions, React-free and window-free, so ./history.ts and the
// tests share them: when two entry states are the same, the back trail, and
// the marks an entry carries.
//
// The back trail answers "would a back stay inside the app". The browser
// does not say: its history length counts entries of other sites and entries
// ahead of this one, and a deep link or a fresh load stands on an entry with
// nothing of the app under it. So the page keeps its own trail: the entries
// it has stood on since it loaded, and where it stands along them. A push
// adds one after where it stands (dropping what was ahead, as the browser
// does), a replace swaps the one it stands on, a pop lands on the nearest
// neighbour it matches. A pop it cannot place (a jump past what it saw, an
// entry from before a reload) starts the trail over there, so back is not
// offered until the next push. Erring that way leaves the browser's own back,
// never an in-app back that leaves the app.
//
// A mark is a state carried by a history entry instead of a flag: "the
// sidebar is open", "editing plane p". The marks live together under one key
// of the entry's state (MARKS_KEY), beside whatever else the state holds, so
// the kit can find and drop them all without knowing their names.

/** Structural equality for structured-clone-safe values, by identity for the rest. */
export function sameState(a: unknown, b: unknown): boolean {
	if (Object.is(a, b)) return true;
	if (a == null || b == null) return (a ?? null) === (b ?? null);
	if (typeof a !== "object" || typeof b !== "object") return false;
	if (Array.isArray(a)) {
		if (!Array.isArray(b) || a.length !== b.length) return false;
		return a.every((v, i) => sameState(v, b[i]));
	}
	if (Array.isArray(b)) return false;
	const pa = Object.getPrototypeOf(a);
	if ((pa !== Object.prototype && pa !== null) || Object.getPrototypeOf(b) !== pa) return false;
	const ka = Object.keys(a);
	const kb = Object.keys(b);
	if (ka.length !== kb.length) return false;
	const ob = b as Record<string, unknown>;
	return ka.every(
		(k) => Object.hasOwn(ob, k) && sameState((a as Record<string, unknown>)[k], ob[k]),
	);
}

// -- Back trail ---------------------------------------------------------------

/** An entry as the trail compares it: its url and its state. */
export type Stop = { url: string; state: unknown };

/** The entries the page has stood on, oldest first, and where it stands. */
export type Trail = { stops: readonly Stop[]; at: number };

function sameStop(a: Stop, b: Stop): boolean {
	return a.url === b.url && sameState(a.state ?? null, b.state ?? null);
}

/** A trail standing on `entry` alone: a fresh load. */
export function startTrail(entry: Stop): Trail {
	return { stops: [{ url: entry.url, state: entry.state }], at: 0 };
}

/**
 * The trail after a move of `kind` to `entry`. A pop lands on the nearest
 * entry it matches, the one under before the one ahead; one it matches
 * nowhere starts the trail over.
 */
export function stepTrail(trail: Trail, kind: "push" | "replace" | "pop", entry: Stop): Trail {
	const { stops, at } = trail;
	const stop = { url: entry.url, state: entry.state };
	if (kind === "push") return { stops: [...stops.slice(0, at + 1), stop], at: at + 1 };
	if (kind === "replace") return { stops: stops.map((s, i) => (i === at ? stop : s)), at };
	for (let d = 1; d < stops.length; d++) {
		if (at - d >= 0 && sameStop(stops[at - d], stop)) return { stops, at: at - d };
		if (at + d < stops.length && sameStop(stops[at + d], stop)) return { stops, at: at + d };
	}
	return startTrail(stop);
}

/** Whether the trail has an entry of the app under the one it stands on. */
export function trailHasBack(trail: Trail): boolean {
	return trail.at > 0;
}

// -- Marks --------------------------------------------------------------------

/** The key of the entry state that holds its marks. */
export const MARKS_KEY = "nuMarks";

function plain(value: unknown): value is Record<string, unknown> {
	return !!value && typeof value === "object" && !Array.isArray(value);
}

/** Every mark `state` carries, by key; empty for none. */
export function marksOf(state: unknown): Readonly<Record<string, unknown>> {
	const marks = plain(state) ? state[MARKS_KEY] : undefined;
	return plain(marks) ? marks : {};
}

/** The value `state` carries under the mark `key`; undefined for none. */
export function markOf(state: unknown, key: string): unknown {
	return marksOf(state)[key];
}

/**
 * `state` with the mark `key` set to `value`, or without it when `value` is
 * null or undefined, the rest kept as it was. A state that is not a plain
 * object has no room for marks and is dropped for one. Null when nothing is
 * left.
 */
export function withMark(state: unknown, key: string, value: unknown): unknown {
	const out: Record<string, unknown> = plain(state) ? { ...state } : {};
	const marks: Record<string, unknown> = { ...marksOf(state) };
	if (value === null || value === undefined) delete marks[key];
	else marks[key] = value;
	if (Object.keys(marks).length) out[MARKS_KEY] = marks;
	else delete out[MARKS_KEY];
	return Object.keys(out).length ? out : null;
}

/** `state` without any mark, the rest kept as it was. Null when nothing is left. */
export function withoutMarks(state: unknown): unknown {
	if (!plain(state) || !(MARKS_KEY in state)) return state ?? null;
	const { [MARKS_KEY]: _marks, ...rest } = state;
	return Object.keys(rest).length ? rest : null;
}
