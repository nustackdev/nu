// useScrollAnchor over a laid out box we stub: jsdom lays nothing out, so
// each item's rect comes from the heights the test sets, stacked in document
// order under the scroller's `scrollTop`. Covers which item is the anchor
// (the first starting in view, never the one cut by the top edge, never a
// nested `data-key`), what `correct` moves, the observers, `overflow-anchor`,
// the inert cases and the pin of `bottom` mode, held or let go only by a
// person's hand.

import { act, useState } from "react";
import { createRoot, type Root } from "react-dom/client";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { INTENT_MS, type ScrollAnchor, type ScrollAnchorOptions, useScrollAnchor } from "./anchor";
import { ITEM_KEY_ATTR } from "./item";

(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;

const VIEW = 300;

// --- a stubbed layout -------------------------------------------------------

let scroller: HTMLDivElement;
let content: HTMLDivElement;
let top = 0;
const rectOf = HTMLElement.prototype.getBoundingClientRect;

const box = (y: number, h: number) =>
	({
		x: 0,
		y,
		top: y,
		left: 0,
		right: 100,
		bottom: y + h,
		width: 100,
		height: h,
		toJSON: () => ({}),
	}) as DOMRect;

const heightOf = (el: HTMLElement) => Number(el.dataset.h ?? 0);
const total = () => [...content.children].reduce((sum, el) => sum + heightOf(el as HTMLElement), 0);
const maxTop = () => Math.max(0, total() - VIEW);

/** Where `el` sits on screen: items stack under the scroller, a nested one sits `data-at` into its parent. */
function layout(this: HTMLElement): DOMRect {
	if (this === scroller) return box(0, VIEW);
	if (this === content) return box(-top, total());
	if (this.parentElement === content) {
		let y = 0;
		for (const el of content.children) {
			if (el === this) break;
			y += heightOf(el as HTMLElement);
		}
		return box(y - top, heightOf(this));
	}
	if (!content.contains(this)) return box(0, 0);
	const up = this.parentElement as HTMLElement;
	return box(up.getBoundingClientRect().top + Number(this.dataset.at ?? 0), heightOf(this));
}

function item(key: string, h: number): HTMLDivElement {
	const el = document.createElement("div");
	el.setAttribute(ITEM_KEY_ATTR, key);
	el.dataset.h = String(h);
	return el;
}

const itemOf = (key: string) =>
	content.querySelector<HTMLElement>(`[${ITEM_KEY_ATTR}="${key}"]`) as HTMLElement;
const grow = (key: string, h: number) => {
	itemOf(key).dataset.h = String(h);
};

/** Fill the content with `n` items of `h` px: k0, k1, ... */
function fill(n: number, h = 100) {
	content.replaceChildren(...Array.from({ length: n }, (_, i) => item(`k${i}`, h)));
}

/** The browser moves the view (a person, or its own clamp) and fires `scroll`. */
function scroll(to: number) {
	scroller.scrollTop = to;
	scroller.dispatchEvent(new Event("scroll"));
}

/** The browser clamps the view after the content shrank, firing `scroll` when it moved. */
function clamp() {
	if (top > maxTop()) scroll(maxTop());
}

// --- a fake ResizeObserver ----------------------------------------------------

class FakeResizeObserver {
	static all: FakeResizeObserver[] = [];
	watched = new Set<Element>();
	readonly fire: () => void;
	constructor(fire: () => void) {
		this.fire = fire;
		FakeResizeObserver.all.push(this);
	}
	observe(el: Element) {
		this.watched.add(el);
	}
	unobserve(el: Element) {
		this.watched.delete(el);
	}
	disconnect() {
		this.watched.clear();
	}
}

/** Every live observer watching `el` reports a resize. */
const resized = (el: Element) => {
	for (const ro of FakeResizeObserver.all) if (ro.watched.has(el)) ro.fire();
};

// --- the hook under test --------------------------------------------------------

let host: HTMLDivElement;
let root: Root;
let anchor: ScrollAnchor;
const seen: ScrollAnchor[] = [];

function Probe({ el, options }: { el: HTMLElement | null; options?: ScrollAnchorOptions }) {
	anchor = useScrollAnchor(el, options);
	seen.push(anchor);
	return null;
}

const mount = (options?: ScrollAnchorOptions, el: HTMLElement | null = scroller) =>
	act(() => root.render(<Probe el={el} options={options} />));

let clock = 10_000;

beforeEach(() => {
	top = 0;
	clock = 10_000;
	seen.length = 0;
	FakeResizeObserver.all = [];
	vi.stubGlobal("ResizeObserver", FakeResizeObserver);
	vi.spyOn(performance, "now").mockImplementation(() => clock);
	HTMLElement.prototype.getBoundingClientRect = layout;

	scroller = document.createElement("div");
	content = document.createElement("div");
	scroller.append(content);
	Object.defineProperty(scroller, "clientHeight", { get: () => VIEW });
	Object.defineProperty(scroller, "scrollHeight", { get: () => Math.max(VIEW, total()) });
	Object.defineProperty(scroller, "scrollTop", {
		configurable: true,
		get: () => top,
		set: (v: number) => {
			top = Math.max(0, Math.min(v, maxTop()));
		},
	});
	document.body.append(scroller);

	host = document.createElement("div");
	document.body.append(host);
	root = createRoot(host);
});

afterEach(async () => {
	await act(async () => root.unmount());
	host.remove();
	scroller.remove();
	HTMLElement.prototype.getBoundingClientRect = rectOf;
	vi.unstubAllGlobals();
	vi.restoreAllMocks();
});

// --- the anchor -------------------------------------------------------------------

describe("the anchor", () => {
	it("is the first item starting at or below the top, not the one the top edge cuts", async () => {
		fill(20);
		await mount();
		scroll(130); // k1 is cut, k2 starts 70px down
		grow("k1", 400); // the cut item grows by 300
		anchor.correct();
		expect(top).toBe(430); // k2 back at 70px: what is read does not move
		expect(itemOf("k2").getBoundingClientRect().top).toBe(70);
	});

	it("takes the item exactly at the top edge as starting in view", async () => {
		fill(20);
		await mount();
		scroll(200); // k2 starts at 0
		grow("k1", 150);
		anchor.correct();
		expect(top).toBe(250);
		expect(itemOf("k2").getBoundingClientRect().top).toBe(0);
	});

	it("passes over a data-key nested in an item", async () => {
		fill(20);
		const inner = item("inner", 10);
		inner.dataset.at = "80";
		itemOf("k1").append(inner);
		await mount();
		scroll(130); // inner starts at 50, k2 at 70
		grow("k1", 200); // inner stays at 50, k2 moves to 170
		anchor.correct();
		expect(top).toBe(230); // held by k2, not inner
	});

	it("finds items wrapped deeper than the content's children", async () => {
		// a plain list in a wrapper: the anchor goes by data-key, not by depth
		const wrap = document.createElement("div");
		wrap.dataset.h = "2000";
		const rows = Array.from({ length: 20 }, (_, i) => item(`r${i}`, 100));
		rows.forEach((row, i) => {
			row.dataset.at = String(i * 100);
			wrap.append(row);
		});
		content.append(wrap);
		await mount();
		scroll(250); // r3 starts at 50
		// r0 grows: the rows below it move down 60
		for (const [i, row] of rows.entries()) row.dataset.at = String(i * 100 + (i > 0 ? 60 : 0));
		wrap.dataset.h = "2060";
		anchor.correct();
		expect(top).toBe(310);
	});

	it("falls back to the item filling the view when none starts in it", async () => {
		content.replaceChildren(item("tall", 2000), item("after", 100));
		await mount();
		scroll(500);
		anchor.correct();
		expect(top).toBe(500);
		// an item put in above (no childList watch fires synchronously): the tall one is held
		content.prepend(item("above", 120));
		anchor.correct();
		expect(top).toBe(620);
	});
});

describe("correct", () => {
	it("moves scrollTop by as much as the anchor moved", async () => {
		fill(20);
		await mount();
		scroll(500); // k5 at 0
		grow("k0", 160);
		grow("k3", 40);
		anchor.correct();
		expect(top).toBe(500);
		grow("k2", 350);
		anchor.correct();
		expect(top).toBe(750);
		expect(itemOf("k5").getBoundingClientRect().top).toBe(0);
	});

	it("does not move when nothing moved, however often it is called", async () => {
		fill(20);
		await mount();
		scroll(420);
		const write = vi.fn();
		const desc = Object.getOwnPropertyDescriptor(scroller, "scrollTop") as PropertyDescriptor;
		Object.defineProperty(scroller, "scrollTop", {
			get: desc.get,
			set: (v) => {
				write(v);
				desc.set?.(v);
			},
		});
		anchor.correct();
		anchor.correct();
		expect(write).not.toHaveBeenCalled();
		expect(top).toBe(420);
	});

	it("is idempotent after a move", async () => {
		fill(20);
		await mount();
		scroll(500);
		grow("k1", 300);
		anchor.correct();
		anchor.correct();
		anchor.correct();
		expect(top).toBe(700);
	});

	it("an item below the view growing moves nothing", async () => {
		fill(20);
		await mount();
		scroll(500);
		grow("k9", 600);
		anchor.correct();
		expect(top).toBe(500);
	});

	it("does not move when the anchor element is gone, then holds the next anchor", async () => {
		fill(20);
		await mount();
		scroll(500); // k5 at 0
		itemOf("k5").remove();
		grow("k1", 200); // k4 now starts at the top
		anchor.correct();
		expect(top).toBe(500);
		grow("k0", 150);
		anchor.correct();
		expect(top).toBe(550); // k4 held from where it was noted afresh
	});

	it("corrects a change landed before the scroll event is read", async () => {
		fill(20);
		await mount();
		scroll(500);
		// an item grows above and the person scrolls 30 down in the same frame,
		// the scroll event read first
		grow("k1", 250);
		scroll(530);
		expect(top).toBe(680);
		expect(itemOf("k5").getBoundingClientRect().top).toBe(-30);
	});

	it("takes in a scroll whose event is still to come, never undoing it", async () => {
		fill(20);
		await mount();
		scroll(500); // k5 at 0
		// the view moves 200 up and the list asks for a correction before the
		// anchor hears the scroll event (its listener ran first)
		scroller.scrollTop = 300;
		anchor.correct();
		expect(top).toBe(300);
		// an item above grows afterwards: k3, now first in view, is held
		grow("k0", 150);
		anchor.correct();
		expect(top).toBe(350);
		// the late event changes nothing
		scroller.dispatchEvent(new Event("scroll"));
		expect(top).toBe(350);
	});

	it("corrects on a resize of the content or of the scroller", async () => {
		fill(20);
		await mount();
		const ro = FakeResizeObserver.all.at(-1) as FakeResizeObserver;
		expect([...ro.watched]).toEqual(expect.arrayContaining([content, scroller]));
		scroll(500);
		grow("k2", 180);
		act(() => resized(content));
		expect(top).toBe(580);
		grow("k3", 140);
		act(() => resized(scroller));
		expect(top).toBe(620);
	});

	it("corrects when items are put in and taken out at once", async () => {
		fill(20);
		await mount();
		scroll(500); // k5 at 0
		// one in above, one out below: the content's size is as it was
		content.prepend(item("new", 100));
		itemOf("k19").remove();
		await act(async () => {}); // the childList watch fires as a microtask
		expect(top).toBe(600);
		expect(itemOf("k5").getBoundingClientRect().top).toBe(0);
	});

	it("watches the content it is given", async () => {
		fill(20);
		const other = document.createElement("div");
		await mount({ content: other });
		const ro = FakeResizeObserver.all.at(-1) as FakeResizeObserver;
		expect(ro.watched.has(other)).toBe(true);
		expect(ro.watched.has(content)).toBe(false);
	});

	it("stops watching on unmount", async () => {
		fill(20);
		await mount();
		const ro = FakeResizeObserver.all.at(-1) as FakeResizeObserver;
		await act(async () => root.unmount());
		expect(ro.watched.size).toBe(0);
		root = createRoot(host);
		scroll(500);
		grow("k1", 300);
		scroll(500);
		expect(top).toBe(500);
	});
});

describe("inert", () => {
	it("does nothing with no scroller", async () => {
		fill(20);
		await mount({ bottom: true }, null);
		expect(FakeResizeObserver.all).toHaveLength(0);
		anchor.correct();
		anchor.pin();
		expect(top).toBe(0);
		expect(anchor.pinned).toBe(false);
	});

	it("does nothing when not enabled, and holds again once enabled", async () => {
		fill(20);
		scroller.style.overflowAnchor = "auto";
		await mount({ enabled: false, bottom: true });
		expect(scroller.style.overflowAnchor).toBe("auto");
		expect(FakeResizeObserver.all).toHaveLength(0);
		scroll(500);
		grow("k1", 300);
		anchor.correct();
		scroll(500);
		expect(top).toBe(500);
		anchor.pin();
		expect(top).toBe(500);
		expect(anchor.pinned).toBe(false);

		await mount({ enabled: true });
		expect(scroller.style.overflowAnchor).toBe("none");
		grow("k2", 200);
		anchor.correct();
		expect(top).toBe(600);
	});
});

describe("overflow-anchor", () => {
	it("is none while held and restored on release", async () => {
		fill(20);
		scroller.style.overflowAnchor = "auto";
		await mount();
		expect(scroller.style.overflowAnchor).toBe("none");
		await mount({ enabled: false });
		expect(scroller.style.overflowAnchor).toBe("auto");
		await mount();
		expect(scroller.style.overflowAnchor).toBe("none");
		await act(async () => root.unmount());
		expect(scroller.style.overflowAnchor).toBe("auto");
		root = createRoot(host);
	});

	it("restores an unset value as unset", async () => {
		fill(20);
		await mount();
		await act(async () => root.unmount());
		expect(scroller.style.overflowAnchor).toBe("");
		root = createRoot(host);
	});
});

describe("identity", () => {
	it("keeps correct and pin across renders and option changes", async () => {
		fill(20);
		await mount();
		await mount({ bottom: true });
		await mount({ bottom: false, content });
		const first = seen[0];
		for (const a of seen) {
			expect(a.correct).toBe(first.correct);
			expect(a.pin).toBe(first.pin);
		}
	});

	it("hands back the same object while nothing changed", async () => {
		fill(20);
		await mount();
		await mount();
		expect(seen.at(-1)).toBe(seen.at(-2));
	});
});

// --- bottom mode --------------------------------------------------------------

const wheel = () => {
	scroller.dispatchEvent(new WheelEvent("wheel", { bubbles: true }));
};

describe("bottom", () => {
	it("is pinned on mount when at the end, and an empty box is at the end", async () => {
		await mount({ bottom: true });
		expect(anchor.pinned).toBe(true);
	});

	it("is not pinned on mount away from the end", async () => {
		fill(20);
		scroller.scrollTop = 500;
		await mount({ bottom: true });
		expect(anchor.pinned).toBe(false);
	});

	it("holds the end as items are appended", async () => {
		fill(20);
		scroller.scrollTop = maxTop();
		await mount({ bottom: true });
		expect(anchor.pinned).toBe(true);
		content.append(item("k20", 100), item("k21", 250));
		await act(async () => resized(content));
		expect(top).toBe(maxTop());
		grow("k21", 600);
		act(() => resized(content));
		expect(top).toBe(maxTop());
		expect(anchor.pinned).toBe(true);
	});

	it("counts within 2px of the end as the end", async () => {
		fill(20);
		scroller.scrollTop = maxTop() - 2;
		await mount({ bottom: true });
		expect(anchor.pinned).toBe(true);
		act(() => anchor.correct());
		expect(top).toBe(maxTop());
	});

	it("stays pinned when the browser clamps the view up as content shrinks", async () => {
		fill(20);
		scroller.scrollTop = maxTop();
		await mount({ bottom: true });
		act(() => {
			itemOf("k19").remove();
			clamp(); // scrollTop goes up by 100 with no hand on the box
		});
		expect(anchor.pinned).toBe(true);
		content.append(item("k20", 300));
		await act(async () => resized(content));
		expect(top).toBe(maxTop());
	});

	it("stays pinned on a scroll up with no input", async () => {
		fill(20);
		scroller.scrollTop = maxTop();
		await mount({ bottom: true });
		act(() => scroll(maxTop() - 200));
		expect(anchor.pinned).toBe(true);
		expect(top).toBe(maxTop()); // corrected back to the end
	});

	it("lets go on a wheel then a scroll up", async () => {
		fill(20);
		scroller.scrollTop = maxTop();
		await mount({ bottom: true });
		act(() => {
			wheel();
			scroll(maxTop() - 200);
		});
		expect(anchor.pinned).toBe(false);
		expect(top).toBe(maxTop() - 200);
		// unpinned, an append does not pull the view down
		content.append(item("k20", 100));
		await act(async () => resized(content));
		expect(top).toBe(1500);
	});

	it.each(["touchmove", "keydown"])("lets go on a %s then a scroll up", async (type) => {
		fill(20);
		scroller.scrollTop = maxTop();
		await mount({ bottom: true });
		act(() => {
			scroller.dispatchEvent(new Event(type, { bubbles: true }));
			scroll(maxTop() - 50);
		});
		expect(anchor.pinned).toBe(false);
	});

	it("lets go on a person's scroll up taken in by a correction before its event", async () => {
		fill(20);
		scroller.scrollTop = maxTop();
		await mount({ bottom: true });
		act(() => {
			wheel();
			scroller.scrollTop = maxTop() - 200;
			anchor.correct();
		});
		expect(anchor.pinned).toBe(false);
		expect(top).toBe(maxTop() - 200);
	});

	it("does not let go on a wheel then a scroll down or no move", async () => {
		fill(20);
		scroller.scrollTop = maxTop();
		await mount({ bottom: true });
		act(() => {
			wheel();
			scroll(maxTop());
		});
		expect(anchor.pinned).toBe(true);
	});

	it("does not take a wheel more than a second old as a hand", async () => {
		fill(20);
		scroller.scrollTop = maxTop();
		await mount({ bottom: true });
		wheel();
		clock += INTENT_MS + 1;
		act(() => scroll(maxTop() - 200));
		expect(anchor.pinned).toBe(true);
	});

	it("takes a held pointer as a hand for as long as it is held", async () => {
		fill(20);
		scroller.scrollTop = maxTop();
		await mount({ bottom: true });
		scroller.dispatchEvent(new Event("pointerdown", { bubbles: true }));
		clock += 5 * INTENT_MS; // a scrollbar dragged slowly
		act(() => scroll(maxTop() - 200));
		expect(anchor.pinned).toBe(false);

		act(() => scroll(maxTop()));
		expect(anchor.pinned).toBe(true);
		window.dispatchEvent(new Event("pointerup"));
		clock += 5 * INTENT_MS;
		act(() => scroll(maxTop() - 200));
		expect(anchor.pinned).toBe(true);
	});

	it("does not take input elsewhere as a hand on the box", async () => {
		fill(20);
		scroller.scrollTop = maxTop();
		await mount({ bottom: true });
		document.body.dispatchEvent(new WheelEvent("wheel", { bubbles: true }));
		act(() => scroll(maxTop() - 200));
		expect(anchor.pinned).toBe(true);
	});

	it("pins again on reaching the end", async () => {
		fill(20);
		scroller.scrollTop = maxTop();
		await mount({ bottom: true });
		act(() => {
			wheel();
			scroll(500);
		});
		expect(anchor.pinned).toBe(false);
		act(() => scroll(maxTop() - 1));
		expect(anchor.pinned).toBe(true);
	});

	it("holds the anchor, not the end, while let go", async () => {
		fill(20);
		scroller.scrollTop = maxTop();
		await mount({ bottom: true });
		act(() => {
			wheel();
			scroll(500);
		});
		grow("k1", 300);
		act(() => resized(content));
		expect(top).toBe(700);
	});

	it("pin() goes to the end and pins", async () => {
		fill(20);
		scroller.scrollTop = 0;
		await mount({ bottom: true });
		expect(anchor.pinned).toBe(false);
		act(() => anchor.pin());
		expect(top).toBe(maxTop());
		expect(anchor.pinned).toBe(true);
		content.append(item("k20", 100));
		await act(async () => resized(content));
		expect(top).toBe(maxTop());
	});

	it("turning bottom on at the end pins, turning it off lets go", async () => {
		fill(20);
		scroller.scrollTop = maxTop();
		await mount();
		expect(anchor.pinned).toBe(false);
		await mount({ bottom: true });
		expect(anchor.pinned).toBe(true);
		await mount({ bottom: false });
		expect(anchor.pinned).toBe(false);
	});

	it("is not pinned once released", async () => {
		await mount({ bottom: true });
		expect(anchor.pinned).toBe(true);
		await mount({ bottom: true, enabled: false });
		expect(anchor.pinned).toBe(false);
	});
});

describe("default mode", () => {
	it("is never pinned, and pin() only goes to the end", async () => {
		fill(20);
		await mount();
		expect(anchor.pinned).toBe(false);
		act(() => anchor.pin());
		expect(top).toBe(maxTop());
		expect(anchor.pinned).toBe(false);
		content.append(item("k20", 100));
		await act(async () => resized(content));
		expect(top).toBe(1700); // held by the anchor, not the end
	});

	it("a scroll up after input never pins or lets go of anything", async () => {
		fill(20);
		scroller.scrollTop = maxTop();
		await mount();
		act(() => {
			wheel();
			scroll(500);
		});
		expect(anchor.pinned).toBe(false);
	});
});

// the hook is usable from a component that finds its scroller by ref
describe("in a component", () => {
	it("takes the scroller once it mounts", async () => {
		let api: ScrollAnchor | null = null;
		function Box() {
			const [el, setEl] = useState<HTMLDivElement | null>(null);
			api = useScrollAnchor(el, { bottom: true });
			return (
				<div ref={setEl}>
					<div />
				</div>
			);
		}
		await act(async () => root.render(<Box />));
		const div = host.firstElementChild as HTMLDivElement;
		expect(div.style.overflowAnchor).toBe("none");
		expect((api as ScrollAnchor | null)?.pinned).toBe(true);
	});
});
