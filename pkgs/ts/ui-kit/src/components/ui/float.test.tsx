// The float stack in a DOM: floats stay mounted whatever comes to the front,
// tabs (in a stable order) bring them forward, minimize shades to the tab bar
// and back, focus follows, Esc does nothing, a drag from the grip or the
// header's empty space (never a tab) shows its landing and snaps to a
// corner, and the inner edges and corner resize. jsdom lays nothing out, so the
// drag reads rects this file hands it; the arithmetic is the model's
// (./float-stack-model.test.ts).

import { act, useEffect, useState } from "react";
import { createRoot, type Root } from "react-dom/client";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { TouchProvider } from "../../lib/touch";
import {
	DropdownMenu,
	DropdownMenuContent,
	DropdownMenuItem,
	DropdownMenuTrigger,
} from "./dropdown-menu";
import {
	Float,
	FloatActions,
	type FloatChange,
	FloatClose,
	FloatContent,
	FloatHeader,
	FloatMenu,
	FloatMinimize,
	FloatStack,
	useFloatStack,
} from "./float";
import { type FloatStackState, floatStackState } from "./float-stack-model";
import { TooltipProvider } from "./tooltip";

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
	document.body.innerHTML = "";
	vi.restoreAllMocks();
});

const mounts: Record<string, number> = {};

// A float body with state of its own: a count, and how often it mounted.
function Body({ id }: { id: string }) {
	const [count, setCount] = useState(0);
	useEffect(() => {
		mounts[id] = (mounts[id] ?? 0) + 1;
	}, [id]);
	return (
		<button type="button" data-count={id} onClick={() => setCount((n) => n + 1)}>
			{id} {count}
		</button>
	);
}

type Seen = { state: FloatStackState; change: FloatChange }[];

type HarnessProps = {
	initial: Partial<FloatStackState>;
	ids?: string[];
	max?: number;
	seen?: Seen;
	/** Draw a child only while its float is open, as most apps will. */
	onlyOpen?: boolean;
	touch?: boolean;
	/** Each float inside a component of the app's. */
	wrapped?: boolean;
	/** Headers with no FloatMinimize of their own. */
	noMinimize?: boolean;
	/** Headers whose more menu has items of the app's. */
	appItems?: boolean;
	/** Changes the app turns down: the state stays as it was. */
	reject?: (change: FloatChange) => boolean;
	/** An app menu outside the stack whose item opens "c". */
	menu?: boolean;
	expose?: (open: (id: string) => string[]) => void;
};

function Harness({
	initial,
	ids = ["a", "b", "c"],
	max,
	seen,
	onlyOpen,
	touch = false,
	wrapped = false,
	noMinimize = false,
	appItems = false,
	reject,
	menu = false,
	expose,
}: HarnessProps) {
	const [state, setState, floats] = useFloatStack({ initial, max });
	expose?.(floats.open);
	const drawn = onlyOpen ? ids.filter((id) => state.order.includes(id)) : ids;
	return (
		<TouchProvider value={touch}>
			<TooltipProvider>
				<button type="button" data-outside>
					outside
				</button>
				{menu && (
					<DropdownMenu>
						<DropdownMenuTrigger data-app-menu>Open</DropdownMenuTrigger>
						<DropdownMenuContent>
							<DropdownMenuItem data-open-c onSelect={() => floats.open("c")}>
								Open c
							</DropdownMenuItem>
						</DropdownMenuContent>
					</DropdownMenu>
				)}
				<FloatStack
					state={state}
					onStateChange={(next, change) => {
						seen?.push({ state: next, change });
						if (!reject?.(change)) setState(next);
					}}
				>
					{drawn.map((id) =>
						wrapped ? (
							<Wrapped key={id} id={id} />
						) : (
							<TestFloat key={id} id={id} noMinimize={noMinimize} appItems={appItems} />
						),
					)}
				</FloatStack>
			</TooltipProvider>
		</TouchProvider>
	);
}

function Wrapped({ id }: { id: string }) {
	return (
		<section data-app-wrapper>
			<TestFloat id={id} />
		</section>
	);
}

function TestFloat({
	id,
	noMinimize = false,
	appItems = false,
}: {
	id: string;
	noMinimize?: boolean;
	appItems?: boolean;
}) {
	return (
		<Float id={id} title={`Float ${id}`}>
			<FloatHeader>
				<FloatActions>
					<Toggle id={id} />
					{appItems && (
						<FloatMenu>
							<DropdownMenuItem data-app-item>Open to the side</DropdownMenuItem>
						</FloatMenu>
					)}
					{noMinimize ? null : <FloatMinimize />}
					<FloatClose />
				</FloatActions>
			</FloatHeader>
			<FloatContent>
				<Body id={id} />
			</FloatContent>
		</Float>
	);
}

const toggleMounts: Record<string, number> = {};

// A header action with state of its own: pressed or not, and how often it mounted.
function Toggle({ id }: { id: string }) {
	const [on, setOn] = useState(false);
	useEffect(() => {
		toggleMounts[id] = (toggleMounts[id] ?? 0) + 1;
	}, [id]);
	return (
		<button
			type="button"
			data-slot="test-toggle"
			aria-pressed={on}
			onClick={() => setOn((v) => !v)}
		>
			pin
		</button>
	);
}

function mount(props: HarnessProps) {
	for (const k of Object.keys(mounts)) delete mounts[k];
	for (const k of Object.keys(toggleMounts)) delete toggleMounts[k];
	act(() => root.render(<Harness {...props} />));
}

const q = <T extends Element = HTMLElement>(sel: string) => document.querySelector<T>(sel);
const float = (id: string) => q(`[data-slot=float][data-float-id="${id}"]`);
const LIVE_TAB = "[data-slot=float-tab]:not([data-leaving])";
const tabs = () =>
	[...document.querySelectorAll<HTMLElement>(LIVE_TAB)].map((t) => t.dataset.floatTab);
const tabButton = (id: string) =>
	q<HTMLButtonElement>(`${LIVE_TAB}[data-float-tab="${id}"] [data-slot=float-tab-button]`);
const tabClose = (id: string) =>
	q<HTMLButtonElement>(`${LIVE_TAB}[data-float-tab="${id}"] [data-slot=float-tab-close]`);
const header = () => q("[data-slot=float-header]");
// What the header shows: the stack's own controls, the front float's actions.
const FRONT_PART = "[data-slot=float-header-part][data-state=front]";
const action = (slot: string) =>
	header()?.querySelector<HTMLElement>(`${FRONT_PART} [data-slot=${slot}]`) ??
	header()?.querySelector<HTMLElement>(
		`[data-slot=${slot}]:not([data-slot=float-header-part] *)`,
	) ??
	null;
const key = (el: Element | null, k: string) =>
	act(() => {
		el?.dispatchEvent(new KeyboardEvent("keydown", { key: k, bubbles: true }));
	});
const click = (el: Element | null) =>
	act(() => {
		(el as HTMLElement | null)?.click();
	});
const openMenu = (trigger: HTMLElement | null) =>
	act(() => {
		trigger?.focus();
		trigger?.dispatchEvent(new KeyboardEvent("keydown", { key: "Enter", bubbles: true }));
	});
const inFloat = (id: string, sel: string) => float(id)?.querySelector<HTMLElement>(sel) ?? null;

describe("FloatStack", () => {
	it("draws each float as a named non-modal dialog, only the front one live", () => {
		mount({ initial: { order: ["a", "b", "c"] } });
		const c = float("c");
		expect(c?.getAttribute("role")).toBe("dialog");
		expect(c?.getAttribute("aria-modal")).toBe("false");
		expect(c?.getAttribute("aria-label")).toBe("Float c");
		expect(c?.dataset.state).toBe("front");
		expect(c?.hasAttribute("inert")).toBe(false);
		expect(float("a")?.dataset.state).toBe("back");
		expect(float("a")?.hasAttribute("inert")).toBe(true);
	});

	it("draws a tab per open float in a labelled tablist, each controlling its float", () => {
		mount({ initial: { order: ["a", "b", "c"] } });
		expect(tabs()).toEqual(["a", "b", "c"]);
		const list = q("[data-slot=float-tabs]");
		expect(list?.getAttribute("role")).toBe("tablist");
		expect(list?.getAttribute("aria-label")).toBe("Floating windows");
		expect(list?.getAttribute("aria-orientation")).toBe("horizontal");
		const a = tabButton("a");
		expect(a?.getAttribute("role")).toBe("tab");
		expect(a?.textContent).toBe("Float a");
		expect(a?.getAttribute("aria-selected")).toBe("false");
		expect(a?.getAttribute("aria-controls")).toBe(float("a")?.id);
		expect(float("a")?.id).toBeTruthy();
		expect(tabButton("c")?.getAttribute("aria-selected")).toBe("true");
		expect(tabClose("a")?.getAttribute("aria-label")).toBe("Close Float a");
		expect(tabClose("a")?.getAttribute("tabindex")).toBe("-1");
		// The front float's actions show in the stack's header, the others' stay
		// mounted there hidden and inert.
		expect(document.querySelectorAll(`${FRONT_PART} [data-slot=float-close]`)).toHaveLength(1);
		expect(action("float-close")).not.toBeNull();
		const parts = [...document.querySelectorAll<HTMLElement>("[data-slot=float-header-part]")];
		expect(parts.map((p) => [p.dataset.floatId, p.dataset.state, p.hasAttribute("inert")])).toEqual(
			[
				["a", "back", true],
				["b", "back", true],
				["c", "front", false],
			],
		);
		// The tab's close is a pointer's: out of the tablist's tree for a reader.
		expect(tabClose("a")?.getAttribute("aria-hidden")).toBe("true");
	});

	it("brings a float to the front from its tab, focus into it, the tabs where they were", () => {
		const seen: Seen = [];
		mount({ initial: { order: ["a", "b", "c"] }, seen });
		click(tabButton("a"));
		expect(seen.map((s) => s.change)).toEqual([{ kind: "focus", id: "a" }]);
		expect(seen[0].state.order).toEqual(["a", "b", "c"]);
		expect(seen[0].state.front).toBe("a");
		expect(float("a")?.dataset.state).toBe("front");
		expect(tabs()).toEqual(["a", "b", "c"]);
		expect(q("[data-slot=float-tab][data-state=active]")?.dataset.floatTab).toBe("a");
		expect(document.activeElement).toBe(float("a"));
	});

	it("keeps the tab order whatever comes to the front", () => {
		const seen: Seen = [];
		mount({ initial: { order: ["a", "b", "c"] }, seen });
		const nodes = () => [...document.querySelectorAll(LIVE_TAB)];
		const before = nodes();
		for (const id of ["c", "a", "b", "a"]) {
			click(tabButton(id));
			expect(tabs()).toEqual(["a", "b", "c"]);
		}
		expect(nodes()).toEqual(before);
		expect(seen.every((s) => s.state.order.join() === "a,b,c")).toBe(true);
	});

	it("draws one float as a plain title: no close on its tab, no fill", () => {
		mount({ initial: { order: ["a"] } });
		expect(tabs()).toEqual(["a"]);
		expect(tabClose("a")).toBeNull();
		expect(q("[data-slot=float-tab-indicator]")?.hasAttribute("data-on")).toBe(false);
		expect(tabButton("a")?.getAttribute("aria-selected")).toBe("true");
	});

	it("moves along the tabs with the keyboard, one tab stop, Enter fronts, Delete closes", () => {
		const seen: Seen = [];
		mount({ initial: { order: ["a", "b", "c"] }, seen, onlyOpen: true });
		expect(tabButton("c")?.tabIndex).toBe(0);
		expect(tabButton("a")?.tabIndex).toBe(-1);
		act(() => tabButton("c")?.focus());
		key(document.activeElement, "ArrowRight");
		expect(document.activeElement).toBe(tabButton("a"));
		key(document.activeElement, "ArrowLeft");
		expect(document.activeElement).toBe(tabButton("c"));
		key(document.activeElement, "Home");
		expect(document.activeElement).toBe(tabButton("a"));
		key(document.activeElement, "End");
		expect(document.activeElement).toBe(tabButton("c"));
		key(document.activeElement, "ArrowLeft");
		expect(document.activeElement).toBe(tabButton("b"));
		expect(seen).toEqual([]);
		key(document.activeElement, "Enter");
		expect(seen.map((s) => s.change)).toEqual([{ kind: "focus", id: "b" }]);
		expect(float("b")?.dataset.state).toBe("front");
		expect(document.activeElement).toBe(tabButton("b"));
		expect(tabButton("b")?.tabIndex).toBe(0);
		key(document.activeElement, "Delete");
		expect(seen.at(-1)?.change).toEqual({ kind: "close", id: "b" });
		expect(tabs()).toEqual(["a", "c"]);
		expect(float("c")?.dataset.state).toBe("front");
		expect(document.activeElement).toBe(tabButton("c"));
	});

	it("keeps every float mounted across switches, its state and its node", () => {
		mount({ initial: { order: ["a", "b"] } });
		const nodeA = float("a");
		click(inFloat("b", "[data-count]"));
		click(inFloat("b", "[data-count]"));
		click(tabButton("a"));
		click(inFloat("a", "[data-count]"));
		click(tabButton("b"));
		expect(inFloat("b", "[data-count]")?.textContent).toBe("b 2");
		expect(inFloat("a", "[data-count]")?.textContent).toBe("a 1");
		expect(float("a")).toBe(nodeA);
		expect(mounts).toEqual({ a: 1, b: 1, c: 1 });
	});

	it("keeps the floats in the app's order in the DOM, whatever is in front", () => {
		mount({ initial: { order: ["c", "a", "b"] } });
		const order = () =>
			[...document.querySelectorAll<HTMLElement>("[data-slot=float]")].map(
				(f) => f.dataset.floatId,
			);
		expect(order()).toEqual(["a", "b", "c"]);
		click(tabButton("c"));
		expect(order()).toEqual(["a", "b", "c"]);
	});

	it("shades to the tab bar in place and restores from a tab, mounted throughout", () => {
		const seen: Seen = [];
		mount({ initial: { order: ["a", "b", "c"] }, seen });
		click(inFloat("c", "[data-count]"));
		act(() => float("c")?.focus());
		expect(action("float-minimize")?.getAttribute("aria-label")).toBe("Minimize");
		click(action("float-minimize"));
		expect(seen.at(-1)?.change).toEqual({ kind: "minimize" });
		// The same window: drawn, its tabs live, its body inert but there.
		const box = q("[data-slot=float-box]");
		expect(box?.dataset.state).toBe("open");
		expect(box?.hasAttribute("inert")).toBe(false);
		expect(q("[data-slot=float-body]")?.hasAttribute("inert")).toBe(true);
		expect(q("[data-slot=float-stack]")?.hasAttribute("data-minimized")).toBe(true);
		expect(q("[data-slot=float-frame]")?.style.height).toBe("42px");
		expect(q("[data-slot=float-resize]")).toBeNull();
		expect(float("c")?.dataset.state).toBe("front");
		expect(float("c")?.hasAttribute("inert")).toBe(true);
		expect(tabs()).toEqual(["a", "b", "c"]);
		expect(tabButton("c")?.getAttribute("aria-selected")).toBe("true");
		expect(document.activeElement).toBe(tabButton("c"));
		expect(action("float-minimize")?.getAttribute("aria-label")).toBe("Restore");

		click(tabButton("a"));
		expect(seen.at(-1)?.change).toEqual({ kind: "restore", id: "a" });
		expect(q("[data-slot=float-body]")?.hasAttribute("inert")).toBe(false);
		expect(q("[data-slot=float-frame]")?.style.height).toBe("560px");
		expect(float("a")?.dataset.state).toBe("front");
		expect(document.activeElement).toBe(float("a"));
		expect(inFloat("c", "[data-count]")?.textContent).toBe("c 1");
		expect(mounts).toEqual({ a: 1, b: 1, c: 1 });
	});

	it("restores from its minimize button, which toggles", () => {
		const seen: Seen = [];
		mount({ initial: { order: ["a", "b"] }, seen });
		click(action("float-minimize"));
		click(action("float-minimize"));
		expect(seen.map((s) => s.change)).toEqual([{ kind: "minimize" }, { kind: "restore", id: "b" }]);
		expect(action("float-minimize")?.getAttribute("aria-label")).toBe("Minimize");
		expect(document.activeElement).toBe(float("b"));
	});

	it("shades and opens on a double click on the header's empty space, not on a tab or button", () => {
		const seen: Seen = [];
		mount({ initial: { order: ["a"] }, seen });
		const dbl = (el: Element | null) =>
			act(() => {
				el?.dispatchEvent(new MouseEvent("dblclick", { bubbles: true }));
			});
		dbl(action("float-close"));
		dbl(tabButton("a"));
		expect(seen).toEqual([]);
		dbl(header());
		dbl(q("[data-slot=float-tabs]"));
		expect(seen.map((s) => s.change)).toEqual([{ kind: "minimize" }, { kind: "restore", id: "a" }]);
	});

	it("moves focus in when a float opens, but not when a saved stack mounts", () => {
		let open: (id: string) => string[] = () => [];
		mount({ initial: { order: ["a"] }, expose: (o) => (open = o) });
		expect(document.activeElement).toBe(document.body);
		const outside = q<HTMLButtonElement>("[data-outside]");
		act(() => outside?.focus());
		expect(document.activeElement).toBe(outside);
		act(() => {
			open("b");
		});
		expect(document.activeElement).toBe(float("b"));
	});

	it("moves focus into a float the app draws only once it opens", () => {
		let open: (id: string) => string[] = () => [];
		mount({ initial: { order: ["a"] }, onlyOpen: true, expose: (o) => (open = o) });
		act(() => {
			open("b");
		});
		expect(float("b")?.dataset.state).toBe("front");
		expect(document.activeElement).toBe(float("b"));
	});

	it("finds floats inside the app's own wrappers", () => {
		mount({ initial: { order: ["a", "b", "c"] }, wrapped: true });
		expect(float("c")?.dataset.state).toBe("front");
		expect(tabs()).toEqual(["a", "b", "c"]);
		click(tabButton("a"));
		expect(float("a")?.dataset.state).toBe("front");
	});

	it("binds no keys outside its own tab bar", () => {
		const seen: Seen = [];
		mount({ initial: { order: ["a", "b"] }, seen });
		for (const k of ["Escape", "Delete", "Backspace", "ArrowLeft", "Enter", "m", "w"]) {
			key(document.body, k);
			key(q("[data-outside]"), k);
		}
		expect(seen).toEqual([]);
	});

	it("does nothing on Esc", () => {
		const seen: Seen = [];
		mount({ initial: { order: ["a", "b"] }, seen });
		const target = inFloat("b", "[data-count]");
		act(() => {
			target?.focus();
			target?.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape", bubbles: true }));
		});
		expect(seen).toEqual([]);
		expect(float("b")?.dataset.state).toBe("front");
		expect(q("[data-slot=float-box]")?.dataset.state).toBe("open");
	});

	it("closing the front float brings the next one forward, focus with it", () => {
		const seen: Seen = [];
		mount({ initial: { order: ["a", "b"] }, seen, onlyOpen: true });
		act(() => float("b")?.focus());
		click(action("float-close"));
		expect(seen.map((s) => s.change)).toEqual([{ kind: "close", id: "b" }]);
		expect(float("a")?.dataset.state).toBe("front");
		expect(document.activeElement).toBe(float("a"));
	});

	it("closes the front float from its tab: its right neighbour comes forward", () => {
		const seen: Seen = [];
		mount({ initial: { order: ["a", "b", "c"], front: "b" }, seen, onlyOpen: true });
		act(() => float("b")?.focus());
		click(tabClose("b"));
		expect(seen.map((s) => s.change)).toEqual([{ kind: "close", id: "b" }]);
		expect(tabs()).toEqual(["a", "c"]);
		expect(float("c")?.dataset.state).toBe("front");
		expect(document.activeElement).toBe(float("c"));
	});

	it("closes a background float from its tab, the front one and focus untouched", () => {
		mount({ initial: { order: ["a", "b", "c"] }, onlyOpen: true });
		act(() => float("c")?.focus());
		click(tabClose("a"));
		expect(tabs()).toEqual(["b", "c"]);
		expect(float("c")?.dataset.state).toBe("front");
		expect(document.activeElement).toBe(float("c"));
	});

	it("closing the last float holds it for the fade, then lets go and gives focus back", async () => {
		let open: (id: string) => string[] = () => [];
		mount({ initial: {}, onlyOpen: true, expose: (o) => (open = o) });
		const outside = q<HTMLButtonElement>("[data-outside]");
		act(() => outside?.focus());
		act(() => {
			open("a");
		});
		expect(document.activeElement).toBe(float("a"));
		click(action("float-close"));
		// Gone from the app's children, still drawn while the frame leaves.
		expect(float("a")?.dataset.state).toBe("front");
		expect(q("[data-slot=float-box]")?.dataset.state).toBe("closed");
		expect(document.activeElement).toBe(outside);
		await act(() => new Promise((r) => setTimeout(r, 300)));
		expect(float("a")).toBeNull();
		expect(mounts).toEqual({ a: 1 });
	});

	it("evicts the oldest past the cap, reported to the caller", () => {
		let open: (id: string) => string[] = () => [];
		mount({
			initial: { order: ["a", "b", "c"] },
			ids: ["a", "b", "c", "d"],
			expose: (o) => (open = o),
		});
		let evicted: string[] = [];
		act(() => {
			evicted = open("d");
		});
		expect(evicted).toEqual(["a"]);
		expect(tabs()).toEqual(["b", "c", "d"]);
		expect(float("d")?.dataset.state).toBe("front");
		// Still drawn by the app: mounted, hidden.
		expect(float("a")?.hasAttribute("inert")).toBe(true);
	});

	it("shows every open float the app draws: the cap is the opener's alone", () => {
		mount({ initial: { order: ["a", "x", "b", "c"] }, max: 2 });
		expect(float("c")?.dataset.state).toBe("front");
		expect(tabs()).toEqual(["a", "b", "c"]);
	});

	it("resizes from the grip with the arrows, and a double click puts the default back", () => {
		const seen: Seen = [];
		mount({ initial: { order: ["a"], size: { width: 400, height: 500 } }, seen });
		const grip = q("[data-slot=float-resize]");
		expect(grip?.getAttribute("aria-label")).toBe("Resize");
		expect(grip?.getAttribute("role")).toBe("separator");
		expect(grip?.getAttribute("tabindex")).toBe("0");
		expect(grip?.getAttribute("aria-keyshortcuts")).toContain("ArrowLeft");
		expect(grip?.getAttribute("aria-valuetext")).toBe("400 by 500");
		act(() => {
			grip?.dispatchEvent(new KeyboardEvent("keydown", { key: "ArrowLeft", bubbles: true }));
		});
		expect(seen.at(-1)?.change).toEqual({ kind: "resize", size: { width: 416, height: 500 } });
		expect(q("[data-slot=float-frame]")?.style.width).toBe("416px");
		act(() => {
			grip?.dispatchEvent(new MouseEvent("dblclick", { bubbles: true }));
		});
		expect(seen.at(-1)?.change).toEqual({ kind: "resize", size: null });
	});

	it("drops a focus move still waiting once focus goes elsewhere", () => {
		let open: (id: string) => string[] = () => [];
		const props: HarnessProps = { initial: { order: ["a"] }, expose: (o) => (open = o) };
		mount(props);
		// "z" is opened before the app draws it: the move into it waits.
		act(() => {
			open("z");
		});
		const outside = q<HTMLButtonElement>("[data-outside]");
		act(() => outside?.focus());
		act(() => root.render(<Harness {...props} ids={["a", "b", "c", "z"]} />));
		expect(float("z")?.dataset.state).toBe("front");
		expect(document.activeElement).toBe(outside);
	});

	it("gives focus back only to where it came from, not to an older place", () => {
		let open: (id: string) => string[] = () => [];
		mount({ initial: {}, onlyOpen: true, expose: (o) => (open = o) });
		const outside = q<HTMLButtonElement>("[data-outside]");
		act(() => outside?.focus());
		act(() => {
			open("a");
		});
		expect(document.activeElement).toBe(float("a"));
		// Focus leaves to nowhere, then comes back from nowhere.
		act(() => (document.activeElement as HTMLElement | null)?.blur());
		act(() => float("a")?.focus());
		click(action("float-close"));
		expect(document.activeElement).not.toBe(outside);
	});

	it("moves focus into a float opened from an app menu item, not back to its trigger", async () => {
		mount({ initial: { order: ["a"] }, menu: true });
		const trigger = q<HTMLButtonElement>("[data-app-menu]");
		act(() => {
			trigger?.focus();
			trigger?.dispatchEvent(new KeyboardEvent("keydown", { key: "Enter", bubbles: true }));
		});
		const item = q<HTMLElement>("[data-open-c]");
		expect(item).not.toBeNull();
		act(() => {
			item?.dispatchEvent(new KeyboardEvent("keydown", { key: "Enter", bubbles: true }));
		});
		expect(float("c")?.dataset.state).toBe("front");
		// The menu gives focus back to its trigger a macrotask later.
		await act(() => new Promise<void>((r) => setTimeout(r, 20)));
		expect(q("[data-open-c]")).toBeNull();
		expect(float("c")?.contains(document.activeElement)).toBe(true);
		// The user's own move out is never taken back.
		act(() => {
			document.dispatchEvent(new PointerEvent("pointerdown", { bubbles: true }));
			trigger?.focus();
		});
		expect(document.activeElement).toBe(trigger);
	});

	it("keeps focus in the tab bar when a pointer closes the focused tab", () => {
		const seen: Seen = [];
		mount({ initial: { order: ["a", "b", "c"] }, seen });
		click(action("float-minimize"));
		expect(document.activeElement).toBe(tabButton("c"));
		click(tabClose("c"));
		expect(seen.at(-1)?.change).toEqual({ kind: "close", id: "c" });
		expect(document.activeElement).toBe(tabButton("b"));
		// Focus on another tab stays there.
		act(() => tabButton("a")?.focus());
		click(tabClose("b"));
		expect(document.activeElement).toBe(tabButton("a"));
	});

	it("drops a tab's own focus target when the app turns its change down", async () => {
		let open: (id: string) => string[] = () => [];
		const seen: Seen = [];
		mount({
			initial: { order: ["a", "b"] },
			seen,
			reject: (c) => c.kind === "focus",
			expose: (o) => (open = o),
		});
		act(() => tabButton("b")?.focus());
		key(document.activeElement, "ArrowLeft");
		key(document.activeElement, "Enter");
		expect(seen.at(-1)?.change).toEqual({ kind: "focus", id: "a" });
		expect(float("b")?.dataset.state).toBe("front");
		await act(() => new Promise<void>((r) => setTimeout(r, 5)));
		// A later change of the app's goes where it says: into the float it opened.
		act(() => {
			open("c");
		});
		expect(document.activeElement).toBe(float("c"));
	});

	it("keeps each float's header actions mounted, their state kept across a switch", () => {
		mount({ initial: { order: ["a", "b"] } });
		click(action("test-toggle"));
		expect(action("test-toggle")?.getAttribute("aria-pressed")).toBe("true");
		click(tabButton("a"));
		expect(action("test-toggle")?.getAttribute("aria-pressed")).toBe("false");
		click(tabButton("b"));
		expect(action("test-toggle")?.getAttribute("aria-pressed")).toBe("true");
		expect(toggleMounts).toEqual({ a: 1, b: 1, c: 1 });
	});

	it("wears the sidebar's states on its tabs and keeps them out of the drag", () => {
		mount({ initial: { order: ["a", "b"] } });
		const behind = q(`${LIVE_TAB}[data-float-tab="a"]`);
		const front = q(`${LIVE_TAB}[data-float-tab="b"]`);
		const cls = (el: Element | null | undefined) => el?.className.split(/\s+/) ?? [];
		// Behind: secondary ink, hover then press washes.
		expect(cls(behind)).toEqual(
			expect.arrayContaining([
				"hover:bg-bg-hover",
				"has-[[data-slot=float-tab-button]:active]:bg-bg-press",
			]),
		);
		expect(cls(tabButton("a"))).toEqual(
			expect.arrayContaining(["text-text-secondary", "group-hover/tab:text-text-primary"]),
		);
		// In front: the indicator's press fill, primary ink, no weight change.
		expect(cls(front).some((c) => c.includes("bg-bg"))).toBe(false);
		const ind = q("[data-slot=float-tab-indicator]");
		expect(cls(ind)).toContain("bg-bg-press");
		expect(cls(ind).some((c) => c.endsWith(":bg-bg-press-strong"))).toBe(true);
		expect(cls(tabButton("b"))).toContain("text-text-primary");
		for (const id of ["a", "b"]) {
			expect(tabButton(id)?.className).not.toContain("font-medium");
			expect(tabButton(id)?.querySelector("span")?.className ?? "").not.toContain(
				"text-text-secondary",
			);
		}
		// The tab close is a plain ghost button: the kit's washes, none of its own.
		expect(cls(tabClose("b"))).toEqual(
			expect.arrayContaining(["hover:bg-bg-hover", "active:bg-bg-press"]),
		);
		expect(tabClose("a")?.className).not.toContain("bg-bg-elevated-hover");
		expect(tabButton("a")?.className).not.toContain("cursor-grab");
	});

	it("never names a floor above the room in a tiny container", () => {
		vi.stubGlobal(
			"ResizeObserver",
			class {
				observe() {}
				unobserve() {}
				disconnect() {}
			},
		);
		vi.spyOn(HTMLElement.prototype, "clientWidth", "get").mockReturnValue(200);
		vi.spyOn(HTMLElement.prototype, "clientHeight", "get").mockReturnValue(150);
		mount({ initial: { order: ["a"] } });
		for (const slot of ["float-resize-x", "float-resize"]) {
			const el = q(`[data-slot=${slot}]`);
			expect(el?.getAttribute("aria-valuemin")).toBe("168");
			expect(el?.getAttribute("aria-valuemax")).toBe("168");
		}
		const y = q("[data-slot=float-resize-y]");
		expect(y?.getAttribute("aria-valuemin")).toBe("118");
		expect(y?.getAttribute("aria-valuemax")).toBe("118");
		vi.unstubAllGlobals();
	});

	it("always has a more menu of corners, after the app's buttons, before minimize and close", () => {
		vi.stubGlobal(
			"ResizeObserver",
			class {
				observe() {}
				unobserve() {}
				disconnect() {}
			},
		);
		const seen: Seen = [];
		mount({ initial: { order: ["a"] }, seen });
		const slots = [
			...(header()?.querySelectorAll<HTMLElement>(`${FRONT_PART} [data-slot=float-actions] > *`) ??
				[]),
		].map((el) => el.dataset.slot);
		expect(slots).toEqual(["test-toggle", "float-menu", "float-minimize", "float-close"]);
		const trigger = action("float-menu");
		expect(trigger?.getAttribute("aria-label")).toBe("More");
		openMenu(trigger);
		// The corners alone: no separator, no items of the app's.
		expect(document.querySelector("[role=menu] [role=separator]")).toBeNull();
		expect(document.querySelectorAll("[role=menuitem]")).toHaveLength(0);
		const items = [...document.querySelectorAll<HTMLElement>("[role=menuitemradio]")];
		expect(items.map((i) => i.textContent)).toEqual([
			"Top left",
			"Top right",
			"Bottom left",
			"Bottom right",
		]);
		expect(items[3].getAttribute("aria-checked")).toBe("true");
		click(items[0]);
		expect(seen.map((x) => x.change)).toEqual([{ kind: "move", corner: "top-left" }]);
		expect(q("[data-slot=float-frame]")?.style.top).toBe("16px");
		vi.unstubAllGlobals();
	});

	it("puts the app's menu items first, then a separator and the corners", () => {
		mount({ initial: { order: ["a"] }, appItems: true });
		expect(header()?.querySelectorAll(`${FRONT_PART} [data-slot=float-menu]`)).toHaveLength(1);
		openMenu(action("float-menu"));
		const menu = q("[role=menu]");
		const kids = [
			...(menu?.querySelectorAll("[data-app-item], [role=separator], [data-slot=float-corners]") ??
				[]),
		];
		expect(
			kids.map((k) => k.getAttribute("role") ?? k.getAttribute("data-slot") ?? "item"),
		).toEqual(["menuitem", "separator", "group"]);
		expect(kids[0].textContent).toBe("Open to the side");
		expect(menu?.querySelectorAll("[role=menuitemradio]")).toHaveLength(4);
	});

	it("takes its first measured size bare, and runs the height after", async () => {
		vi.stubGlobal(
			"ResizeObserver",
			class {
				observe() {}
				unobserve() {}
				disconnect() {}
			},
		);
		vi.spyOn(HTMLElement.prototype, "clientWidth", "get").mockReturnValue(1000);
		vi.spyOn(HTMLElement.prototype, "clientHeight", "get").mockReturnValue(500);
		mount({ initial: { order: ["a"] } });
		const frame = q("[data-slot=float-frame]");
		expect(frame?.classList.contains("transition-none")).toBe(true);
		for (let i = 0; i < 2; i++) {
			await act(() => new Promise<void>((r) => requestAnimationFrame(() => r())));
		}
		expect(frame?.classList.contains("transition-none")).toBe(false);
		vi.unstubAllGlobals();
	});

	it("rests in its corner a margin off the edges", () => {
		mount({ initial: { order: ["a"], corner: "top-left" } });
		const frame = q("[data-slot=float-frame]");
		expect(frame?.style.top).toBe("16px");
		expect(frame?.style.left).toBe("16px");
		expect(frame?.style.bottom).toBe("");
	});
});

describe("FloatStack drag", () => {
	// The container is 1000 x 800 at the origin; the frame 420 x 560 in the
	// bottom right corner, moved by whatever transform the drag set.
	function layout() {
		const real = HTMLElement.prototype.getBoundingClientRect;
		vi.spyOn(HTMLElement.prototype, "getBoundingClientRect").mockImplementation(function (
			this: HTMLElement,
		) {
			if (this.dataset.slot === "float-stack") return new DOMRect(0, 0, 1000, 800);
			if (this.dataset.slot === "float-frame") {
				const m = /translate\((-?[\d.]+)px, (-?[\d.]+)px\)/.exec(this.style.transform);
				const dx = m ? Number(m[1]) : 0;
				const dy = m ? Number(m[2]) : 0;
				const right = this.style.right !== "";
				const bottom = this.style.bottom !== "";
				return new DOMRect((right ? 564 : 16) + dx, (bottom ? 224 : 16) + dy, 420, 560);
			}
			return real.call(this);
		});
	}

	const frame = () => act(() => new Promise<void>((r) => requestAnimationFrame(() => r())));
	const pointer = (el: Element | null, type: string, x: number, y: number) =>
		act(() => {
			el?.dispatchEvent(
				new PointerEvent(type, { bubbles: true, clientX: x, clientY: y, button: 0, pointerId: 1 }),
			);
		});

	it("follows the pointer, held in the container, and snaps to the nearest corner", async () => {
		layout();
		const seen: Seen = [];
		mount({ initial: { order: ["a"] }, seen });
		const head = header();
		const frameEl = q("[data-slot=float-frame]");
		pointer(head, "pointerdown", 700, 240);
		pointer(head, "pointermove", 100, 40);
		await frame();
		// Held inside: no further left than the container's edge.
		expect(frameEl?.style.transform).toBe("translate(-564px, -200px)");
		expect(frameEl?.hasAttribute("data-dragging")).toBe(true);
		pointer(head, "pointerup", 100, 40);
		expect(seen.map((s) => s.change)).toEqual([{ kind: "move", corner: "top-left" }]);
		expect(frameEl?.style.left).toBe("16px");
		expect(frameEl?.style.top).toBe("16px");
		expect(frameEl?.hasAttribute("data-dragging")).toBe(false);
	});

	const ended = (el: Element | null, propertyName: string) =>
		act(() => {
			const e = new Event("transitionend", { bubbles: true });
			Object.defineProperty(e, "propertyName", { value: propertyName });
			el?.dispatchEvent(e);
		});

	it("settles into its corner until the move's own transition ends, not a shadow's", async () => {
		layout();
		mount({ initial: { order: ["a"] } });
		const head = header();
		const frameEl = q("[data-slot=float-frame]");
		pointer(head, "pointerdown", 700, 240);
		pointer(head, "pointermove", 100, 40);
		await frame();
		pointer(head, "pointerup", 100, 40);
		expect(frameEl?.hasAttribute("data-settling")).toBe(true);
		ended(q("[data-slot=float-box]"), "box-shadow");
		expect(frameEl?.hasAttribute("data-settling")).toBe(true);
		ended(frameEl, "height");
		expect(frameEl?.hasAttribute("data-settling")).toBe(true);
		ended(frameEl, "transform");
		expect(frameEl?.hasAttribute("data-settling")).toBe(false);
	});

	it("carries a frame caught mid settle on from where it is, and the old wait never cuts the next", async () => {
		layout();
		vi.useFakeTimers({ toFake: ["setTimeout", "clearTimeout"] });
		try {
			const seen: Seen = [];
			mount({ initial: { order: ["a"] }, seen });
			const head = header();
			const frameEl = q("[data-slot=float-frame]");
			pointer(head, "pointerdown", 700, 240);
			pointer(head, "pointermove", 100, 40);
			await frame();
			pointer(head, "pointerup", 100, 40);
			expect(frameEl?.hasAttribute("data-settling")).toBe(true);
			// On its way to the top left, still 200 right and 100 down of it.
			if (frameEl) frameEl.style.transform = "translate(200px, 100px)";
			act(() => vi.advanceTimersByTime(30));
			pointer(head, "pointerdown", 300, 200);
			expect(frameEl?.hasAttribute("data-settling")).toBe(false);
			expect(frameEl?.style.transform).toBe("translate(200px, 100px)");
			pointer(head, "pointermove", 320, 200);
			await frame();
			expect(frameEl?.style.transform).toBe("translate(220px, 100px)");
			// Let go there: it settles back home, on a wait of its own.
			pointer(head, "pointerup", 320, 200);
			expect(seen).toHaveLength(1);
			expect(frameEl?.hasAttribute("data-settling")).toBe(true);
			act(() => vi.advanceTimersByTime(40));
			expect(frameEl?.hasAttribute("data-settling")).toBe(true);
			act(() => vi.advanceTimersByTime(40));
			expect(frameEl?.hasAttribute("data-settling")).toBe(false);
		} finally {
			vi.useRealTimers();
		}
	});

	it("is a click, not a drag, under the slop, and never starts on a button", () => {
		layout();
		const seen: Seen = [];
		mount({ initial: { order: ["a"] }, seen });
		const head = header();
		pointer(head, "pointerdown", 700, 240);
		pointer(head, "pointermove", 701, 241);
		pointer(head, "pointerup", 701, 241);
		const close = action("float-close");
		pointer(close, "pointerdown", 700, 240);
		pointer(head, "pointermove", 100, 40);
		pointer(head, "pointerup", 100, 40);
		expect(seen).toEqual([]);
		expect(q("[data-slot=float-frame]")?.style.transform).toBe("");
	});

	it("never drags from a tab: pressed and moved it does nothing, clicked it switches", async () => {
		layout();
		const seen: Seen = [];
		mount({ initial: { order: ["a", "b"] }, seen });
		for (const el of [tabButton("a"), q(`${LIVE_TAB}[data-float-tab="a"]`), tabClose("a")]) {
			pointer(el, "pointerdown", 700, 240);
			pointer(document.body, "pointermove", 100, 40);
			await frame();
			expect(q("[data-slot=float-frame]")?.hasAttribute("data-dragging")).toBe(false);
			pointer(document.body, "pointerup", 100, 40);
		}
		expect(seen).toEqual([]);
		expect(q("[data-slot=float-frame]")?.style.transform).toBe("");
		expect(document.body.style.cursor).toBe("");
		click(tabButton("a"));
		expect(seen.map((s) => s.change)).toEqual([{ kind: "focus", id: "a" }]);
	});

	it("drags from the grip, which a click without travel turns into the corner picker", async () => {
		layout();
		const seen: Seen = [];
		mount({ initial: { order: ["a", "b"] }, seen });
		const grip = action("float-grip");
		expect(grip?.tagName).toBe("BUTTON");
		expect(grip?.getAttribute("aria-label")).toBe("Move");
		expect(grip?.getAttribute("aria-haspopup")).toBe("menu");
		expect(grip?.className).toContain("cursor-grab");
		// A header button like the rest: the same size, no squeezed width.
		expect(grip?.className.split(/\s+/)).toContain("size-6");
		expect(grip?.className.split(/\s+/)).toEqual(
			expect.arrayContaining(
				action("float-close")
					?.className.split(/\s+/)
					.filter((c) => c.startsWith("size-")) ?? [],
			),
		);
		expect(grip?.className).not.toMatch(/\bw-4\b/);
		// Tabs and buttons say nothing of grabbing.
		expect(tabButton("a")?.className).not.toContain("cursor-grab");
		expect(action("float-close")?.className).not.toContain("cursor-grab");
		pointer(grip, "pointerdown", 580, 240);
		pointer(document.body, "pointermove", 100, 40);
		await frame();
		expect(q("[data-slot=float-frame]")?.hasAttribute("data-dragging")).toBe(true);
		expect(q("[data-slot=float-corners]")).toBeNull();
		pointer(document.body, "pointerup", 100, 40);
		expect(seen.map((s) => s.change)).toEqual([{ kind: "move", corner: "top-left" }]);
		expect(q("[data-slot=float-corners]")).toBeNull();
		pointer(action("float-grip"), "pointerdown", 30, 30);
		pointer(document.body, "pointerup", 31, 31);
		expect(q("[data-slot=float-corners]")).not.toBeNull();
		expect(seen).toHaveLength(1);
	});

	it("shows where it will land, tracking the corner, and lifts the stack while carried", async () => {
		layout();
		const seen: Seen = [];
		mount({ initial: { order: ["a"] }, seen });
		const stack = q("[data-slot=float-stack]");
		const preview = q("[data-slot=float-snap-preview]");
		expect(preview?.getAttribute("aria-hidden")).toBe("true");
		expect(preview?.hasAttribute("data-on")).toBe(false);
		expect(stack?.hasAttribute("data-dragging")).toBe(false);
		pointer(header(), "pointerdown", 700, 240);
		// A little way: the center stays in the bottom right quarter.
		pointer(document.body, "pointermove", 680, 230);
		await frame();
		expect(stack?.hasAttribute("data-dragging")).toBe(true);
		expect(preview?.hasAttribute("data-on")).toBe(true);
		expect(preview?.dataset.corner).toBe("bottom-right");
		expect(preview?.style.transform).toBe("translate(564px, 224px)");
		expect(preview?.style.width).toBe("420px");
		expect(preview?.style.height).toBe("560px");
		// Past the middle line on x: the outline goes to the bottom left.
		pointer(document.body, "pointermove", 400, 240);
		await frame();
		expect(preview?.dataset.corner).toBe("bottom-left");
		expect(preview?.style.transform).toBe("translate(16px, 224px)");
		// And on y too: the top left.
		pointer(document.body, "pointermove", 400, 0);
		await frame();
		expect(preview?.dataset.corner).toBe("top-left");
		expect(preview?.style.transform).toBe("translate(16px, 16px)");
		pointer(document.body, "pointerup", 400, 0);
		expect(seen.map((s) => s.change)).toEqual([{ kind: "move", corner: "top-left" }]);
		expect(preview?.hasAttribute("data-on")).toBe(false);
		expect(stack?.hasAttribute("data-dragging")).toBe(false);
		expect(q("[data-slot=float-frame]")?.hasAttribute("data-dragging")).toBe(false);
		// A cancel puts it all away too, and moves nothing.
		pointer(header(), "pointerdown", 100, 40);
		pointer(document.body, "pointermove", 700, 600);
		await frame();
		expect(preview?.dataset.corner).toBe("bottom-right");
		expect(preview?.hasAttribute("data-on")).toBe(true);
		pointer(document.body, "pointercancel", 700, 600);
		expect(preview?.hasAttribute("data-on")).toBe(false);
		expect(stack?.hasAttribute("data-dragging")).toBe(false);
		expect(seen).toHaveLength(1);
	});
});

describe("FloatStack edge resize", () => {
	const frame = () => act(() => new Promise<void>((r) => requestAnimationFrame(() => r())));
	const pointer = (el: Element | null, type: string, x: number, y: number) =>
		act(() => {
			el?.dispatchEvent(
				new PointerEvent(type, { bubbles: true, clientX: x, clientY: y, button: 0, pointerId: 1 }),
			);
		});
	const edge = (axis: "x" | "y") => q(`[data-slot=float-resize-${axis}]`);
	const frameEl = () => q("[data-slot=float-frame]");

	it("names each edge as a separator on its axis", () => {
		mount({ initial: { order: ["a"], size: { width: 400, height: 500 } } });
		const x = edge("x");
		expect(x?.getAttribute("role")).toBe("separator");
		expect(x?.getAttribute("aria-label")).toBe("Resize width");
		expect(x?.getAttribute("aria-orientation")).toBe("vertical");
		expect(x?.getAttribute("aria-valuenow")).toBe("400");
		expect(x?.getAttribute("aria-valuemin")).toBe("280");
		expect(x?.getAttribute("aria-keyshortcuts")).toBe("ArrowLeft ArrowRight");
		expect(x?.getAttribute("tabindex")).toBe("0");
		const y = edge("y");
		expect(y?.getAttribute("aria-label")).toBe("Resize height");
		expect(y?.getAttribute("aria-orientation")).toBe("horizontal");
		expect(y?.getAttribute("aria-valuenow")).toBe("500");
		expect(y?.getAttribute("aria-valuemin")).toBe("200");
		expect(y?.getAttribute("aria-keyshortcuts")).toBe("ArrowUp ArrowDown");
	});

	it("resizes one axis live from each edge and stores it on release", async () => {
		const seen: Seen = [];
		mount({ initial: { order: ["a"], size: { width: 400, height: 500 } }, seen });
		pointer(edge("x"), "pointerdown", 100, 100);
		pointer(document.body, "pointermove", 60, 80);
		await frame();
		expect(frameEl()?.style.width).toBe("440px");
		expect(frameEl()?.style.height).toBe("500px");
		expect(edge("x")?.hasAttribute("data-dragging")).toBe(true);
		expect(edge("y")?.hasAttribute("data-dragging")).toBe(false);
		expect(document.body.style.cursor).toBe("ew-resize");
		pointer(document.body, "pointerup", 60, 80);
		expect(seen.at(-1)?.change).toEqual({ kind: "resize", size: { width: 440, height: 500 } });
		expect(document.body.style.cursor).toBe("");
		pointer(edge("y"), "pointerdown", 100, 100);
		pointer(document.body, "pointermove", 60, 80);
		await frame();
		expect(frameEl()?.style.width).toBe("440px");
		expect(frameEl()?.style.height).toBe("520px");
		expect(document.body.style.cursor).toBe("ns-resize");
		pointer(document.body, "pointerup", 60, 80);
		expect(seen.at(-1)?.change).toEqual({ kind: "resize", size: { width: 440, height: 520 } });
	});

	it("steps each edge along its own axis with the arrows, and resets on a double click", () => {
		const seen: Seen = [];
		mount({ initial: { order: ["a"], size: { width: 400, height: 500 } }, seen });
		key(edge("x"), "ArrowUp");
		expect(seen).toEqual([]);
		key(edge("x"), "ArrowLeft");
		expect(seen.at(-1)?.change).toEqual({ kind: "resize", size: { width: 416, height: 500 } });
		key(edge("y"), "ArrowRight");
		expect(seen).toHaveLength(1);
		key(edge("y"), "ArrowUp");
		expect(seen.at(-1)?.change).toEqual({ kind: "resize", size: { width: 416, height: 516 } });
		act(() => {
			edge("y")?.dispatchEvent(new MouseEvent("dblclick", { bubbles: true }));
		});
		expect(seen.at(-1)?.change).toEqual({ kind: "resize", size: null });
	});

	it("sits on the inner sides of its corner and is gone while shaded", () => {
		mount({ initial: { order: ["a"], corner: "top-left" } });
		expect(edge("x")?.className).toContain("-right-1");
		expect(edge("y")?.className).toContain("-bottom-1");
		click(action("float-minimize"));
		expect(edge("x")).toBeNull();
		expect(edge("y")).toBeNull();
		expect(q("[data-slot=float-resize]")).toBeNull();
	});

	it("drops an edge resize whose float closes mid-gesture, and the next one works", async () => {
		const seen: Seen = [];
		mount({
			initial: { order: ["a", "b"], size: { width: 400, height: 500 } },
			seen,
			onlyOpen: true,
		});
		pointer(edge("x"), "pointerdown", 100, 100);
		pointer(document.body, "pointermove", 60, 100);
		await frame();
		expect(frameEl()?.style.width).toBe("440px");
		click(action("float-close"));
		expect(frameEl()?.style.width).toBe("400px");
		expect(document.body.style.cursor).toBe("");
		pointer(document.body, "pointerup", 60, 100);
		expect(seen.map((x) => x.change)).toEqual([{ kind: "close", id: "b" }]);
		pointer(edge("y"), "pointerdown", 100, 100);
		pointer(document.body, "pointermove", 100, 90);
		pointer(document.body, "pointerup", 100, 90);
		expect(seen.at(-1)?.change).toEqual({ kind: "resize", size: { width: 400, height: 510 } });
	});
});

describe("FloatStack gestures that lose their float", () => {
	const frame = () => act(() => new Promise<void>((r) => requestAnimationFrame(() => r())));
	const pointer = (el: Element | null, type: string, x: number, y: number) =>
		act(() => {
			el?.dispatchEvent(
				new PointerEvent(type, { bubbles: true, clientX: x, clientY: y, button: 0, pointerId: 1 }),
			);
		});
	const grip = () => q("[data-slot=float-resize]");
	const frameEl = () => q("[data-slot=float-frame]");

	it("resizes live from the grip and stores the size on release", async () => {
		const seen: Seen = [];
		mount({ initial: { order: ["a"], size: { width: 400, height: 500 } }, seen });
		pointer(grip(), "pointerdown", 100, 100);
		pointer(window.document.body, "pointermove", 60, 80);
		await frame();
		expect(frameEl()?.style.width).toBe("440px");
		expect(frameEl()?.style.height).toBe("520px");
		expect(document.body.style.cursor).toBe("nwse-resize");
		expect(seen).toEqual([]);
		pointer(window.document.body, "pointerup", 60, 80);
		expect(seen.map((x) => x.change)).toEqual([
			{ kind: "resize", size: { width: 440, height: 520 } },
		]);
		expect(document.body.style.cursor).toBe("");
	});

	it("drops a resize whose grip goes away mid-gesture, and the next one works", async () => {
		const seen: Seen = [];
		mount({ initial: { order: ["a"], size: { width: 400, height: 500 } }, seen });
		pointer(grip(), "pointerdown", 100, 100);
		pointer(document.body, "pointermove", 60, 80);
		await frame();
		click(action("float-minimize"));
		expect(grip()).toBeNull();
		expect(frameEl()?.style.width).toBe("400px");
		expect(document.body.style.cursor).toBe("");
		expect(document.body.style.userSelect).toBe("");
		// A late release changes nothing.
		pointer(document.body, "pointerup", 60, 80);
		expect(seen.map((x) => x.change)).toEqual([{ kind: "minimize" }]);
		click(tabButton("a"));
		pointer(grip(), "pointerdown", 100, 100);
		pointer(document.body, "pointermove", 90, 100);
		pointer(document.body, "pointerup", 90, 100);
		expect(seen.at(-1)?.change).toEqual({ kind: "resize", size: { width: 410, height: 500 } });
	});

	it("drops a drag whose float closes mid-gesture, and the next one works", async () => {
		const seen: Seen = [];
		mount({ initial: { order: ["a", "b"] }, seen, onlyOpen: true });
		pointer(header(), "pointerdown", 700, 240);
		pointer(document.body, "pointermove", 600, 200);
		await frame();
		expect(frameEl()?.hasAttribute("data-dragging")).toBe(true);
		click(action("float-close"));
		expect(frameEl()?.hasAttribute("data-dragging")).toBe(false);
		expect(frameEl()?.style.transform).toBe("");
		expect(document.body.style.cursor).toBe("");
		pointer(document.body, "pointerup", 600, 200);
		expect(seen.map((x) => x.change)).toEqual([{ kind: "close", id: "b" }]);
		pointer(header(), "pointerdown", 700, 240);
		pointer(document.body, "pointermove", 600, 200);
		await frame();
		expect(frameEl()?.hasAttribute("data-dragging")).toBe(true);
		pointer(document.body, "pointercancel", 600, 200);
		expect(frameEl()?.hasAttribute("data-dragging")).toBe(false);
	});
});

describe("FloatStack on touch", () => {
	it("is a sheet with the tab bar as its header, no grips, no drag", () => {
		mount({ initial: { order: ["a", "b"] }, touch: true });
		const sheet = q("[data-slot=float-sheet]");
		expect(sheet?.dataset.state).toBe("open");
		expect(sheet?.querySelector("[data-slot=float-header] [data-slot=float-tabs]")).not.toBeNull();
		expect(q("[data-slot=float-resize]")).toBeNull();
		expect(q("[data-slot=float-resize-x]")).toBeNull();
		expect(q("[data-slot=float-grip]")).toBeNull();
		expect(q("[data-slot=float-snap-preview]")).toBeNull();
		expect(q("[data-slot=float-frame]")).toBeNull();
		expect(tabs()).toEqual(["a", "b"]);
		expect(q("[data-slot=float-tab-close]")).toBeNull();
		expect(header()?.className).not.toContain("cursor-grab");
	});

	it("shades to its header and back from a tab, every float mounted", () => {
		mount({ initial: { order: ["a", "b"] }, touch: true });
		click(inFloat("b", "[data-count]"));
		click(action("float-minimize"));
		const sheet = q("[data-slot=float-sheet]");
		expect(sheet?.dataset.state).toBe("minimized");
		expect(sheet?.hasAttribute("inert")).toBe(false);
		expect(q("[data-slot=float-body]")?.hasAttribute("inert")).toBe(true);
		expect(tabs()).toEqual(["a", "b"]);
		click(tabButton("a"));
		expect(sheet?.dataset.state).toBe("open");
		expect(float("a")?.dataset.state).toBe("front");
		expect(inFloat("b", "[data-count]")?.textContent).toBe("b 1");
		expect(mounts).toEqual({ a: 1, b: 1, c: 1 });
	});
});

describe("FloatStack on touch, the header", () => {
	it("draws tabs behind as named icons and the front one with its title", () => {
		mount({ initial: { order: ["a", "b", "c"] }, touch: true });
		expect(header()?.className).toContain("h-13");
		for (const id of ["a", "b"]) {
			const label = tabButton(id)?.querySelector(".sr-only");
			expect(label?.textContent).toBe(`Float ${id}`);
			expect(tabButton(id)?.getAttribute("aria-selected")).toBe("false");
		}
		const front = tabButton("c");
		expect(front?.getAttribute("aria-selected")).toBe("true");
		expect(front?.querySelector(".sr-only")).toBeNull();
		expect(front?.querySelector(".truncate")?.textContent).toBe("Float c");
		expect(front?.className).toContain("text-lg");
		click(tabButton("a"));
		expect(tabButton("a")?.querySelector(".truncate")?.textContent).toBe("Float a");
		expect(tabButton("c")?.querySelector(".sr-only")?.textContent).toBe("Float c");
		expect(float("a")?.dataset.state).toBe("front");
	});

	it("has no grip, no edges, no corner picker and no tab closes", () => {
		mount({ initial: { order: ["a", "b"] }, touch: true });
		for (const slot of [
			"float-grip",
			"float-resize",
			"float-resize-x",
			"float-resize-y",
			"float-menu",
			"float-corners",
			"float-tab-close",
			"float-snap-preview",
		]) {
			expect(q(`[data-slot=${slot}]`)).toBeNull();
		}
		expect(action("float-minimize")).not.toBeNull();
		expect(action("float-close")).not.toBeNull();
	});

	it("shows the more menu only with the app's items, and no corners in it", () => {
		mount({ initial: { order: ["a", "b"] }, touch: true, appItems: true });
		const trigger = action("float-menu");
		expect(trigger).not.toBeNull();
		expect(trigger?.className).toContain("size-11");
		// On touch the menu is a bottom sheet, opened by a tap; vaul asks
		// matchMedia as it opens, which jsdom lacks.
		vi.stubGlobal("matchMedia", () => ({
			matches: false,
			addEventListener() {},
			removeEventListener() {},
		}));
		click(trigger);
		expect(q("[data-app-item]")?.textContent).toBe("Open to the side");
		expect(q("[data-slot=menu-sheet-separator]")).toBeNull();
		expect(q("[data-slot=float-corners]")).toBeNull();
		vi.unstubAllGlobals();
	});

	it("wears the sidebar rail's states on the tabs behind", () => {
		mount({ initial: { order: ["a", "b"] }, touch: true });
		const behind = q(`${LIVE_TAB}[data-float-tab="a"]`)?.className.split(/\s+/);
		expect(behind).toEqual(
			expect.arrayContaining([
				"hover:bg-bg-hover",
				"has-[[data-slot=float-tab-button]:active]:bg-bg-press",
			]),
		);
		expect(tabButton("a")?.className.split(/\s+/)).toEqual(
			expect.arrayContaining(["text-text-muted", "group-hover/tab:text-text-primary"]),
		);
		expect(tabButton("b")?.className.split(/\s+/)).toContain("text-text-primary");
	});
});

describe("FloatStack on touch, the mini player", () => {
	const sheet = () => q("[data-slot=float-sheet]");
	const handle = () => q("[data-slot=float-sheet-handle]");

	it("minimizes from its button and restores from it, the body kept", () => {
		const seen: Seen = [];
		mount({ initial: { order: ["a", "b"] }, touch: true, seen });
		click(inFloat("b", "[data-count]"));
		expect(action("float-minimize")?.getAttribute("aria-label")).toBe("Minimize");
		click(action("float-minimize"));
		expect(sheet()?.dataset.state).toBe("minimized");
		expect(q("[data-slot=float-body]")?.hasAttribute("inert")).toBe(true);
		expect(float("b")?.dataset.state).toBe("front");
		expect(action("float-minimize")?.getAttribute("aria-label")).toBe("Restore");
		click(action("float-minimize"));
		expect(sheet()?.dataset.state).toBe("open");
		expect(seen.map((x) => x.change)).toEqual([{ kind: "minimize" }, { kind: "restore", id: "b" }]);
		expect(inFloat("b", "[data-count]")?.textContent).toBe("b 1");
		expect(mounts).toEqual({ a: 1, b: 1, c: 1 });
	});

	it("restores from a tap on the handle, and a tap while open does nothing", () => {
		const seen: Seen = [];
		mount({ initial: { order: ["a", "b"] }, touch: true, seen });
		click(handle());
		expect(seen).toEqual([]);
		click(action("float-minimize"));
		click(handle());
		expect(sheet()?.dataset.state).toBe("open");
		expect(seen.map((x) => x.change)).toEqual([{ kind: "minimize" }, { kind: "restore", id: "b" }]);
	});

	it("restores from a tab tap with that tab in front", () => {
		mount({ initial: { order: ["a", "b"], minimized: true }, touch: true });
		expect(sheet()?.dataset.state).toBe("minimized");
		click(tabButton("a"));
		expect(sheet()?.dataset.state).toBe("open");
		expect(float("a")?.dataset.state).toBe("front");
		expect(float("a")?.hasAttribute("inert")).toBe(false);
	});

	it("restores from a tap on the header's empty space, never from its buttons", () => {
		const seen: Seen = [];
		mount({ initial: { order: ["a", "b"] }, touch: true, seen });
		click(header());
		expect(seen).toEqual([]);
		click(action("float-minimize"));
		click(q("[data-slot=float-tabs]"));
		expect(sheet()?.dataset.state).toBe("open");
		click(action("float-minimize"));
		click(header());
		expect(sheet()?.dataset.state).toBe("open");
		click(action("float-minimize"));
		click(q("[data-slot=float-sheet-grip]"));
		expect(sheet()?.dataset.state).toBe("open");
		click(action("float-minimize"));
		// The minimize is a button: it restores as itself, once, not twice.
		click(action("float-minimize"));
		expect(seen.filter((x) => x.change.kind === "restore")).toHaveLength(4);
	});

	it("draws its own minimize when the front float's header has none", () => {
		const seen: Seen = [];
		mount({ initial: { order: ["a", "b"] }, touch: true, seen, noMinimize: true });
		const own = action("float-minimize");
		expect(own?.getAttribute("aria-label")).toBe("Minimize");
		expect(own?.hasAttribute("data-default")).toBe(true);
		click(own);
		expect(sheet()?.dataset.state).toBe("minimized");
		expect(action("float-minimize")?.getAttribute("aria-label")).toBe("Restore");
		click(action("float-minimize"));
		expect(seen.map((x) => x.change)).toEqual([{ kind: "minimize" }, { kind: "restore", id: "b" }]);
	});

	it("keeps the float's own minimize and adds none, and none off touch", () => {
		mount({ initial: { order: ["a", "b"] }, touch: true });
		expect(document.querySelectorAll(`${FRONT_PART} [data-slot=float-minimize]`)).toHaveLength(1);
		expect(header()?.querySelector("[data-default]")).toBeNull();
		expect(action("float-minimize")?.hasAttribute("data-default")).toBe(false);
		act(() => root.unmount());
		root = createRoot(host);
		mount({ initial: { order: ["a", "b"] }, noMinimize: true });
		expect(q("[data-slot=float-minimize]")).toBeNull();
	});

	it("restores from a pull up of one bar's height, not a share of the sheet", async () => {
		mount({ initial: { order: ["a"], minimized: true }, touch: true });
		const el = sheet();
		if (el) Object.defineProperty(el, "offsetHeight", { value: 700, configurable: true });
		const grip = q("[data-slot=float-sheet-grip]");
		const at = (type: string, y: number) =>
			act(() => {
				grip?.dispatchEvent(
					new PointerEvent(type, {
						bubbles: true,
						clientX: 100,
						clientY: y,
						button: 0,
						pointerId: 1,
					}),
				);
			});
		// Slow: the last move holds still, so no flick decides.
		const pull = async (by: number) => {
			const still = () => act(() => new Promise((r) => setTimeout(r, 30)));
			at("pointerdown", 800);
			await still();
			at("pointermove", 800 - by);
			await still();
			at("pointermove", 800 - by);
			at("pointerup", 800 - by);
		};
		expect(sheet()?.dataset.state).toBe("minimized");
		await pull(40);
		expect(sheet()?.dataset.state).toBe("minimized");
		await pull(80);
		expect(sheet()?.dataset.state).toBe("open");
	});

	it("takes the swipe on the handle and the header, never the body", () => {
		mount({ initial: { order: ["a"] }, touch: true });
		const grip = q("[data-slot=float-sheet-grip]");
		expect(grip?.contains(handle())).toBe(true);
		expect(grip?.contains(header())).toBe(true);
		expect(grip?.style.touchAction).toBe("pan-x");
		expect(sheet()?.style.touchAction).toBeFalsy();
		expect(grip?.contains(q("[data-slot=float-body]"))).toBe(false);
	});
});

describe("FloatStack on touch, the bottom edge and the keyboard", () => {
	const sheet = () => q("[data-slot=float-sheet]");
	const layer = () => q("[data-slot=float-stack]");

	// A phone's visual viewport, shrunk by a keyboard of `inset` px.
	const keyboard = (inset: number) => {
		const vv = Object.assign(new EventTarget(), { height: 844 - inset, offsetTop: 0, scale: 1 });
		vi.spyOn(window, "innerHeight", "get").mockReturnValue(844);
		Object.defineProperty(window, "visualViewport", { value: vv, configurable: true });
		return vv;
	};
	// The stack's box: its bottom `gap` px above the screen's.
	const box = (gap: number) => {
		const was = HTMLElement.prototype.getBoundingClientRect;
		vi.spyOn(HTMLElement.prototype, "getBoundingClientRect").mockImplementation(function (
			this: HTMLElement,
		) {
			if (this.dataset.slot !== "float-stack") return was.call(this);
			return DOMRect.fromRect({ x: 0, y: 0, width: 390, height: 844 - gap });
		});
	};
	afterEach(() => {
		Reflect.deleteProperty(window, "visualViewport");
	});

	it("stands on the frame's bottom edge, the mini player showing the bar alone", () => {
		mount({ initial: { order: ["a"] }, touch: true });
		const cls = sheet()?.className ?? "";
		expect(cls).toContain("var(--frame-bottom,env(safe-area-inset-bottom))");
		expect(cls).toContain("bottom-(--float-floor)");
		expect(cls).not.toContain("pb-[");
		expect(layer()?.contains(sheet() ?? null)).toBe(true);
		click(action("float-minimize"));
		expect(sheet()?.className).toContain("translate-y-[calc(100%-var(--float-bar))]");
		expect(sheet()?.style.getPropertyValue("--float-bar")).toBe("64px");
	});

	it("rides on the keyboard while open, by what it covers of the box, no taller than it", () => {
		keyboard(400);
		box(56);
		mount({ initial: { order: ["a"] }, touch: true });
		// 400 covered, the box ends 56 above the screen's bottom: lifted 344.
		expect(sheet()?.style.bottom).toBe("344px");
		// 90% of the 444 left visible, within the 788 box less the lift.
		expect(sheet()?.style.height).toBe("400px");
	});

	it("caps the height at what the box has above the keyboard", () => {
		keyboard(100);
		box(0);
		mount({ initial: { order: ["a"] }, touch: true });
		expect(sheet()?.style.bottom).toBe("100px");
		// 90% of 744 is 670, under the 744 the box has above the lift.
		expect(sheet()?.style.height).toBe("670px");
	});

	it("drops the lift once minimized, the keyboard still up", () => {
		keyboard(400);
		box(0);
		mount({ initial: { order: ["a"] }, touch: true });
		expect(sheet()?.style.bottom).toBe("400px");
		click(action("float-minimize"));
		expect(sheet()?.dataset.state).toBe("minimized");
		expect(sheet()?.style.bottom).toBe("");
		expect(sheet()?.style.height).toBe("");
	});

	it("eases in and out between open and the mini player, out from closed", () => {
		mount({ initial: { order: ["a"] }, touch: true });
		expect(sheet()?.className).toMatch(/(^| )ease-out( |$)/);
		click(action("float-minimize"));
		expect(sheet()?.className).toContain("ease-in-out");
		click(action("float-minimize"));
		expect(sheet()?.dataset.state).toBe("open");
		expect(sheet()?.className).toContain("ease-in-out");
	});
});

describe("FloatStack on touch, leaving", () => {
	it("keeps the last float drawn until the sheet's own slide ends", async () => {
		mount({ initial: { order: ["a"] }, touch: true, onlyOpen: true });
		const sheet = q("[data-slot=float-sheet]");
		if (sheet) sheet.style.transitionDuration = "280ms";
		click(action("float-close"));
		expect(sheet?.dataset.state).toBe("closed");
		await act(() => new Promise((r) => setTimeout(r, 100)));
		expect(float("a")?.dataset.state).toBe("front");
		expect(tabs()).toEqual(["a"]);
		act(() => {
			sheet?.dispatchEvent(new Event("transitionend"));
		});
		expect(float("a")).toBeNull();
	});
});

describe("useFloatStack", () => {
	it("starts from the initial state it is given", () => {
		let seen: FloatStackState | null = null;
		function Probe() {
			const [state] = useFloatStack({ initial: { corner: "top-right" } });
			seen = state;
			return null;
		}
		act(() => root.render(<Probe />));
		expect(seen).toEqual(floatStackState({ corner: "top-right" }));
	});
});
