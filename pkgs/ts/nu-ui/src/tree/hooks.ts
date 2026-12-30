// React bindings over the tree store.
//
// Every hook reads one path and wakes only on a change there: `useNode` and
// the prop hooks on the node's own type, props and hidden flag, the child
// hooks on which children it has. The store replaces a node's `props` object
// when its props change and nothing else, so props compare by identity.
// `useNodeSelect` is the one primitive under all of them, for a reader that
// wants something else from a node. `useChildFold` and `useChildMax` are for
// a reader that wants something from each child (a count, an extent): they
// read each child apart and hear which children came and went by name, so a
// change in one child costs that child.
//
// What a child hook costs per change of the children is what it reads:
// `useChildCount` and `useHasChild` O(1), `useChildWindow` the window,
// `useChildren` the whole list (copied and compared). A collection that can
// grow without bound reads a window and a count, never the whole list.

import { useCallback, useMemo, useRef, useSyncExternalStore } from "react";
import {
	drawCount,
	drawOrder,
	drawWindow,
	KeyedOrder,
	type Path,
	type Props,
	pathKey,
	type Scope,
	type TreeNode,
} from "../core";
import { tree } from "./store";

const NO_PROPS: Props = {};
const NO_CHILDREN: string[] = [];
const NO_ITEMS: unknown[] = [];

/** Same arrays item by item, or same plain objects key by key. One level deep. */
export function shallowEqual<T>(a: T, b: T): boolean {
	if (Object.is(a, b)) return true;
	if (typeof a !== "object" || typeof b !== "object" || a === null || b === null) return false;
	if (Array.isArray(a) !== Array.isArray(b)) return false;
	const ka = Object.keys(a) as (keyof T)[];
	if (ka.length !== Object.keys(b).length) return false;
	return ka.every((k) => Object.hasOwn(b, k) && Object.is(a[k], b[k]));
}

const isTreeNode = (v: unknown): boolean =>
	typeof v === "object" && v !== null && "props" in v && (v as TreeNode).children instanceof Map;

// A node, a children map or a keyed order: live objects the store changes in
// place, so their identity never changes and a reader holding one never wakes.
const isLiveObject = (v: unknown): boolean =>
	v instanceof KeyedOrder ||
	isTreeNode(v) ||
	(v instanceof Map && isTreeNode(v.values().next().value));

// The same, or a list or plain object that holds one (one level deep, as
// `shallowEqual` compares): it compares its items by identity, so it never
// wakes either.
function isLive(v: unknown, node: TreeNode | null): boolean {
	if (isLiveObject(v) || (node !== null && v === node.children)) return true;
	if (Array.isArray(v)) return v.length > 0 && isLiveObject(v[0]);
	if (typeof v !== "object" || v === null || Object.getPrototypeOf(v) !== Object.prototype)
		return false;
	return Object.values(v).some(isLiveObject);
}

/**
 * What `select` makes of the node at `path` (null when it is not there),
 * read again on each change in `scope` there. Re-renders only when the
 * result changes by `equal`. Select a value, never the node itself, its
 * `children` or its `order`: those are changed in place and never compare
 * unequal, so the reader would never redraw (dev builds warn).
 */
export function useNodeSelect<T>(
	path: Path,
	select: (node: TreeNode | null) => T,
	scope: Scope = "node",
	equal: (a: T, b: T) => boolean = Object.is,
): T {
	const key = pathKey(path);
	const last = useRef<{ value: T } | null>(null);
	const warned = useRef(false);
	// biome-ignore lint/correctness/useExhaustiveDependencies: path is compared by value.
	const subscribe = useCallback(
		(wake: () => void) => tree.subscribe(path, wake, scope),
		[key, scope],
	);
	const read = () => {
		const node = tree.getIn(path);
		const next = select(node);
		const prev = last.current;
		if (prev && equal(prev.value, next)) return prev.value;
		if (process.env.NODE_ENV !== "production" && !warned.current && isLive(next, node)) {
			warned.current = true;
			console.warn(
				`nu.ui [${path.join(" / ")}]: a selector returned a live tree object (a node, ` +
					"its children or its order). It changes in place and never compares unequal, " +
					"so this reader will not redraw. Select the values you need from it.",
			);
		}
		last.current = { value: next };
		return next;
	};
	return useSyncExternalStore(subscribe, read, read);
}

/** The node's type and props. Re-renders on this node's own change only. */
export function useNode(path: Path): { type: string | null; props: Props } {
	const key = pathKey(path);
	const type = useNodeSelect(path, (n) => n?.type ?? null);
	const props = useNodeSelect(path, (n) => n?.props ?? NO_PROPS);
	// biome-ignore lint/correctness/useExhaustiveDependencies: path is compared by value.
	return useMemo(() => ({ type, props }), [key, type, props]);
}

/** Just the props. The common case for a leaf component. */
export function useProps(path: Path): Props {
	return useNode(path).props;
}

/** One prop, with a fallback. Re-renders only when that prop's node changes. */
export function useProp<T>(path: Path, key: string, fallback: T): T {
	const props = useProps(path);
	const v = props[key];
	return v === undefined ? fallback : (v as T);
}

// Props arrive off the wire, so a component reads them the way it wants them
// rather than trusting the writer. These are the coercions every type needs.

/** A prop as a string. A null or missing value falls back. */
export function useStringProp(path: Path, key: string, fallback = ""): string {
	const v = useProps(path)[key];
	return v == null ? fallback : String(v);
}

/**
 * A prop as one of `allowed`, or the fallback. What every variant, size and
 * tone prop reads through, so an unknown value off the wire draws the default.
 */
export function useEnumProp<T extends string>(
	path: Path,
	key: string,
	allowed: readonly T[],
	fallback: T,
): T {
	const v = useProps(path)[key];
	return typeof v === "string" && (allowed as readonly string[]).includes(v) ? (v as T) : fallback;
}

/** A prop as a finite number, or the fallback. */
export function useNumberProp(path: Path, key: string, fallback: number): number {
	const n = Number(useProps(path)[key]);
	return Number.isFinite(n) ? n : fallback;
}

/** A prop as a boolean. Missing falls back; anything else is truthiness. */
export function useBoolProp(path: Path, key: string, fallback = false): boolean {
	const v = useProps(path)[key];
	return v === undefined || v === null ? fallback : Boolean(v);
}

/** A prop as a list. Anything that is not one reads as empty. */
export function useListProp<T>(path: Path, key: string): T[] {
	const v = useProps(path)[key];
	return Array.isArray(v) ? (v as T[]) : (NO_ITEMS as T[]);
}

/** Shorthand for the canonical `value` prop. */
export function useValue<T>(path: Path, fallback: T): T {
	return useProp(path, "value", fallback);
}

/** Whether a node is there at all. */
export function useExists(path: Path): boolean {
	return useNodeSelect(path, (n) => n !== null);
}

/** Whether the node is hidden (`Ref.hide()`): it keeps its state and draws nothing. */
export function useHidden(path: Path): boolean {
	return useNodeSelect(path, (n) => n?.hidden === true);
}

/**
 * The children a container draws, in the order they draw (`drawOrder`): its
 * keyed order when it keeps one, else index order (`indexed`) or write
 * order. A hidden child is left out, so it takes no cell and leaves no gap;
 * it comes back in its place when shown.
 *
 * Costs the whole list on every change of the children: it is copied, then
 * compared with the last one. Right for a container that draws all of its
 * children and has a handful; a collection that can grow reads
 * `useChildWindow` and `useChildCount` instead.
 */
export function useChildren(path: Path, indexed = false): string[] {
	return useNodeSelect(
		path,
		(n) => {
			const out = drawOrder(n, indexed);
			return out.length ? out : NO_CHILDREN;
		},
		"children",
		shallowEqual,
	);
}

/**
 * The children at draw positions `start` up to `end`, in the order they draw:
 * `useChildren(path, indexed).slice(start, end)` without reading the rest.
 * With a keyed order a change of the children costs the window, O(W log n);
 * without one the store has to walk the children to know the positions.
 */
export function useChildWindow(path: Path, start: number, end: number, indexed = false): string[] {
	return useNodeSelect(
		path,
		(n) => {
			const out = drawWindow(n, start, end, indexed);
			return out.length ? out : NO_CHILDREN;
		},
		"children",
		shallowEqual,
	);
}

/**
 * How many children draw: `useChildren(path).length` without the list.
 * O(1) per change with a keyed order.
 */
export function useChildCount(path: Path): number {
	return useNodeSelect(path, drawCount, "children");
}

/** Whether `segment` is a child that draws (there and not hidden). O(1) per change. */
export function useHasChild(path: Path, segment: string): boolean {
	return useNodeSelect(
		path,
		(n) => {
			const child = n?.children.get(segment);
			return child !== undefined && !child.hidden;
		},
		"children",
	);
}

/**
 * A fold over the children of the node at `path`: `each` reads one child
 * (re-read on a change in `scope` at that child, and when the child comes,
 * goes, or is hidden or shown), `fold` combines what they read. A change in
 * one child re-reads that child alone, then folds them all, so a fold is for
 * a container's handful; a collection that can grow reads `useChildMax`.
 * Re-renders only when the fold changes by `equal`. `each` and `fold` are
 * read once per path: pass module-level functions.
 */
export function useChildFold<V, T>(
	path: Path,
	each: (segment: string, child: TreeNode) => V,
	fold: (values: ReadonlyMap<string, V>) => T,
	scope: Scope = "node",
	equal: (a: T, b: T) => boolean = Object.is,
): T {
	const key = pathKey(path);
	// biome-ignore lint/correctness/useExhaustiveDependencies: path is compared by value; each, fold and equal are fixed.
	const folder = useMemo(
		() => childReader(path, each, () => foldTally(fold), scope, equal),
		[key, scope],
	);
	return useSyncExternalStore(folder.subscribe, folder.get, folder.get);
}

/**
 * The largest of what `each` reads from the children, place by place: `each`
 * gives `size` numbers for a child (null for one that counts for nothing),
 * and this is the max at each place over the children, 0 with none. Kept in
 * step as children come, go and change: a change costs that child, and a
 * walk of the rest only when the last child holding a max lets it go. What
 * a table reads its extent with. `each` is read once per path.
 */
export function useChildMax(
	path: Path,
	size: number,
	each: (segment: string, child: TreeNode) => readonly number[] | null,
	scope: Scope = "node",
): readonly number[] {
	const key = pathKey(path);
	// biome-ignore lint/correctness/useExhaustiveDependencies: path is compared by value; each is fixed.
	const folder = useMemo(
		() => childReader(path, each, () => maxTally(size), scope, shallowEqual),
		[key, size, scope],
	);
	return useSyncExternalStore(folder.subscribe, folder.get, folder.get);
}

// What a child reader keeps of what each child read.
type Tally<V, T> = {
	set: (segment: string, value: V) => void;
	drop: (segment: string) => void;
	get: () => T;
};

function foldTally<V, T>(fold: (values: ReadonlyMap<string, V>) => T): Tally<V, T> {
	const values = new Map<string, V>();
	return {
		set: (segment, value) => {
			values.set(segment, value);
		},
		drop: (segment) => {
			values.delete(segment);
		},
		get: () => fold(values),
	};
}

// The max at each place, with how many children hold it. A place whose last
// holder lets go is stale until read, and only then walks the values.
function maxTally(size: number): Tally<readonly number[] | null, readonly number[]> {
	const values = new Map<string, readonly number[]>();
	const max: number[] = new Array(size).fill(0);
	const holders: number[] = new Array(size).fill(0);
	const stale: boolean[] = new Array(size).fill(false);
	const drop = (segment: string) => {
		const old = values.get(segment);
		if (!old) return;
		values.delete(segment);
		for (let i = 0; i < size; i++) {
			if (stale[i] || (old[i] ?? 0) !== max[i]) continue;
			holders[i]--;
			if (holders[i] === 0) stale[i] = true;
		}
	};
	return {
		drop,
		set: (segment, value) => {
			drop(segment);
			if (!value) return;
			values.set(segment, value);
			for (let i = 0; i < size; i++) {
				if (stale[i]) continue;
				const v = value[i] ?? 0;
				if (v > max[i]) {
					max[i] = v;
					holders[i] = 1;
				} else if (v === max[i]) holders[i]++;
			}
		},
		get: () => {
			for (let i = 0; i < size; i++) {
				if (!stale[i]) continue;
				max[i] = 0;
				holders[i] = 0;
				for (const value of values.values()) {
					const v = value[i] ?? 0;
					if (v > max[i]) {
						max[i] = v;
						holders[i] = 1;
					} else if (v === max[i]) holders[i]++;
				}
				stale[i] = false;
			}
			return [...max];
		},
	};
}

// What `useChildFold` and `useChildMax` keep: a reader of which children of
// the parent changed, one reader per child in `scope`, and the tally of what
// each child read. A change names the children it touched, so it costs
// those; only the first read and the subscribe walk them all.
function childReader<V, T>(
	path: Path,
	each: (segment: string, child: TreeNode) => V,
	makeTally: () => Tally<V, T>,
	scope: Scope,
	equal: (a: T, b: T) => boolean,
) {
	const offs = new Map<string, () => void>();
	let tally = makeTally();
	let wake: (() => void) | null = null;
	let offParent: (() => void) | null = null;
	let current: { value: T } | null = null;

	const publish = () => {
		const next = tally.get();
		if (current && equal(current.value, next)) return;
		current = { value: next };
		wake?.();
	};
	// Read the child at `segment` again: it came, changed, was replaced, or
	// went. A new one gets a reader, one gone loses it.
	const touch = (segment: string) => {
		const child = tree.getIn([...path, segment]);
		if (!child) {
			const off = offs.get(segment);
			if (!off) return;
			off();
			offs.delete(segment);
			tally.drop(segment);
			return;
		}
		if (!offs.has(segment)) {
			const off = tree.subscribe([...path, segment], () => changed(segment), scope);
			offs.set(segment, off);
		}
		tally.set(segment, each(segment, child));
	};
	const changed = (segment: string) => {
		touch(segment);
		publish();
	};
	const dispose = () => {
		offParent?.();
		offParent = null;
		for (const off of offs.values()) off();
		offs.clear();
		current = null;
	};
	return {
		subscribe: (fn: () => void) => {
			wake = fn;
			tally = makeTally();
			offParent = tree.subscribeEach(path, changed);
			for (const segment of tree.getIn(path)?.children.keys() ?? []) touch(segment);
			publish();
			return () => {
				wake = null;
				dispose();
			};
		},
		get: (): T => {
			if (!current) {
				// Not subscribed yet (the first render): read every child once.
				const once = makeTally();
				for (const [segment, child] of tree.getIn(path)?.children ?? []) {
					once.set(segment, each(segment, child));
				}
				current = { value: once.get() };
			}
			return current.value;
		},
	};
}

/** Send a frame from this node. */
export function useSend(path: Path): (op: string, payload?: unknown, id?: string) => void {
	const key = pathKey(path);
	// biome-ignore lint/correctness/useExhaustiveDependencies: path is compared by value.
	return useCallback(
		(op: string, payload: unknown = null, id?: string) => tree.send({ op, ref: path, payload, id }),
		[key],
	);
}

/** Merge props into this node locally, without going near the wire. */
export function useSetProps(path: Path): (props: Props) => void {
	const key = pathKey(path);
	// biome-ignore lint/correctness/useExhaustiveDependencies: path is compared by value.
	return useCallback((props: Props) => tree.setProps(path, props), [key]);
}

/** Local edit of the `value` prop. What a controlled input calls as you type. */
export function useSetValue(path: Path): (value: unknown) => void {
	const setProps = useSetProps(path);
	return useCallback((value: unknown) => setProps({ value }), [setProps]);
}

/** Read a node outside of render (event handlers, handlers, effects). */
export function nodeAt(path: Path): TreeNode | null {
	return tree.getIn(path);
}

export { pathKey };
