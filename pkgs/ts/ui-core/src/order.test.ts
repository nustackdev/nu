// Keyed order: the order itself, the op math, and the handlers over a real store.

import { describe, expect, it } from "vitest";
import {
	applyOrderOp,
	drawCount,
	drawOrder,
	drawWindow,
	indexedOrder,
	KeyedOrder,
	ORDER_OPS,
	OrderError,
	orderHandlers,
} from "./order";
import { type Behaviour, createTreeStore, type TreeFrame } from "./tree";

// One op on an order of `keys`, every key with a child unless `present` says.
function op(name: string, payload: unknown, keys: string[], present: string[] = keys) {
	const order = new KeyedOrder(keys);
	const drop = applyOrderOp(name, payload, order, (k) => present.includes(k));
	return { order: [...order], drop };
}

describe("default order", () => {
	it("sorts indices by number and keeps names where written", () => {
		expect(indexedOrder(["2", "a", "0", "b", "1"])).toEqual(["0", "a", "1", "b", "2"]);
	});
});

describe("KeyedOrder", () => {
	it("keeps each key once, in order", () => {
		const order = new KeyedOrder(["a", "b", "a", "c"]);
		expect([...order]).toEqual(["a", "b", "c"]);
		expect(order.size).toBe(3);
		expect(order.indexOf("c")).toBe(2);
		expect(order.indexOf("zz")).toBe(-1);
		expect(order.at(1)).toBe("b");
		expect(order.at(3)).toBeUndefined();
	});

	it("inserts at a clamped position and moves a key already there", () => {
		const order = new KeyedOrder(["a", "b"]);
		order.insert("n", 1);
		order.insert("z", 99);
		order.insert("a", 2);
		expect([...order]).toEqual(["n", "b", "a", "z"]);
	});

	it("slices a window and truncates the tail", () => {
		const order = new KeyedOrder(["a", "b", "c", "d", "e"]);
		expect(order.slice(1, 3)).toEqual(["b", "c"]);
		expect(order.slice(4, 10)).toEqual(["e"]);
		expect(order.truncate(2)).toEqual(["c", "d", "e"]);
		expect([...order]).toEqual(["a", "b"]);
		expect(order.has("c")).toBe(false);
	});

	it("agrees with a plain list over many random edits", () => {
		const order = new KeyedOrder();
		const list: string[] = [];
		let seed = 7;
		const rand = (n: number) => {
			seed = (seed * 1103515245 + 12345) % 2147483648;
			return seed % n;
		};
		for (let i = 0; i < 2000; i++) {
			const key = `k${rand(300)}`;
			if (rand(3) === 0) {
				const had = list.indexOf(key);
				if (had >= 0) list.splice(had, 1);
				expect(order.delete(key)).toBe(had >= 0);
			} else {
				const had = list.indexOf(key);
				if (had >= 0) list.splice(had, 1);
				const at = rand(list.length + 1);
				list.splice(at, 0, key);
				order.insert(key, at);
			}
		}
		expect([...order]).toEqual(list);
		for (const [i, key] of list.entries()) expect(order.indexOf(key)).toBe(i);
		expect(order.slice(10, 20)).toEqual(list.slice(10, 20));
	});

	it("counts and windows shown places only, over many random edits", () => {
		const order = new KeyedOrder();
		const list: string[] = [];
		const on = new Set<string>();
		let seed = 11;
		const rand = (n: number) => {
			seed = (seed * 1103515245 + 12345) % 2147483648;
			return seed % n;
		};
		for (let i = 0; i < 2000; i++) {
			const key = `k${rand(200)}`;
			const pick = rand(4);
			const had = list.indexOf(key);
			if (pick === 0) {
				if (had >= 0) list.splice(had, 1);
				on.delete(key);
				order.delete(key);
			} else if (pick === 1 && had >= 0) {
				const shows = rand(2) === 0;
				if (shows) on.add(key);
				else on.delete(key);
				order.setShown(key, shows);
			} else {
				// A move keeps whether the place shows; a new place shows by the coin.
				if (had >= 0) list.splice(had, 1);
				const at = rand(list.length + 1);
				list.splice(at, 0, key);
				if (had < 0) {
					const shows = rand(2) === 0;
					if (shows) on.add(key);
					order.insert(key, at, shows);
				} else order.insert(key, at);
			}
		}
		const shown = list.filter((k) => on.has(k));
		expect([...order]).toEqual(list);
		expect(order.shownCount).toBe(shown.length);
		expect(order.shownSlice(0)).toEqual(shown);
		expect(order.shownSlice(5, 17)).toEqual(shown.slice(5, 17));
		expect(order.slice(3, 40)).toEqual(list.slice(3, 40));
	});
});

describe("insert_item", () => {
	it("appends by default", () => {
		expect(op(ORDER_OPS.insert, { key: "n" }, ["0", "1"])).toEqual({
			order: ["0", "1", "n"],
			drop: [],
		});
	});

	it("places at a position, clamped", () => {
		expect(op(ORDER_OPS.insert, { key: "n", at: 1 }, ["a", "b"]).order).toEqual(["a", "n", "b"]);
		expect(op(ORDER_OPS.insert, { key: "n", at: 99 }, ["a"]).order).toEqual(["a", "n"]);
	});

	it("places before and after a key", () => {
		expect(op(ORDER_OPS.insert, { key: "n", before: "b" }, ["a", "b"]).order).toEqual([
			"a",
			"n",
			"b",
		]);
		expect(op(ORDER_OPS.insert, { key: "n", after: "a" }, ["a", "b"]).order).toEqual([
			"a",
			"n",
			"b",
		]);
	});

	it("moves a key already placed", () => {
		expect(op(ORDER_OPS.insert, { key: "b", at: 0 }, ["a", "b"]).order).toEqual(["b", "a"]);
	});

	it("refuses an anchor with no place, changing nothing", () => {
		const order = new KeyedOrder(["a"]);
		expect(() =>
			applyOrderOp(ORDER_OPS.insert, { key: "n", before: "zz" }, order, () => true),
		).toThrow(OrderError);
		expect([...order]).toEqual(["a"]);
	});
});

describe("move_item", () => {
	it("moves one place, the rest keep theirs", () => {
		expect(op(ORDER_OPS.move, { key: "2", at: 0 }, ["0", "1", "2"]).order).toEqual(["2", "0", "1"]);
		expect(op(ORDER_OPS.move, { key: "0" }, ["0", "1", "2"]).order).toEqual(["1", "2", "0"]);
	});

	it("refuses a key with no place", () => {
		expect(() => op(ORDER_OPS.move, { key: "q" }, ["a"])).toThrow(OrderError);
	});
});

describe("remove, truncate, keep", () => {
	it("removes one child and its place, a missing key is a no-op", () => {
		expect(op(ORDER_OPS.remove, { key: "b" }, ["a", "b", "c"])).toEqual({
			order: ["a", "c"],
			drop: ["b"],
		});
		expect(op(ORDER_OPS.remove, { key: "q" }, ["a"])).toEqual({ order: ["a"], drop: [] });
	});

	it("truncates to the first places, dropping only children there", () => {
		expect(op(ORDER_OPS.truncate, { count: 2 }, ["0", "1", "2", "x"], ["0", "1", "2"])).toEqual({
			order: ["0", "1"],
			drop: ["2"],
		});
		expect(op(ORDER_OPS.truncate, { count: 0 }, ["a"])).toEqual({ order: [], drop: ["a"] });
	});

	it("keeps the keys named, where they are", () => {
		expect(op(ORDER_OPS.keep, { keys: ["c", "a", "zz"] }, ["a", "b", "c"])).toEqual({
			order: ["a", "c"],
			drop: ["b"],
		});
	});

	it("refuses a bad payload", () => {
		expect(() => op(ORDER_OPS.truncate, { count: -1 }, [])).toThrow(OrderError);
		expect(() => op(ORDER_OPS.keep, { keys: "a" }, [])).toThrow(OrderError);
		expect(() => op(ORDER_OPS.remove, {}, [])).toThrow(OrderError);
	});
});

describe("order_items", () => {
	it("puts the named first, the rest keep theirs after", () => {
		expect(op(ORDER_OPS.order, { keys: ["c", "zz", "a"] }, ["a", "b", "c", "d"]).order).toEqual([
			"c",
			"a",
			"b",
			"d",
		]);
	});

	it("is not one of the ops for anything else", () => {
		expect(op("write", {}, []).drop).toBeNull();
	});
});

describe("handlers over a store", () => {
	const frame = (opName: string, payload: unknown, id?: string): TreeFrame => ({
		op: opName,
		ref: ["l"],
		payload,
		id,
	});

	function setup() {
		const disposed: string[] = [];
		const sent: TreeFrame[] = [];
		const behaviours: Record<string, Behaviour> = {
			L: { handlers: orderHandlers() },
			T: { dispose: ({ path }) => disposed.push(path.join("/")) },
		};
		const store = createTreeStore({ resolve: (t) => behaviours[t], send: (f) => sent.push(f) });
		store.write([["l", "L", {}]]);
		for (const k of ["2", "0", "1"])
			store.write([
				["l", "L", {}],
				[k, "T", {}],
			]);
		const kids = () => [...(store.getIn(["l"])?.children.keys() ?? [])];
		const order = () => {
			const kept = store.getIn(["l"])?.order;
			return kept ? [...kept] : undefined;
		};
		const drawn = () => drawOrder(store.getIn(["l"]), true);
		return { store, disposed, sent, kids, order, drawn };
	}

	it("draws in index order until the first op, then keeps the order", () => {
		const { store, kids, order, drawn } = setup();
		expect(drawn()).toEqual(["0", "1", "2"]);
		const child = store.getIn(["l", "1"]);
		store.dispatch(frame(ORDER_OPS.move, { key: "2", at: 0 }));
		expect(order()).toEqual(["2", "0", "1"]);
		expect(kids()).toEqual(["2", "0", "1"]);
		expect(store.getIn(["l", "1"])).toBe(child);
	});

	it("drops children through the store, dispose included", () => {
		const { store, disposed, kids, order } = setup();
		store.dispatch(frame(ORDER_OPS.truncate, { count: 1 }));
		expect(kids()).toEqual(["0"]);
		expect(order()).toEqual(["0"]);
		expect(disposed.sort()).toEqual(["l/1", "l/2"]);
	});

	it("draws a child written into an inserted place there", () => {
		const { store, drawn } = setup();
		store.dispatch(frame(ORDER_OPS.insert, { key: "n", at: 0 }));
		expect(drawn()).toEqual(["0", "1", "2"]);
		store.write([
			["l", "L", {}],
			["n", "T", {}],
		]);
		expect(drawn()).toEqual(["n", "0", "1", "2"]);
	});

	it("gives a child written with no place the last one", () => {
		const { store, order, drawn } = setup();
		store.dispatch(frame(ORDER_OPS.move, { key: "0", at: 2 }));
		store.write([
			["l", "L", {}],
			["x", "T", {}],
		]);
		expect(order()).toEqual(["1", "2", "0", "x"]);
		expect(drawn()).toEqual(["1", "2", "0", "x"]);
	});

	it("keeps the place of a child removed on its own, and leaves out a hidden one", () => {
		const { store, order, drawn } = setup();
		store.dispatch(frame(ORDER_OPS.move, { key: "2", at: 0 }));
		store.remove(["l", "0"]);
		store.setHidden(["l", "1"], true);
		expect(order()).toEqual(["2", "0", "1"]);
		expect(drawn()).toEqual(["2"]);
	});

	it("wakes the children readers once per op", () => {
		const { store } = setup();
		let woken = 0;
		store.subscribe(["l"], () => woken++, "children");
		store.dispatch(frame(ORDER_OPS.truncate, { count: 1 }));
		expect(woken).toBe(1);
	});

	it("answers a payload it cannot apply with an error, changing nothing", () => {
		const { store, sent, order } = setup();
		store.dispatch(frame(ORDER_OPS.move, { key: "q" }, "7"));
		expect(order()).toBeUndefined();
		expect(sent).toHaveLength(1);
		expect(sent[0]).toMatchObject({ op: "error", ref: ["l"], id: "7" });
		expect((sent[0].payload as { code: string }).code).toBe("payload_invalid");
	});

	it("puts the order back when an outer frame fails after inner ops held", () => {
		const disposed: string[] = [];
		const behaviours: Record<string, Behaviour> = {
			L: {
				handlers: {
					...orderHandlers(),
					boom: (ctx) => {
						ctx.store.dispatch(frame(ORDER_OPS.move, { key: "0", at: 2 }));
						ctx.store.dispatch(frame(ORDER_OPS.truncate, { count: 1 }));
						ctx.store.dispatch(frame(ORDER_OPS.insert, { key: "n", at: 0 }));
						ctx.store.dispatch(frame(ORDER_OPS.keep, { keys: ["n"] }));
						throw new Error("outer");
					},
				},
			},
			T: { dispose: ({ path }) => disposed.push(path.join("/")) },
		};
		const store = createTreeStore({ resolve: (t) => behaviours[t], onError: () => {} });
		store.write([["l", "L", {}]]);
		for (const k of ["0", "1", "2"])
			store.write([
				["l", "L", {}],
				[k, "T", {}],
			]);
		store.dispatch(frame(ORDER_OPS.move, { key: "2", at: 0 }));
		store.setHidden(["l", "1"], true);
		const node = store.getIn(["l"]);
		const kept = node?.order;
		store.dispatch(frame("boom", null));
		expect(node?.order).toBe(kept);
		expect([...(kept ?? [])]).toEqual(["2", "0", "1"]);
		expect([...(node?.children.keys() ?? [])].sort()).toEqual(["0", "1", "2"]);
		expect(drawOrder(node ?? null)).toEqual(["2", "0"]);
		expect(drawCount(node ?? null)).toBe(2);
		expect(drawWindow(node ?? null, 0, 5)).toEqual(["2", "0"]);
		expect(disposed).toEqual([]);
	});

	it("turns an op down when the node refuses it, changing nothing", () => {
		const sent: TreeFrame[] = [];
		const behaviours: Record<string, Behaviour> = {
			G: {
				handlers: orderHandlers((props) =>
					props.cols ? "a placed grid keeps no order" : undefined,
				),
			},
		};
		const store = createTreeStore({ resolve: (t) => behaviours[t], send: (f) => sent.push(f) });
		store.write([["l", "G", { cols: "2fr 1fr" }]]);
		store.dispatch(frame(ORDER_OPS.remove, { key: "0" }, "9"));
		expect(store.getIn(["l"])?.order).toBeUndefined();
		expect(sent[0]).toMatchObject({ op: "error", ref: ["l"], id: "9" });
		expect((sent[0].payload as { message: string }).message).toContain("placed grid");
	});
});

describe("draw window", () => {
	function box(ordered: boolean) {
		const store = createTreeStore();
		for (const s of ["c", "1", "a", "0", "b", "2"])
			store.write([
				["box", "Box"],
				[s, "Text"],
			]);
		if (ordered) store.setOrder(["box"], new KeyedOrder(["b", "c", "a", "0", "1", "2"]));
		store.setHidden(["box", "a"], true);
		store.remove(["box", "1"]);
		store.write([
			["box", "Box"],
			["d", "Text"],
		]);
		return store.getIn(["box"]);
	}

	for (const ordered of [true, false]) {
		for (const indexed of [false, true]) {
			it(`reads the slice the draw order would (ordered ${ordered}, indexed ${indexed})`, () => {
				const node = box(ordered);
				const all = drawOrder(node, indexed);
				expect(drawCount(node)).toBe(all.length);
				for (const [start, end] of [
					[0, 2],
					[1, 4],
					[3, 99],
					[-1, 1],
					[2, 2],
				]) {
					expect(drawWindow(node, start, end, indexed)).toEqual(all.slice(Math.max(0, start), end));
				}
			});
		}
	}

	it("reads nothing for a node that is not there", () => {
		expect(drawWindow(null, 0, 5)).toEqual([]);
		expect(drawCount(null)).toBe(0);
	});
});
