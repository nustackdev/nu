// WindowedChildren draws a node's children by window, and reads no more.

import { KeyedOrder, type Path } from "@nustackdev/ui-core";
import { act } from "react";
import { createRoot, type Root } from "react-dom/client";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { type NodeProps, register, registry } from "./registry";
import { tree } from "./store";
import { WindowedChildren } from "./windowed";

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

function mount() {
	act(() => {
		root.render(<WindowedChildren path={FEED} scroller={null} estimateSize={40} overscan={2} />);
	});
}

describe("WindowedChildren", () => {
	it("draws the window of a long child list, in order", () => {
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

	it("never reads the whole child list, drawing or on a change", () => {
		const walk = vi.spyOn(KeyedOrder.prototype, Symbol.iterator);
		feed(5000);
		walk.mockClear();
		mount();
		act(() => tree.setHidden([...FEED, "k1"], true));
		act(() => tree.setProps([...FEED, "k4999"], { value: "x" }));
		expect(walk).not.toHaveBeenCalled();
		expect(rows().slice(0, 2)).toEqual(["k0", "k2"]);
	});
});
