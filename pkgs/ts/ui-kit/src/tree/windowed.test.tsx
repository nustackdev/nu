// WindowedChildren draws a node's children through WindowedList: the ones
// near the view, each in an item box marked with its segment, in draw order,
// a hidden child left out and back in its place, a child's state kept while
// it stays mounted.

import { KeyedOrder, type Path } from "@nustackdev/ui-core";
import { act, useState } from "react";
import { createRoot, type Root } from "react-dom/client";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { CellProps } from "./NodeView";
import { type NodeProps, register, registry } from "./registry";
import { tree } from "./store";
import { WindowedChildren, type WindowedChildrenProps } from "./windowed";

(globalThis as unknown as { IS_REACT_ACT_ENVIRONMENT: boolean }).IS_REACT_ACT_ENVIRONMENT = true;

let host: HTMLDivElement;
let root: Root;

function Row({ path }: NodeProps) {
	return <span data-row={path[path.length - 1]} />;
}

beforeEach(() => {
	host = document.createElement("div");
	document.body.appendChild(host);
	root = createRoot(host);
	register("WinRow", { component: Row });
});

afterEach(() => {
	act(() => root.unmount());
	host.remove();
	tree.remove([]);
	delete registry.WinRow;
	vi.restoreAllMocks();
});

const FEED: Path = ["feed"];

function feed(n: number) {
	const keys = Array.from({ length: n }, (_, i) => `k${i}`);
	for (const key of keys)
		tree.write([
			["feed", "Box"],
			[key, "WinRow"],
		]);
	tree.setOrder(FEED, new KeyedOrder(keys));
}

const rows = () =>
	[...host.querySelectorAll("[data-row]")].map((el) => el.getAttribute("data-row"));

const items = () =>
	[...host.querySelectorAll<HTMLElement>("[data-slot=windowed-item]")].map((el) => el.dataset.key);

function mount(props: Partial<WindowedChildrenProps> = {}) {
	act(() => {
		root.render(
			<WindowedChildren path={FEED} scroller={null} estimate={40} overscan={2} {...props} />,
		);
	});
}

describe("WindowedChildren", () => {
	it("draws the children near the view of a long child list, in order", () => {
		feed(5000);
		mount();
		const drawn = rows();
		expect(drawn.length).toBeGreaterThan(0);
		expect(drawn.length).toBeLessThan(100);
		expect(drawn.slice(0, 3)).toEqual(["k0", "k1", "k2"]);
		const box = host.querySelector("[data-slot=windowed-list]") as HTMLElement;
		const after = box.lastElementChild as HTMLElement;
		expect(after.style.height).toBe(`${(5000 - drawn.length) * 40}px`);
	});

	it("marks each child's item box with its segment", () => {
		feed(10);
		mount();
		expect(items()).toEqual(rows());
	});

	it("follows the keyed order as it changes", () => {
		feed(5);
		mount();
		act(() => tree.setOrder(FEED, new KeyedOrder(["k4", "k0", "k3", "k1", "k2"])));
		expect(rows()).toEqual(["k4", "k0", "k3", "k1", "k2"]);
	});

	it("leaves a hidden child out and puts it back in its place", () => {
		feed(5000);
		mount();
		act(() => tree.setHidden([...FEED, "k1"], true));
		expect(rows().slice(0, 2)).toEqual(["k0", "k2"]);
		act(() => tree.setHidden([...FEED, "k1"], false));
		expect(rows().slice(0, 3)).toEqual(["k0", "k1", "k2"]);
	});

	it("wraps each child in `cell`", () => {
		feed(3);
		function Cell({ path, children }: CellProps) {
			return <div data-cell={path[path.length - 1]}>{children}</div>;
		}
		mount({ cell: Cell });
		const cells = [...host.querySelectorAll<HTMLElement>("[data-cell]")];
		expect(cells.map((el) => el.dataset.cell)).toEqual(["k0", "k1", "k2"]);
		expect(cells.map((el) => el.querySelector("[data-row]")?.getAttribute("data-row"))).toEqual([
			"k0",
			"k1",
			"k2",
		]);
	});

	it("keeps a child's state while children come and go around it", () => {
		function Counter({ path }: NodeProps) {
			const [n, setN] = useState(0);
			return (
				<button type="button" data-row={path[path.length - 1]} onClick={() => setN(n + 1)}>
					{n}
				</button>
			);
		}
		register("WinCounter", { component: Counter });
		for (const key of ["a", "b"])
			tree.write([
				["feed", "Box"],
				[key, "WinCounter"],
			]);
		tree.setOrder(FEED, new KeyedOrder(["a", "b"]));
		mount();
		const b = () => host.querySelector<HTMLElement>('[data-row="b"]') as HTMLElement;
		act(() => b().click());
		act(() => {
			tree.write([
				["feed", "Box"],
				["c", "WinCounter"],
			]);
			tree.setOrder(FEED, new KeyedOrder(["c", "a", "b"]));
		});
		expect(rows()).toEqual(["c", "a", "b"]);
		expect(b().textContent).toBe("1");
		delete registry.WinCounter;
	});

	it("passes its list props through", () => {
		feed(3);
		mount({ className: "feed-box", "aria-label": "feed" });
		const box = host.querySelector("[data-slot=windowed-list]") as HTMLElement;
		expect(box.classList.contains("feed-box")).toBe(true);
		expect(box.getAttribute("aria-label")).toBe("feed");
	});
});
