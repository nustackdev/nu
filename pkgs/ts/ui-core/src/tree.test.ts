// The tree store, tested in isolation: no React, no socket, no server.
// Everything below is a plain frame in and a plain node out.

import { describe, expect, it, vi } from "vitest";
import { KeyedOrder } from "./order";
import { OP_ERROR } from "./protocol";
import {
	type Behaviour,
	type ChainStep,
	createTreeStore,
	type NodeCtx,
	OPS,
	type Scope,
	type TreeFrame,
} from "./tree";

function step(
	segment: string,
	type: string | null = null,
	props?: Record<string, unknown>,
): ChainStep {
	return props ? [segment, type, props] : [segment, type];
}

/** Child segments in order. The whole point of the Map, so read it directly. */
function segments(node: { children: Map<string, unknown> } | null): string[] {
	return node ? [...node.children.keys()] : [];
}

function frame(op: string, ref: string[], payload?: unknown, chain?: ChainStep[]): TreeFrame {
	return { op, ref, payload, chain };
}

describe("write", () => {
	it("autovivifies every level in one go", () => {
		const store = createTreeStore();
		store.write([step("page", "Page"), step("form", "Form"), step("inp", "Input")], {
			value: "hi",
		});

		const root = store.root;
		expect(segments(root)).toEqual(["page"]);
		const page = root.children.get("page");
		expect(page?.type).toBe("Page");
		expect(page?.children.get("form")?.type).toBe("Form");
		const inp = store.getIn(["page", "form", "inp"]);
		expect(inp).toEqual({ type: "Input", props: { value: "hi" }, children: new Map() });
	});

	it("leaves a level untyped when the chain does not name a type", () => {
		const store = createTreeStore();
		store.write([step("a"), step("b", "Text")], { value: 1 });
		expect(store.getIn(["a"])?.type).toBeNull();
		expect(store.getIn(["b"])).toBeNull();
	});

	it("claims an untyped level when a later write names its type", () => {
		const store = createTreeStore();
		store.write([step("a"), step("b", "Text")]);
		store.write([step("a", "Column", { gap: 2 })]);
		expect(store.getIn(["a"])?.type).toBe("Column");
		// The child that caused the autovivify is still there.
		expect(store.getIn(["a", "b"])?.type).toBe("Text");
	});

	it("merges the payload into a level that already exists", () => {
		const store = createTreeStore();
		store.write([step("a", "Input", { label: "Name", value: "" })]);
		store.write([step("a", "Input")], { value: "gor" });
		expect(store.getIn(["a"])?.props).toEqual({ label: "Name", value: "gor" });
	});

	it("seeds chain props on creation only, never as an update", () => {
		const store = createTreeStore();
		store.write([step("sec", "Card", { title: "One" }), step("t", "Text")]);
		// Same chain, same declared props, new child below it. The declared
		// title must not come back and overwrite a runtime one.
		store.setProps(["sec"], { title: "Live" });
		store.write([step("sec", "Card", { title: "One" }), step("u", "Text")]);
		expect(store.getIn(["sec"])?.props).toEqual({ title: "Live" });
		expect(segments(store.getIn(["sec"]))).toEqual(["t", "u"]);
	});

	it("keeps the declared props as the node's seed, untouched by later writes", () => {
		const store = createTreeStore();
		store.write([step("f", "Form"), step("title", "Input", { value: "seed" })]);
		store.setProps(["f", "title"], { value: "typed" });
		store.write([step("f", "Form"), step("title", "Input", { value: "seed" })], {
			value: "written",
		});
		const node = store.getIn(["f", "title"]);
		expect(node?.props.value).toBe("written");
		expect(node?.seed).toEqual({ value: "seed" });
	});

	it("keeps a prop set at runtime when a deep write rides through", () => {
		const store = createTreeStore();
		const chain = [
			step("page", "Page", { title: "Page" }),
			step("sec", "Section", { variant: "plain" }),
			step("t", "Text", { value: "" }),
		];
		store.write(chain);
		store.setProps(["page", "sec"], { variant: "auto-scroll" });
		store.write(chain, { value: "tick" });
		expect(store.getIn(["page", "sec"])?.props).toEqual({ variant: "auto-scroll" });
		expect(store.getIn(["page", "sec", "t"])?.props.value).toBe("tick");
	});

	it("skips the walk when the leaf is already there", () => {
		const store = createTreeStore();
		store.write([step("sec", "Card", { title: "One" }), step("t", "Text")]);
		store.write([step("sec", "Card", { title: "Two" }), step("t", "Text")], {
			value: "x",
		});
		expect(store.getIn(["sec"])?.props).toEqual({ title: "One" });
		expect(store.getIn(["sec", "t"])?.props).toEqual({ value: "x" });
	});

	it("refuses a write naming another kind for a node already there", () => {
		const errors: [string, string[]][] = [];
		const dispose = vi.fn();
		const store = createTreeStore({
			resolve: () => ({ dispose }),
			onError: (message, path) => errors.push([message, path]),
		});
		store.write([step("sec", "Card", { title: "One" }), step("t", "Text")]);
		const before = store.root;

		const applied = store.write([step("sec", "Modal", { open: true })], { open: true });

		expect(applied).toBe(false);
		// Nothing of the refused write lands, and nothing is torn down.
		expect(store.root).toBe(before);
		expect(dispose).not.toHaveBeenCalled();
		expect(errors).toHaveLength(1);
		expect(errors[0][0]).toContain("kind mismatch at sec: the node is Card, the write names Modal");
	});

	it("refuses a mismatch above a leaf that is already there", () => {
		const errors: string[] = [];
		const store = createTreeStore({ onError: (message) => errors.push(message) });
		store.write([step("a", "Card"), step("t", "Text", { value: "x" })]);

		const applied = store.write([step("a", "Grid"), step("t", "Text")], { value: "y" });

		expect(applied).toBe(false);
		expect(store.getIn(["a", "t"])?.props).toEqual({ value: "x" });
		expect(errors[0]).toContain("kind mismatch at a: the node is Card, the write names Grid");
	});

	it("puts another kind at an address once the old node is removed", () => {
		const store = createTreeStore({ onError: () => {} });
		store.write([step("a", "Text"), step("x", "Text")]);
		store.write([step("b", "Text")]);
		store.remove(["a"]);
		expect(store.write([step("a", "Card")])).toBe(true);
		expect(store.getIn(["a"])?.type).toBe("Card");
	});

	it("keeps a node whose write does not name a type", () => {
		const store = createTreeStore();
		store.write([step("a", "Input", { value: "x" })]);
		store.write([step("a")], { value: "y" });
		expect(store.getIn(["a"])).toEqual({
			type: "Input",
			props: { value: "y" },
			children: new Map(),
			seed: { value: "x" },
		});
	});

	it("treats a segment with a dot as one segment", () => {
		const store = createTreeStore();
		store.write([step("a.b", "Card"), step("c.d", "Text", { value: 1 })]);
		expect(store.getIn(["a.b", "c.d"])?.props).toEqual({ value: 1 });
		expect(store.getIn(["a", "b", "c", "d"])).toBeNull();
		expect(segments(store.root)).toEqual(["a.b"]);
	});

	it("keeps a numeric-looking segment where it was written", () => {
		// A plain object hoists "0" and "1" to the front no matter when they
		// went in. Render order is insertion order, so they must not move.
		const store = createTreeStore();
		for (const seg of ["z", "0", "a", "1"]) {
			store.write([step("box", "Column"), step(seg, "Text", { value: seg })]);
		}
		expect(segments(store.getIn(["box"]))).toEqual(["z", "0", "a", "1"]);
	});

	it("writes into the root with an empty chain", () => {
		const store = createTreeStore();
		store.write([], { title: "root" });
		expect(store.root.props).toEqual({ title: "root" });
	});
});

describe("getIn", () => {
	it("returns null for a path that is not there", () => {
		const store = createTreeStore();
		store.write([step("a", "Card")]);
		expect(store.getIn(["a", "nope"])).toBeNull();
		expect(store.getIn(["nope"])).toBeNull();
	});

	it("returns the root for an empty path", () => {
		const store = createTreeStore();
		expect(store.getIn([])).toBe(store.root);
	});
});

describe("remove", () => {
	it("drops the subtree and disposes descendants first", () => {
		const gone: string[][] = [];
		const dispose = (ctx: { path: string[] }) => gone.push(ctx.path);
		const behaviours: Record<string, Behaviour> = {
			Card: { dispose },
			Column: { dispose },
			Text: { dispose },
		};
		const store = createTreeStore({ resolve: (t) => behaviours[t] });
		store.write([step("sec", "Card"), step("col", "Column"), step("t", "Text", { value: 1 })]);
		store.write([step("other", "Text")]);

		store.remove(["sec"]);

		expect(gone).toEqual([["sec", "col", "t"], ["sec", "col"], ["sec"]]);
		expect(store.getIn(["sec"])).toBeNull();
		expect(store.getIn(["other"])?.type).toBe("Text");
	});

	it("hands dispose the removed node, props as they were", () => {
		const seen: unknown[] = [];
		const store = createTreeStore({
			resolve: () => ({ dispose: (ctx) => seen.push(ctx.node.props.value) }),
		});
		store.write([step("a", "Text", { value: "keep" })]);
		store.remove(["a"]);
		expect(seen).toEqual(["keep"]);
	});

	it("skips untyped nodes when disposing", () => {
		const dispose = vi.fn();
		const store = createTreeStore({ resolve: () => ({ dispose }) });
		store.write([step("a"), step("b")]);
		store.remove(["a"]);
		expect(dispose).not.toHaveBeenCalled();
	});

	it("is a no-op for a path that is not there", () => {
		const store = createTreeStore();
		store.write([step("a", "Card")]);
		store.remove(["nope", "deeper"]);
		expect(store.getIn(["a"])?.type).toBe("Card");
	});

	it("clears everything for an empty path", () => {
		const store = createTreeStore();
		store.write([step("a", "Card"), step("b", "Text")]);
		store.remove([]);
		expect(store.root).toEqual({ type: null, props: {}, children: new Map() });
	});
});

describe("dispatch", () => {
	it("creates the node on the first write it sees", () => {
		const store = createTreeStore();
		store.dispatch(
			frame(OPS.write, ["page", "inp"], "hello", [step("page", "Page"), step("inp", "Input")]),
		);
		expect(store.getIn(["page", "inp"])).toEqual({
			type: "Input",
			props: { value: "hello" },
			children: new Map(),
		});
	});

	it("merges an object payload as props", () => {
		const store = createTreeStore();
		store.dispatch(frame(OPS.write, ["a"], { label: "L", value: 2 }, [step("a", "Input")]));
		expect(store.getIn(["a"])?.props).toEqual({ label: "L", value: 2 });
	});

	it("lands a list payload on value rather than spreading it", () => {
		const store = createTreeStore();
		store.dispatch(frame(OPS.write, ["a"], [1, 2, 3], [step("a", "DataTable")]));
		expect(store.getIn(["a"])?.props).toEqual({ value: [1, 2, 3] });
	});

	it("walks the ref untyped when a frame arrives with no chain", () => {
		const store = createTreeStore();
		store.dispatch(frame(OPS.write, ["a", "b"], "x"));
		expect(store.getIn(["a"])?.type).toBeNull();
		expect(store.getIn(["a", "b"])).toEqual({
			type: null,
			props: { value: "x" },
			children: new Map(),
		});
	});

	it("keeps a typed node's type when a chainless write lands on it", () => {
		const store = createTreeStore();
		store.write([step("a", "Input", { label: "L" })]);
		store.dispatch(frame(OPS.write, ["a"], "typed"));
		expect(store.getIn(["a"])).toEqual({
			type: "Input",
			props: { label: "L", value: "typed" },
			children: new Map(),
			seed: { label: "L" },
		});
	});

	it("routes an op to the handler for the node's type", () => {
		const behaviours: Record<string, Behaviour> = {
			DataTable: {
				handlers: {
					append: (ctx, payload) =>
						ctx.update((props) => {
							props.rows = [...((props.rows as unknown[]) ?? []), payload];
						}),
				},
			},
		};
		const store = createTreeStore({ resolve: (t) => behaviours[t] });
		store.write([step("t", "DataTable", { rows: [] })]);
		store.dispatch(frame("append", ["t"], { id: 1 }));
		store.dispatch(frame("append", ["t"], { id: 2 }));
		expect(store.getIn(["t"])?.props.rows).toEqual([{ id: 1 }, { id: 2 }]);
	});

	it("creates the node from a custom op's chain, then runs its handler", () => {
		const behaviours: Record<string, Behaviour> = {
			Card: {
				handlers: {
					set_title: (ctx, payload) =>
						ctx.update((props) => {
							props.title = String(payload);
						}),
				},
			},
		};
		const store = createTreeStore({ resolve: (t) => behaviours[t] });
		store.dispatch(
			frame("set_title", ["col", "card"], "Hi", [
				step("col", "Column"),
				step("card", "Card", { title: "", footer: "" }),
			]),
		);
		expect(store.getIn(["col"])?.type).toBe("Column");
		expect(store.getIn(["col", "card"])?.props).toEqual({ title: "Hi", footer: "" });
	});

	it("still reports a custom op with no chain on a missing node", () => {
		const onError = vi.fn();
		const store = createTreeStore({ onError });
		store.dispatch(frame("set_title", ["nope"], "Hi"));
		expect(onError).toHaveBeenCalledOnce();
		expect(store.getIn(["nope"])).toBeNull();
	});

	it("gives a type's own write handler the raw payload", () => {
		const behaviours: Record<string, Behaviour> = {
			Input: {
				handlers: {
					// A null write must not make the input uncontrolled.
					write: (ctx, payload) =>
						ctx.update((props) => {
							props.value = payload == null ? "" : String(payload);
						}),
				},
			},
		};
		const store = createTreeStore({ resolve: (t) => behaviours[t] });
		store.dispatch(frame(OPS.write, ["i"], null, [step("i", "Input")]));
		expect(store.getIn(["i"])?.props).toEqual({ value: "" });
	});

	it("builds structure from an init and touches no value", () => {
		const store = createTreeStore();
		store.write([step("a", "Input", { label: "L" })], { value: "typed" });
		store.dispatch(frame(OPS.init, ["a"], null, [step("a", "Input", { label: "L" })]));
		store.dispatch(frame(OPS.init, ["b"], null, [step("b", "Text", { value: "" })]));
		expect(store.getIn(["a"])?.props).toEqual({ label: "L", value: "typed" });
		expect(store.getIn(["b"])?.type).toBe("Text");
	});

	it("removes on a remove frame", () => {
		const store = createTreeStore();
		store.write([step("a", "Card"), step("b", "Text")]);
		store.dispatch(frame(OPS.remove, ["a"]));
		expect(store.getIn(["a"])).toBeNull();
	});

	it("answers a read with the node's value and the same id", () => {
		const sent: TreeFrame[] = [];
		const store = createTreeStore({ send: (f) => sent.push(f) });
		store.write([step("a", "Input", { value: "gor" })]);
		store.dispatch({ op: OPS.read, ref: ["a"], payload: null, id: "f1" });
		expect(sent).toEqual([{ op: OPS.read, ref: ["a"], payload: "gor", id: "f1" }]);
	});

	it("lets a type answer a read itself", () => {
		const sent: TreeFrame[] = [];
		const behaviours: Record<string, Behaviour> = {
			Markdown: {
				handlers: {
					read: (ctx) => ctx.send(OPS.read, `md:${ctx.node.props.value}`, ctx.frame.id),
				},
			},
		};
		const store = createTreeStore({ send: (f) => sent.push(f), resolve: (t) => behaviours[t] });
		store.write([step("p", "Markdown", { value: "hi" })]);
		store.dispatch({ op: OPS.read, ref: ["p"], payload: null, id: "f2" });
		expect(sent).toEqual([{ op: OPS.read, ref: ["p"], payload: "md:hi", id: "f2" }]);
	});

	it("answers a read through the type's reads, per field", () => {
		const sent: TreeFrame[] = [];
		const behaviours: Record<string, Behaviour> = {
			Tree: {
				reads: {
					"": (p) => p.selected ?? null,
					expanded: (p) => p.expanded ?? [],
				},
			},
		};
		const store = createTreeStore({ send: (f) => sent.push(f), resolve: (t) => behaviours[t] });
		store.write([step("t", "Tree", { selected: "x", expanded: ["a"] })]);
		store.dispatch({ op: OPS.read, ref: ["t"], payload: null, id: "r1" });
		store.dispatch({ op: OPS.read, ref: ["t"], payload: { field: "" }, id: "r2" });
		store.dispatch({ op: OPS.read, ref: ["t"], payload: { field: "expanded" }, id: "r3" });
		expect(sent).toEqual([
			{ op: OPS.read, ref: ["t"], payload: "x", id: "r1" },
			{ op: OPS.read, ref: ["t"], payload: "x", id: "r2" },
			{ op: OPS.read, ref: ["t"], payload: ["a"], id: "r3" },
		]);
	});

	it("answers a read of a field the type does not declare with an error", () => {
		const sent: TreeFrame[] = [];
		const store = createTreeStore({ send: (f) => sent.push(f) });
		store.write([step("a", "Input", { value: "gor" })]);
		store.dispatch({ op: OPS.read, ref: ["a"], payload: { field: "nope" }, id: "f3" });
		expect(sent).toHaveLength(1);
		expect(sent[0]).toMatchObject({ op: OP_ERROR, ref: ["a"], id: "f3" });
		expect((sent[0].payload as { code: string }).code).toBe("payload_invalid");
	});

	it("reports an op on a node that is not there", () => {
		const errors: string[] = [];
		const store = createTreeStore({ onError: (m) => errors.push(m) });
		store.dispatch(frame("append", ["nope"], 1));
		expect(errors).toHaveLength(1);
	});

	it("reports an op the node's type does not support", () => {
		const errors: string[] = [];
		const store = createTreeStore({ onError: (m) => errors.push(m) });
		store.write([step("a", "Text")]);
		store.dispatch(frame("append", ["a"], 1));
		expect(errors).toHaveLength(1);
	});
});

describe("visibility", () => {
	it("hides a node and keeps its props and children", () => {
		const store = createTreeStore();
		store.write([step("a", "Card", { title: "T" }), step("b", "Text")], { value: "x" });
		store.dispatch(frame(OPS.hide, ["a"], null, [step("a", "Card", { title: "T" })]));
		const a = store.getIn(["a"]);
		expect(a?.hidden).toBe(true);
		expect(a?.props).toEqual({ title: "T" });
		expect(store.getIn(["a", "b"])?.props).toEqual({ value: "x" });
	});

	it("shows it again on display", () => {
		const store = createTreeStore();
		store.write([step("a", "Text")]);
		store.dispatch(frame(OPS.hide, ["a"], null, [step("a", "Text")]));
		store.dispatch(frame(OPS.display, ["a"], null, [step("a", "Text")]));
		expect(store.getIn(["a"])?.hidden).toBeUndefined();
	});

	it("brings a node into being hidden when the hide is the first frame", () => {
		const store = createTreeStore();
		store.dispatch(
			frame(OPS.hide, ["a", "b"], null, [
				step("a", "Column"),
				step("b", "Text", { value: "seed" }),
			]),
		);
		const b = store.getIn(["a", "b"]);
		expect(b?.type).toBe("Text");
		expect(b?.props).toEqual({ value: "seed" });
		expect(b?.hidden).toBe(true);
		expect(store.getIn(["a"])?.hidden).toBeUndefined();
	});

	it("keeps the flag through prop merges and a type's own write handler", () => {
		const behaviours: Record<string, Behaviour> = {
			Heading: {
				handlers: {
					write: (ctx, payload) =>
						ctx.update((props) => {
							props.label = String(payload);
						}),
				},
			},
		};
		const store = createTreeStore({ resolve: (t) => behaviours[t] });
		store.write([step("h", "Heading"), step("t", "Text")]);
		store.dispatch(frame(OPS.hide, ["h"], null, [step("h", "Heading")]));
		store.dispatch(frame(OPS.hide, ["h", "t"], null, [step("h", "Heading"), step("t", "Text")]));
		store.dispatch(frame(OPS.write, ["h"], "hello", [step("h", "Heading")]));
		store.dispatch(
			frame(OPS.write, ["h", "t"], { value: 1, hidden: false }, [
				step("h", "Heading"),
				step("t", "Text"),
			]),
		);
		expect(store.getIn(["h"])?.hidden).toBe(true);
		expect(store.getIn(["h"])?.props.label).toBe("hello");
		expect(store.getIn(["h", "t"])?.hidden).toBe(true);
	});

	it("never asks a type's handlers", () => {
		const errors: string[] = [];
		const hide = vi.fn();
		const behaviours: Record<string, Behaviour> = { Text: { handlers: { hide } } };
		const store = createTreeStore({
			resolve: (t) => behaviours[t],
			onError: (m) => errors.push(m),
		});
		store.write([step("a", "Text")]);
		store.dispatch(frame(OPS.hide, ["a"], null, [step("a", "Text")]));
		expect(hide).not.toHaveBeenCalled();
		expect(errors).toEqual([]);
	});

	it("wakes nobody on a repeat", () => {
		const store = createTreeStore();
		store.write([step("a", "Text")]);
		store.dispatch(frame(OPS.hide, ["a"], null, [step("a", "Text")]));
		let woken = 0;
		store.subscribe(["a"], () => woken++);
		store.subscribe([], () => woken++, "children");
		store.dispatch(frame(OPS.hide, ["a"], null, [step("a", "Text")]));
		expect(woken).toBe(0);
	});

	it("still removes a hidden node", () => {
		const store = createTreeStore();
		store.write([step("a", "Text")]);
		store.dispatch(frame(OPS.hide, ["a"], null, [step("a", "Text")]));
		store.dispatch(frame(OPS.remove, ["a"]));
		expect(store.getIn(["a"])).toBeNull();
	});
});

describe("kind mismatch", () => {
	it("answers a refused write with an error frame and runs no handler", () => {
		const sent: TreeFrame[] = [];
		const handler = vi.fn();
		const store = createTreeStore({
			resolve: (t) => (t === "Modal" ? { handlers: { write: handler } } : undefined),
			onError: () => {},
		});
		store.setSender((f) => sent.push(f));
		store.dispatch(frame(OPS.write, ["a"], "x", [step("a", "Text")]));

		store.dispatch(frame(OPS.write, ["a"], { open: true }, [step("a", "Modal")]));

		expect(handler).not.toHaveBeenCalled();
		expect(store.getIn(["a"])).toEqual({
			type: "Text",
			props: { value: "x" },
			children: new Map(),
		});
		expect(sent).toHaveLength(1);
		expect(sent[0].op).toBe(OP_ERROR);
		expect(sent[0].ref).toEqual(["a"]);
		expect(sent[0].payload).toMatchObject({ code: "kind_mismatch" });
		expect((sent[0].payload as { message: string }).message).toContain(
			"the node is Text, the write names Modal",
		);
	});

	it("refuses init, hide and custom ops the same way", () => {
		const sent: TreeFrame[] = [];
		const store = createTreeStore({ onError: () => {} });
		store.setSender((f) => sent.push(f));
		store.write([step("a", "Card")]);

		store.dispatch(frame(OPS.init, ["a"], null, [step("a", "Grid")]));
		store.dispatch(frame(OPS.hide, ["a"], null, [step("a", "Grid")]));
		store.dispatch(frame("set_span", ["a", "c"], [2, 1], [step("a", "Grid"), step("c")]));

		expect(sent.map((f) => f.op)).toEqual([OP_ERROR, OP_ERROR, OP_ERROR]);
		expect(store.getIn(["a"])?.type).toBe("Card");
		expect(store.getIn(["a"])?.hidden).toBeUndefined();
		expect(store.getIn(["a", "c"])).toBeNull();
	});

	it("hands an inbound error frame to onError", () => {
		const errors: [string, string[]][] = [];
		const store = createTreeStore({ onError: (message, path) => errors.push([message, path]) });
		store.dispatch(frame(OP_ERROR, ["a"], { code: "internal", message: "boom" }));
		expect(errors).toEqual([["server: boom", ["a"]]]);
	});
});

describe("send", () => {
	it("drops frames until a sender is set, then delivers", () => {
		const sent: TreeFrame[] = [];
		const store = createTreeStore();
		store.send({ op: OPS.notify, ref: ["a"], payload: null });
		store.setSender((f) => sent.push(f));
		store.send({ op: OPS.notify, ref: ["a"], payload: null });
		expect(sent).toHaveLength(1);
	});
});

describe("subscription", () => {
	function counter(store: ReturnType<typeof createTreeStore>, path: string[], scope?: Scope) {
		const hits = { n: 0 };
		const off = store.subscribe(path, () => hits.n++, scope);
		return Object.assign(hits, { off });
	}

	it("wakes only the readers of the node a prop write touched", () => {
		const store = createTreeStore();
		store.write([step("left", "Card"), step("t", "Text", { value: 1 })]);
		store.write([step("right", "Card"), step("t", "Text", { value: 1 })]);
		const left = counter(store, ["left", "t"]);
		const right = counter(store, ["right", "t"]);
		const parent = counter(store, ["right"]);
		const kids = counter(store, ["right"], "children");

		store.write([step("right", "Card"), step("t", "Text")], { value: 2 });

		expect([left.n, right.n, parent.n, kids.n]).toEqual([0, 1, 0, 0]);
	});

	it("replaces only the touched node's props object", () => {
		const store = createTreeStore();
		store.write([step("a", "Text", { value: 1 })]);
		store.write([step("b", "Text", { value: 1 })]);
		const a = store.getIn(["a"])?.props;
		const b = store.getIn(["b"])?.props;
		const root = store.root;
		store.setProps(["b"], { value: 2 });
		expect(store.getIn(["a"])?.props).toBe(a);
		expect(store.getIn(["b"])?.props).not.toBe(b);
		expect(store.root).toBe(root);
	});

	it("wakes the parent's children readers and a reader waiting for the child", () => {
		const store = createTreeStore();
		store.write([step("list", "Column")]);
		const kids = counter(store, ["list"], "children");
		const self = counter(store, ["list"]);
		const waiting = counter(store, ["list", "x"]);
		store.write([step("list", "Column"), step("x", "Text")], { value: "hi" });
		expect([kids.n, self.n, waiting.n]).toEqual([1, 0, 1]);
	});

	it("wakes the parent's children readers on hide and show", () => {
		const store = createTreeStore();
		store.write([step("p", "Column"), step("a", "Text")]);
		const kids = counter(store, ["p"], "children");
		store.setHidden(["p", "a"], true);
		store.setHidden(["p", "a"], false);
		expect(kids.n).toBe(2);
	});

	it("wakes no reader above a deep write", () => {
		const store = createTreeStore();
		store.write([step("a", "Card"), step("t", "Text")]);
		const self = counter(store, ["a"]);
		const kids = counter(store, ["a"], "children");
		const top = counter(store, [], "children");
		store.setProps(["a", "t"], { value: 1 });
		expect([self.n, kids.n, top.n]).toEqual([0, 0, 0]);
	});

	it("reports a reader that throws and still runs every reader due", () => {
		const errors: [string, string[], unknown][] = [];
		const store = createTreeStore({ onError: (m, p, c) => errors.push([m, p, c]) });
		store.write([step("a", "Text")]);
		let later = 0;
		const boom = new Error("boom");
		store.subscribe(["a"], () => {
			throw boom;
		});
		store.subscribe(["a"], () => later++);
		expect(() => store.setProps(["a"], { value: 1 })).not.toThrow();
		expect(later).toBe(1);
		expect(errors).toEqual([["a reader threw: boom", ["a"], boom]]);
	});

	it("keeps a reader's throw out of dispatch", () => {
		const errors: string[] = [];
		const store = createTreeStore({ onError: (m) => errors.push(m) });
		store.subscribe(["a"], () => {
			throw new Error("boom");
		});
		expect(() =>
			store.dispatch(frame(OPS.write, ["a"], { value: 1 }, [step("a", "Text")])),
		).not.toThrow();
		expect(store.getIn(["a"])?.props.value).toBe(1);
		expect(errors).toEqual(["a reader threw: boom"]);
	});

	it("keeps an ordered collection's shown count in step", () => {
		const store = createTreeStore();
		store.write([step("list", "Column"), step("a", "Text")]);
		store.write([step("list", "Column"), step("b", "Text")]);
		store.setOrder(["list"], new KeyedOrder(["a", "b"]));
		const order = store.getIn(["list"])?.order as KeyedOrder;
		store.write([step("list", "Column"), step("c", "Text")]);
		expect(order.shownCount).toBe(3);
		store.setHidden(["list", "b"], true);
		expect(order.shownSlice(0, 5)).toEqual(["a", "c"]);
		store.remove(["list", "a"]);
		expect([order.size, order.shownCount]).toEqual([3, 1]);
		store.write([step("list", "Column"), step("a", "Text")]);
		expect(order.shownSlice(0, 5)).toEqual(["a", "c"]);
	});

	it("wakes the readers of everything a remove takes away", () => {
		const store = createTreeStore();
		store.write([step("a", "Card"), step("t", "Text")]);
		const deep = counter(store, ["a", "t"]);
		const kids = counter(store, [], "children");
		store.remove(["a"]);
		expect([deep.n, kids.n]).toEqual([1, 1]);
	});

	it("wakes each reader once per frame, after every change landed", () => {
		const store = createTreeStore();
		const seen: unknown[] = [];
		store.subscribe(["a", "b"], () => seen.push(store.getIn(["a", "b"])?.props.value));
		store.dispatch(
			frame(OPS.write, ["a", "b"], { value: 3 }, [step("a", "Card"), step("b", "Text")]),
		);
		expect(seen).toEqual([3]);
	});

	it("stops waking once unsubscribed", () => {
		const store = createTreeStore();
		store.write([step("a", "Text")]);
		const hits = counter(store, ["a"]);
		hits.off();
		store.setProps(["a"], { value: 1 });
		expect(hits.n).toBe(0);
	});
});

describe("readers", () => {
	it("counts listeners per path and scope, and forgets a path with none", () => {
		const store = createTreeStore();
		const offs = [
			store.subscribe(["a"], () => {}),
			store.subscribe(["a"], () => {}),
			store.subscribe(["a"], () => {}, "children"),
			store.subscribe(["a", "b"], () => {}),
			store.subscribeEach(["a"], () => {}),
		];
		expect(store.readers()).toEqual([
			{ path: ["a"], node: 2, children: 1, each: 1 },
			{ path: ["a", "b"], node: 1, children: 0, each: 0 },
		]);
		for (const off of offs) off();
		offs[0]();
		expect(store.readers()).toEqual([]);
	});
});

describe("onError that throws", () => {
	it("still wakes every reader and never leaves dispatch", () => {
		const log = vi.spyOn(console, "error").mockImplementation(() => {});
		const store = createTreeStore({
			resolve: () => ({
				handlers: {
					boom: () => {
						throw new Error("no");
					},
				},
			}),
			onError: () => {
				throw new Error("host");
			},
		});
		store.write([step("a", "A")]);
		const seen: string[] = [];
		store.subscribe(["a"], () => {
			throw new Error("reader");
		});
		store.subscribe(["a"], () => seen.push("second"));
		store.setProps(["a"], { v: 1 });
		expect(seen).toEqual(["second"]);
		expect(() => store.dispatch(frame("boom", ["a"], null))).not.toThrow();
		expect(log).toHaveBeenCalledWith("nu.ui: onError threw", expect.any(Error));
		log.mockRestore();
	});

	it("reports a reader that throws at the path it reads", () => {
		const errors: string[][] = [];
		const store = createTreeStore({ onError: (_m, p) => errors.push(p) });
		store.subscribe(["a"], () => {
			throw new Error("reader");
		});
		store.write([step("a"), step("b"), step("c")]);
		expect(errors).toEqual([["a"]]);
	});
});

describe("subscribeEach", () => {
	it("names each child that came, went, or was hidden, once per wake", () => {
		const store = createTreeStore();
		const seen: string[][] = [];
		let wake: string[] = [];
		store.subscribeEach(["l"], (s) => wake.push(s));
		const drain = () => {
			seen.push(wake.sort());
			wake = [];
		};
		store.batch(() => {
			for (const s of ["0", "1", "1"]) store.write([step("l"), step(s, "T")]);
		});
		drain();
		store.setProps(["l", "0"], { v: 1 });
		store.write([step("l"), step("0", "T"), step("x", "T")]);
		drain();
		store.setHidden(["l", "1"], true);
		drain();
		store.remove(["l", "0"]);
		drain();
		store.remove(["l"]);
		drain();
		expect(seen).toEqual([["0", "1"], [], ["1"], ["0"], ["1"]]);
	});
});

describe("a frame that fails", () => {
	function failing(fail: (ctx: NodeCtx) => void) {
		const errors: [string, string[]][] = [];
		const sent: TreeFrame[] = [];
		const disposed: string[][] = [];
		const behaviours: Record<string, Behaviour> = {
			Box: { handlers: { boom: (ctx) => fail(ctx) } },
			Text: { dispose: (ctx) => disposed.push(ctx.path) },
		};
		const store = createTreeStore({
			resolve: (t) => behaviours[t],
			send: (f) => sent.push(f),
			onError: (m, p) => errors.push([m, p]),
		});
		return { store, errors, sent, disposed };
	}

	it("is reported and answered, never thrown into the connection", () => {
		const { store, errors, sent } = failing(() => {
			throw new Error("bad payload");
		});
		store.write([step("box", "Box")]);
		expect(() => store.dispatch({ ...frame("boom", ["box"], null), id: "7" })).not.toThrow();
		expect(errors).toEqual([["boom failed: bad payload", ["box"]]]);
		expect(sent).toEqual([
			{
				op: OP_ERROR,
				ref: ["box"],
				payload: { code: "internal", message: "boom failed: bad payload" },
				id: "7",
			},
		]);
	});

	it("leaves the tree as it was before the frame", () => {
		const { store, disposed } = failing((ctx) => {
			ctx.update((p) => {
				p.count = 2;
			});
			ctx.store.write([step("box", "Box"), step("new", "Text")], { value: "n" });
			ctx.store.write([step("box", "Box"), step("t", "Text")], { value: "changed" });
			ctx.store.setHidden(["box", "u"], true);
			ctx.store.remove(["box", "v"]);
			ctx.store.setOrder(["box"], new KeyedOrder(["v", "u", "t"]));
			throw new Error("halfway");
		});
		store.write([step("box", "Box", { count: 1 })]);
		for (const s of ["t", "u", "v", "w"]) store.write([step("box", "Box"), step(s, "Text")]);
		store.setProps(["box", "t"], { value: "was" });
		const box = store.getIn(["box"]);
		const props = box?.props;
		const tProps = store.getIn(["box", "t"])?.props;
		// A frame with a chain that creates the level it is for, too.
		store.dispatch(frame("boom", ["box"], null, [step("box", "Box")]));
		expect(store.getIn(["box"])).toBe(box);
		expect(box?.props).toBe(props);
		expect(store.getIn(["box", "t"])?.props).toBe(tProps);
		expect(segments(box ?? null)).toEqual(["t", "u", "v", "w"]);
		expect(store.getIn(["box", "u"])?.hidden).toBeUndefined();
		expect(box?.order).toBeUndefined();
		expect(disposed).toEqual([]);
	});

	it("takes back the structure its own chain made", () => {
		const { store } = failing(() => {
			throw new Error("no");
		});
		store.dispatch(frame("boom", ["a", "box"], null, [step("a", "Card"), step("box", "Box")]));
		expect(store.getIn(["a"])).toBeNull();
	});

	it("takes back changes to a keyed order's shown places", () => {
		const { store } = failing((ctx) => {
			ctx.store.remove(["box", "a"]);
			ctx.store.setHidden(["box", "b"], true);
			ctx.store.write([step("box", "Box"), step("c", "Text")]);
			throw new Error("no");
		});
		store.write([step("box", "Box")]);
		for (const s of ["a", "b"]) store.write([step("box", "Box"), step(s, "Text")]);
		store.setOrder(["box"], new KeyedOrder(["b", "a"]));
		const order = store.getIn(["box"])?.order as KeyedOrder;
		store.dispatch(frame("boom", ["box"], null));
		expect([...order]).toEqual(["b", "a"]);
		expect(order.shownSlice(0)).toEqual(["b", "a"]);
		expect(store.getIn(["box", "a"])?.type).toBe("Text");
		expect(store.getIn(["box", "c"])).toBeNull();
	});

	it("runs a removed node's teardown only once the frame holds", () => {
		const { store, disposed } = failing((ctx) => {
			ctx.store.remove(["box", "t"]);
			if (ctx.frame.payload === "fail") throw new Error("no");
		});
		store.write([step("box", "Box"), step("t", "Text")]);
		store.dispatch(frame("boom", ["box"], "fail"));
		expect(disposed).toEqual([]);
		expect(store.getIn(["box", "t"])).not.toBeNull();
		store.dispatch(frame("boom", ["box"], "ok"));
		expect(disposed).toEqual([["box", "t"]]);
		expect(store.getIn(["box", "t"])).toBeNull();
	});

	it("wakes readers that then read the tree as it was", () => {
		const { store } = failing((ctx) => {
			ctx.update((p) => {
				p.value = "half";
			});
			throw new Error("no");
		});
		store.write([step("box", "Box")], { value: "whole" });
		const seen: unknown[] = [];
		store.subscribe(["box"], () => seen.push(store.getIn(["box"])?.props.value));
		store.dispatch(frame("boom", ["box"], null));
		expect(seen).toEqual(["whole"]);
	});

	it("takes back a removed root", () => {
		const { store } = failing((ctx) => {
			ctx.store.remove([]);
			throw new Error("no");
		});
		store.write([step("box", "Box")]);
		const root = store.root;
		store.dispatch(frame("boom", ["box"], null));
		expect(store.root).toBe(root);
	});

	it("runs an old node's teardown before a node written again at its path", () => {
		const held = new Map<string, string>();
		const behaviours: Record<string, Behaviour> = {
			Box: {
				handlers: {
					redo: (ctx) => {
						ctx.store.remove(["box", "s"]);
						ctx.store.write([step("box", "Box"), step("s", "Stream")]);
						held.set("box/s", "new");
					},
				},
			},
			Stream: { dispose: ({ path }) => held.delete(path.join("/")) },
		};
		const store = createTreeStore({ resolve: (t) => behaviours[t] });
		store.write([step("box", "Box"), step("s", "Stream")]);
		held.set("box/s", "old");
		store.dispatch(frame("redo", ["box"], null));
		expect(held.get("box/s")).toBe("new");
		expect(store.getIn(["box", "s"])?.type).toBe("Stream");
	});

	it("keeps the rest of a rollback going when one step throws", () => {
		const errors: string[] = [];
		const behaviours: Record<string, Behaviour> = {
			Box: {
				handlers: {
					boom: (ctx) => {
						ctx.update((p) => {
							p.count = 2;
						});
						ctx.store.record(() => {
							throw new Error("step");
						});
						throw new Error("no");
					},
				},
			},
			Text: { dispose: () => {} },
		};
		const store = createTreeStore({
			resolve: (t) => behaviours[t],
			onError: (m) => errors.push(m),
		});
		store.write([step("box", "Box", { count: 1 })]);
		store.dispatch(frame("boom", ["box"], null));
		expect(store.getIn(["box"])?.props.count).toBe(1);
		expect(errors).toEqual(["taking a frame back threw: step", "boom failed: no"]);
		// The log is closed: a write after the frame logs nothing and a
		// remove tears down at once.
		store.write([step("box", "Box"), step("t", "Text")]);
		const dispose = vi.fn();
		behaviours.Text.dispose = dispose;
		store.remove(["box", "t"]);
		expect(dispose).toHaveBeenCalledTimes(1);
	});

	it("puts removed children back in their place, however many went", () => {
		const { store } = failing((ctx) => {
			for (const s of ["b", "d", "a"]) ctx.store.remove(["box", s]);
			ctx.store.write([step("box", "Box"), step("e", "Text")]);
			ctx.store.write([step("box", "Box"), step("b", "Text")]);
			throw new Error("no");
		});
		for (const s of ["a", "b", "c", "d"]) store.write([step("box", "Box"), step(s, "Text")]);
		const box = store.getIn(["box"]);
		const kids = segments(box).map((s) => box?.children.get(s));
		store.dispatch(frame("boom", ["box"], null));
		expect(segments(box)).toEqual(["a", "b", "c", "d"]);
		expect(segments(box).map((s) => box?.children.get(s))).toEqual(kids);
	});

	it("takes back a nested frame that held when the outer one fails", () => {
		const { store } = failing((ctx) => {
			if (ctx.frame.payload === "inner") {
				ctx.update((p) => {
					p.inner = true;
				});
				return;
			}
			ctx.store.dispatch(frame("boom", ["box"], "inner"));
			throw new Error("outer");
		});
		store.write([step("box", "Box")]);
		store.dispatch(frame("boom", ["box"], "outer"));
		expect(store.getIn(["box"])?.props.inner).toBeUndefined();
	});
});
