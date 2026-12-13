import { act } from "react";
import { createRoot, type Root } from "react-dom/client";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { WindowedList } from "./windowed-list";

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
});

describe("WindowedList", () => {
	it("draws a window of a long list, not the list", () => {
		act(() => {
			root.render(
				<WindowedList
					count={100_000}
					itemKey={(i) => `k${i}`}
					renderItem={(i) => <span data-item>{i}</span>}
					scroller={null}
					estimateSize={40}
					overscan={2}
				/>,
			);
		});
		const drawn = host.querySelectorAll("[data-item]");
		expect(drawn.length).toBeGreaterThan(0);
		expect(drawn.length).toBeLessThan(100);
		expect(drawn[0].textContent).toBe("0");
	});

	it("keeps the room of the items it leaves out", () => {
		act(() => {
			root.render(
				<WindowedList
					count={1000}
					itemKey={(i) => i}
					renderItem={(i) => <span>{i}</span>}
					scroller={null}
					estimateSize={10}
					overscan={0}
				/>,
			);
		});
		const list = host.querySelector("[data-slot=windowed-list]") as HTMLElement;
		const after = list.lastElementChild as HTMLElement;
		const drawn = list.querySelectorAll("[data-slot=windowed-item]").length;
		expect(after.style.height).toBe(`${(1000 - drawn) * 10}px`);
	});
});
