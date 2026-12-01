// The pager in a DOM: its pages named, drawn lazily, only the settled one
// live, the keys on its scroller. jsdom lays nothing out, so no scroll here:
// where a scroll settles is the model's (./pager-model.test.ts).

import type * as React from "react";
import { act } from "react";
import { createRoot } from "react-dom/client";
import { describe, expect, it } from "vitest";
import { Pager, PagerPage } from "./pager";

(globalThis as unknown as { IS_REACT_ACT_ENVIRONMENT: boolean }).IS_REACT_ACT_ENVIRONMENT = true;

const PAGES = ["a", "b", "c", "d", "e"];

function setup() {
	const host = document.createElement("div");
	const root = createRoot(host);
	const asked: number[] = [];
	const render = (props: Partial<React.ComponentProps<typeof Pager>> = {}) =>
		act(() =>
			root.render(
				<Pager index={0} onIndexChange={(i) => asked.push(i)} label="Desk" {...props}>
					{PAGES.map((p) => (
						<PagerPage key={p}>{p}</PagerPage>
					))}
				</Pager>,
			),
		);
	const frames = () => [...host.querySelectorAll<HTMLElement>("[data-slot=pager-frame]")];
	const drawn = () => frames().map((f) => f.textContent);
	const scroller = () => host.querySelector<HTMLElement>("[data-slot=pager-scroller]");
	const key = (k: string) =>
		act(() => {
			scroller()?.dispatchEvent(new KeyboardEvent("keydown", { key: k, bubbles: true }));
		});
	return { host, asked, render, frames, drawn, key, unmount: () => act(() => root.unmount()) };
}

describe("Pager", () => {
	it("names itself and every page, n of m", () => {
		const { host, render, frames, unmount } = setup();
		render();
		expect(host.querySelector("[data-slot=pager]")?.getAttribute("aria-label")).toBe("Desk");
		expect(frames().map((f) => f.getAttribute("aria-label"))).toEqual([
			"page 1 of 5",
			"page 2 of 5",
			"page 3 of 5",
			"page 4 of 5",
			"page 5 of 5",
		]);
		unmount();
	});

	it("draws the page on screen and its neighbours, the rest as empty boxes", () => {
		const { render, drawn, frames, unmount } = setup();
		render({ index: 2 });
		expect(drawn()).toEqual(["", "b", "c", "d", ""]);
		expect(frames().map((f) => f.hasAttribute("inert"))).toEqual([true, true, false, true, true]);
		unmount();
	});

	it("steps with the arrow keys on its scroller, and not while locked", () => {
		const { asked, render, key, unmount } = setup();
		render({ index: 1 });
		key("ArrowRight");
		key("ArrowLeft");
		key("End");
		expect(asked).toEqual([2, 0, 4]);
		render({ index: 1, locked: true });
		key("ArrowRight");
		expect(asked).toEqual([2, 0, 4]);
		unmount();
	});

	it("previews the page a scroll stands nearest as it moves, once a page", () => {
		const { host, render, unmount } = setup();
		const width = Object.getOwnPropertyDescriptor(HTMLElement.prototype, "clientWidth");
		Object.defineProperty(HTMLElement.prototype, "clientWidth", {
			configurable: true,
			get: () => 100,
		});
		const seen: number[] = [];
		render({ onIndexPreview: (i) => seen.push(i) });
		const el = host.querySelector<HTMLElement>("[data-slot=pager-scroller]");
		const scroll = (left: number) =>
			act(() => {
				if (!el) return;
				el.scrollLeft = left;
				el.dispatchEvent(new Event("scroll"));
			});
		scroll(40);
		scroll(60);
		scroll(90);
		scroll(260);
		expect(seen).toEqual([0, 1, 3]);
		if (width) Object.defineProperty(HTMLElement.prototype, "clientWidth", width);
		unmount();
	});

	it("draws dots only when asked", () => {
		const { host, render, unmount } = setup();
		render();
		expect(host.querySelector("[data-slot=pager-dots]")).toBeNull();
		render({ index: 1, indicator: "dots" });
		const dots = host.querySelectorAll("[data-slot=pager-dots] > span");
		expect(dots.length).toBe(5);
		unmount();
	});
});
