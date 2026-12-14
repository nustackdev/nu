// The child hooks that read part of a node's children, and how the bindings
// hold up under React's harder modes.
//
// A window or a count must not wake its reader for a change it cannot see,
// or a long collection costs every reader the whole list again.

import { KeyedOrder, type Path, type TreeNode } from "@nustackdev/ui-core";
import { act } from "react";
import { createRoot, type Root } from "react-dom/client";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { useChildCount, useChildWindow, useHasChild, useNodeSelect } from "./hooks";
import { tree } from "./store";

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
		useNodeSelect(LIST, select, "children");
		return null;
	}

	for (const [name, select] of [
		["the node", (n: TreeNode | null) => n],
		["its children", (n: TreeNode | null) => n?.children],
		["its order", (n: TreeNode | null) => n?.order],
		["a child", (n: TreeNode | null) => n?.children.get("a")],
		["a child's children", (n: TreeNode | null) => n?.children.get("a")?.children],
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
