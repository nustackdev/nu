// The tray stack in a DOM. On a desktop: one bar (an item per tray, a
// layout menu, a close all) whose items open and shut windows laid out by
// the mode; every tray stays mounted whatever opens, shuts or switches
// mode; focus follows; Esc does nothing; the windows resize and free ones
// move, live and stored on release; the side panel reports its inset. On
// touch: the sheet with its tabs and the mini player, as before. jsdom lays
// nothing out, so sizes are the stored ones or the defaults; the arithmetic
// is the model's (./tray-stack-model.test.ts).

import type * as React from "react";
import { act, useEffect, useState } from "react";
import { createRoot, type Root } from "react-dom/client";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { TouchProvider } from "../../lib/touch";
import { ContextMenuItem } from "./context-menu";
import {
	DropdownMenu,
	DropdownMenuContent,
	DropdownMenuItem,
	DropdownMenuTrigger,
} from "./dropdown-menu";
import { TooltipProvider } from "./tooltip";
import {
	Tray,
	TrayActions,
	type TrayChange,
	TrayClose,
	TrayContent,
	TrayHeader,
	TrayMenu,
	TrayMinimize,
	TrayStack,
	useTrayStack,
} from "./tray";
import {
	TRAY_BAR,
	TRAY_GAP,
	TRAY_MARGIN,
	TRAY_SIDE_GUTTER,
	TRAY_SIDE_WIDTH,
	type TrayStackState,
	trayStackState,
} from "./tray-stack-model";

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

// A tray body with state of its own: a count, and how often it mounted.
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

type Seen = { state: TrayStackState; change: TrayChange }[];

type HarnessProps = {
	initial: Partial<TrayStackState>;
	ids?: string[];
	max?: number;
	seen?: Seen;
	/** Draw a child only while its tray is in the stack, as most apps will. */
	onlyOpen?: boolean;
	touch?: boolean;
	/** Each tray inside a component of the app's. */
	wrapped?: boolean;
	/** Headers with no TrayMinimize of their own. */
	noMinimize?: boolean;
	/** Headers whose more menu has items of the app's. */
	appItems?: boolean;
	/** Trays the app locks, with their reasons. */
	locked?: Record<string, boolean | string>;
	/** Items of the app's in the bar's layout menu. */
	barItems?: boolean;
	/** The bar's menu without the three modes. */
	noModes?: boolean;
	offset?: number | { x?: number; y?: number };
	/** Changes the app turns down: the state stays as it was. */
	reject?: (change: TrayChange) => boolean;
	/** An app menu outside the stack whose item opens "c". */
	menu?: boolean;
	onInset?: (inset: number) => void;
	onBottomInset?: (inset: number) => void;
	edges?: React.ComponentProps<typeof TrayStack>["edges"];
	limits?: React.ComponentProps<typeof TrayStack>["limits"];
	bounds?: React.ComponentProps<typeof TrayStack>["bounds"];
	snapTo?: React.ComponentProps<typeof TrayStack>["snapTo"];
	expose?: (trays: ReturnType<typeof useTrayStack>[2]) => void;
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
	onBottomInset,
	edges,
	limits,
	bounds,
	snapTo,
	expose,
}: HarnessProps) {
	const [state, setState, trays] = useTrayStack({ initial, max });
	expose?.(trays);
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
							<DropdownMenuItem data-open-c onSelect={() => trays.open("c")}>
								Open c
							</DropdownMenuItem>
						</DropdownMenuContent>
					</DropdownMenu>
				)}
				<TrayStack
					state={state}
					menu={barItems ? <DropdownMenuItem data-bar-item>Settings</DropdownMenuItem> : undefined}
					modes={!noModes}
					offset={offset}
					onSideInsetChange={onInset}
					onBottomInsetChange={onBottomInset}
					edges={edges}
					limits={limits}
					bounds={bounds}
					snapTo={snapTo}
					onStateChange={(next, change) => {
						seen?.push({ state: next, change });
						if (!reject?.(change)) setState(next);
					}}
				>
					{drawn.map((id) =>
						wrapped ? (
							<section key={id} data-app-wrapper>
								<TestTray id={id} />
							</section>
						) : (
							<TestTray
								key={id}
								id={id}
								noMinimize={noMinimize}
								appItems={appItems}
								locked={locked[id]}
							/>
						),
					)}
				</TrayStack>
			</TooltipProvider>
		</TouchProvider>
	);
}

function TestTray({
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
		<Tray id={id} title={`Tray ${id}`} locked={locked}>
			<TrayHeader
				menu={
					appItems ? (
						<ContextMenuItem data-app-context>Open to the side</ContextMenuItem>
					) : undefined
				}
			>
				<TrayActions>
					<Toggle id={id} />
					{appItems && (
						<TrayMenu>
							<DropdownMenuItem data-app-item>Open to the side</DropdownMenuItem>
						</TrayMenu>
					)}
					{noMinimize ? null : <TrayMinimize />}
					<TrayClose />
				</TrayActions>
			</TrayHeader>
			<TrayContent>
				<Body id={id} />
			</TrayContent>
		</Tray>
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
const tray = (id: string) => q(`[data-slot=tray][data-tray-id="${id}"]`);
const inTray = (id: string, sel: string) => tray(id)?.querySelector<HTMLElement>(sel) ?? null;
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
const bar = () => q("[data-slot=tray-bar]");
const item = (id: string) => q(`[data-slot=tray-item][data-tray-item="${id}"]`);
const itemButton = (id: string) =>
	item(id)?.querySelector<HTMLButtonElement>("[data-slot=tray-item-button]") ?? null;
const items = () =>
	[...document.querySelectorAll<HTMLElement>("[data-slot=tray-item]")].map(
		(el) => el.dataset.trayItem,
	);
const layoutMenu = () => q("[data-slot=tray-bar-menu]");
const closeAll = () => q("[data-slot=tray-bar-close-all]");
const open = (id: string) => tray(id)?.dataset.state === "open";
// A tray's header action: in its open bar item (bottom) or its window's header.
const actionOf = (id: string, slot: string) =>
	item(id)?.querySelector<HTMLElement>(`[data-slot=${slot}]`) ??
	tray(id)?.querySelector<HTMLElement>(`[data-slot=tray-header] [data-slot=${slot}]`) ??
	null;

// The touch sheet.
const LIVE_TAB = "[data-slot=tray-tab]:not([data-leaving])";
const tabs = () =>
	[...document.querySelectorAll<HTMLElement>(LIVE_TAB)].map((t) => t.dataset.trayTab);
const tabButton = (id: string) =>
	q<HTMLButtonElement>(`${LIVE_TAB}[data-tray-tab="${id}"] [data-slot=tray-tab-button]`);
const header = () => q("[data-slot=tray-header]");
const FRONT_PART = "[data-slot=tray-header-part][data-state=front]";
const action = (slot: string) =>
	header()?.querySelector<HTMLElement>(`${FRONT_PART} [data-slot=${slot}]`) ??
	header()?.querySelector<HTMLElement>(`[data-slot=${slot}]:not([data-slot=tray-header-part] *)`) ??
	null;

describe("TrayStack bar", () => {
	it("is one toolbar: an item per tray in order, a divider, the layout menu, close all", () => {
		mount({ initial: { order: ["a", "b", "c"], open: ["c"] } });
		expect(document.querySelectorAll("[data-slot=tray-bar]")).toHaveLength(1);
		expect(bar()?.getAttribute("role")).toBe("toolbar");
		expect(bar()?.getAttribute("aria-label")).toBe("Floating windows");
		expect(items()).toEqual(["a", "b", "c"]);
		const kids = [...(bar()?.children ?? [])].map(
			(el) => (el as HTMLElement).dataset.slot ?? el.getAttribute("role"),
		);
		expect(kids).toEqual(["tray-bar-items", "separator", "tray-bar-menu", "tray-bar-close-all"]);
		expect(layoutMenu()?.getAttribute("aria-label")).toBe("Layout");
		expect(closeAll()?.getAttribute("aria-label")).toBe("Close all");
	});

	it("puts shut trays first and open ones last, next to the menu", () => {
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
		expect(itemButton("a")?.querySelector(".truncate")?.textContent).toBe("Tray a");
		remount({ initial: { mode: "free", order: ["a", "b"] } });
		expect(bar()?.getAttribute("aria-orientation")).toBe("vertical");
		expect(bar()?.className).toContain("flex-col");
		expect(itemButton("a")?.querySelector(".sr-only")?.textContent).toBe("Tray a");
		expect(itemButton("a")?.getAttribute("aria-label")).toBe("Tray a");
	});

	it("hides with the last tray and shows again with the next", () => {
		let trays: ReturnType<typeof useTrayStack>[2] | null = null;
		mount({ initial: {}, expose: (f) => (trays = f) });
		expect(bar()?.dataset.state).toBe("closed");
		expect(bar()?.hasAttribute("inert")).toBe(true);
		act(() => {
			trays?.open("a");
		});
		expect(bar()?.dataset.state).toBe("open");
		expect(bar()?.hasAttribute("inert")).toBe(false);
	});

	it("says which window each item controls and whether it is open", () => {
		mount({ initial: { order: ["a", "b"], open: ["b"] } });
		expect(itemButton("a")?.getAttribute("aria-expanded")).toBe("false");
		expect(itemButton("b")?.getAttribute("aria-expanded")).toBe("true");
		expect(itemButton("b")?.getAttribute("aria-controls")).toBe(tray("b")?.id);
		expect(item("b")?.dataset.state).toBe("open");
		expect(item("b")?.className.split(/\s+/)).toContain("bg-bg-press");
		expect(item("a")?.className.split(/\s+/)).toEqual(
			expect.arrayContaining([
				"hover:bg-bg-hover",
				"has-[[data-slot=tray-item-button]:active]:bg-bg-press",
			]),
		);
		expect(itemButton("a")?.className).toContain("text-text-secondary");
		expect(itemButton("b")?.className).toContain("text-text-primary");
	});

	it("opens and shuts a window from its item, the tray kept in the stack", () => {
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

	it("closes every tray from close all, reported with their ids", () => {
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
		expect(itemButton("a")?.getAttribute("aria-label")).toBe("Tray a, Open in main");
		// Open in the state, held shut by the lock.
		expect(open("a")).toBe(false);
		expect(itemButton("a")?.getAttribute("aria-expanded")).toBe("false");
		click(itemButton("a"));
		click(itemButton("b"));
		expect(seen).toEqual([]);
		expect(mounts).toEqual({ a: 1, b: 1, c: 1 });
	});

	it("is one tab stop: the arrows along it, Delete closes an item's tray", () => {
		const seen: Seen = [];
		mount({ initial: { order: ["a", "b", "c"] }, seen });
		const stops = () =>
			[...(bar()?.querySelectorAll<HTMLElement>("[tabindex='0']") ?? [])].filter(
				(el) => el.closest("[data-slot=tray-bar]") === bar(),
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

describe("TrayStack windows", () => {
	it("draws each tray as a named non-modal dialog, only the open ones live", () => {
		mount({ initial: { order: ["a", "b"], open: ["b"] } });
		for (const id of ["a", "b", "c"]) {
			const el = tray(id);
			expect(el?.getAttribute("role")).toBe("dialog");
			expect(el?.getAttribute("aria-modal")).toBe("false");
			expect(el?.getAttribute("aria-label")).toBe(`Tray ${id}`);
		}
		expect(tray("b")?.dataset.state).toBe("open");
		expect(tray("b")?.hasAttribute("inert")).toBe(false);
		expect(tray("a")?.dataset.state).toBe("closed");
		expect(tray("a")?.hasAttribute("inert")).toBe(true);
		expect(tray("c")?.dataset.state).toBe("closed");
	});

	it("keeps every tray mounted across opens, shuts and mode switches, state and node", () => {
		let trays: ReturnType<typeof useTrayStack>[2] | null = null;
		mount({ initial: { order: ["a", "b"], open: ["a", "b"] }, expose: (f) => (trays = f) });
		const node = tray("a");
		click(inTray("a", "[data-count]"));
		click(itemButton("a"));
		click(itemButton("a"));
		for (const mode of ["side", "free", "bottom"] as const) {
			act(() => trays?.setMode(mode));
		}
		expect(tray("a")).toBe(node);
		expect(inTray("a", "[data-count]")?.textContent).toBe("a 1");
		expect(mounts).toEqual({ a: 1, b: 1, c: 1 });
	});

	it("keeps the trays where the app put them in the DOM, whatever opens", () => {
		mount({ initial: { mode: "free", order: ["a", "b", "c"], open: ["c", "a", "b"] } });
		const order = () =>
			[...document.querySelectorAll<HTMLElement>("[data-slot=tray]")].map(
				(el) => el.dataset.trayId,
			);
		expect(order()).toEqual(["a", "b", "c"]);
		click(itemButton("a"));
		click(itemButton("a"));
		expect(order()).toEqual(["a", "b", "c"]);
	});

	it("finds trays inside the app's own wrappers", () => {
		mount({ initial: { order: ["a", "b", "c"], open: ["c"] }, wrapped: true });
		expect(items()).toEqual(["a", "b", "c"]);
		expect(open("c")).toBe(true);
		click(itemButton("a"));
		expect(open("a")).toBe(true);
	});

	it("draws nothing for TrayMinimize on a desktop", () => {
		mount({ initial: { order: ["a"], open: ["a"] } });
		expect(q("[data-slot=tray-minimize]")).toBeNull();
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
		const target = inTray("a", "[data-count]");
		act(() => {
			target?.focus();
			target?.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape", bubbles: true }));
		});
		expect(seen).toEqual([]);
		expect(open("a")).toBe(true);
	});

	it("shows every tray the app draws: the cap is the opener's alone", () => {
		mount({ initial: { order: ["a", "b", "c"] }, max: 1 });
		expect(items()).toEqual(["a", "b", "c"]);
	});

	it("evicts past the cap where trays open, reported to the caller", () => {
		let trays: ReturnType<typeof useTrayStack>[2] | null = null;
		let evicted: string[] = [];
		mount({
			initial: { order: ["a", "b"], open: ["b"] },
			ids: ["a", "b", "c"],
			max: 2,
			expose: (f) => (trays = f),
		});
		act(() => {
			evicted = trays?.open("c") ?? [];
		});
		expect(evicted).toEqual(["a"]);
		expect(items()).toEqual(["b", "c"]);
	});
});

describe("TrayStack in bottom", () => {
	it("stands each open window on its item, as wide, with no header of its own", () => {
		mount({
			initial: {
				order: ["a", "b"],
				open: ["a"],
				sizes: { a: { width: 400, height: 300 } },
				bottomHeight: 300,
			},
		});
		expect(tray("a")?.querySelector("[data-slot=tray-header]")).toBeNull();
		expect(tray("a")?.style.width).toBe("400px");
		expect(tray("a")?.style.height).toBe("300px");
		expect(item("a")?.style.width).toBe("400px");
		// A shut item keeps its own width.
		expect(item("b")?.style.width).toBe("");
		expect(tray("a")?.className).toContain("rounded-lg");
		expect(tray("a")?.className).toContain("shadow-floating");
	});

	it("puts the window's actions in its open item, nowhere while it is shut", () => {
		const seen: Seen = [];
		mount({ initial: { order: ["a", "b"], open: ["a"] }, seen, appItems: true });
		expect(actionOf("a", "tray-close")?.closest("[data-slot=tray-item]")).toBe(item("a"));
		expect(actionOf("a", "tray-menu")).not.toBeNull();
		expect(item("b")?.querySelector("[data-slot=tray-close]")).toBeNull();
		click(actionOf("a", "tray-close"));
		expect(seen.map((s) => s.change)).toEqual([{ kind: "close", id: "a" }]);
		expect(items()).toEqual(["b"]);
	});

	it("opens several side by side", () => {
		mount({ initial: { order: ["a", "b", "c"], open: ["a", "c"] } });
		expect(open("a")).toBe(true);
		expect(open("c")).toBe(true);
		expect(item("a")?.querySelector("[data-slot=tray-item-actions]")).not.toBeNull();
		expect(item("c")?.querySelector("[data-slot=tray-item-actions]")).not.toBeNull();
	});

	it("resizes from its top, left and right edges and both top corners, live then stored", async () => {
		const seen: Seen = [];
		mount({
			initial: {
				order: ["a"],
				open: ["a"],
				sizes: { a: { width: 400, height: 300 } },
				bottomHeight: 300,
			},
			seen,
		});
		const edges = [...(tray("a")?.querySelectorAll<HTMLElement>("[role=separator]") ?? [])];
		expect(edges.map((e) => e.dataset.edge)).toEqual([
			"top",
			"left",
			"right",
			"top-left",
			"top-right",
		]);
		const left = q("[data-edge=left]");
		expect(left?.getAttribute("aria-label")).toBe("Resize width");
		expect(left?.getAttribute("aria-valuenow")).toBe("400");
		expect(left?.getAttribute("aria-keyshortcuts")).toBe("ArrowLeft ArrowRight");
		pointer(left, "pointerdown", 100, 100);
		pointer(document.body, "pointermove", 60, 80);
		await frame();
		expect(tray("a")?.style.width).toBe("440px");
		expect(item("a")?.style.width).toBe("440px");
		expect(tray("a")?.style.height).toBe("300px");
		expect(left?.hasAttribute("data-dragging")).toBe(true);
		expect(q("[data-slot=tray-size]")).toBeNull();
		expect(document.body.style.cursor).toBe("ew-resize");
		pointer(document.body, "pointerup", 60, 80);
		expect(seen.at(-1)?.change).toEqual({
			kind: "resize",
			id: "a",
			size: { width: 440, height: 300 },
		});
		expect(document.body.style.cursor).toBe("");
		// The right edge widens it too: the bar's row grows.
		const right = q("[data-edge=right]");
		pointer(right, "pointerdown", 100, 100);
		pointer(document.body, "pointermove", 130, 100);
		await frame();
		expect(item("a")?.style.width).toBe("470px");
		pointer(document.body, "pointerup", 130, 100);
		expect(seen.at(-1)?.change).toEqual({
			kind: "resize",
			id: "a",
			size: { width: 470, height: 300 },
		});
		// The top edge sets the strip's height, the window's own width kept.
		const top = q("[data-edge=top]");
		pointer(top, "pointerdown", 100, 100);
		pointer(document.body, "pointermove", 60, 80);
		await frame();
		expect(tray("a")?.style.height).toBe("320px");
		expect(tray("a")?.style.width).toBe("470px");
		pointer(document.body, "pointerup", 60, 80);
		expect(seen.at(-1)?.change).toEqual({ kind: "bottomHeight", height: 320 });
		expect(seen.at(-1)?.state.bottomHeight).toBe(320);
		// Its own stored height (free's) is left as it was.
		expect(seen.at(-1)?.state.sizes.a).toEqual({ width: 470, height: 300 });
	});

	it("is one strip: one height for every window, each its own width", async () => {
		const seen: Seen = [];
		mount({
			initial: {
				order: ["a", "b", "c"],
				open: ["a", "c"],
				sizes: { a: { width: 400, height: 500 }, c: { width: 300, height: 250 } },
				bottomHeight: 320,
			},
			seen,
		});
		expect(tray("a")?.style.height).toBe("320px");
		expect(tray("c")?.style.height).toBe("320px");
		expect(item("a")?.style.width).toBe("400px");
		expect(item("c")?.style.width).toBe("300px");
		// Pulling one's top moves the whole strip, live.
		const top = tray("c")?.querySelector<HTMLElement>("[data-edge=top]") ?? null;
		pointer(top, "pointerdown", 100, 100);
		pointer(document.body, "pointermove", 100, 60);
		await frame();
		expect(tray("a")?.style.height).toBe("360px");
		expect(tray("c")?.style.height).toBe("360px");
		pointer(document.body, "pointerup", 100, 60);
		expect(seen.at(-1)?.change).toEqual({ kind: "bottomHeight", height: 360 });
		// Pulling one's side widens that one alone.
		const right = tray("c")?.querySelector<HTMLElement>("[data-edge=right]") ?? null;
		pointer(right, "pointerdown", 100, 100);
		pointer(document.body, "pointermove", 140, 100);
		await frame();
		expect(item("c")?.style.width).toBe("340px");
		expect(item("a")?.style.width).toBe("400px");
		pointer(document.body, "pointerup", 140, 100);
		expect(seen.at(-1)?.change).toEqual({
			kind: "resize",
			id: "c",
			size: { width: 340, height: 360 },
		});
	});

	it("takes the app's handles and size rules over the defaults", async () => {
		const seen: Seen = [];
		mount({
			initial: {
				order: ["a"],
				open: ["a"],
				sizes: { a: { width: 400, height: 300 } },
				bottomHeight: 300,
			},
			seen,
			edges: { bottom: ["top"] },
			limits: { bottom: { height: { min: 100, max: 320 } } },
		});
		const edges = [...(tray("a")?.querySelectorAll<HTMLElement>("[role=separator]") ?? [])];
		expect(edges.map((e) => e.dataset.edge)).toEqual(["top"]);
		expect(edges[0].getAttribute("aria-valuemax")).toBe("320");
		pointer(edges[0], "pointerdown", 100, 100);
		pointer(document.body, "pointermove", 100, -100);
		await frame();
		pointer(document.body, "pointerup", 100, -100);
		expect(seen.at(-1)?.change).toEqual({ kind: "bottomHeight", height: 320 });
	});

	it("steps an edge along its own axis with the arrows, and resets on a double click", () => {
		const seen: Seen = [];
		mount({
			initial: {
				order: ["a"],
				open: ["a"],
				sizes: { a: { width: 400, height: 300 } },
				bottomHeight: 300,
			},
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
		act(() => {
			left?.dispatchEvent(
				new KeyboardEvent("keydown", { key: "ArrowRight", shiftKey: true, bubbles: true }),
			);
		});
		expect(seen.at(-1)?.change).toEqual({
			kind: "resize",
			id: "a",
			size: { width: 352, height: 300 },
		});
		key(q("[data-edge=top-left]"), "ArrowDown");
		expect(seen.at(-1)?.change).toEqual({
			kind: "resize",
			id: "a",
			size: { width: 352, height: 284 },
		});
		expect(seen.at(-1)?.state.bottomHeight).toBe(284);
		act(() => {
			q("[data-edge=top]")?.dispatchEvent(new MouseEvent("dblclick", { bubbles: true }));
		});
		expect(seen.at(-1)?.change).toEqual({ kind: "bottomHeight", height: null });
		act(() => {
			q("[data-edge=left]")?.dispatchEvent(new MouseEvent("dblclick", { bubbles: true }));
		});
		expect(seen.at(-1)?.change).toEqual({ kind: "resize", id: "a", size: null });
	});

	it("draws no handles on a shut window", () => {
		mount({ initial: { order: ["a"] } });
		expect(tray("a")?.querySelector("[role=separator]")).toBeNull();
	});
});

describe("TrayStack header menu", () => {
	const rightClick = (el: Element | null | undefined) =>
		act(() => {
			el?.dispatchEvent(
				new MouseEvent("contextmenu", { bubbles: true, cancelable: true, button: 2 }),
			);
		});

	it("opens the app's items on a right-click on an open item, the bottom header", () => {
		mount({ initial: { order: ["a", "b"], open: ["a"] }, appItems: true });
		rightClick(item("a"));
		expect(q("[data-app-context]")).not.toBeNull();
	});

	it("opens them on a right-click on the slim header in side", () => {
		mount({ initial: { mode: "side", order: ["a"], side: "a" }, appItems: true });
		rightClick(tray("a")?.querySelector("[data-slot=tray-header]"));
		expect(q("[data-app-context]")).not.toBeNull();
	});

	it("opens nothing on a tray with no menu", () => {
		mount({ initial: { order: ["a"], open: ["a"] } });
		rightClick(item("a"));
		expect(q("[data-slot=context-menu-content]")).toBeNull();
	});
});

describe("TrayStack in side", () => {
	it("draws one window at the right as a floating card, clear of the bar, its slim header on it", () => {
		mount({ initial: { mode: "side", order: ["a", "b"], side: "a" } });
		expect(q("[data-slot=tray-side]")).toBeNull();
		expect(tray("a")?.style.right).toBe(`${TRAY_MARGIN + TRAY_BAR + TRAY_GAP}px`);
		expect(tray("a")?.style.top).toBe(`${TRAY_MARGIN}px`);
		expect(tray("a")?.style.bottom).toBe(`${TRAY_MARGIN}px`);
		expect(tray("a")?.style.width).toBe(`${TRAY_SIDE_WIDTH}px`);
		const head = tray("a")?.querySelector("[data-slot=tray-header]");
		expect(head?.textContent).toContain("Tray a");
		expect(actionOf("a", "tray-close")?.closest("[data-slot=tray-header]")).toBe(head);
		// The same card as every other window: its own surface and shadow.
		expect(tray("a")?.className).toContain("shadow-floating");
	});

	it("follows the bar's offset", () => {
		mount({ initial: { mode: "side", order: ["a"], side: "a" }, offset: { x: 32, y: 16 } });
		expect(tray("a")?.style.right).toBe(`${32 + TRAY_BAR + TRAY_GAP}px`);
		expect(tray("a")?.style.top).toBe("16px");
	});

	it("asks the app to pad its body by the panel's width and gutter while open", () => {
		const insets: number[] = [];
		let trays: ReturnType<typeof useTrayStack>[2] | null = null;
		mount({
			initial: { order: ["a"], open: ["a"] },
			onInset: (n) => insets.push(n),
			expose: (f) => (trays = f),
		});
		expect(insets).toEqual([]);
		act(() => trays?.setMode("side"));
		expect(insets).toEqual([TRAY_SIDE_WIDTH + TRAY_SIDE_GUTTER]);
		click(itemButton("a"));
		expect(insets.at(-1)).toBe(0);
		click(itemButton("a"));
		act(() => trays?.setMode("free"));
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
		const edge = q("[data-slot=tray-side-resize]");
		expect(edge?.getAttribute("aria-label")).toBe("Resize panel");
		pointer(edge, "pointerdown", 500, 100);
		pointer(document.body, "pointermove", 450, 100);
		await frame();
		expect(tray("a")?.style.width).toBe("450px");
		expect(insets.at(-1)).toBe(450 + TRAY_SIDE_GUTTER);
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

describe("TrayStack in free", () => {
	const state = {
		mode: "free" as const,
		order: ["a", "b"],
		open: ["a", "b"],
		sizes: { a: { width: 300, height: 200 }, b: { width: 300, height: 200 } },
		positions: { a: { x: 100, y: 50 }, b: { x: 200, y: 80 } },
	};

	it("draws each open window where it was put, with a slim header, in raise order", () => {
		mount({ initial: state });
		expect(tray("a")?.style.left).toBe("100px");
		expect(tray("a")?.style.top).toBe("50px");
		expect(tray("a")?.querySelector("[data-slot=tray-header]")?.textContent).toContain("Tray a");
		expect(Number(tray("b")?.style.zIndex)).toBeGreaterThan(Number(tray("a")?.style.zIndex));
	});

	it("brings a window to the top from a press anywhere on it", () => {
		const seen: Seen = [];
		mount({ initial: state, seen });
		pointer(inTray("a", "[data-count]"), "pointerdown", 0, 0);
		pointer(document.body, "pointerup", 0, 0);
		expect(seen.map((s) => s.change)).toEqual([{ kind: "focus", id: "a" }]);
		expect(Number(tray("a")?.style.zIndex)).toBeGreaterThan(Number(tray("b")?.style.zIndex));
		pointer(inTray("a", "[data-count]"), "pointerdown", 0, 0);
		pointer(document.body, "pointerup", 0, 0);
		expect(seen).toHaveLength(1);
	});

	it("moves by its header, lifted while carried, stored where it is let go", async () => {
		const seen: Seen = [];
		mount({ initial: state, seen });
		const head = tray("a")?.querySelector<HTMLElement>("[data-slot=tray-header]") ?? null;
		expect(head?.className).toContain("cursor-grab");
		pointer(head, "pointerdown", 10, 10);
		pointer(document.body, "pointermove", 60, 30);
		await frame();
		expect(tray("a")?.style.left).toBe("150px");
		expect(tray("a")?.style.top).toBe("70px");
		expect(tray("a")?.hasAttribute("data-dragging")).toBe(true);
		expect(document.body.style.cursor).toBe("grabbing");
		pointer(document.body, "pointerup", 60, 30);
		expect(seen.at(-1)?.change).toEqual({
			kind: "move",
			id: "a",
			point: { corner: "top-left", x: 150, y: 70 },
		});
		expect(tray("a")?.hasAttribute("data-dragging")).toBe(false);
	});

	it("is a press, not a move, under the slop, and never moves from a header button", async () => {
		const seen: Seen = [];
		mount({ initial: state, seen });
		const head = tray("b")?.querySelector<HTMLElement>("[data-slot=tray-header]") ?? null;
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

	it("snaps a drag to the box's edges, drawing nothing for it", async () => {
		const seen: Seen = [];
		mount({ initial: state, seen });
		const head = tray("a")?.querySelector<HTMLElement>("[data-slot=tray-header]") ?? null;
		pointer(head, "pointerdown", 100, 100);
		pointer(document.body, "pointermove", 10, 100);
		await frame();
		expect(tray("a")?.style.left).toBe("8px");
		// The snap is felt, not shown: no guide line.
		expect(q("[data-slot=tray-guide]")).toBeNull();
		pointer(document.body, "pointerup", 10, 100);
		expect(seen.at(-1)?.change).toEqual({
			kind: "move",
			id: "a",
			point: { corner: "top-left", x: 8, y: 50 },
		});
	});

	it("moves by the arrows on its focused header, a big step with Shift", () => {
		const seen: Seen = [];
		mount({ initial: state, seen });
		const head = tray("a")?.querySelector<HTMLElement>("[data-slot=tray-header]") ?? null;
		expect(head?.tabIndex).toBe(0);
		expect(head?.getAttribute("aria-label")).toBe("Move Tray a");
		key(head, "ArrowRight");
		expect(seen.at(-1)?.change).toEqual({
			kind: "move",
			id: "a",
			point: { corner: "top-left", x: 116, y: 50 },
		});
		act(() => {
			head?.dispatchEvent(
				new KeyboardEvent("keydown", { key: "ArrowDown", shiftKey: true, bubbles: true }),
			);
		});
		expect(seen.at(-1)?.change).toEqual({
			kind: "move",
			id: "a",
			point: { corner: "top-left", x: 116, y: 114 },
		});
		// Not from a button inside it.
		const before = seen.length;
		key(actionOf("a", "test-toggle"), "ArrowRight");
		expect(seen).toHaveLength(before);
	});

	it("resizes from every edge and corner, a left or top one moving it", async () => {
		const seen: Seen = [];
		mount({ initial: state, seen });
		const edges = [...(tray("a")?.querySelectorAll<HTMLElement>("[role=separator]") ?? [])];
		expect(edges.map((e) => e.dataset.edge)).toEqual([
			"top",
			"right",
			"bottom",
			"left",
			"top-left",
			"top-right",
			"bottom-left",
			"bottom-right",
		]);
		key(q("[data-edge=top-left]"), "ArrowUp");
		expect(seen.at(-1)?.change).toEqual({
			kind: "resize",
			id: "a",
			size: { width: 300, height: 216 },
			place: { corner: "top-left", x: 100, y: 34 },
		});
		pointer(q("[data-edge=bottom-right]"), "pointerdown", 100, 100);
		pointer(document.body, "pointermove", 140, 130);
		await frame();
		expect(tray("a")?.style.width).toBe("340px");
		expect(tray("a")?.style.height).toBe("246px");
		expect(document.body.style.cursor).toBe("nwse-resize");
		pointer(document.body, "pointerup", 140, 130);
		expect(seen.at(-1)?.change).toEqual({
			kind: "resize",
			id: "a",
			size: { width: 340, height: 246 },
		});
	});

	it("drops a move whose window shuts mid-gesture, and the next one works", async () => {
		const seen: Seen = [];
		let trays: ReturnType<typeof useTrayStack>[2] | null = null;
		mount({ initial: state, seen, expose: (f) => (trays = f) });
		const head = () => tray("a")?.querySelector<HTMLElement>("[data-slot=tray-header]") ?? null;
		pointer(head(), "pointerdown", 10, 10);
		pointer(document.body, "pointermove", 60, 30);
		await frame();
		act(() => trays?.toggle("a"));
		pointer(document.body, "pointerup", 60, 30);
		expect(seen.filter((s) => s.change.kind === "move")).toEqual([]);
		expect(document.body.style.cursor).toBe("");
		act(() => trays?.toggle("a"));
		pointer(head(), "pointerdown", 10, 10);
		pointer(document.body, "pointermove", 20, 10);
		await frame();
		pointer(document.body, "pointerup", 20, 10);
		expect(seen.at(-1)?.change).toEqual({
			kind: "move",
			id: "a",
			point: { corner: "top-left", x: 110, y: 50 },
		});
	});
});

describe("TrayStack bounds", () => {
	// A 1440 x 900 stack, a docked box right of a 260 strip, measured.
	function measured() {
		vi.stubGlobal(
			"ResizeObserver",
			class {
				observe() {}
				disconnect() {}
			},
		);
		vi.spyOn(HTMLElement.prototype, "getBoundingClientRect").mockImplementation(function (
			this: HTMLElement,
		) {
			const box = (x: number, w: number) => new DOMRect(x, 0, w, 900);
			if (this.dataset.slot === "tray-stack") return box(0, 1440);
			if (this.id === "docked") return box(260, 1180);
			// In bottom the bar and the windows draw in a box over the docked one.
			if (this.dataset.slot === "tray-frame" && this.style.width) return box(260, 1180);
			if (this.dataset.slot === "tray-frame") return box(0, 1440);
			if (this.id === "strip") return box(0, 260);
			// The bar a margin off the docked box's corner, an item at its right end.
			if (this.dataset.slot === "tray-bar") return new DOMRect(1220, 842, 200, 38);
			if (this.dataset.slot === "tray-item") return new DOMRect(1300, 846, 80, 30);
			return box(0, 0);
		});
		const docked = document.createElement("div");
		docked.id = "docked";
		const strip = document.createElement("div");
		strip.id = "strip";
		document.body.append(docked, strip);
		return { docked, strip };
	}

	it("keeps the docked modes and the bar to the docked box, free windows to theirs", () => {
		const { docked } = measured();
		const bottoms: number[] = [];
		mount({
			initial: {
				order: ["a"],
				open: ["a"],
				sizes: { a: { width: 3000, height: 3000 } },
				bottomHeight: 3000,
			},
			bounds: { free: "parent", docked },
			onBottomInset: (n) => bottoms.push(n),
		});
		// Bottom: the bar and the windows in a clipping box over the docked one,
		// the bar a margin off its corner.
		const frameBox = q("[data-slot=tray-frame]");
		expect(frameBox?.style.left).toBe("260px");
		expect(frameBox?.style.width).toBe("1180px");
		expect(frameBox?.style.overflow).toBe("hidden");
		expect(frameBox?.contains(tray("a"))).toBe(true);
		expect(frameBox?.contains(bar())).toBe(true);
		expect(bar()?.style.right).toBe(`${TRAY_MARGIN}px`);
		expect(bar()?.style.bottom).toBe(`${TRAY_MARGIN}px`);
		// Half the docked box's width, 60% of its height.
		expect(tray("a")?.style.width).toBe("590px");
		expect(tray("a")?.style.height).toBe("540px");
		expect(bottoms.at(-1)).toBe(540 + TRAY_GAP + TRAY_BAR + TRAY_MARGIN);
		remount({
			initial: {
				mode: "free",
				order: ["a"],
				open: ["a"],
				sizes: { a: { width: 3000, height: 3000 } },
			},
			bounds: { free: "parent", docked },
		});
		// Free: the whole box, over the strip, in a box held fixed over it
		// that clips what runs off it, so nothing around it scrolls.
		const freeBox = q("[data-slot=tray-frame]");
		expect(freeBox?.style.position).toBe("fixed");
		expect(freeBox?.style.overflow).toBe("clip");
		expect([freeBox?.style.left, freeBox?.style.top, freeBox?.style.width]).toEqual([
			"0px",
			"0px",
			"1440px",
		]);
		expect(bar()?.style.maxWidth).toBe(`${1180 - 2 * TRAY_MARGIN}px`);
		expect(tray("a")?.style.left).toBe("0px");
		expect(tray("a")?.style.width).toBe("1440px");
		expect(bottoms.at(-1)).toBe(540 + TRAY_GAP + TRAY_BAR + TRAY_MARGIN);
	});

	it("lays the bottom windows out as one strip on their items, following the row's scroll, clipped", async () => {
		vi.stubGlobal(
			"ResizeObserver",
			class {
				observe() {}
				disconnect() {}
			},
		);
		// The items as the bar lays them out, left and right in the layer's
		// px: a and c open, side by side, the row scrolled by `scroll`.
		let scroll = 0;
		const at: Record<string, [number, number]> = { b: [300, 380], a: [384, 784], c: [788, 1088] };
		vi.spyOn(HTMLElement.prototype, "getBoundingClientRect").mockImplementation(function (
			this: HTMLElement,
		) {
			if (this.dataset.slot === "tray-stack") return new DOMRect(0, 0, 1440, 900);
			if (this.dataset.slot === "tray-frame") return new DOMRect(0, 0, 1440, 900);
			if (this.dataset.slot === "tray-bar") return new DOMRect(296, 842, 1124, 38);
			const id = this.dataset.trayItem;
			if (this.dataset.slot === "tray-item" && id && at[id]) {
				const [l, r] = at[id];
				return new DOMRect(l - scroll, 846, r - l, 30);
			}
			return new DOMRect(0, 0, 0, 0);
		});
		mount({
			initial: {
				order: ["a", "b", "c"],
				open: ["a", "c"],
				sizes: { a: { width: 400, height: 300 }, c: { width: 300, height: 300 } },
				bottomHeight: 300,
			},
		});
		const span = (id: string) => {
			const s = tray(id)?.style;
			const right = 1440 - Number.parseFloat(s?.right ?? "0");
			return [right - Number.parseFloat(s?.width ?? "0"), right];
		};
		// Each window stands on its item, as wide: side by side, never overlapping.
		expect(span("a")).toEqual([384, 784]);
		expect(span("c")).toEqual([788, 1088]);
		expect(span("a")[1]).toBeLessThanOrEqual(span("c")[0]);
		expect(tray("a")?.style.bottom).toBe(tray("c")?.style.bottom);
		// The strip and the bar draw in one box that clips them at its edges.
		const frameBox = q("[data-slot=tray-frame]");
		expect(frameBox?.style.overflow).toBe("hidden");
		expect(frameBox?.contains(tray("a"))).toBe(true);
		expect(frameBox?.contains(bar())).toBe(true);
		// Past the room the row scrolls, and the strip follows it.
		expect(q("[data-slot=tray-bar-items]")?.className).toContain("overflow-x-auto");
		scroll = 200;
		act(() => {
			q("[data-slot=tray-bar-items]")?.dispatchEvent(new Event("scroll"));
		});
		await frame();
		expect(span("a")).toEqual([184, 584]);
		expect(span("c")).toEqual([588, 888]);
	});

	it("caps the side panel at half the docked box", () => {
		const { docked } = measured();
		mount({
			initial: { mode: "side", order: ["a"], side: "a", sideWidth: 2000 },
			bounds: { docked },
		});
		expect(tray("a")?.style.width).toBe("590px");
		expect(q("[data-slot=tray-side-resize]")?.getAttribute("aria-valuemax")).toBe("590");
	});

	it("snaps a free drag to the edges of an element the app names", async () => {
		const { docked, strip } = measured();
		const seen: Seen = [];
		mount({
			initial: {
				mode: "free",
				order: ["a"],
				open: ["a"],
				sizes: { a: { width: 300, height: 200 } },
				positions: { a: { corner: "top-left", x: 500, y: 100 } },
			},
			bounds: { free: "parent", docked },
			snapTo: [strip],
			seen,
		});
		const head = tray("a")?.querySelector<HTMLElement>("[data-slot=tray-header]") ?? null;
		pointer(head, "pointerdown", 500, 100);
		pointer(document.body, "pointermove", 500 - 228, 100);
		await frame();
		expect(tray("a")?.style.left).toBe(`${260 + 8}px`);
		pointer(document.body, "pointerup", 500 - 228, 100);
		expect(seen.at(-1)?.change).toEqual({
			kind: "move",
			id: "a",
			point: { corner: "top-left", x: 268, y: 100 },
		});
	});
});

describe("TrayStack focus", () => {
	it("moves focus into a window that opens, but not when a saved stack mounts", () => {
		let trays: ReturnType<typeof useTrayStack>[2] | null = null;
		mount({ initial: { order: ["a"], open: ["a"] }, expose: (f) => (trays = f) });
		expect(document.activeElement).toBe(document.body);
		const outside = q<HTMLButtonElement>("[data-outside]");
		act(() => outside?.focus());
		act(() => {
			trays?.open("b");
		});
		expect(document.activeElement).toBe(tray("b"));
	});

	it("moves focus into a tray the app draws only once it opens", () => {
		let trays: ReturnType<typeof useTrayStack>[2] | null = null;
		mount({ initial: { order: ["a"] }, onlyOpen: true, expose: (f) => (trays = f) });
		act(() => {
			trays?.open("b");
		});
		expect(open("b")).toBe(true);
		expect(document.activeElement).toBe(tray("b"));
	});

	it("hands focus to the item of a window that shut under it", () => {
		let trays: ReturnType<typeof useTrayStack>[2] | null = null;
		mount({ initial: { order: ["a", "b"], open: ["a"] }, expose: (f) => (trays = f) });
		act(() => inTray("a", "[data-count]")?.focus());
		act(() => trays?.toggle("a"));
		expect(document.activeElement).toBe(itemButton("a"));
	});

	it("hands focus to the window in front when its tray closes", () => {
		let trays: ReturnType<typeof useTrayStack>[2] | null = null;
		mount({ initial: { mode: "free", order: [] }, onlyOpen: true, expose: (f) => (trays = f) });
		act(() => {
			trays?.open("a");
		});
		act(() => {
			trays?.open("b");
		});
		expect(document.activeElement).toBe(tray("b"));
		click(actionOf("b", "tray-close"));
		expect(document.activeElement).toBe(tray("a"));
	});

	it("gives focus back where it came from when the last tray closes", () => {
		let trays: ReturnType<typeof useTrayStack>[2] | null = null;
		mount({ initial: { mode: "free", order: [] }, onlyOpen: true, expose: (f) => (trays = f) });
		const outside = q<HTMLButtonElement>("[data-outside]");
		act(() => outside?.focus());
		act(() => {
			trays?.open("a");
		});
		expect(document.activeElement).toBe(tray("a"));
		click(actionOf("a", "tray-close"));
		expect(document.activeElement).toBe(outside);
	});

	it("sends focus back from close all", () => {
		let trays: ReturnType<typeof useTrayStack>[2] | null = null;
		mount({ initial: {}, expose: (f) => (trays = f) });
		const outside = q<HTMLButtonElement>("[data-outside]");
		act(() => outside?.focus());
		act(() => {
			trays?.open("a");
		});
		act(() => closeAll()?.focus());
		click(closeAll());
		expect(document.activeElement).toBe(outside);
	});

	it("drops a focus move still waiting once focus goes elsewhere", () => {
		let trays: ReturnType<typeof useTrayStack>[2] | null = null;
		const props: HarnessProps = { initial: { order: ["a"] }, expose: (f) => (trays = f) };
		mount(props);
		// "z" is opened before the app draws it: the move into it waits.
		act(() => {
			trays?.open("z");
		});
		const outside = q<HTMLButtonElement>("[data-outside]");
		act(() => outside?.focus());
		act(() => root.render(<Harness {...props} ids={["a", "b", "c", "z"]} />));
		expect(open("z")).toBe(true);
		expect(document.activeElement).toBe(outside);
	});

	it("moves focus into a tray opened from an app menu item, not back to its trigger", async () => {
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
		expect(tray("c")?.contains(document.activeElement)).toBe(true);
		// The user's own move out is never taken back.
		act(() => {
			document.dispatchEvent(new PointerEvent("pointerdown", { bubbles: true }));
			trigger?.focus();
		});
		expect(document.activeElement).toBe(trigger);
	});

	it("keeps each tray's header actions' state across a switch of the panel", () => {
		mount({ initial: { mode: "side", order: ["a", "b"], side: "a" } });
		click(actionOf("a", "test-toggle"));
		expect(actionOf("a", "test-toggle")?.getAttribute("aria-pressed")).toBe("true");
		click(itemButton("b"));
		click(itemButton("a"));
		expect(actionOf("a", "test-toggle")?.getAttribute("aria-pressed")).toBe("true");
		expect(toggleMounts).toEqual({ a: 1, b: 1, c: 1 });
	});
});

describe("TrayStack on touch", () => {
	it("is a sheet with the tab bar as its header: no bar, no modes, no handles", () => {
		mount({ initial: { mode: "free", order: ["a", "b"], open: ["a", "b"] }, touch: true });
		const sheet = q("[data-slot=tray-sheet]");
		expect(sheet?.dataset.state).toBe("open");
		expect(sheet?.querySelector("[data-slot=tray-header] [data-slot=tray-tabs]")).not.toBeNull();
		for (const slot of [
			"tray-bar",
			"tray-side",
			"tray-resize",
			"tray-resize-x",
			"tray-resize-y",
			"tray-menu",
		]) {
			expect(q(`[data-slot=${slot}]`)).toBeNull();
		}
		expect(tabs()).toEqual(["a", "b"]);
		expect(action("tray-minimize")).not.toBeNull();
		expect(action("tray-close")).not.toBeNull();
	});

	it("shades to its header and back from a tab, every tray mounted", () => {
		mount({ initial: { order: ["a", "b"] }, touch: true });
		click(inTray("b", "[data-count]"));
		click(action("tray-minimize"));
		const sheet = q("[data-slot=tray-sheet]");
		expect(sheet?.dataset.state).toBe("minimized");
		expect(sheet?.hasAttribute("inert")).toBe(false);
		expect(q("[data-slot=tray-body]")?.hasAttribute("inert")).toBe(true);
		expect(tabs()).toEqual(["a", "b"]);
		click(tabButton("a"));
		expect(sheet?.dataset.state).toBe("open");
		expect(tray("a")?.dataset.state).toBe("front");
		expect(inTray("b", "[data-count]")?.textContent).toBe("b 1");
		expect(mounts).toEqual({ a: 1, b: 1, c: 1 });
	});

	it("draws tabs behind as named icons and the front one with its title", () => {
		mount({ initial: { order: ["a", "b", "c"] }, touch: true });
		expect(header()?.className).toContain("h-13");
		for (const id of ["a", "b"]) {
			expect(tabButton(id)?.querySelector(".sr-only")?.textContent).toBe(`Tray ${id}`);
			expect(tabButton(id)?.getAttribute("aria-selected")).toBe("false");
		}
		const front = tabButton("c");
		expect(front?.getAttribute("aria-selected")).toBe("true");
		expect(front?.querySelector(".truncate")?.textContent).toBe("Tray c");
		expect(front?.className).toContain("text-lg");
		click(tabButton("a"));
		expect(tabButton("a")?.querySelector(".truncate")?.textContent).toBe("Tray a");
		expect(tray("a")?.dataset.state).toBe("front");
	});

	it("dims a locked tab, which brings nothing forward", () => {
		const seen: Seen = [];
		mount({ initial: { order: ["a", "b"] }, touch: true, seen, locked: { a: "Open in main" } });
		expect(q(`${LIVE_TAB}[data-tray-tab="a"]`)?.className).toContain("opacity-50");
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
		const trigger = action("tray-menu");
		expect(trigger).not.toBeNull();
		expect(trigger?.className).toContain("size-11");
	});
});

describe("TrayStack on touch, the mini player", () => {
	const sheet = () => q("[data-slot=tray-sheet]");
	const handle = () => q("[data-slot=tray-sheet-handle]");

	it("minimizes from its button and restores from it, the body kept", () => {
		const seen: Seen = [];
		mount({ initial: { order: ["a", "b"] }, touch: true, seen });
		click(inTray("b", "[data-count]"));
		expect(action("tray-minimize")?.getAttribute("aria-label")).toBe("Minimize");
		click(action("tray-minimize"));
		expect(sheet()?.dataset.state).toBe("minimized");
		expect(action("tray-minimize")?.getAttribute("aria-label")).toBe("Restore");
		click(action("tray-minimize"));
		expect(sheet()?.dataset.state).toBe("open");
		expect(seen.map((x) => x.change)).toEqual([{ kind: "minimize" }, { kind: "restore", id: "b" }]);
		expect(inTray("b", "[data-count]")?.textContent).toBe("b 1");
		expect(mounts).toEqual({ a: 1, b: 1, c: 1 });
	});

	it("restores from a tap on the handle, and a tap while open does nothing", () => {
		const seen: Seen = [];
		mount({ initial: { order: ["a", "b"] }, touch: true, seen });
		click(handle());
		expect(seen).toEqual([]);
		click(action("tray-minimize"));
		click(handle());
		expect(sheet()?.dataset.state).toBe("open");
		expect(seen.map((x) => x.change)).toEqual([{ kind: "minimize" }, { kind: "restore", id: "b" }]);
	});

	it("restores from a tab tap with that tab in front", () => {
		mount({ initial: { order: ["a", "b"], minimized: true }, touch: true });
		expect(sheet()?.dataset.state).toBe("minimized");
		click(tabButton("a"));
		expect(sheet()?.dataset.state).toBe("open");
		expect(tray("a")?.dataset.state).toBe("front");
		expect(tray("a")?.hasAttribute("inert")).toBe(false);
	});

	it("draws its own minimize when the front tray's header has none", () => {
		const seen: Seen = [];
		mount({ initial: { order: ["a", "b"] }, touch: true, seen, noMinimize: true });
		const own = action("tray-minimize");
		expect(own?.hasAttribute("data-default")).toBe(true);
		click(own);
		expect(sheet()?.dataset.state).toBe("minimized");
		click(action("tray-minimize"));
		expect(seen.map((x) => x.change)).toEqual([{ kind: "minimize" }, { kind: "restore", id: "b" }]);
	});

	it("hands focus to the front tab on a minimize from inside", () => {
		mount({ initial: { order: ["a", "b"] }, touch: true });
		act(() => action("tray-minimize")?.focus());
		click(action("tray-minimize"));
		expect(document.activeElement).toBe(tabButton("b"));
	});

	it("stands on the frame's bottom edge, the mini player showing the bar alone", () => {
		mount({ initial: { order: ["a"] }, touch: true });
		expect(sheet()?.className).toContain("var(--frame-bottom,env(safe-area-inset-bottom))");
		click(action("tray-minimize"));
		expect(sheet()?.className).toContain("translate-y-[calc(100%-var(--tray-bar))]");
		expect(sheet()?.style.getPropertyValue("--tray-bar")).toBe("64px");
	});

	it("takes the swipe on the handle and the header, never the body", () => {
		mount({ initial: { order: ["a"] }, touch: true });
		const grip = q("[data-slot=tray-sheet-grip]");
		expect(grip?.contains(handle())).toBe(true);
		expect(grip?.contains(header())).toBe(true);
		expect(grip?.contains(q("[data-slot=tray-body]"))).toBe(false);
	});

	it("keeps the last tray drawn until the sheet's own slide ends", async () => {
		mount({ initial: { order: ["a"] }, touch: true, onlyOpen: true });
		const el = sheet();
		if (el) el.style.transitionDuration = "280ms";
		click(action("tray-close"));
		expect(el?.dataset.state).toBe("closed");
		await act(() => new Promise((r) => setTimeout(r, 100)));
		expect(tray("a")?.dataset.state).toBe("front");
		act(() => {
			el?.dispatchEvent(new Event("transitionend"));
		});
		expect(tray("a")).toBeNull();
	});
});

describe("useTrayStack", () => {
	it("starts from the initial state it is given, made whole", () => {
		let seen: TrayStackState | null = null;
		function Probe() {
			const [state] = useTrayStack({ initial: { mode: "free", order: ["a"], open: ["a", "z"] } });
			seen = state;
			return null;
		}
		act(() => root.render(<Probe />));
		expect(seen).toEqual(trayStackState({ mode: "free", order: ["a"], open: ["a"] }));
	});
});
