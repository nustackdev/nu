// The child hooks that read part of a node's children, and how the bindings
// hold up under React's harder modes.
//
// A window or a count must not wake its reader for a change it cannot see,
// or a long collection costs every reader the whole list again.

import { KeyedOrder, type Path, type TreeNode } from "@nustackdev/ui-core";
import { act, StrictMode, startTransition, use, useState } from "react";
import { createRoot, type Root } from "react-dom/client";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import {
	shallowEqual,
	useChildCount,
	useChildFold,
	useChildMax,
	useChildWindow,
	useHasChild,
	useNodeSelect,
	useStringProp,
} from "./hooks";
import { NodeChildren, NodeView } from "./NodeView";
import { type NodeProps, register, registry } from "./registry";
import { inspectReaders, tree } from "./store";

(globalThis as unknown as { IS_REACT_ACT_ENVIRONMENT: boolean }).IS_REACT_ACT_ENVIRONMENT = true;

let host: HTMLDivElement;
let root: Root;

beforeEach(() => {
	host = document.createElement("div");
	document.body.appendChild(host);
	root = createRoot(host);
});

afterEach(() => {
	act(() => root.unmount());
	host.remove();
	tree.remove([]);
});

function mount(el: React.ReactElement) {
	act(() => {
		root.render(el);
	});
}

const LIST: Path = ["list"];

// A list of `keys`, kept in a keyed order.
function list(keys: string[]) {
	for (const key of keys)
		tree.write([
			["list", "Box"],
			[key, "Text"],
		]);
	tree.setOrder(LIST, new KeyedOrder(keys));
}

function seen(): string | null | undefined {
	return host.querySelector("[data-testid=out]")?.textContent;
}

describe("useChildWindow", () => {
	let renders = 0;
	function Window({ start, end }: { start: number; end: number }) {
		renders++;
		return <span data-testid="out">{useChildWindow(LIST, start, end).join(",")}</span>;
	}

	beforeEach(() => {
		renders = 0;
	});

	it("reads the shown children in the window, in order", () => {
		list(["a", "b", "c", "d", "e"]);
		tree.setHidden([...LIST, "b"], true);
		mount(<Window start={1} end={3} />);
		expect(seen()).toBe("c,d");
	});

	it("follows a change inside the window", () => {
		list(["a", "b", "c", "d"]);
		mount(<Window start={0} end={2} />);
		act(() => tree.remove([...LIST, "a"]));
		expect(seen()).toBe("b,c");
	});

	it("does not re-render for a change past the window", () => {
		list(["a", "b", "c", "d"]);
		mount(<Window start={0} end={2} />);
		const before = renders;
		act(() => {
			tree.write([
				["list", "Box"],
				["e", "Text"],
			]);
			tree.setHidden([...LIST, "d"], true);
		});
		expect(renders).toBe(before);
		expect(seen()).toBe("a,b");
	});

	it("reads a new window when the bounds move", () => {
		list(["a", "b", "c", "d"]);
		mount(<Window start={0} end={2} />);
		mount(<Window start={2} end={4} />);
		expect(seen()).toBe("c,d");
	});

	it("clamps a window that runs past either end of a keyed order", () => {
		list(["a", "b", "c"]);
		mount(<Window start={-2} end={9} />);
		expect(seen()).toBe("a,b,c");
		mount(<Window start={2} end={9} />);
		expect(seen()).toBe("c");
		mount(<Window start={5} end={9} />);
		expect(seen()).toBe("");
	});

	it("reads a window of an unordered node in draw order", () => {
		for (const key of ["x", "y", "z"])
			tree.write([
				["list", "Box"],
				[key, "Text"],
			]);
		mount(<Window start={1} end={5} />);
		expect(seen()).toBe("y,z");
	});
});

describe("useChildMax", () => {
	let reads = 0;
	const extent = (_: string, row: TreeNode) => {
		reads++;
		return [row.children.size, Number(row.props.n) || 0];
	};
	function Max() {
		return <span data-testid="out">{useChildMax(LIST, 2, extent, "children").join(",")}</span>;
	}
	const row = (key: string, cells: number, n = 0) => {
		for (let c = 0; c < cells; c++)
			tree.write(
				[
					["list", "Box"],
					[key, "Box", { n }],
					[String(c), "Text"],
				],
				{},
			);
	};

	it("reads only the row that came, as rows stream in", () => {
		row("0", 2);
		mount(<Max />);
		for (let r = 1; r < 50; r++) {
			const before = reads;
			act(() => row(String(r), 1 + (r % 3)));
			expect(reads - before).toBeLessThanOrEqual(3);
		}
		expect(seen()).toBe("3,0");
	});

	it("finds the next max once the row that held it goes", () => {
		row("0", 2);
		row("1", 4);
		row("2", 4);
		mount(<Max />);
		expect(seen()).toBe("4,0");
		act(() => tree.remove([...LIST, "1"]));
		expect(seen()).toBe("4,0");
		act(() => tree.remove([...LIST, "2"]));
		expect(seen()).toBe("2,0");
		act(() => tree.remove(LIST));
		expect(seen()).toBe("0,0");
	});
});

describe("useChildCount", () => {
	let renders = 0;
	function Count() {
		renders++;
		return <span data-testid="out">{useChildCount(LIST)}</span>;
	}

	it("counts the children that draw, and wakes only when that changes", () => {
		list(["a", "b", "c"]);
		mount(<Count />);
		expect(seen()).toBe("3");
		act(() => tree.setHidden([...LIST, "a"], true));
		expect(seen()).toBe("2");
		const before = renders;
		act(() => {
			const order = tree.getIn(LIST)?.order as KeyedOrder;
			order.insert("c", 0);
			tree.setOrder(LIST, order);
		});
		expect(renders).toBe(before);
		act(() => tree.remove([...LIST, "b"]));
		expect(seen()).toBe("1");
	});

	it("counts an unordered node", () => {
		mount(<Count />);
		expect(seen()).toBe("0");
		act(() =>
			tree.write([
				["list", "Box"],
				["x", "Text"],
			]),
		);
		expect(seen()).toBe("1");
	});
});

describe("useHasChild", () => {
	function Has() {
		return <span data-testid="out">{String(useHasChild(LIST, "header"))}</span>;
	}

	it("is true while the child is there and shown", () => {
		mount(<Has />);
		expect(seen()).toBe("false");
		act(() =>
			tree.write([
				["list", "Box"],
				["header", "Text"],
			]),
		);
		expect(seen()).toBe("true");
		act(() => tree.setHidden([...LIST, "header"], true));
		expect(seen()).toBe("false");
		act(() => tree.setHidden([...LIST, "header"], false));
		act(() => tree.remove([...LIST, "header"]));
		expect(seen()).toBe("false");
	});
});

describe("a selector that returns a live tree object", () => {
	let warn: ReturnType<typeof vi.spyOn>;
	beforeEach(() => {
		warn = vi.spyOn(console, "warn").mockImplementation(() => {});
	});
	afterEach(() => warn.mockRestore());

	function Select({ select }: { select: (n: TreeNode | null) => unknown }) {
		// Compared item by item, as a selector that builds a list would be.
		useNodeSelect(LIST, select, "children", shallowEqual);
		return null;
	}

	for (const [name, select] of [
		["the node", (n: TreeNode | null) => n],
		["its children", (n: TreeNode | null) => n?.children],
		["its order", (n: TreeNode | null) => n?.order],
		["a child", (n: TreeNode | null) => n?.children.get("a")],
		["a child's children", (n: TreeNode | null) => n?.children.get("a")?.children],
		["a list of children", (n: TreeNode | null) => [...(n?.children.values() ?? [])]],
		["an object holding a child", (n: TreeNode | null) => ({ first: n?.children.get("a") })],
	] as const) {
		it(`warns once in dev for ${name}`, () => {
			list(["a", "b"]);
			tree.write([
				["list", "Box"],
				["a", "Text"],
				["x", "Text"],
			]);
			mount(<Select select={select} />);
			act(() =>
				tree.write([
					["list", "Box"],
					["c", "Text"],
				]),
			);
			expect(warn).toHaveBeenCalledTimes(1);
			expect(String(warn.mock.calls[0][0])).toContain("live tree object");
		});
	}

	it("stays quiet for a value", () => {
		list(["a", "b"]);
		mount(<Select select={(n) => n?.children.size ?? 0} />);
		expect(warn).not.toHaveBeenCalled();
	});
});

describe("under React's harder modes", () => {
	const registered: string[] = [];
	function add(type: string, entry: Parameters<typeof register>[1]) {
		register(type, entry);
		registered.push(type);
	}
	afterEach(() => {
		for (const type of registered.splice(0)) delete registry[type];
	});

	function Leaf({ path }: NodeProps) {
		return <span data-leaf={path.join("/")}>{useStringProp(path, "value")}</span>;
	}
	function Box({ path }: NodeProps) {
		const count = useChildCount(path);
		const head = useChildWindow(path, 0, 2);
		const extent = useChildFold(path, childValue, sum);
		return (
			<div data-testid="box" data-count={count} data-head={head.join(",")} data-sum={extent}>
				<NodeChildren path={path} />
			</div>
		);
	}
	const childValue = (_: string, child: TreeNode) => Number(child.props.value) || 0;
	const sum = (values: ReadonlyMap<string, number>) => {
		let total = 0;
		for (const v of values.values()) total += v;
		return total;
	};

	function boxOf(keys: string[]) {
		add("Leaf", { component: Leaf });
		add("Box", { component: Box });
		for (const [i, key] of keys.entries()) {
			tree.write(
				[
					["box", "Box"],
					[key, "Leaf"],
				],
				{ value: String(i + 1) },
			);
		}
	}
	const attr = (name: string) => host.querySelector("[data-testid=box]")?.getAttribute(name);
	const leaf = (key: string) => host.querySelector(`[data-leaf="box/${key}"]`)?.textContent;

	it("subscribes once and follows writes under StrictMode", () => {
		boxOf(["a", "b"]);
		mount(<NodeView path={["box"]} />);
		const plain = inspectReaders();
		act(() => root.unmount());
		root = createRoot(host);
		// StrictMode mounts, unmounts and mounts again: what stays is one
		// reader per hook, the same as a plain mount.
		mount(
			<StrictMode>
				<NodeView path={["box"]} />
			</StrictMode>,
		);
		expect(inspectReaders()).toEqual(plain);
		act(() =>
			tree.write(
				[
					["box", "Box"],
					["c", "Leaf"],
				],
				{ value: "3" },
			),
		);
		act(() => tree.setProps(["box", "a"], { value: "10" }));
		expect([attr("data-count"), attr("data-head"), attr("data-sum")]).toEqual(["3", "a,b", "15"]);
		expect(leaf("a")).toBe("10");
	});

	it("leaves no reader behind once unmounted", () => {
		boxOf(["a", "b", "c"]);
		mount(
			<StrictMode>
				<NodeView path={["box"]} />
			</StrictMode>,
		);
		expect(inspectReaders().length).toBeGreaterThan(0);
		act(() => tree.remove(["box", "b"]));
		act(() =>
			tree.write(
				[
					["box", "Box"],
					["b", "Leaf"],
				],
				{ value: "2" },
			),
		);
		expect(leaf("b")).toBe("2");
		act(() => root.unmount());
		expect(inspectReaders()).toEqual([]);
		root = createRoot(host);
	});

	it("follows a remove and a rewrite at the same path while mounted", () => {
		boxOf(["a"]);
		mount(<NodeView path={["box"]} />);
		act(() => tree.remove(["box"]));
		expect(host.querySelector("[data-testid=box]")).toBeNull();
		act(() =>
			tree.write(
				[
					["box", "Box"],
					["a", "Leaf"],
				],
				{ value: "again" },
			),
		);
		expect(leaf("a")).toBe("again");
	});

	it("never tears when the store changes while a transition render waits", async () => {
		tree.write([["v", "Leaf"]], { value: "before" });
		// What each reader drew with, render by render.
		const drawn: string[] = [];
		function Reader({ id }: { id: string }) {
			const value = useStringProp(["v"], "value");
			drawn.push(`${id}:${value}`);
			return <span data-reader={id}>{value}</span>;
		}
		let release: () => void = () => {};
		const gate = new Promise<void>((done) => {
			release = done;
		});
		// Holds the render up between the two readers: the first has read
		// the store, the second (below it, so not drawn ahead) has not.
		function Wait({ on, children }: { on: boolean; children: React.ReactNode }) {
			if (on) use(gate);
			return children;
		}
		let show: (n: number) => void = () => {};
		function Readers() {
			const [n, setN] = useState(0);
			show = setN;
			return (
				<>
					<Reader key={`first${n}`} id="first" />
					<Wait on={n > 0}>
						<Reader key={`second${n}`} id="second" />
					</Wait>
				</>
			);
		}
		mount(<Readers />);
		const error = vi.spyOn(console, "error");
		drawn.length = 0;
		await act(async () => {
			startTransition(() => show(1));
			await Promise.resolve();
		});
		// The render is waiting, first drawn with what was there.
		expect(drawn).toEqual(["first:before"]);
		await act(async () => {
			tree.setProps(["v"], { value: "after" });
			release();
			await gate;
		});
		const read = (id: string) => host.querySelector(`[data-reader=${id}]`)?.textContent;
		expect(read("first")).toBe("after");
		expect(read("second")).toBe("after");
		expect(error.mock.calls.filter(([m]) => String(m).includes("while rendering"))).toEqual([]);
		error.mockRestore();
	});

	it("keeps drawing when another reader throws", () => {
		boxOf(["a"]);
		mount(<NodeView path={["box"]} />);
		const error = vi.spyOn(console, "error").mockImplementation(() => {});
		const off = tree.subscribe(["box", "a"], () => {
			throw new Error("third party");
		});
		expect(() =>
			act(() => tree.dispatch({ op: "write", ref: ["box", "a"], payload: { value: "next" } })),
		).not.toThrow();
		off();
		expect(leaf("a")).toBe("next");
		expect(String(error.mock.calls[0][0])).toContain("a reader threw: third party");
		error.mockRestore();
	});

	it("draws nothing of a frame whose handler throws", () => {
		let renders = 0;
		function Counted({ path }: NodeProps) {
			renders++;
			return <span data-leaf={path.join("/")}>{useStringProp(path, "value")}</span>;
		}
		add("Counted", {
			component: Counted,
			handlers: {
				half: (ctx) => {
					ctx.update((p) => {
						p.value = "half";
					});
					throw new Error("halfway");
				},
			},
		});
		add("Box", { component: Box });
		tree.write(
			[
				["box", "Box"],
				["a", "Counted"],
			],
			{ value: "whole" },
		);
		mount(<NodeView path={["box"]} />);
		const before = renders;
		const sent: unknown[] = [];
		tree.setSender((f) => sent.push(f));
		const error = vi.spyOn(console, "error").mockImplementation(() => {});
		act(() => tree.dispatch({ op: "half", ref: ["box", "a"], payload: null, id: "9" }));
		error.mockRestore();
		tree.setSender(null);
		expect(leaf("a")).toBe("whole");
		expect(renders).toBe(before);
		expect(sent).toEqual([
			{
				op: "error",
				ref: ["box", "a"],
				payload: { code: "internal", message: "half failed: halfway" },
				id: "9",
			},
		]);
	});
});
