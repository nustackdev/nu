// The browser store, as a tree.
//
// One node is three things: a `type`, a bag of `props`, and `children`
// keyed by segment (plus the `hidden` flag the visibility ops set). `type` is
// null for a node that exists only because something below it was written.
// `value` is just a prop, not a field of its own -- a node's current value
// lives at `props.value` like everything else.
//
// Writes autovivify. A frame carries a `chain`, root-first, one triple per
// level, so a write to `a.b.c` creates `a` and `b` with the type and props
// each was annotated with, exactly like a kv set on a nested path. Nothing is
// mounted ahead of time and there is no fields list. Chain props are a seed
// for a level being created, never an update to one already there.
//
// A node's type is fixed once named. A chain that names another type for a
// node already there is refused whole: nothing lands, `onError` reports it and
// a frame from the server gets an `error` frame back. Changing what sits at an
// address takes a `remove` first.
//
// Readers subscribe per path. A write wakes the readers of what it touched
// and nobody else: the node's own readers when its type, props or hidden
// flag change, and its parent's children readers when it comes, goes, gets
// its type or is hidden or shown. No reader wakes for a change below what it
// reads; one that wants a fold over its children subscribes to each child,
// and to `subscribeEach` to hear which children came and went by name.
// Nodes are live objects mutated in place; only a node's `props` object is
// replaced when its props change, so a reader can compare props by identity.
// No write copies anything but the one props object it changes.
//
// Errors never leave `dispatch`. A frame is applied whole or not at all: the
// generic ops check before they change anything (type fixity, order payloads),
// and an op that runs a type's handler is applied under an undo log, so a
// handler that throws halfway leaves the tree as it was before the frame.
// `onError` has the throw and the server gets an `internal` error frame. The
// log covers every store write (`write`, `setProps`, `setHidden`, `setOrder`,
// `remove`, whose teardown waits for the frame to hold, and what a handler
// logs through `record`, as the order ops do); it cannot take back a frame
// already sent, or a live node a handler changed by hand. A removed node's
// teardown runs early when the frame writes its path again, since the
// teardowns are keyed by path; a frame that fails after that gets the node
// back without what it held.
// A reader that throws is reported the same way, and the rest still wake:
// its bug is its own, never the writer's, and never the connection's.
//
// React-free on purpose, so core stays usable from a worker, a test, or
// anywhere else with no DOM. The React bindings and the component registry
// live in ../tree.

import type { KeyedOrder } from "./order";
import { type ChainLevel, type ErrorPayload, type Frame, OP_ERROR } from "./protocol";

/** A node's address: segments, root-first. A segment may contain any character. */
export type Path = string[];

export type Props = Record<string, unknown>;

// A Map and not a plain object: render order is insertion order, and an
// object hoists integer-like keys to the front, so a segment like "0" or an
// index from a dynamic ref would silently jump the queue.
//
// `hidden` lives on the node and not in its props, so no prop merge and no
// type's own write handler can clobber it. Unset means shown.
export type Node = {
	type: string | null;
	props: Props;
	children: Map<string, Node>;
	hidden?: boolean;
	// The props the node's slot declared, as they came on the chain that
	// created it. Never written after that, so a reset (an input back to its
	// declared value) has something to go back to once the live props moved.
	seed?: Props;
	// The keyed order of an ordered collection (see `order.ts`), once the
	// first order op arrived. Unset: children draw in the default order.
	order?: KeyedOrder;
};

/** Alias for consumers where the DOM's `Node` is also in scope. */
export type TreeNode = Node;

// One level of a write's chain: the segment, the type the level should have,
// and the props its slot declared. This is the wire `ChainLevel`: a frame
// that arrives with no chain gets one synthesized from its ref, and those
// levels know neither type nor props.
//
// Chain props are a create-time seed and nothing else. The same chain rides
// along on every write to anything below that level, carrying the declared
// defaults, so merging them into a level that already exists would stomp on
// whatever the program set at runtime. An existing level is compared by type
// and otherwise left alone.
export type ChainStep = ChainLevel;

// A frame as it arrives. The chain is the wire type, so this is `Frame`; the
// alias stays because the store talks about frames it may have synthesized.
export type TreeFrame = Frame;

/** The op vocabulary. There is no mount and no unmount. */
export const OPS = {
	write: "write",
	// Chain only, no payload: brings a node into being ahead of the first
	// write to it. What a boot batch is made of.
	init: "init",
	remove: "remove",
	// Chain only, no payload, like init. Hide keeps the node, its props and
	// its children (state survives, the browser just draws nothing); display
	// shows it again. Every type takes them, none handles them.
	hide: "hide",
	display: "display",
	// Payload `{field}` or null. Null (or no field) asks for the node's main
	// read; a field names one of its other reads. See `Reads`.
	read: "read",
	notify: "notify",
	// Server to browser, plain path, payload `{event}`: someone on the
	// server listens for `event` on this ref (`*` for every event), or
	// stopped listening. Kept by path, apart from the nodes: see `isWatched`.
	watch: "watch",
	unwatch: "unwatch",
	// Browser to server, payload a list of `[ref, payload]` pairs in order:
	// several notifies in one frame.
	batch: "batch",
} as const;

export type NodeCtx = {
	path: Path;
	/** The node the frame is for (the live node, not a copy). */
	node: Node;
	/** Mutate this node's own props. */
	update: (mutate: (props: Props) => void) => void;
	/** Send a frame rooted at this node. */
	send: (op: string, payload: unknown, id?: string) => void;
	store: TreeStore;
	frame: TreeFrame;
};

export type NodeHandler = (ctx: NodeCtx, payload: unknown) => void;

export type DisposeCtx = { path: Path; node: Node };

/**
 * What a read answers, per field, from the node's props. `""` is the main
 * read (the ref itself on the server); any other key is a named read
 * (`tree.expanded()` asks for `expanded`). A type with no `""` entry answers
 * its main read with `props.value`.
 */
export type Reads = Record<string, (props: Props) => unknown>;

/** What a type contributes to the store: inbound ops, reads and teardown. */
export type Behaviour = {
	handlers?: Record<string, NodeHandler>;
	reads?: Reads;
	dispose?: (ctx: DisposeCtx) => void;
};

/** The event a watch matching every event names. */
export const ANY_EVENT = "*";

/** The event a `watch` / `unwatch` frame names, or null when it names none. */
export function watchEvent(payload: unknown): string | null {
	if (!isPlainProps(payload)) return null;
	const event = payload.event;
	return typeof event === "string" && event !== "" ? event : null;
}

/** The field a read frame asks for: `""` for the main read. */
export function readField(payload: unknown): string {
	if (!isPlainProps(payload)) return "";
	const field = payload.field;
	return typeof field === "string" ? field : "";
}

/**
 * One field of a node, through its type's `reads`. Undefined when the type
 * declares no such field; the main read always answers (`props.value`, or
 * null, when the type declares none).
 */
export function readNode(
	behaviour: Behaviour | undefined,
	props: Props,
	field = "",
): { value: unknown } | undefined {
	const reader = behaviour?.reads?.[field];
	if (reader) return { value: reader(props) };
	if (field === "") return { value: props.value ?? null };
	return undefined;
}

export type Resolve = (type: string) => Behaviour | undefined;

/**
 * Which readers of a path a change wakes. `node`: the node's own type, props
 * and hidden flag, and whether it is there at all. `children`: which children
 * it has, their types, hidden flags and its keyed order.
 */
export type Scope = "node" | "children";

export type Listener = () => void;

/** A reader of which children changed: called with each one's segment. */
export type EachListener = (segment: string) => void;

export type TreeStore = {
	/** The root node. Live: read it, never write it. */
	readonly root: Node;
	/**
	 * Walk the chain, creating what is missing, then merge `props` into the leaf.
	 * False when the chain names a kind other than a node's already there: the
	 * write is refused whole and `onError` has it.
	 */
	write: (chain: ChainStep[], props?: Props) => boolean;
	/** Drop a subtree, running dispose down the branch. Server-driven only. */
	remove: (path: Path) => void;
	getIn: (path: Path) => Node | null;
	/** Merge props into an existing node. No-op when the node is not there. */
	setProps: (path: Path, props: Props) => void;
	/** Hide or show an existing node. No-op when the node is not there. */
	setHidden: (path: Path, hidden: boolean) => void;
	/**
	 * Keep `order` as the node's keyed order and wake its children readers.
	 * What an order op calls once it changed the order. No-op when the node
	 * is not there.
	 */
	setOrder: (path: Path, order: KeyedOrder) => void;
	/**
	 * Call `listener` after each change in `scope` at `path`. The path need
	 * not exist yet. Returns the unsubscribe.
	 */
	subscribe: (path: Path, listener: Listener, scope?: Scope) => () => void;
	/**
	 * Call `listener` with the segment of each child of `path` that came,
	 * went, got its type, or was hidden or shown, once per child per wake
	 * (a keyed order change names no child). What a fold over many children
	 * keeps in step with, so a change costs the children it names and never
	 * a walk of the rest. The path need not exist yet. Returns the unsubscribe.
	 */
	subscribeEach: (path: Path, listener: EachListener) => () => void;
	/** Run `fn`, waking each reader once after it returns, not once per change. */
	batch: <T>(fn: () => T) => T;
	/**
	 * Log how to take back a change the store cannot see (a keyed order a
	 * handler changed in place), so a frame that fails later undoes it too.
	 * No-op outside a frame.
	 */
	record: (undo: () => void) => void;
	/**
	 * Whether the server listens for `event` on the node at `path`: a watch on
	 * that event or on `*`. A node sends only the events this answers true for.
	 */
	isWatched: (path: Path, event: string) => boolean;
	/** Start sending `event` from `path`; what a `watch` frame does. */
	watch: (path: Path, event: string) => void;
	/** Stop sending `event` from `path`; what an `unwatch` frame does. */
	unwatch: (path: Path, event: string) => void;
	/** Forget every watch: a new connection's session watches afresh. */
	unwatchAll: () => void;
	/**
	 * Count every event as watched, whatever the table holds. For a host whose
	 * server sends no watches, and for tests that drive nodes with no server.
	 */
	setWatchAll: (on: boolean) => void;
	/**
	 * Route an inbound frame to its node, by node type and frame op. Never
	 * throws: a frame that fails is reported and leaves the tree untouched.
	 */
	dispatch: (frame: TreeFrame) => void;
	/** Outbound. No-op until a sender is set. */
	send: (frame: TreeFrame) => void;
	setSender: (send: ((frame: TreeFrame) => void) | null) => void;
	setResolve: (resolve: Resolve) => void;
	/**
	 * Who reads where: the listener count per path and scope, paths with none
	 * left out. A debugging aid (and what a leak test counts); it walks every
	 * path that has a reader, so keep it out of hot code.
	 */
	readers: () => ReaderCount[];
};

/** One row of `TreeStore.readers`. */
export type ReaderCount = { path: Path; node: number; children: number; each: number };

export type TreeStoreOptions = {
	/** Behaviour lookup by type name. The node registry supplies this. */
	resolve?: Resolve;
	send?: (frame: TreeFrame) => void;
	/**
	 * Where a refused write, a failed frame, an inbound error frame and a
	 * reader that threw are reported. `cause` is the thrown value, when there
	 * is one. Default: `console.error`.
	 */
	onError?: (message: string, path: Path, cause?: unknown) => void;
};

function describe(err: unknown): string {
	return err instanceof Error ? err.message : String(err);
}

export function emptyNode(type: string | null = null): Node {
	return { type, props: {}, children: new Map() };
}

function isPlainProps(v: unknown): v is Props {
	return typeof v === "object" && v !== null && !Array.isArray(v);
}

/** A write payload as props: an object merges, anything else lands on `value`. */
export function asProps(payload: unknown): Props {
	return isPlainProps(payload) ? payload : { value: payload };
}

/** The chain a frame carries, or an untyped one built from its ref. */
export function frameChain(frame: TreeFrame): ChainStep[] {
	if (frame.chain) return frame.chain;
	return frame.ref.map((segment) => [segment, null] as ChainStep);
}

/** Where `chain` names a type other than the node already there has, or null. */
export function kindConflict(
	root: Node,
	chain: ChainStep[],
): { path: Path; have: string; want: string } | null {
	let node: Node = root;
	const here: Path = [];
	for (const [segment, rawType] of chain) {
		const child = node.children.get(segment);
		if (!child) return null;
		here.push(segment);
		const want = rawType ?? null;
		// An untyped side on either end is no claim: a synthesized chain names
		// no type, and an autovivified level takes the first one named.
		if (want !== null && child.type !== null && child.type !== want) {
			return { path: [...here], have: child.type, want };
		}
		node = child;
	}
	return null;
}

function mismatch(conflict: { path: Path; have: string; want: string }): string {
	return (
		`kind mismatch at ${conflict.path.join(" / ")}: the node is ${conflict.have}, ` +
		`the write names ${conflict.want}; remove it first to put another kind there`
	);
}

/** Pure lookup from a node down. */
export function getNode(root: Node, path: Path): Node | null {
	let node: Node = root;
	for (const segment of path) {
		const next = node.children.get(segment);
		if (!next) return null;
		node = next;
	}
	return node;
}

// Post-order: a child tears down before its parent.
function walkRemoved(node: Node, path: Path, out: DisposeCtx[]): void {
	for (const [segment, child] of node.children) {
		walkRemoved(child, [...path, segment], out);
	}
	out.push({ path, node });
}

/** Stable key for a path. Segments can hold anything, so join safely. */
export function pathKey(path: Path): string {
	return JSON.stringify(path);
}

type Readers = { node?: Set<Listener>; children?: Set<Listener>; each?: Set<EachListener> };

export function createTreeStore(options: TreeStoreOptions = {}): TreeStore {
	let resolve: Resolve = options.resolve ?? (() => undefined);
	let outbound = options.send ?? null;
	const toConsole = (message: string, path: Path, cause?: unknown) =>
		cause === undefined
			? console.error(`nu.ui [${path.join(" / ")}]: ${message}`)
			: console.error(`nu.ui [${path.join(" / ")}]: ${message}`, cause);
	const hostOnError = options.onError;
	// A host's `onError` that throws must not cut a flush short or leave
	// `dispatch`: its throw goes to the console with what it was reporting.
	const onError = (message: string, path: Path, cause?: unknown) => {
		if (!hostOnError) return toConsole(message, path, cause);
		try {
			hostOnError(message, path, cause);
		} catch (err) {
			toConsole(message, path, cause);
			console.error("nu.ui: onError threw", err);
		}
	};

	let root = emptyNode();

	// What the server listens to, per path: event names, `*` for all of them.
	// Kept out of the node tree on purpose. A watch may land before the node
	// is drawn, and survives a remove and a redraw at the same path: the
	// server's subscription is to the address, not to one incarnation of the
	// node. Nothing renders from it, so nobody is woken. The server counts its
	// listeners and sends one watch and one unwatch per (path, event), so a
	// set is enough here.
	const watches = new Map<string, Set<string>>();
	let watchAll = false;

	// Readers by path key.
	const readers = new Map<string, Readers>();

	// Listeners due, each with the path it reads (for the report when one
	// throws), woken once the outermost change returns.
	let depth = 0;
	const due = new Map<Listener, Path>();
	// Readers of which children changed, each with its path and the
	// segments due to it.
	const dueEach = new Map<EachListener, { path: Path; segments: Set<string> }>();

	const wakeSet = (set: Set<Listener> | undefined, path: Path) => {
		if (set) for (const fn of set) due.set(fn, path);
	};
	const wakeEach = (set: Set<EachListener> | undefined, path: Path, segment: string) => {
		if (!set) return;
		for (const fn of set) {
			let entry = dueEach.get(fn);
			if (!entry) {
				entry = { path, segments: new Set() };
				dueEach.set(fn, entry);
			}
			entry.segments.add(segment);
		}
	};
	// The node at `path` changed itself.
	const changedNode = (path: Path) => wakeSet(readers.get(pathKey(path))?.node, path);
	// The children of the node at `path` changed: the child at `segment`,
	// or (none named) their keyed order.
	const changedChildren = (path: Path, segment?: string) => {
		const own = readers.get(pathKey(path));
		if (!own) return;
		wakeSet(own.children, path);
		if (segment !== undefined) wakeEach(own.each, path, segment);
	};

	// Wake every reader due. One that throws is reported and the rest still
	// run; nothing comes back out to the writer.
	const flush = () => {
		const woken = [...due];
		due.clear();
		const fed = [...dueEach];
		dueEach.clear();
		for (const [listener, path] of woken) {
			try {
				listener();
			} catch (err) {
				onError(`a reader threw: ${describe(err)}`, path, err);
			}
		}
		for (const [listener, { path, segments }] of fed) {
			for (const segment of segments) {
				try {
					listener(segment);
				} catch (err) {
					onError(`a reader threw: ${describe(err)}`, path, err);
				}
			}
		}
	};

	const batch = <T>(fn: () => T): T => {
		depth++;
		try {
			return fn();
		} finally {
			depth--;
			if (depth === 0 && (due.size || dueEach.size)) flush();
		}
	};

	// The undo log of the frame being applied under `atomically`, the nodes
	// it removed (by path key), whose teardown waits for the frame to hold,
	// and the parents whose child order a remove already saved. Null outside
	// one, so a write that is not part of a frame logs nothing. `frames` is
	// every frame open, innermost last, for a write to find a held teardown
	// at its path in any of them.
	type Open = { undo: (() => void)[]; held: Map<string, DisposeCtx[]>; saved: Set<Node> };
	const frames: Open[] = [];
	let undo: (() => void)[] | null = null;
	let held: Map<string, DisposeCtx[]> | null = null;
	let saved: Set<Node> | null = null;
	const record = (fn: () => void) => {
		undo?.push(fn);
	};
	const hold = (removed: DisposeCtx[]) => {
		if (!held) return runDispose(removed);
		for (const ctx of removed) {
			const key = pathKey(ctx.path);
			const at = held.get(key);
			if (at) at.push(ctx);
			else held.set(key, [ctx]);
		}
	};
	// A node is written where one removed in this frame was: the old one's
	// teardown, keyed by path like the new one's state, runs now, before it
	// could wipe what the new one holds.
	const disposeHeldAt = (path: Path) => {
		const key = pathKey(path);
		for (const frame of frames) {
			const at = frame.held.get(key);
			if (!at) continue;
			frame.held.delete(key);
			runDispose(at);
		}
	};

	// Run `fn` whole or not at all. Every store write in it logs how to take
	// itself back; when `fn` throws, the log runs backwards and the throw goes
	// on. Readers already due still wake and read the tree as it was, which
	// compares equal, so nothing redraws. Nested: an inner one that holds
	// hands its log to the outer one, which can still take it back. A step of
	// the log that throws is reported and the rest still run.
	const atomically = (fn: () => void) => {
		const outer = { undo, held, saved };
		const frame: Open = { undo: [], held: new Map(), saved: new Set() };
		frames.push(frame);
		undo = frame.undo;
		held = frame.held;
		saved = frame.saved;
		try {
			fn();
		} catch (err) {
			for (let i = frame.undo.length - 1; i >= 0; i--) {
				try {
					frame.undo[i]();
				} catch (stepErr) {
					onError(`taking a frame back threw: ${describe(stepErr)}`, [], stepErr);
				}
			}
			throw err;
		} finally {
			frames.pop();
			undo = outer.undo;
			held = outer.held;
			saved = outer.saved;
		}
		const removed = [...frame.held.values()].flat();
		if (undo) {
			for (const step of frame.undo) undo.push(step);
			hold(removed);
		} else runDispose(removed);
	};

	const runDispose = (removed: DisposeCtx[]) => {
		for (const ctx of removed) {
			const behaviour = ctx.node.type ? resolve(ctx.node.type) : undefined;
			if (!behaviour?.dispose) continue;
			try {
				behaviour.dispose(ctx);
			} catch (err) {
				console.warn(`nu.ui: dispose threw for ${ctx.path.join(" / ")}`, err);
			}
		}
	};

	const setProps = (path: Path, props: Props) => {
		const node = getNode(root, path);
		if (!node) return;
		batch(() => {
			const before = node.props;
			node.props = { ...node.props, ...props };
			record(() => {
				node.props = before;
			});
			changedNode(path);
		});
	};

	const write = (chain: ChainStep[], props?: Props): boolean => {
		const path = chain.map((step) => step[0]);
		const conflict = kindConflict(root, chain);
		if (conflict) {
			onError(mismatch(conflict), path);
			return false;
		}
		batch(() => {
			let node = root;
			const here: Path = [];
			for (const [segment, rawType, stepProps] of chain) {
				const parentPath = [...here];
				here.push(segment);
				const type = rawType ?? null;
				let child = node.children.get(segment);
				if (!child) {
					child = emptyNode(type);
					if (stepProps) {
						child.props = { ...stepProps };
						child.seed = { ...stepProps };
					}
					node.children.set(segment, child);
					// A child written with no place in its parent's keyed order
					// takes the last one; one written into its place shows there.
					const parent = node;
					const order = node.order;
					const placed = order?.has(segment) ?? false;
					const shown = order?.shows(segment) ?? false;
					if (order) {
						if (placed) order.setShown(segment, true);
						else order.insert(segment, order.size, true);
					}
					record(() => {
						parent.children.delete(segment);
						if (order && placed) order.setShown(segment, shown);
						else order?.delete(segment);
					});
					if (frames.some((f) => f.held.size)) disposeHeldAt(here);
					changedChildren(parentPath, segment);
					changedNode([...here]);
				} else if (child.type === null && type !== null) {
					// Autovivified earlier by something below it, so it never
					// got its declared props. This write names its type, which
					// is when it really comes into being.
					const named = child;
					const { props: before, seed } = child;
					child.type = type;
					if (stepProps) {
						child.props = { ...child.props, ...stepProps };
						child.seed = { ...stepProps };
					}
					record(() => {
						named.type = null;
						named.props = before;
						if (seed) named.seed = seed;
						else delete named.seed;
					});
					changedChildren(parentPath, segment);
					changedNode([...here]);
				}
				// Otherwise: the level is already there with the right type.
				// The chain says nothing new about it.
				node = child;
			}
			if (props && Object.keys(props).length) {
				const leaf = node;
				const before = node.props;
				node.props = { ...node.props, ...props };
				record(() => {
					leaf.props = before;
				});
				changedNode(path);
			}
		});
		return true;
	};

	const remove = (path: Path) => {
		const removed: DisposeCtx[] = [];
		batch(() => {
			if (!path.length) {
				walkRemoved(root, [], removed);
				const before = root;
				root = emptyNode();
				record(() => {
					root = before;
				});
			} else {
				const parent = getNode(root, path.slice(0, -1));
				const segment = path[path.length - 1];
				const node = parent?.children.get(segment);
				if (!parent || !node) return;
				walkRemoved(node, path, removed);
				const order = parent.order;
				const shown = order?.shows(segment) ?? false;
				// Taking it back puts it where it was. With a keyed order the
				// map's own order draws nothing; without one it is the draw
				// order, so the first remove under a parent in a frame saves
				// its keys, once, and taking that remove back (the last step
				// for this parent) lays the map out in that order again.
				if (saved && !order && !saved.has(parent)) {
					saved.add(parent);
					const keys = [...parent.children.keys()];
					record(() => {
						const now = new Map(parent.children);
						parent.children.clear();
						for (const key of keys) {
							const child = now.get(key);
							if (!child) continue;
							parent.children.set(key, child);
							now.delete(key);
						}
						for (const [key, child] of now) parent.children.set(key, child);
					});
				}
				parent.children.delete(segment);
				// The place stays, empty, so a child written back lands there.
				order?.setShown(segment, false);
				record(() => {
					parent.children.set(segment, node);
					order?.setShown(segment, shown);
				});
				changedChildren(path.slice(0, -1), segment);
			}
			// Everyone reading something that went away hears it, and a
			// reader of which children changed hears of each of them.
			for (const { path: at, node: gone } of removed) {
				const own = readers.get(pathKey(at));
				if (!own) continue;
				wakeSet(own.node, at);
				wakeSet(own.children, at);
				if (own.each) for (const segment of gone.children.keys()) wakeEach(own.each, at, segment);
			}
		});
		hold(removed.filter((ctx) => ctx.node.type !== null));
	};

	const store: TreeStore = {
		get root() {
			return root;
		},

		write,
		remove,
		setProps,
		batch,

		getIn: (path) => getNode(root, path),

		setHidden: (path, hidden) => {
			const node = getNode(root, path);
			if (!node || Boolean(node.hidden) === hidden) return;
			batch(() => {
				const segment = path[path.length - 1];
				const order = path.length ? getNode(root, path.slice(0, -1))?.order : undefined;
				const shown = order?.shows(segment) ?? false;
				if (hidden) node.hidden = true;
				else delete node.hidden;
				record(() => {
					if (hidden) delete node.hidden;
					else node.hidden = true;
					order?.setShown(segment, shown);
				});
				changedNode(path);
				if (path.length) {
					order?.setShown(segment, !hidden);
					changedChildren(path.slice(0, -1), segment);
				}
			});
		},

		setOrder: (path, order) => {
			const node = getNode(root, path);
			if (!node) return;
			batch(() => {
				const before = node.order;
				node.order = order;
				record(() => {
					if (before) node.order = before;
					else delete node.order;
				});
				changedChildren(path);
			});
		},

		subscribe: (path, listener, scope = "node") => {
			const key = pathKey(path);
			let own = readers.get(key);
			if (!own) {
				own = {};
				readers.set(key, own);
			}
			let set = own[scope];
			if (!set) {
				set = new Set();
				own[scope] = set;
			}
			set.add(listener);
			return () => {
				const now = readers.get(key);
				const listeners = now?.[scope];
				if (!now || !listeners?.delete(listener)) return;
				if (!listeners.size) delete now[scope];
				if (!now.node && !now.children && !now.each) readers.delete(key);
			};
		},

		subscribeEach: (path, listener) => {
			const key = pathKey(path);
			let own = readers.get(key);
			if (!own) {
				own = {};
				readers.set(key, own);
			}
			if (!own.each) own.each = new Set();
			own.each.add(listener);
			return () => {
				const now = readers.get(key);
				if (!now?.each?.delete(listener)) return;
				dueEach.delete(listener);
				if (!now.each.size) delete now.each;
				if (!now.node && !now.children && !now.each) readers.delete(key);
			};
		},

		record,

		isWatched: (path, event) => {
			if (watchAll) return true;
			const events = watches.get(pathKey(path));
			return events !== undefined && (events.has(event) || events.has(ANY_EVENT));
		},

		watch: (path, event) => {
			const key = pathKey(path);
			let events = watches.get(key);
			if (!events) {
				events = new Set();
				watches.set(key, events);
			}
			events.add(event);
		},

		unwatch: (path, event) => {
			const key = pathKey(path);
			const events = watches.get(key);
			if (!events) return;
			events.delete(event);
			if (events.size === 0) watches.delete(key);
		},

		unwatchAll: () => {
			watches.clear();
		},

		setWatchAll: (on) => {
			watchAll = on;
		},

		send: (frame) => {
			if (outbound) outbound(frame);
		},

		setSender: (sender) => {
			outbound = sender;
		},

		setResolve: (next) => {
			resolve = next;
		},

		readers: () => {
			const out: ReaderCount[] = [];
			for (const [key, own] of readers) {
				out.push({
					path: JSON.parse(key) as Path,
					node: own.node?.size ?? 0,
					children: own.children?.size ?? 0,
					each: own.each?.size ?? 0,
				});
			}
			return out;
		},

		// One frame, one wake: every change it makes lands before a reader
		// runs. A frame that throws is reported here and goes no further, so
		// the connection that delivered it carries on with the next.
		dispatch: (frame) =>
			batch(() => {
				try {
					dispatchFrame(frame);
				} catch (err) {
					const message = `${frame.op} failed: ${describe(err)}`;
					onError(message, frame.ref, err);
					store.send({
						op: OP_ERROR,
						ref: frame.ref,
						payload: { code: "internal", message } satisfies ErrorPayload,
						id: frame.id,
					});
				}
			}),
	};

	const dispatchFrame = (frame: TreeFrame) => {
		if (frame.op === OP_ERROR) {
			const payload = (frame.payload ?? {}) as Partial<ErrorPayload>;
			onError(`server: ${payload.message ?? payload.code ?? "error"}`, frame.ref);
			return;
		}
		// A chain the store refused never reaches a handler; the server
		// hears why, since the write it sent did not land.
		const refuse = () => {
			const conflict = kindConflict(root, frameChain(frame));
			const message = conflict ? mismatch(conflict) : "write refused";
			store.send({
				op: OP_ERROR,
				ref: frame.ref,
				payload: { code: "kind_mismatch", message } satisfies ErrorPayload,
				id: frame.id,
			});
		};
		if (frame.op === OPS.watch || frame.op === OPS.unwatch) {
			// Generic for every type, and no node needed: the table is
			// keyed by path, so a watch may come before the node does.
			const event = watchEvent(frame.payload);
			if (event === null) {
				onError(`${frame.op} names no event`, frame.ref);
				return;
			}
			if (frame.op === OPS.watch) store.watch(frame.ref, event);
			else store.unwatch(frame.ref, event);
			return;
		}
		if (frame.op === OPS.remove) {
			// Watches stay: they belong to the path, and the node may be
			// drawn there again.
			remove(frame.ref);
			return;
		}
		const chain = frameChain(frame);
		if (frame.op === OPS.init) {
			// Structure and nothing else. An init carries no payload, so it
			// never touches a value the program already set.
			if (!write(chain)) refuse();
			return;
		}
		if (frame.op === OPS.hide || frame.op === OPS.display) {
			// Structure first (the node may not exist yet), then the flag.
			// Generic for every type, never a handler's call.
			if (!write(chain)) {
				refuse();
				return;
			}
			store.setHidden(frame.ref, frame.op === OPS.hide);
			return;
		}
		// From here on a type's handler may run: applied whole or not at all.
		atomically(() => applyOp(frame, chain, refuse));
	};

	// An op that may reach a type's handler: a write, a read, or any op of
	// the type's own. Runs under `atomically`.
	const applyOp = (frame: TreeFrame, chain: ChainStep[], refuse: () => void) => {
		const handlerFor = (node: Node | null) => {
			const behaviour = node?.type ? resolve(node.type) : undefined;
			return behaviour?.handlers?.[frame.op];
		};
		if (frame.op === OPS.write) {
			// Structure first, always: the node may not exist yet, so the
			// chain runs before anything can be looked up by type.
			if (!write(chain)) {
				refuse();
				return;
			}
			const written = getNode(root, frame.ref);
			if (!written) return;
			const custom = handlerFor(written);
			if (custom) {
				// The type owns what its payload means.
				custom(makeCtx(store, frame, written), frame.payload);
				return;
			}
			if (frame.payload !== undefined) setProps(frame.ref, asProps(frame.payload));
			return;
		}
		// Any other op that carries a chain brings its node into being first,
		// the same way a write does: a Card's `set_title` may be the first
		// frame that ever names that Card. A frame with no chain is addressed
		// at a node that should already be there.
		if (frame.chain && !write(chain)) {
			refuse();
			return;
		}
		const node = getNode(root, frame.ref);
		if (!node) {
			onError(`no node for op "${frame.op}"`, frame.ref);
			return;
		}
		const handler = handlerFor(node);
		if (handler) {
			handler(makeCtx(store, frame, node), frame.payload);
			return;
		}
		if (frame.op === OPS.read) {
			// The server is asking for one field of the node, the main read
			// when it names none. Same id back so its future resolves, a
			// value or an error. A type whose read needs more than its props
			// (a Form gathers its children) keeps a `read` handler, which
			// answered above.
			const field = readField(frame.payload);
			const found = readNode(node.type ? resolve(node.type) : undefined, node.props, field);
			if (found) {
				store.send({ op: OPS.read, ref: frame.ref, payload: found.value, id: frame.id });
				return;
			}
			store.send({
				op: OP_ERROR,
				ref: frame.ref,
				payload: {
					code: "payload_invalid",
					message: `${node.type ?? "untyped node"} has no read "${field}"`,
				} satisfies ErrorPayload,
				id: frame.id,
			});
			return;
		}
		onError(`op "${frame.op}" not supported by ${node.type ?? "untyped node"}`, frame.ref);
	};

	return store;
}

function makeCtx(store: TreeStore, frame: TreeFrame, node: Node): NodeCtx {
	const path = frame.ref;
	return {
		path,
		node,
		frame,
		store,
		update: (mutate) => {
			const next: Props = { ...(store.getIn(path)?.props ?? node.props) };
			mutate(next);
			store.setProps(path, next);
		},
		send: (op, payload, id) => store.send({ op, ref: path, payload, id }),
	};
}
