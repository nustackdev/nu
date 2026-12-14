// React bindings over the tree store.
//
// Every hook reads one path and wakes only on a change there: `useNode` and
// the prop hooks on the node's own type, props and hidden flag, the child
// hooks on which children it has. The store replaces a node's `props` object
// when its props change and nothing else, so props compare by identity.
// `useNodeSelect` is the one primitive under all of them, for a reader that
// wants something else from a node. `useChildFold` is for a reader that
// wants something from each child (a count, an extent): it reads each child
// apart, so a change in one child costs that child.
//
// What a child hook costs per change of the children is what it reads:
// `useChildCount` and `useHasChild` O(1), `useChildWindow` the window,
// `useChildren` the whole list (copied and compared). A collection that can
// grow without bound reads a window and a count, never the whole list.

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
} from "@nustackdev/ui-core";
import { useCallback, useMemo, useRef, useSyncExternalStore } from "react";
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
function isLive(v: unknown, node: TreeNode | null): boolean {
	if (v instanceof KeyedOrder || isTreeNode(v)) return true;
	if (!(v instanceof Map)) return false;
	return v === node?.children || isTreeNode(v.values().next().value);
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
		if (import.meta.env.DEV && !warned.current && isLive(next, node)) {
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
 * (re-read on a change in `scope` at that child, and when the child comes or
 * goes), `fold` combines what they read. A change in one child re-reads that
 * child alone, then folds. Re-renders only when the fold changes by `equal`.
 * `each` and `fold` are read once per path: pass module-level functions.
 * A change of which children there are walks them all, to find who came
 * and went: a fold is for a container's handful, not a long collection.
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
	const folder = useMemo(() => childFold(path, each, fold, scope, equal), [key, scope]);
	return useSyncExternalStore(folder.subscribe, folder.get, folder.get);
}

// What `useChildFold` keeps: one reader on the parent's children, one per
// child in `scope`, and the last value each child read.
function childFold<V, T>(
	path: Path,
	each: (segment: string, child: TreeNode) => V,
	fold: (values: ReadonlyMap<string, V>) => T,
	scope: Scope,
	equal: (a: T, b: T) => boolean,
) {
	type Entry = { node: TreeNode; value: V; off: () => void };
	const entries = new Map<string, Entry>();
	const values = new Map<string, V>();
	let wake: (() => void) | null = null;
	let offParent: (() => void) | null = null;
	let current: { value: T } | null = null;

	const publish = () => {
		const next = fold(values);
		if (current && equal(current.value, next)) return;
		current = { value: next };
		wake?.();
	};
	const readChild = (segment: string) => {
		const entry = entries.get(segment);
		const child = tree.getIn([...path, segment]);
		if (!entry || !child) return;
		entry.node = child;
		entry.value = each(segment, child);
		values.set(segment, entry.value);
		publish();
	};
	// The children that came or went: a new child gets a reader, one gone
	// loses it, one replaced under the same segment is read again.
	const syncChildren = () => {
		const parent = tree.getIn(path);
		const live = parent?.children ?? new Map<string, TreeNode>();
		for (const [segment, entry] of entries) {
			if (live.has(segment)) continue;
			entry.off();
			entries.delete(segment);
			values.delete(segment);
		}
		for (const [segment, child] of live) {
			const entry = entries.get(segment);
			if (entry?.node === child) continue;
			const value = each(segment, child);
			values.set(segment, value);
			if (entry) {
				entry.node = child;
				entry.value = value;
			} else {
				const off = tree.subscribe([...path, segment], () => readChild(segment), scope);
				entries.set(segment, { node: child, value, off });
			}
		}
		publish();
	};
	const dispose = () => {
		offParent?.();
		offParent = null;
		for (const entry of entries.values()) entry.off();
		entries.clear();
		values.clear();
		current = null;
	};
	return {
		subscribe: (fn: () => void) => {
			wake = fn;
			offParent = tree.subscribe(path, syncChildren, "children");
			syncChildren();
			return () => {
				wake = null;
				dispose();
			};
		},
		get: (): T => {
			if (!current) {
				// Not subscribed yet (the first render): read every child once.
				const all = new Map<string, V>();
				for (const [segment, child] of tree.getIn(path)?.children ?? []) {
					all.set(segment, each(segment, child));
				}
				current = { value: fold(all) };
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
