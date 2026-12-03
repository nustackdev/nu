// The float stack in a DOM. On a desktop: one bar (an item per float, a
// layout menu, a close all) whose items open and shut windows laid out by
// the mode; every float stays mounted whatever opens, shuts or switches
// mode; focus follows; Esc does nothing; the windows resize and free ones
// move, live and stored on release; the side panel reports its inset. On
// touch: the sheet with its tabs and the mini player, as before. jsdom lays
// nothing out, so sizes are the stored ones or the defaults; the arithmetic
// is the model's (./float-stack-model.test.ts).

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
import {
	FLOAT_BAR,
	FLOAT_GAP,
	FLOAT_MARGIN,
	FLOAT_SIDE_GUTTER,
	FLOAT_SIDE_WIDTH,
	floatStackState,
	type FloatStackState,
} from "./float-stack-model";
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
	vi.unstubAllGlobals();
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
	/** Draw a child only while its float is in the stack, as most apps will. */
	onlyOpen?: boolean;
	touch?: boolean;
	/** Each float inside a component of the app's. */
	wrapped?: boolean;
	/** Headers with no FloatMinimize of their own. */
	noMinimize?: boolean;
	/** Headers whose more menu has items of the app's. */
	appItems?: boolean;
	/** Floats the app locks, with their reasons. */
	locked?: Record<string, boolean | string>;
	/** Items of the app's in the bar's layout menu. */
	barItems?: boolean;
	/** The bar's menu without the three modes. */
	noModes?: boolean;
	offset?: number | { x?: number; y?: number };
	/** Changes the app turns down: the state stays as it was. */
	reject?: (change: FloatChange) => boolean;
	/** An app menu outside the stack whose item opens "c". */
	menu?: boolean;
	onInset?: (inset: number) => void;
	expose?: (floats: ReturnType<typeof useFloatStack>[2]) => void;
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
	locked = {},
	barItems = false,
	noModes = false,
	offset,
	reject,
	menu = false,
	onInset,
	expose,
}: HarnessProps) {
	const [state, setState, floats] = useFloatStack({ initial, max });
	expose?.(floats);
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
					menu={barItems ? <DropdownMenuItem data-bar-item>Settings</DropdownMenuItem> : undefined}
					modes={!noModes}
					offset={offset}
					onSideInsetChange={onInset}
					onStateChange={(next, change) => {
						seen?.push({ state: next, change });
						if (!reject?.(change)) setState(next);
					}}
				>
					{drawn.map((id) =>
						wrapped ? (
							<section key={id} data-app-wrapper>
								<TestFloat id={id} />
							</section>
						) : (
							<TestFloat
								key={id}
								id={id}
								noMinimize={noMinimize}
								appItems={appItems}
								locked={locked[id]}
							/>
						),
					)}
				</FloatStack>
			</TooltipProvider>
		</TouchProvider>
	);
}

function TestFloat({
	id,
	noMinimize = false,
	appItems = false,
	locked,
}: {
	id: string;
	noMinimize?: boolean;
	appItems?: boolean;
	locked?: boolean | string;
}) {
	return (
		<Float id={id} title={`Float ${id}`} locked={locked}>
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

/** Mount afresh: the harness reads its initial state once. */
function remount(props: HarnessProps) {
	act(() => root.unmount());
	root = createRoot(host);
	mount(props);
}

function mount(props: HarnessProps) {
	for (const k of Object.keys(mounts)) delete mounts[k];
	for (const k of Object.keys(toggleMounts)) delete toggleMounts[k];
	act(() => root.render(<Harness {...props} />));
}

const q = <T extends Element = HTMLElement>(sel: string) => document.querySelector<T>(sel);
const float = (id: string) => q(`[data-slot=float][data-float-id="${id}"]`);
const inFloat = (id: string, sel: string) => float(id)?.querySelector<HTMLElement>(sel) ?? null;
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
const frame = () => act(() => new Promise<void>((r) => requestAnimationFrame(() => r())));
const pointer = (el: Element | null, type: string, x: number, y: number) =>
	act(() => {
		el?.dispatchEvent(
			new PointerEvent(type, { bubbles: true, clientX: x, clientY: y, button: 0, pointerId: 1 }),
		);
	});

// The desktop bar.
const bar = () => q("[data-slot=float-bar]");
const item = (id: string) => q(`[data-slot=float-item][data-float-item="${id}"]`);
const itemButton = (id: string) =>
	item(id)?.querySelector<HTMLButtonElement>("[data-slot=float-item-button]") ?? null;
const items = () =>
	[...document.querySelectorAll<HTMLElement>("[data-slot=float-item]")].map(
		(el) => el.dataset.floatItem,
	);
const layoutMenu = () => q("[data-slot=float-bar-menu]");
const closeAll = () => q("[data-slot=float-bar-close-all]");
const open = (id: string) => float(id)?.dataset.state === "open";
// A float's header action: in its open bar item (bottom) or its window's header.
const actionOf = (id: string, slot: string) =>
	item(id)?.querySelector<HTMLElement>(`[data-slot=${slot}]`) ??
	float(id)?.querySelector<HTMLElement>(`[data-slot=float-header] [data-slot=${slot}]`) ??
	null;

// The touch sheet.
const LIVE_TAB = "[data-slot=float-tab]:not([data-leaving])";
const tabs = () =>
	[...document.querySelectorAll<HTMLElement>(LIVE_TAB)].map((t) => t.dataset.floatTab);
const tabButton = (id: string) =>
	q<HTMLButtonElement>(`${LIVE_TAB}[data-float-tab="${id}"] [data-slot=float-tab-button]`);
const header = () => q("[data-slot=float-header]");
const FRONT_PART = "[data-slot=float-header-part][data-state=front]";
const action = (slot: string) =>
	header()?.querySelector<HTMLElement>(`${FRONT_PART} [data-slot=${slot}]`) ??
	header()?.querySelector<HTMLElement>(
		`[data-slot=${slot}]:not([data-slot=float-header-part] *)`,
	) ??
	null;

describe("FloatStack bar", () => {
	it("is one toolbar: an item per float in order, a divider, the layout menu, close all", () => {
		mount({ initial: { order: ["a", "b", "c"], open: ["c"] } });
		expect(document.querySelectorAll("[data-slot=float-bar]")).toHaveLength(1);
		expect(bar()?.getAttribute("role")).toBe("toolbar");
		expect(bar()?.getAttribute("aria-label")).toBe("Floating windows");
		expect(items()).toEqual(["a", "b", "c"]);
		const kids = [...(bar()?.children ?? [])].map(
			(el) => (el as HTMLElement).dataset.slot ?? el.getAttribute("role"),
		);
		expect(kids).toEqual(["float-bar-items", "separator", "float-bar-menu", "float-bar-close-all"]);
		expect(layoutMenu()?.getAttribute("aria-label")).toBe("Layout");
		expect(closeAll()?.getAttribute("aria-label")).toBe("Close all");
	});

	it("puts shut floats first and open ones last, next to the menu", () => {
		mount({ initial: { order: ["a", "b", "c"], open: ["a"] } });
		expect(items()).toEqual(["b", "c", "a"]);
	});

	it("takes an offset off the corner, per axis", () => {
		mount({ initial: { order: ["a"] }, offset: { x: 32, y: 16 } });
		expect(bar()?.style.right).toBe("32px");
		expect(bar()?.style.bottom).toBe("16px");
	});

	it("drops the menu chip with modes off and no items of the app's", () => {
		mount({ initial: { order: ["a", "b"] }, noModes: true });
		expect(layoutMenu()).toBeNull();
		expect(closeAll()).not.toBeNull();
	});

	it("keeps the menu chip with modes off when the app has items, as More", () => {
		mount({ initial: { order: ["a", "b"] }, noModes: true, barItems: true });
		expect(layoutMenu()?.getAttribute("aria-label")).toBe("More");
	});

	it("sits a margin off the container's bottom right corner, the same in every mode", () => {
		for (const mode of ["bottom", "side", "free"] as const) {
			remount({ initial: { mode, order: ["a"] } });
			expect(bar()?.style.right).toBe("20px");
			expect(bar()?.style.bottom).toBe("20px");
			expect(bar()?.dataset.mode).toBe(mode);
		}
	});

	it("runs sideways with titles in bottom, upright with icons and named items in side and free", () => {
		mount({ initial: { order: ["a", "b"] } });
		expect(bar()?.getAttribute("aria-orientation")).toBe("horizontal");
		expect(itemButton("a")?.querySelector(".truncate")?.textContent).toBe("Float a");
		remount({ initial: { mode: "free", order: ["a", "b"] } });
		expect(bar()?.getAttribute("aria-orientation")).toBe("vertical");
		expect(bar()?.className).toContain("flex-col");
		expect(itemButton("a")?.querySelector(".sr-only")?.textContent).toBe("Float a");
		expect(itemButton("a")?.getAttribute("aria-label")).toBe("Float a");
	});

	it("hides with the last float and shows again with the next", () => {
		let floats: ReturnType<typeof useFloatStack>[2] | null = null;
		mount({ initial: {}, expose: (f) => (floats = f) });
		expect(bar()?.dataset.state).toBe("closed");
		expect(bar()?.hasAttribute("inert")).toBe(true);
		act(() => {
			floats?.open("a");
		});
		expect(bar()?.dataset.state).toBe("open");
		expect(bar()?.hasAttribute("inert")).toBe(false);
	});

	it("says which window each item controls and whether it is open", () => {
		mount({ initial: { order: ["a", "b"], open: ["b"] } });
		expect(itemButton("a")?.getAttribute("aria-expanded")).toBe("false");
		expect(itemButton("b")?.getAttribute("aria-expanded")).toBe("true");
		expect(itemButton("b")?.getAttribute("aria-controls")).toBe(float("b")?.id);
		expect(item("b")?.dataset.state).toBe("open");
		expect(item("b")?.className.split(/\s+/)).toContain("bg-bg-press");
		expect(item("a")?.className.split(/\s+/)).toEqual(
			expect.arrayContaining([
				"hover:bg-bg-hover",
				"has-[[data-slot=float-item-button]:active]:bg-bg-press",
			]),
		);
		expect(itemButton("a")?.className).toContain("text-text-secondary");
		expect(itemButton("b")?.className).toContain("text-text-primary");
	});

	it("opens and shuts a window from its item, the float kept in the stack", () => {
		const seen: Seen = [];
		mount({ initial: { order: ["a", "b"] }, seen });
		click(itemButton("a"));
		expect(open("a")).toBe(true);
		click(itemButton("b"));
		expect(open("a")).toBe(true);
		expect(open("b")).toBe(true);
		click(itemButton("a"));
		expect(open("a")).toBe(false);
		expect(items()).toEqual(["a", "b"]);
		expect(seen.map((s) => s.change)).toEqual([
			{ kind: "open", id: "a" },
			{ kind: "open", id: "b" },
			{ kind: "hide", id: "a" },
		]);
	});

	it("switches the panel in side, and shuts it from the open item", () => {
		const seen: Seen = [];
		mount({ initial: { mode: "side", order: ["a", "b"], side: "a" }, seen });
		expect(open("a")).toBe(true);
		click(itemButton("b"));
		expect(open("a")).toBe(false);
		expect(open("b")).toBe(true);
		click(itemButton("b"));
		expect(open("b")).toBe(false);
		expect(seen.map((s) => s.change)).toEqual([
			{ kind: "open", id: "b" },
			{ kind: "hide", id: "b" },
		]);
	});

	it("closes every float from close all, reported with their ids", () => {
		const seen: Seen = [];
		mount({ initial: { order: ["a", "b", "c"], open: ["a"] }, seen });
		click(closeAll());
		expect(seen.map((s) => s.change)).toEqual([{ kind: "closeAll", ids: ["a", "b", "c"] }]);
		expect(items()).toEqual([]);
		expect(bar()?.dataset.state).toBe("closed");
		expect(mounts).toEqual({ a: 1, b: 1, c: 1 });
	});

	it("lists the three modes in the layout menu, the current one checked, then the app's items", () => {
		const seen: Seen = [];
		mount({ initial: { order: ["a", "b"], open: ["a", "b"] }, seen, barItems: true });
		openMenu(layoutMenu());
		const modes = [...document.querySelectorAll<HTMLElement>("[role=menuitemradio]")];
		expect(modes.map((m) => m.textContent)).toEqual(["To bottom", "To side", "Free"]);
		expect(modes[0].getAttribute("aria-checked")).toBe("true");
		const menu = q("[role=menu]");
		const kids = [
			...(menu?.querySelectorAll("[role=menuitemradio], [role=separator], [data-bar-item]") ?? []),
		];
		expect(kids.map((k) => k.getAttribute("role"))).toEqual([
			"menuitemradio",
			"menuitemradio",
			"menuitemradio",
			"separator",
			"menuitem",
		]);
		click(modes[1]);
		expect(seen.map((s) => s.change)).toEqual([{ kind: "mode", mode: "side" }]);
		expect(seen[0].state.side).toBe("b");
		expect(bar()?.dataset.mode).toBe("side");
		expect(open("b")).toBe(true);
		expect(open("a")).toBe(false);
	});

	it("has no separator in the layout menu without the app's items", () => {
		mount({ initial: { order: ["a"] } });
		openMenu(layoutMenu());
		expect(q("[role=menu] [role=separator]")).toBeNull();
		expect(document.querySelectorAll("[role=menuitemradio]")).toHaveLength(3);
	});

	it("dims a locked item, opens nothing from it and names the app's reason", () => {
		const seen: Seen = [];
		mount({
			initial: { order: ["a", "b"], open: ["a"] },
			seen,
			locked: { a: "Open in main", b: true },
		});
		expect(item("a")?.hasAttribute("data-locked")).toBe(true);
		expect(item("a")?.className).toContain("opacity-50");
		expect(itemButton("a")?.getAttribute("aria-disabled")).toBe("true");
		expect(itemButton("a")?.getAttribute("aria-label")).toBe("Float a, Open in main");
		// Open in the state, held shut by the lock.
		expect(open("a")).toBe(false);
		expect(itemButton("a")?.getAttribute("aria-expanded")).toBe("false");
		click(itemButton("a"));
		click(itemButton("b"));
		expect(seen).toEqual([]);
		expect(mounts).toEqual({ a: 1, b: 1, c: 1 });
	});

	it("is one tab stop: the arrows along it, Delete closes an item's float", () => {
		const seen: Seen = [];
		mount({ initial: { order: ["a", "b", "c"] }, seen });
		const stops = () =>
			[...(bar()?.querySelectorAll<HTMLElement>("[tabindex='0']") ?? [])].filter(
				(el) => el.closest("[data-slot=float-bar]") === bar(),
			);
		expect(stops()).toEqual([itemButton("a")]);
		act(() => itemButton("a")?.focus());
		key(document.activeElement, "ArrowRight");
		expect(document.activeElement).toBe(itemButton("b"));
		key(document.activeElement, "End");
		expect(document.activeElement).toBe(closeAll());
		key(document.activeElement, "Home");
		expect(document.activeElement).toBe(itemButton("a"));
		key(document.activeElement, "ArrowRight");
		key(document.activeElement, "Delete");
		expect(seen.map((s) => s.change)).toEqual([{ kind: "close", id: "b" }]);
		expect(items()).toEqual(["a", "c"]);
		expect(document.activeElement).toBe(itemButton("c"));
	});

	it("moves along an upright bar with the up and down arrows", () => {
		mount({ initial: { mode: "side", order: ["a", "b"] } });
		act(() => itemButton("a")?.focus());
		key(document.activeElement, "ArrowDown");
		expect(document.activeElement).toBe(itemButton("b"));
		key(document.activeElement, "ArrowRight");
		expect(document.activeElement).toBe(itemButton("b"));
	});
});

describe("FloatStack windows", () => {
	it("draws each float as a named non-modal dialog, only the open ones live", () => {
		mount({ initial: { order: ["a", "b"], open: ["b"] } });
		for (const id of ["a", "b", "c"]) {
			const el = float(id);
			expect(el?.getAttribute("role")).toBe("dialog");
			expect(el?.getAttribute("aria-modal")).toBe("false");
			expect(el?.getAttribute("aria-label")).toBe(`Float ${id}`);
		}
		expect(float("b")?.dataset.state).toBe("open");
		expect(float("b")?.hasAttribute("inert")).toBe(false);
		expect(float("a")?.dataset.state).toBe("closed");
		expect(float("a")?.hasAttribute("inert")).toBe(true);
		expect(float("c")?.dataset.state).toBe("closed");
	});

	it("keeps every float mounted across opens, shuts and mode switches, state and node", () => {
		let floats: ReturnType<typeof useFloatStack>[2] | null = null;
		mount({ initial: { order: ["a", "b"], open: ["a", "b"] }, expose: (f) => (floats = f) });
		const node = float("a");
		click(inFloat("a", "[data-count]"));
		click(itemButton("a"));
		click(itemButton("a"));
		for (const mode of ["side", "free", "bottom"] as const) {
			act(() => floats?.setMode(mode));
		}
		expect(float("a")).toBe(node);
		expect(inFloat("a", "[data-count]")?.textContent).toBe("a 1");
		expect(mounts).toEqual({ a: 1, b: 1, c: 1 });
	});

	it("keeps the floats where the app put them in the DOM, whatever opens", () => {
		mount({ initial: { mode: "free", order: ["a", "b", "c"], open: ["c", "a", "b"] } });
		const order = () =>
			[...document.querySelectorAll<HTMLElement>("[data-slot=float]")].map(
				(el) => el.dataset.floatId,
			);
		expect(order()).toEqual(["a", "b", "c"]);
		click(itemButton("a"));
		click(itemButton("a"));
		expect(order()).toEqual(["a", "b", "c"]);
	});

	it("finds floats inside the app's own wrappers", () => {
		mount({ initial: { order: ["a", "b", "c"], open: ["c"] }, wrapped: true });
		expect(items()).toEqual(["a", "b", "c"]);
		expect(open("c")).toBe(true);
		click(itemButton("a"));
		expect(open("a")).toBe(true);
	});

	it("draws nothing for FloatMinimize on a desktop", () => {
		mount({ initial: { order: ["a"], open: ["a"] } });
		expect(q("[data-slot=float-minimize]")).toBeNull();
	});

	it("binds no keys outside its own bar", () => {
		const seen: Seen = [];
		mount({ initial: { order: ["a", "b"], open: ["a"] }, seen });
		for (const k of ["Escape", "Delete", "Backspace", "ArrowLeft", "Enter", "m", "w"]) {
			key(document.body, k);
			key(q("[data-outside]"), k);
		}
		expect(seen).toEqual([]);
	});

	it("does nothing on Esc", () => {
		const seen: Seen = [];
		mount({ initial: { order: ["a"], open: ["a"] }, seen });
		const target = inFloat("a", "[data-count]");
		act(() => {
			target?.focus();
			target?.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape", bubbles: true }));
		});
		expect(seen).toEqual([]);
		expect(open("a")).toBe(true);
	});

	it("shows every float the app draws: the cap is the opener's alone", () => {
		mount({ initial: { order: ["a", "b", "c"] }, max: 1 });
		expect(items()).toEqual(["a", "b", "c"]);
	});

	it("evicts past the cap where floats open, reported to the caller", () => {
		let floats: ReturnType<typeof useFloatStack>[2] | null = null;
		let evicted: string[] = [];
		mount({
			initial: { order: ["a", "b"], open: ["b"] },
			ids: ["a", "b", "c"],
			max: 2,
			expose: (f) => (floats = f),
		});
		act(() => {
			evicted = floats?.open("c") ?? [];
		});
		expect(evicted).toEqual(["a"]);
		expect(items()).toEqual(["b", "c"]);
	});
});

describe("FloatStack in bottom", () => {
	it("stands each open window on its item, as wide, with no header of its own", () => {
		mount({
			initial: { order: ["a", "b"], open: ["a"], sizes: { a: { width: 400, height: 300 } } },
		});
		expect(float("a")?.querySelector("[data-slot=float-header]")).toBeNull();
		expect(float("a")?.style.width).toBe("400px");
		expect(float("a")?.style.height).toBe("300px");
		expect(item("a")?.style.width).toBe("400px");
		// A shut item keeps its own width.
		expect(item("b")?.style.width).toBe("");
		expect(float("a")?.className).toContain("rounded-lg");
		expect(float("a")?.className).toContain("shadow-floating");
	});

	it("puts the window's actions in its open item, nowhere while it is shut", () => {
		const seen: Seen = [];
		mount({ initial: { order: ["a", "b"], open: ["a"] }, seen, appItems: true });
		expect(actionOf("a", "float-close")?.closest("[data-slot=float-item]")).toBe(item("a"));
		expect(actionOf("a", "float-menu")).not.toBeNull();
		expect(item("b")?.querySelector("[data-slot=float-close]")).toBeNull();
		click(actionOf("a", "float-close"));
		expect(seen.map((s) => s.change)).toEqual([{ kind: "close", id: "a" }]);
		expect(items()).toEqual(["b"]);
	});

	it("opens several side by side", () => {
		mount({ initial: { order: ["a", "b", "c"], open: ["a", "c"] } });
		expect(open("a")).toBe(true);
		expect(open("c")).toBe(true);
		expect(item("a")?.querySelector("[data-slot=float-item-actions]")).not.toBeNull();
		expect(item("c")?.querySelector("[data-slot=float-item-actions]")).not.toBeNull();
	});

	it("resizes from its left and top edges and the corner between, live then stored", async () => {
		const seen: Seen = [];
		mount({
			initial: { order: ["a"], open: ["a"], sizes: { a: { width: 400, height: 300 } } },
			seen,
		});
		const edges = [...(float("a")?.querySelectorAll<HTMLElement>("[role=separator]") ?? [])];
		expect(edges.map((e) => e.dataset.edge)).toEqual(["left", "top", "top-left"]);
		const left = edges[0];
		expect(left.getAttribute("aria-label")).toBe("Resize width");
		expect(left.getAttribute("aria-valuenow")).toBe("400");
		expect(left.getAttribute("aria-keyshortcuts")).toBe("ArrowLeft ArrowRight");
		pointer(left, "pointerdown", 100, 100);
		pointer(document.body, "pointermove", 60, 80);
		await frame();
		expect(float("a")?.style.width).toBe("440px");
		expect(item("a")?.style.width).toBe("440px");
		expect(float("a")?.style.height).toBe("300px");
		expect(left.hasAttribute("data-dragging")).toBe(true);
		expect(document.body.style.cursor).toBe("ew-resize");
		pointer(document.body, "pointerup", 60, 80);
		expect(seen.at(-1)?.change).toEqual({
			kind: "resize",
			id: "a",
			size: { width: 440, height: 300 },
		});
		expect(document.body.style.cursor).toBe("");
		const top = q("[data-edge=top]");
		pointer(top, "pointerdown", 100, 100);
		pointer(document.body, "pointermove", 60, 80);
		await frame();
		expect(float("a")?.style.height).toBe("320px");
		pointer(document.body, "pointerup", 60, 80);
		expect(seen.at(-1)?.change).toEqual({
			kind: "resize",
			id: "a",
			size: { width: 440, height: 320 },
		});
	});

	it("steps an edge along its own axis with the arrows, and resets on a double click", () => {
		const seen: Seen = [];
		mount({
			initial: { order: ["a"], open: ["a"], sizes: { a: { width: 400, height: 300 } } },
			seen,
		});
		const left = q("[data-edge=left]");
		key(left, "ArrowUp");
		expect(seen).toEqual([]);
		key(left, "ArrowLeft");
		expect(seen.at(-1)?.change).toEqual({
			kind: "resize",
			id: "a",
			size: { width: 416, height: 300 },
		});
		key(q("[data-edge=top-left]"), "ArrowDown");
		expect(seen.at(-1)?.change).toEqual({
			kind: "resize",
			id: "a",
			size: { width: 416, height: 284 },
		});
		act(() => {
			q("[data-edge=top]")?.dispatchEvent(new MouseEvent("dblclick", { bubbles: true }));
		});
		expect(seen.at(-1)?.change).toEqual({ kind: "resize", id: "a", size: null });
	});

	it("draws no handles on a shut window", () => {
		mount({ initial: { order: ["a"] } });
		expect(float("a")?.querySelector("[role=separator]")).toBeNull();
	});
});

describe("FloatStack in side", () => {
	it("draws one window at the right as a floating card, clear of the bar, its slim header on it", () => {
		mount({ initial: { mode: "side", order: ["a", "b"], side: "a" } });
		expect(q("[data-slot=float-side]")).toBeNull();
		expect(float("a")?.style.right).toBe(`${FLOAT_MARGIN + FLOAT_BAR + FLOAT_GAP}px`);
		expect(float("a")?.style.top).toBe(`${FLOAT_MARGIN}px`);
		expect(float("a")?.style.bottom).toBe(`${FLOAT_MARGIN}px`);
		expect(float("a")?.style.width).toBe(`${FLOAT_SIDE_WIDTH}px`);
		const head = float("a")?.querySelector("[data-slot=float-header]");
		expect(head?.textContent).toContain("Float a");
		expect(actionOf("a", "float-close")?.closest("[data-slot=float-header]")).toBe(head);
		// The same card as every other window: its own surface and shadow.
		expect(float("a")?.className).toContain("shadow-floating");
	});

	it("follows the bar's offset", () => {
		mount({ initial: { mode: "side", order: ["a"], side: "a" }, offset: { x: 32, y: 16 } });
		expect(float("a")?.style.right).toBe(`${32 + FLOAT_BAR + FLOAT_GAP}px`);
		expect(float("a")?.style.top).toBe("16px");
	});

	it("asks the app to pad its body by the panel's width and gutter while open", () => {
		const insets: number[] = [];
		let floats: ReturnType<typeof useFloatStack>[2] | null = null;
		mount({
			initial: { order: ["a"], open: ["a"] },
			onInset: (n) => insets.push(n),
			expose: (f) => (floats = f),
		});
		expect(insets).toEqual([]);
		act(() => floats?.setMode("side"));
		expect(insets).toEqual([FLOAT_SIDE_WIDTH + FLOAT_SIDE_GUTTER]);
		click(itemButton("a"));
		expect(insets.at(-1)).toBe(0);
		click(itemButton("a"));
		act(() => floats?.setMode("free"));
		expect(insets.at(-1)).toBe(0);
	});

	it("pulls its width from its left edge, live into the inset, stored on release", async () => {
		const seen: Seen = [];
		const insets: number[] = [];
		mount({
			initial: { mode: "side", order: ["a"], side: "a", sideWidth: 400 },
			seen,
			onInset: (n) => insets.push(n),
		});
		const edge = q("[data-slot=float-side-resize]");
		expect(edge?.getAttribute("aria-label")).toBe("Resize panel");
		pointer(edge, "pointerdown", 500, 100);
		pointer(document.body, "pointermove", 450, 100);
		await frame();
		expect(float("a")?.style.width).toBe("450px");
		expect(insets.at(-1)).toBe(450 + FLOAT_SIDE_GUTTER);
		pointer(document.body, "pointerup", 450, 100);
		expect(seen.at(-1)?.change).toEqual({ kind: "sideWidth", width: 450 });
		key(edge, "ArrowLeft");
		expect(seen.at(-1)?.change).toEqual({ kind: "sideWidth", width: 466 });
		act(() => {
			edge?.dispatchEvent(new MouseEvent("dblclick", { bubbles: true }));
		});
		expect(seen.at(-1)?.change).toEqual({ kind: "sideWidth", width: null });
	});
});

describe("FloatStack in free", () => {
	const state = {
		mode: "free" as const,
		order: ["a", "b"],
		open: ["a", "b"],
		sizes: { a: { width: 300, height: 200 }, b: { width: 300, height: 200 } },
		positions: { a: { x: 100, y: 50 }, b: { x: 200, y: 80 } },
	};

	it("draws each open window where it was put, with a slim header, in raise order", () => {
		mount({ initial: state });
		expect(float("a")?.style.left).toBe("100px");
		expect(float("a")?.style.top).toBe("50px");
		expect(float("a")?.querySelector("[data-slot=float-header]")?.textContent).toContain("Float a");
		expect(Number(float("b")?.style.zIndex)).toBeGreaterThan(Number(float("a")?.style.zIndex));
	});

	it("brings a window to the top from a press anywhere on it", () => {
		const seen: Seen = [];
		mount({ initial: state, seen });
		pointer(inFloat("a", "[data-count]"), "pointerdown", 0, 0);
		pointer(document.body, "pointerup", 0, 0);
		expect(seen.map((s) => s.change)).toEqual([{ kind: "focus", id: "a" }]);
		expect(Number(float("a")?.style.zIndex)).toBeGreaterThan(Number(float("b")?.style.zIndex));
		pointer(inFloat("a", "[data-count]"), "pointerdown", 0, 0);
		pointer(document.body, "pointerup", 0, 0);
		expect(seen).toHaveLength(1);
	});

	it("moves by its header, lifted while carried, stored where it is let go", async () => {
		const seen: Seen = [];
		mount({ initial: state, seen });
		const head = float("a")?.querySelector<HTMLElement>("[data-slot=float-header]") ?? null;
		expect(head?.className).toContain("cursor-grab");
		pointer(head, "pointerdown", 10, 10);
		pointer(document.body, "pointermove", 60, 30);
		await frame();
		expect(float("a")?.style.left).toBe("150px");
		expect(float("a")?.style.top).toBe("70px");
		expect(float("a")?.hasAttribute("data-dragging")).toBe(true);
		expect(document.body.style.cursor).toBe("grabbing");
		pointer(document.body, "pointerup", 60, 30);
		expect(seen.at(-1)?.change).toEqual({ kind: "move", id: "a", point: { x: 150, y: 70 } });
		expect(float("a")?.hasAttribute("data-dragging")).toBe(false);
	});

	it("is a press, not a move, under the slop, and never moves from a header button", async () => {
		const seen: Seen = [];
		mount({ initial: state, seen });
		const head = float("b")?.querySelector<HTMLElement>("[data-slot=float-header]") ?? null;
		pointer(head, "pointerdown", 10, 10);
		pointer(document.body, "pointermove", 11, 11);
		await frame();
		pointer(document.body, "pointerup", 11, 11);
		pointer(actionOf("b", "test-toggle"), "pointerdown", 10, 10);
		pointer(document.body, "pointermove", 80, 80);
		await frame();
		pointer(document.body, "pointerup", 80, 80);
		expect(seen.filter((s) => s.change.kind === "move")).toEqual([]);
	});

	it("resizes from its right and bottom edges and the corner between", async () => {
		const seen: Seen = [];
		mount({ initial: state, seen });
		const edges = [...(float("a")?.querySelectorAll<HTMLElement>("[role=separator]") ?? [])];
		expect(edges.map((e) => e.dataset.edge)).toEqual(["right", "bottom", "bottom-right"]);
		pointer(edges[2], "pointerdown", 100, 100);
		pointer(document.body, "pointermove", 140, 130);
		await frame();
		expect(float("a")?.style.width).toBe("340px");
		expect(float("a")?.style.height).toBe("230px");
		expect(document.body.style.cursor).toBe("nwse-resize");
		pointer(document.body, "pointerup", 140, 130);
		expect(seen.at(-1)?.change).toEqual({
			kind: "resize",
			id: "a",
			size: { width: 340, height: 230 },
		});
	});

	it("drops a move whose window shuts mid-gesture, and the next one works", async () => {
		const seen: Seen = [];
		let floats: ReturnType<typeof useFloatStack>[2] | null = null;
		mount({ initial: state, seen, expose: (f) => (floats = f) });
		const head = () => float("a")?.querySelector<HTMLElement>("[data-slot=float-header]") ?? null;
		pointer(head(), "pointerdown", 10, 10);
		pointer(document.body, "pointermove", 60, 30);
		await frame();
		act(() => floats?.toggle("a"));
		pointer(document.body, "pointerup", 60, 30);
		expect(seen.filter((s) => s.change.kind === "move")).toEqual([]);
		expect(document.body.style.cursor).toBe("");
		act(() => floats?.toggle("a"));
		pointer(head(), "pointerdown", 10, 10);
		pointer(document.body, "pointermove", 20, 10);
		await frame();
		pointer(document.body, "pointerup", 20, 10);
		expect(seen.at(-1)?.change).toEqual({ kind: "move", id: "a", point: { x: 110, y: 50 } });
	});
});

describe("FloatStack focus", () => {
	it("moves focus into a window that opens, but not when a saved stack mounts", () => {
		let floats: ReturnType<typeof useFloatStack>[2] | null = null;
		mount({ initial: { order: ["a"], open: ["a"] }, expose: (f) => (floats = f) });
		expect(document.activeElement).toBe(document.body);
		const outside = q<HTMLButtonElement>("[data-outside]");
		act(() => outside?.focus());
		act(() => {
			floats?.open("b");
		});
		expect(document.activeElement).toBe(float("b"));
	});

	it("moves focus into a float the app draws only once it opens", () => {
		let floats: ReturnType<typeof useFloatStack>[2] | null = null;
		mount({ initial: { order: ["a"] }, onlyOpen: true, expose: (f) => (floats = f) });
		act(() => {
			floats?.open("b");
		});
		expect(open("b")).toBe(true);
		expect(document.activeElement).toBe(float("b"));
	});

	it("hands focus to the item of a window that shut under it", () => {
		let floats: ReturnType<typeof useFloatStack>[2] | null = null;
		mount({ initial: { order: ["a", "b"], open: ["a"] }, expose: (f) => (floats = f) });
		act(() => inFloat("a", "[data-count]")?.focus());
		act(() => floats?.toggle("a"));
		expect(document.activeElement).toBe(itemButton("a"));
	});

	it("hands focus to the window in front when its float closes", () => {
		let floats: ReturnType<typeof useFloatStack>[2] | null = null;
		mount({ initial: { mode: "free", order: [] }, onlyOpen: true, expose: (f) => (floats = f) });
		act(() => {
			floats?.open("a");
		});
		act(() => {
			floats?.open("b");
		});
		expect(document.activeElement).toBe(float("b"));
		click(actionOf("b", "float-close"));
		expect(document.activeElement).toBe(float("a"));
	});

	it("gives focus back where it came from when the last float closes", () => {
		let floats: ReturnType<typeof useFloatStack>[2] | null = null;
		mount({ initial: { mode: "free", order: [] }, onlyOpen: true, expose: (f) => (floats = f) });
		const outside = q<HTMLButtonElement>("[data-outside]");
		act(() => outside?.focus());
		act(() => {
			floats?.open("a");
		});
		expect(document.activeElement).toBe(float("a"));
		click(actionOf("a", "float-close"));
		expect(document.activeElement).toBe(outside);
	});

	it("sends focus back from close all", () => {
		let floats: ReturnType<typeof useFloatStack>[2] | null = null;
		mount({ initial: {}, expose: (f) => (floats = f) });
		const outside = q<HTMLButtonElement>("[data-outside]");
		act(() => outside?.focus());
		act(() => {
			floats?.open("a");
		});
		act(() => closeAll()?.focus());
		click(closeAll());
		expect(document.activeElement).toBe(outside);
	});

	it("drops a focus move still waiting once focus goes elsewhere", () => {
		let floats: ReturnType<typeof useFloatStack>[2] | null = null;
		const props: HarnessProps = { initial: { order: ["a"] }, expose: (f) => (floats = f) };
		mount(props);
		// "z" is opened before the app draws it: the move into it waits.
		act(() => {
			floats?.open("z");
		});
		const outside = q<HTMLButtonElement>("[data-outside]");
		act(() => outside?.focus());
		act(() => root.render(<Harness {...props} ids={["a", "b", "c", "z"]} />));
		expect(open("z")).toBe(true);
		expect(document.activeElement).toBe(outside);
	});

	it("moves focus into a float opened from an app menu item, not back to its trigger", async () => {
		mount({ initial: { order: ["a"] }, menu: true });
		const trigger = q<HTMLButtonElement>("[data-app-menu]");
		act(() => {
			trigger?.focus();
			trigger?.dispatchEvent(new KeyboardEvent("keydown", { key: "Enter", bubbles: true }));
		});
		const entry = q<HTMLElement>("[data-open-c]");
		expect(entry).not.toBeNull();
		act(() => {
			entry?.dispatchEvent(new KeyboardEvent("keydown", { key: "Enter", bubbles: true }));
		});
		expect(open("c")).toBe(true);
		// The menu gives focus back to its trigger a macrotask later.
		await act(() => new Promise<void>((r) => setTimeout(r, 20)));
		expect(float("c")?.contains(document.activeElement)).toBe(true);
		// The user's own move out is never taken back.
		act(() => {
			document.dispatchEvent(new PointerEvent("pointerdown", { bubbles: true }));
			trigger?.focus();
		});
		expect(document.activeElement).toBe(trigger);
	});

	it("keeps each float's header actions' state across a switch of the panel", () => {
		mount({ initial: { mode: "side", order: ["a", "b"], side: "a" } });
		click(actionOf("a", "test-toggle"));
		expect(actionOf("a", "test-toggle")?.getAttribute("aria-pressed")).toBe("true");
		click(itemButton("b"));
		click(itemButton("a"));
		expect(actionOf("a", "test-toggle")?.getAttribute("aria-pressed")).toBe("true");
		expect(toggleMounts).toEqual({ a: 1, b: 1, c: 1 });
	});
});

describe("FloatStack on touch", () => {
	it("is a sheet with the tab bar as its header: no bar, no modes, no handles", () => {
		mount({ initial: { mode: "free", order: ["a", "b"], open: ["a", "b"] }, touch: true });
		const sheet = q("[data-slot=float-sheet]");
		expect(sheet?.dataset.state).toBe("open");
		expect(sheet?.querySelector("[data-slot=float-header] [data-slot=float-tabs]")).not.toBeNull();
		for (const slot of [
			"float-bar",
			"float-side",
			"float-resize",
			"float-resize-x",
			"float-resize-y",
			"float-menu",
		]) {
			expect(q(`[data-slot=${slot}]`)).toBeNull();
		}
		expect(tabs()).toEqual(["a", "b"]);
		expect(action("float-minimize")).not.toBeNull();
		expect(action("float-close")).not.toBeNull();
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

	it("draws tabs behind as named icons and the front one with its title", () => {
		mount({ initial: { order: ["a", "b", "c"] }, touch: true });
		expect(header()?.className).toContain("h-13");
		for (const id of ["a", "b"]) {
			expect(tabButton(id)?.querySelector(".sr-only")?.textContent).toBe(`Float ${id}`);
			expect(tabButton(id)?.getAttribute("aria-selected")).toBe("false");
		}
		const front = tabButton("c");
		expect(front?.getAttribute("aria-selected")).toBe("true");
		expect(front?.querySelector(".truncate")?.textContent).toBe("Float c");
		expect(front?.className).toContain("text-lg");
		click(tabButton("a"));
		expect(tabButton("a")?.querySelector(".truncate")?.textContent).toBe("Float a");
		expect(float("a")?.dataset.state).toBe("front");
	});

	it("dims a locked tab, which brings nothing forward", () => {
		const seen: Seen = [];
		mount({ initial: { order: ["a", "b"] }, touch: true, seen, locked: { a: "Open in main" } });
		expect(q(`${LIVE_TAB}[data-float-tab="a"]`)?.className).toContain("opacity-50");
		expect(tabButton("a")?.getAttribute("aria-disabled")).toBe("true");
		click(tabButton("a"));
		expect(seen).toEqual([]);
	});

	it("moves along the tabs with the keyboard, Enter fronts, Delete closes", () => {
		const seen: Seen = [];
		mount({ initial: { order: ["a", "b", "c"] }, touch: true, seen, onlyOpen: true });
		act(() => tabButton("c")?.focus());
		key(document.activeElement, "ArrowRight");
		expect(document.activeElement).toBe(tabButton("a"));
		key(document.activeElement, "Enter");
		expect(seen.at(-1)?.change).toEqual({ kind: "focus", id: "a" });
		expect(document.activeElement).toBe(tabButton("a"));
		key(document.activeElement, "Delete");
		expect(seen.at(-1)?.change).toEqual({ kind: "close", id: "a" });
		expect(tabs()).toEqual(["b", "c"]);
		expect(document.activeElement).toBe(tabButton("b"));
	});

	it("shows the more menu only with the app's items", () => {
		mount({ initial: { order: ["a", "b"] }, touch: true, appItems: true });
		const trigger = action("float-menu");
		expect(trigger).not.toBeNull();
		expect(trigger?.className).toContain("size-11");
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

	it("draws its own minimize when the front float's header has none", () => {
		const seen: Seen = [];
		mount({ initial: { order: ["a", "b"] }, touch: true, seen, noMinimize: true });
		const own = action("float-minimize");
		expect(own?.hasAttribute("data-default")).toBe(true);
		click(own);
		expect(sheet()?.dataset.state).toBe("minimized");
		click(action("float-minimize"));
		expect(seen.map((x) => x.change)).toEqual([{ kind: "minimize" }, { kind: "restore", id: "b" }]);
	});

	it("hands focus to the front tab on a minimize from inside", () => {
		mount({ initial: { order: ["a", "b"] }, touch: true });
		act(() => action("float-minimize")?.focus());
		click(action("float-minimize"));
		expect(document.activeElement).toBe(tabButton("b"));
	});

	it("stands on the frame's bottom edge, the mini player showing the bar alone", () => {
		mount({ initial: { order: ["a"] }, touch: true });
		expect(sheet()?.className).toContain("var(--frame-bottom,env(safe-area-inset-bottom))");
		click(action("float-minimize"));
		expect(sheet()?.className).toContain("translate-y-[calc(100%-var(--float-bar))]");
		expect(sheet()?.style.getPropertyValue("--float-bar")).toBe("64px");
	});

	it("takes the swipe on the handle and the header, never the body", () => {
		mount({ initial: { order: ["a"] }, touch: true });
		const grip = q("[data-slot=float-sheet-grip]");
		expect(grip?.contains(handle())).toBe(true);
		expect(grip?.contains(header())).toBe(true);
		expect(grip?.contains(q("[data-slot=float-body]"))).toBe(false);
	});

	it("keeps the last float drawn until the sheet's own slide ends", async () => {
		mount({ initial: { order: ["a"] }, touch: true, onlyOpen: true });
		const el = sheet();
		if (el) el.style.transitionDuration = "280ms";
		click(action("float-close"));
		expect(el?.dataset.state).toBe("closed");
		await act(() => new Promise((r) => setTimeout(r, 100)));
		expect(float("a")?.dataset.state).toBe("front");
		act(() => {
			el?.dispatchEvent(new Event("transitionend"));
		});
		expect(float("a")).toBeNull();
	});
});

describe("useFloatStack", () => {
	it("starts from the initial state it is given, made whole", () => {
		let seen: FloatStackState | null = null;
		function Probe() {
			const [state] = useFloatStack({ initial: { mode: "free", order: ["a"], open: ["a", "z"] } });
			seen = state;
			return null;
		}
		act(() => root.render(<Probe />));
		expect(seen).toEqual(floatStackState({ mode: "free", order: ["a"], open: ["a"] }));
	});
});
