// History: the one writer of the browser's history, and the one place that
// says where the page is.
//
// An entry is a URL plus state, a structured-clone-safe value that rides
// with the entry and is not in the URL (nuspace keeps its pane layout
// there). Every move goes through `History`: nothing else in the kit, and
// nothing in a host built on it, calls `pushState` or `replaceState`. So
// every move is heard, synchronously, by everything that subscribed:
//   - push and replace announce themselves the moment they land
//   - back, forward and go land later, as a popstate, and are announced then
//   - a move the browser makes on its own (the user's back button, a
//     fragment link) is a popstate too
//
// Each move carries a `source`: "program" for one some code asked for
// (push, replace, or a popstate a back / forward / go of ours caused) and
// "browser" for the rest. A caller can tag its move with an `origin`, any
// value, and the move announces it, so a listener can tell its own moves
// from everyone else's (the HistoryRef node tags its writes, but reports
// every move, its own included). A popstate is matched to the traversal that
// caused it in call order; a traversal that leads nowhere (forward at the
// end of the stack) fires no popstate, so its tag expires after
// TRAVERSE_WINDOW_MS rather than tagging some later move of the user's.
//
// A push or replace to the entry the page is already on, same URL and same
// state, is no move: no entry, no announcement. A URL on another origin is
// not a history move at all: push assigns the location, replace replaces
// it, and the page leaves.
//
// On top of the moves, three things any app with screens needs (their
// decisions in ./history-model.ts):
//   - the back trail: which entries this page itself stood on, so
//     `canGoBack` / `useCanGoBack` say whether a back stays inside the app.
//     A deep link or a reload starts it empty.
//   - marks: a state carried by the entry instead of a flag ("the sidebar is
//     open"). `pushMark` pushes the entry the page is on again with the mark,
//     so the system back, Android's back and the iOS edge swipe all leave it
//     and forward comes back to it. `useMark` reads it, `dropMark` leaves it,
//     `settleMarks` drops the stale ones a reload lands on.
//   - `backThen`: back one entry, then navigate, so leaving a marked entry
//     through a link reads [A, B] in the stack, never [A, A+mark, B] where
//     back from B would bring the mark again.
//
// Hosts cannot swap this. A host with its own router listens (see
// ./router), it does not take over the writing.

import { useSyncExternalStore } from "react";
import { resolveHref, sameOrigin } from "../lib/anchor";
import {
	markOf,
	marksOf,
	sameState,
	startTrail,
	stepTrail,
	type Trail,
	trailHasBack,
	withMark,
	withoutMarks,
} from "./history-model";
import { parseQuery, type Query } from "./query";

/** Where the page is: the URL, its parts, and the state that rides with it. */
export type Entry = {
	/** Path, query and hash: "/movie?id=42#cast". */
	url: string;
	/** "/movie" */
	path: string;
	/** The query as a dict: {id: "42"}. */
	query: Query;
	/** "#cast", or "" for none. */
	hash: string;
	/** The entry's state, or null for none. */
	state: unknown;
};

/** What a move did: added an entry, replaced the current one, or traversed. */
export type MoveKind = "push" | "replace" | "pop";

/** One move, as a subscriber hears it. */
export type Move = {
	kind: MoveKind;
	/** "program" when some code asked for it, "browser" when the browser moved by itself. */
	source: "program" | "browser";
	/** The tag the caller passed, if any. Always undefined for a browser move. */
	origin: unknown;
	/** Where the page is now. */
	entry: Entry;
	/** Where it was. */
	previous: Entry;
};

/** How a caller tags its move. */
export type MoveOptions = { origin?: unknown };

/** How long a back / forward / go waits for its popstate before its tag lapses. */
export const TRAVERSE_WINDOW_MS = 1000;

type Listener = (move: Move) => void;

const listeners = new Set<Listener>();

// The entry, rebuilt only when the address or the state object changes, so a
// React store sees one stable snapshot per entry.
let cached: { href: string; state: unknown; entry: Entry } | null = null;

function readEntry(): Entry {
	const href = window.location.href;
	const state = window.history.state ?? null;
	if (cached && cached.href === href && cached.state === state) return cached.entry;
	const { pathname, search, hash } = window.location;
	const entry: Entry = {
		url: pathname + search + hash,
		path: pathname,
		query: parseQuery(search),
		hash,
		state,
	};
	cached = { href, state, entry };
	return entry;
}

// Traversals of ours still waiting for their popstate, oldest first.
const pending: { origin: unknown; at: number }[] = [];

function announce(move: Move): void {
	for (const fn of [...listeners]) {
		try {
			fn(move);
		} catch (err) {
			console.error("History listener failed", err);
		}
	}
}

let last: Entry | null = null;

// The entries this page has stood on, started when History first listens
// (./history-model.ts). Every push goes through History, which listens
// first, so nothing the page pushed is missed.
let trail: Trail | null = null;

function onPopState(): void {
	const now = Date.now();
	while (pending.length && now - pending[0].at > TRAVERSE_WINDOW_MS) pending.shift();
	const own = pending.shift();
	const previous = last ?? readEntry();
	const entry = readEntry();
	last = entry;
	trail = stepTrail(trail ?? startTrail(previous), "pop", entry);
	announce({
		kind: "pop",
		source: own ? "program" : "browser",
		origin: own?.origin,
		entry,
		previous,
	});
}

let listening = false;

function listen(): void {
	if (listening || typeof window === "undefined") return;
	listening = true;
	last = readEntry();
	trail = startTrail(last);
	window.addEventListener("popstate", onPopState);
}

function write(kind: "push" | "replace", url: string, state: unknown, opts?: MoveOptions): boolean {
	listen();
	const target = resolveHref(url);
	if (!target) return false;
	if (target.origin !== window.location.origin) {
		if (kind === "push") window.location.assign(target.href);
		else window.location.replace(target.href);
		return false;
	}
	const previous = readEntry();
	const next = target.pathname + target.search + target.hash;
	const nextState = state === undefined ? null : state;
	if (next === previous.url && sameState(nextState, previous.state)) return false;
	if (kind === "push") window.history.pushState(nextState, "", next);
	else window.history.replaceState(nextState, "", next);
	const entry = readEntry();
	last = entry;
	trail = stepTrail(trail ?? startTrail(previous), kind, entry);
	announce({ kind, source: "program", origin: opts?.origin, entry, previous });
	return true;
}

function traverse(delta: number, opts?: MoveOptions): void {
	listen();
	if (delta === 0) return;
	pending.push({ origin: opts?.origin, at: Date.now() });
	window.history.go(delta);
}

/** The browser's history, the only way the kit moves the page. */
export const History = {
	/**
	 * A new entry at `url` with `state`. Relative URLs resolve against the
	 * page. Returns whether the page moved: false for the entry it is on
	 * already, and for a URL on another origin (which leaves the page).
	 */
	push(url: string, state?: unknown, opts?: MoveOptions): boolean {
		return write("push", url, state, opts);
	},
	/** `url` with `state` in place of the current entry. Returns whether the page moved. */
	replace(url: string, state?: unknown, opts?: MoveOptions): boolean {
		return write("replace", url, state, opts);
	},
	/** One entry back. Lands later, as a "pop" move. */
	back(opts?: MoveOptions): void {
		traverse(-1, opts);
	},
	/** One entry forward. Lands later, as a "pop" move. */
	forward(opts?: MoveOptions): void {
		traverse(1, opts);
	},
	/** `delta` entries along the stack. Lands later, as a "pop" move. */
	go(delta: number, opts?: MoveOptions): void {
		traverse(delta, opts);
	},
	/** Where the page is now. The same object until the entry changes. */
	current(): Entry {
		return readEntry();
	},
	/**
	 * Whether a back lands on an entry of this page: one it pushed or stood
	 * on since it loaded. False on a fresh load or a deep link.
	 */
	canGoBack(): boolean {
		listen();
		return readBack();
	},
	/**
	 * Back one entry, then `then` (a navigation) once the back has landed.
	 * Nothing of the app under the page: `then` at once, no back. A back
	 * whose pop never comes still runs `then` once TRAVERSE_WINDOW_MS lapses.
	 */
	backThen(then: () => void, opts?: MoveOptions): void {
		if (!History.canGoBack()) {
			then();
			return;
		}
		let done = false;
		const run = () => {
			if (done) return;
			done = true;
			unlisten();
			clearTimeout(timer);
			then();
		};
		const unlisten = History.subscribe((move) => {
			if (move.kind === "pop") run();
		});
		const timer = setTimeout(run, TRAVERSE_WINDOW_MS);
		History.back(opts);
	},
	/** The value the current entry carries under the mark `key`; undefined for none. */
	mark(key: string): unknown {
		return markOf(readEntry().state, key);
	},
	/**
	 * Mark the page `key` (with `value`, true by default): the entry it is on
	 * pushed again with the mark. Marked with that value already: nothing.
	 * Marked with another value: replaced in place, no second entry. Returns
	 * whether the page moved.
	 */
	pushMark(key: string, value: unknown = true, opts?: MoveOptions): boolean {
		const now = readEntry();
		const was = markOf(now.state, key);
		if (was !== undefined && sameState(was, value)) return false;
		const state = withMark(now.state, key, value);
		if (was !== undefined) return History.replace(now.url, state, opts);
		return History.push(now.url, state, opts);
	},
	/**
	 * Leave the mark `key`: one entry back, to the entry it was pushed over.
	 * Nothing of the app under the page (a mark it never pushed): the mark
	 * dropped in place instead. `then` runs once the page has left it, at
	 * once when it is not marked.
	 */
	dropMark(key: string, then?: () => void, opts?: MoveOptions): void {
		const now = readEntry();
		if (markOf(now.state, key) === undefined) {
			then?.();
			return;
		}
		if (History.canGoBack()) {
			if (then) History.backThen(then, opts);
			else History.back(opts);
			return;
		}
		History.replace(now.url, withMark(now.state, key, null), opts);
		then?.();
	},
	/**
	 * Drop every mark on the current entry, in place. For the page's first
	 * render: a reload or a deep link that lands on a marked entry has nothing
	 * of this page under it, so the mark is stale.
	 */
	settleMarks(opts?: MoveOptions): void {
		const now = readEntry();
		if (Object.keys(marksOf(now.state)).length === 0) return;
		History.replace(now.url, withoutMarks(now.state), opts);
	},
	/** Hear every move, synchronously. Returns the unsubscribe. */
	subscribe(fn: (move: Move) => void): () => void {
		listen();
		listeners.add(fn);
		return () => {
			listeners.delete(fn);
		};
	},
};

const SERVER_ENTRY: Entry = { url: "/", path: "/", query: {}, hash: "", state: null };

function subscribeStore(onChange: () => void): () => void {
	return History.subscribe(onChange);
}

/** The current entry, re-rendering on every move. */
export function useEntry(): Entry {
	return useSyncExternalStore(subscribeStore, readEntry, () => SERVER_ENTRY);
}

function readBack(): boolean {
	return trail ? trailHasBack(trail) : false;
}

/**
 * Whether a back stays inside the app (`History.canGoBack`), re-rendering as
 * that changes.
 */
export function useCanGoBack(): boolean {
	return useSyncExternalStore(subscribeStore, readBack, () => false);
}

/**
 * The value the current entry carries under the mark `key` (`History.pushMark`),
 * undefined for none, re-rendering only as it changes.
 */
export function useMark(key: string): unknown {
	return useSyncExternalStore(
		subscribeStore,
		() => markOf(readEntry().state, key),
		() => undefined,
	);
}

/** Start the back trail over where the page stands. For tests. */
export function restartTrail(): void {
	listen();
	trail = startTrail(readEntry());
}

function readPath(): string {
	return readEntry().path;
}

/** The page's pathname, re-rendering only when it changes. */
export function usePathname(): string {
	return useSyncExternalStore(subscribeStore, readPath, () => "/");
}

/** Whether `href` names the page at `pathname`, or one above it unless `exact`. */
export function matchesPath(href: string, pathname: string, exact: boolean): boolean {
	if (!sameOrigin(href)) return false;
	const target = resolveHref(href);
	if (!target) return false;
	const want = trimSlash(target.pathname);
	const here = trimSlash(pathname);
	if (want === here) return true;
	if (exact || want === "/") return false;
	return here.startsWith(`${want}/`);
}

/** A pathname without its trailing slash, "/" kept as is. */
export function trimSlash(p: string): string {
	return p.length > 1 && p.endsWith("/") ? p.slice(0, -1) : p;
}
