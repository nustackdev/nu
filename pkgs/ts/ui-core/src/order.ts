// Keyed order: where the children of an ordered collection draw (Row,
// Column, a flowing Grid, List).
//
// A child's segment is its key, its identity; where it draws is a place in
// the collection's order. The order is the node's own (`node.order`, a
// `KeyedOrder`) and the browser is the only one that holds it: the server
// never knows which children are there, so each op names keys and positions
// and the store works out the rest here.
//
// - No order yet: children draw in the default order, `indexedOrder`
//   (index segments by number, named ones where first written).
// - The first op writes the order down as drawn, every child placed. From
//   then on a child written with no place takes the last one.
// - A place may hold no child: `insert` before the child is written, or a
//   child erased on its own (`remove` on its path). A child written there
//   later shows in that place. Places with no child draw nothing.
// - insert / move edit one place and rewrite no child. remove / truncate /
//   keep drop children and their places together.
// - An empty place stays until remove_item, truncate_items or keep_items
//   names it, so the order holds every key placed since and not dropped. A
//   server that erases children for good drops them with remove_item.
// - Each place knows whether it shows (a child is there and not hidden); the
//   store keeps that in step. A window counts and reads shown places only,
//   so empty and hidden places take no room in it.
//
// An op costs what it names: insert, move and remove one key are
// O(log n) in the size of the order, truncate is O(log n) per place it drops,
// and a window of W places reads in O(W log n) at most. keep and order name the
// whole collection, so they cost that.
//
// Ops (payload, keys as segment text):
//   insert_item     {key, at? | before? | after?}  none of them: the end
//   move_item       {key, at? | before? | after?}  the key must be there
//   remove_item     {key}                           missing key: no-op
//   truncate_items  {count}                         keep the first count places
//   keep_items      {keys}                          drop every other child
//   order_items     {keys}                          these first, the rest after

import { OP_ERROR } from "./protocol";
import type { Node, NodeCtx, NodeHandler, Path } from "./tree";

/** The child ops of an ordered collection, by wire name. */
export const ORDER_OPS = {
	insert: "insert_item",
	move: "move_item",
	remove: "remove_item",
	truncate: "truncate_items",
	keep: "keep_items",
	order: "order_items",
} as const;

const isIndex = (s: string) => /^\d+$/.test(s);

/**
 * The default order: segments that are indices ("0", "1", ...) sort by
 * number among the places indexed children hold; named segments keep their
 * place in write order. So `[2]` written before `[0]` still draws 0 before 2.
 */
export function indexedOrder(segments: readonly string[]): string[] {
	const indexed = segments.filter(isIndex).sort((a, b) => Number(a) - Number(b));
	let next = 0;
	return segments.map((s) => (isIndex(s) ? indexed[next++] : s));
}

// ---- the order itself ------------------------------------------------------

// A treap keyed by position: each node knows the size of its subtree, so a
// position is found from the top and a key's position from its node up.
// `shows` is this place's own flag, `shown` the count of shown places in
// its subtree.
type Place = {
	key: string;
	rank: number;
	size: number;
	shows: boolean;
	shown: number;
	left: Place | null;
	right: Place | null;
	parent: Place | null;
};

const sizeOf = (p: Place | null) => (p ? p.size : 0);
const shownOf = (p: Place | null) => (p ? p.shown : 0);

function fix(p: Place): Place {
	p.size = 1 + sizeOf(p.left) + sizeOf(p.right);
	p.shown = (p.shows ? 1 : 0) + shownOf(p.left) + shownOf(p.right);
	if (p.left) p.left.parent = p;
	if (p.right) p.right.parent = p;
	return p;
}

// The first `count` places, and the rest.
function split(p: Place | null, count: number): [Place | null, Place | null] {
	if (!p) return [null, null];
	if (sizeOf(p.left) >= count) {
		const [a, b] = split(p.left, count);
		p.left = b;
		if (a) a.parent = null;
		return [a, fix(p)];
	}
	const [a, b] = split(p.right, count - sizeOf(p.left) - 1);
	p.right = a;
	if (b) b.parent = null;
	return [fix(p), b];
}

function join(a: Place | null, b: Place | null): Place | null {
	if (!a) return b;
	if (!b) return a;
	if (a.rank > b.rank) {
		a.right = join(a.right, b);
		return fix(a);
	}
	b.left = join(a, b.left);
	return fix(b);
}

// The keys at positions `start` up to `end` of the subtree at `p`, into
// `out`, counting every place (`count` sizeOf) or shown ones only
// (`count` shownOf). Subtrees with nothing in range are skipped, so a
// window of W costs O(W + log n) visits plus the places it skips over.
function collect(
	p: Place | null,
	start: number,
	end: number,
	count: (p: Place | null) => number,
	out: string[],
): void {
	if (!p || start >= end || end <= 0 || start >= count(p)) return;
	const left = count(p.left);
	collect(p.left, start, end, count, out);
	const own = count === sizeOf || p.shows ? 1 : 0;
	if (own && start <= left && left < end) out.push(p.key);
	collect(p.right, start - left - own, end - left - own, count, out);
}

/**
 * The places of an ordered collection: keys in order, each at most once,
 * each shown or not. Every op on one key is O(log n).
 */
export class KeyedOrder implements Iterable<string> {
	private top: Place | null = null;
	private readonly byKey = new Map<string, Place>();

	/** `keys` in order; `shown` says which show (all of them when unset). */
	constructor(keys: Iterable<string> = [], shown: (key: string) => boolean = () => true) {
		for (const key of keys) if (!this.byKey.has(key)) this.insert(key, this.size, shown(key));
	}

	get size(): number {
		return sizeOf(this.top);
	}

	/** How many places show. */
	get shownCount(): number {
		return shownOf(this.top);
	}

	has(key: string): boolean {
		return this.byKey.has(key);
	}

	/** The key's position, or -1 when it has no place. */
	indexOf(key: string): number {
		let p = this.byKey.get(key);
		if (!p) return -1;
		let at = sizeOf(p.left);
		while (p.parent) {
			if (p.parent.right === p) at += sizeOf(p.parent.left) + 1;
			p = p.parent;
		}
		return at;
	}

	/** The key at a position, or undefined past the end. */
	at(index: number): string | undefined {
		let p = this.top;
		let i = index;
		while (p) {
			const left = sizeOf(p.left);
			if (i < left) p = p.left;
			else if (i === left) return p.key;
			else {
				i -= left + 1;
				p = p.right;
			}
		}
		return undefined;
	}

	/**
	 * Put `key` at `index` (clamped). A key already placed moves there and
	 * keeps whether it shows unless `shows` says; a new one shows only when
	 * `shows` says so.
	 */
	insert(key: string, index: number, shows?: boolean): void {
		const was = this.byKey.get(key)?.shows ?? false;
		this.delete(key);
		const on = shows ?? was;
		const place: Place = {
			key,
			rank: Math.random(),
			size: 1,
			shows: on,
			shown: on ? 1 : 0,
			left: null,
			right: null,
			parent: null,
		};
		this.byKey.set(key, place);
		const [a, b] = split(this.top, Math.max(0, Math.min(index, this.size)));
		this.top = join(join(a, place), b);
		if (this.top) this.top.parent = null;
	}

	/** Drop `key`'s place. False when it had none. */
	delete(key: string): boolean {
		const at = this.indexOf(key);
		if (at < 0) return false;
		this.byKey.delete(key);
		const [a, rest] = split(this.top, at);
		const [, b] = split(rest, 1);
		this.top = join(a, b);
		if (this.top) this.top.parent = null;
		return true;
	}

	/** Whether `key`'s place shows; false when it has none. */
	shows(key: string): boolean {
		return this.byKey.get(key)?.shows ?? false;
	}

	/** Mark `key`'s place shown or not. No-op when it has none. */
	setShown(key: string, shows: boolean): void {
		const place = this.byKey.get(key);
		if (!place || place.shows === shows) return;
		place.shows = shows;
		for (let p: Place | null = place; p; p = p.parent)
			p.shown = (p.shows ? 1 : 0) + shownOf(p.left) + shownOf(p.right);
	}

	/** Drop every place from `count` on; the keys dropped, in order. */
	truncate(count: number): string[] {
		const [kept, gone] = split(this.top, Math.max(0, count));
		this.top = kept;
		if (kept) kept.parent = null;
		const out = gone ? [...walk(gone)] : [];
		for (const key of out) this.byKey.delete(key);
		return out;
	}

	/** The keys at positions `start` up to `end`, in order. */
	slice(start: number, end: number = this.size): string[] {
		const out: string[] = [];
		collect(this.top, Math.max(0, start), end, sizeOf, out);
		return out;
	}

	/** The shown keys at shown positions `start` up to `end`, in order. */
	shownSlice(start: number, end: number = this.shownCount): string[] {
		const out: string[] = [];
		collect(this.top, Math.max(0, start), end, shownOf, out);
		return out;
	}

	[Symbol.iterator](): Iterator<string> {
		return walk(this.top);
	}
}

function* walk(top: Place | null): Generator<string> {
	const stack: Place[] = [];
	let p = top;
	while (p || stack.length) {
		while (p) {
			stack.push(p);
			p = p.left;
		}
		const next = stack.pop() as Place;
		yield next.key;
		p = next.right;
	}
}

/**
 * The children of `node` in the order they draw, hidden ones left out: its
 * keyed order when it keeps one, else index order (`indexed`) or the order
 * they were written in.
 */
export function drawOrder(node: Node | null, indexed = false): string[] {
	if (!node?.children.size) return [];
	const shown = (s: string) => {
		const child = node.children.get(s);
		return child !== undefined && !child.hidden;
	};
	if (node.order) return [...node.order].filter(shown);
	const written = [...node.children.keys()].filter(shown);
	return indexed ? indexedOrder(written) : written;
}

/**
 * The children at draw positions `start` up to `end`: the same keys as
 * `drawOrder(node, indexed).slice(start, end)`. With a keyed order this reads
 * the window alone, O(W log n) for W keys; without one it has to walk every
 * child to know the positions.
 */
export function drawWindow(
	node: Node | null,
	start: number,
	end: number,
	indexed = false,
): string[] {
	if (!node?.children.size || end <= start) return [];
	if (node.order) return node.order.shownSlice(start, end);
	return drawOrder(node, indexed).slice(Math.max(0, start), end);
}

/**
 * How many children draw: `drawOrder(node).length`. O(1) with a keyed order,
 * a walk of the children without one.
 */
export function drawCount(node: Node | null): number {
	if (!node?.children.size) return 0;
	if (node.order) return node.order.shownCount;
	let count = 0;
	for (const child of node.children.values()) if (!child.hidden) count++;
	return count;
}

// ---- the ops ---------------------------------------------------------------

/** Why an op could not apply: the frame is refused and nothing changes. */
export class OrderError extends Error {}

type Payload = Record<string, unknown>;

function keyOf(payload: Payload, field = "key"): string {
	const raw = payload[field];
	if (typeof raw === "string" && raw) return raw;
	if (typeof raw === "number" && Number.isInteger(raw) && raw >= 0) return String(raw);
	throw new OrderError(`${field} must be a key, got ${JSON.stringify(raw)}`);
}

function keysOf(payload: Payload): string[] {
	const raw = payload.keys;
	if (!Array.isArray(raw)) throw new OrderError(`keys must be a list, got ${JSON.stringify(raw)}`);
	return raw.map(String);
}

// Where `key` goes among the places without it, checked before anything moves.
function slotOf(order: KeyedOrder, key: string, payload: Payload): () => number {
	if (payload.at != null) {
		const at = Number(payload.at);
		if (!Number.isInteger(at) || at < 0) {
			throw new OrderError(`at must be a position >= 0, got ${JSON.stringify(payload.at)}`);
		}
		return () => at;
	}
	for (const side of ["before", "after"] as const) {
		if (payload[side] == null) continue;
		const anchor = keyOf(payload, side);
		if (anchor === key || !order.has(anchor)) {
			throw new OrderError(`${side} names ${anchor}, which has no place here`);
		}
		return () => order.indexOf(anchor) + (side === "after" ? 1 : 0);
	}
	return () => order.size;
}

const asPayload = (raw: unknown): Payload =>
	typeof raw === "object" && raw !== null && !Array.isArray(raw) ? (raw as Payload) : {};

/**
 * How to put `order` back as it is now once `op` changed it, read before the
 * op runs. Costs what the op does: one key's place, the tail a truncate
 * drops, or the whole order for keep and order. Throws `OrderError` for a
 * key it cannot read, as the op would.
 */
export function orderInverse(op: string, rawPayload: unknown, order: KeyedOrder): () => void {
	const payload = asPayload(rawPayload);
	const placesFrom = (start: number) =>
		order.slice(start).map((key) => [key, order.shows(key)] as const);
	switch (op) {
		case ORDER_OPS.insert:
		case ORDER_OPS.move:
		case ORDER_OPS.remove: {
			const key = keyOf(payload);
			const at = order.indexOf(key);
			const shows = order.shows(key);
			return () => {
				if (at < 0) order.delete(key);
				else order.insert(key, at, shows);
			};
		}
		case ORDER_OPS.truncate: {
			const count = Number(payload.count);
			if (!Number.isInteger(count) || count < 0) return () => {};
			const tail = placesFrom(count);
			return () => {
				for (const [key, shows] of tail) order.insert(key, order.size, shows);
			};
		}
		case ORDER_OPS.keep:
		case ORDER_OPS.order: {
			const all = placesFrom(0);
			return () => {
				order.truncate(0);
				for (const [key, shows] of all) order.insert(key, order.size, shows);
			};
		}
		default:
			return () => {};
	}
}

/**
 * Apply one op to `order` in place, and return the keys of the children to
 * drop (`present` says which keys have one, `shown` which of those show, all
 * of them when unset). Throws `OrderError`, with `order` untouched, for a
 * payload it cannot apply; returns null for an op that is not one of
 * `ORDER_OPS`.
 */
export function applyOrderOp(
	op: string,
	rawPayload: unknown,
	order: KeyedOrder,
	present: (key: string) => boolean,
	shown: (key: string) => boolean = present,
): string[] | null {
	const payload = asPayload(rawPayload);
	switch (op) {
		case ORDER_OPS.insert:
		case ORDER_OPS.move: {
			const key = keyOf(payload);
			if (op === ORDER_OPS.move && !order.has(key)) {
				throw new OrderError(`no child at ${key} to move`);
			}
			const slot = slotOf(order, key, payload);
			const shows = order.has(key) ? order.shows(key) : shown(key);
			order.delete(key);
			order.insert(key, slot(), shows);
			return [];
		}
		case ORDER_OPS.remove: {
			const key = keyOf(payload);
			order.delete(key);
			return present(key) ? [key] : [];
		}
		case ORDER_OPS.truncate: {
			const count = Number(payload.count);
			if (!Number.isInteger(count) || count < 0) {
				throw new OrderError(`count must be >= 0, got ${JSON.stringify(payload.count)}`);
			}
			return order.truncate(count).filter(present);
		}
		case ORDER_OPS.keep: {
			const kept = new Set(keysOf(payload));
			const gone = [...order].filter((s) => !kept.has(s));
			for (const key of gone) order.delete(key);
			return gone.filter(present);
		}
		case ORDER_OPS.order: {
			const first = [...new Set(keysOf(payload))].filter((s) => order.has(s));
			first.forEach((key, i) => {
				order.insert(key, i);
			});
			return [];
		}
		default:
			return null;
	}
}

/** Why a container takes no order op right now (a placed grid), or undefined when it does. */
export type OrderRefusal = (props: Record<string, unknown>) => string | undefined;

/**
 * Handlers that make a type an ordered collection: one per op in
 * `ORDER_OPS`, keeping the order on the node and dropping children through
 * the store (so their dispose runs). A payload that cannot apply, or an op
 * `refuse` turns down, changes nothing and goes back to the server as a
 * `payload_invalid` error.
 */
export function orderHandlers(refuse?: OrderRefusal): Record<string, NodeHandler> {
	return Object.fromEntries(
		Object.values(ORDER_OPS).map((op) => [
			op,
			(ctx: NodeCtx, payload: unknown) => applyTo(ctx, op, payload, refuse),
		]),
	);
}

// The order changes in place, which the store's undo log cannot see, so
// everything that can refuse the op runs before the order is touched, and
// the op logs its own inverse: a frame that fails later puts the order back
// as it was, places and all, with the children it dropped.
function applyTo(ctx: NodeCtx, op: string, payload: unknown, refuse?: OrderRefusal): void {
	const store = ctx.store;
	const node = store.getIn(ctx.path) ?? ctx.node;
	// The first op writes down the order as drawn, every child placed.
	const shown = (key: string) => {
		const child = node.children.get(key);
		return child !== undefined && !child.hidden;
	};
	const order = node.order ?? new KeyedOrder(indexedOrder([...node.children.keys()]), shown);
	let drop: string[] | null;
	try {
		const why = refuse?.(node.props);
		if (why) throw new OrderError(why);
		// A new order goes with the frame on its own when the frame fails.
		const inverse = node.order ? orderInverse(op, payload, order) : null;
		drop = applyOrderOp(op, payload, order, (key) => node.children.has(key), shown);
		if (inverse && drop) store.record(inverse);
	} catch (err) {
		if (!(err instanceof OrderError)) throw err;
		store.send({
			op: OP_ERROR,
			ref: ctx.path,
			payload: { code: "payload_invalid", message: `${op}: ${err.message}` },
			id: ctx.frame.id,
		});
		return;
	}
	if (!drop) return;
	store.batch(() => {
		store.setOrder(ctx.path, order);
		for (const segment of drop) store.remove([...ctx.path, segment] as Path);
	});
}
