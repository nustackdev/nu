// Floating content keeps inside the window (../../lib/floating.ts). jsdom
// lays nothing out, so these check the contract rather than the geometry:
// every popper gets the shared edge margin, is capped to the room its popper
// measured, and has a scroller for what is past the cap (the list, not the
// head, where there is a head). Submenus are portalled out of their parent,
// so its scroller never clips them. The anchor tip, placed by hand, flips
// under its anchor when there is no room above.
//
// Radix keeps placement props to itself (they go to floating-ui, never the
// DOM), so the primitives' contents are wrapped to record what they get.

import * as React from "react";
import { act } from "react";
import { createRoot, type Root } from "react-dom/client";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { FLOAT_EDGE } from "../../lib/floating";
import {
	Combobox,
	ComboboxContent,
	ComboboxInput,
	ComboboxItem,
	ComboboxList,
	ComboboxTrigger,
} from "../choice/combobox";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "../choice/select";
import { AnchorTip } from "../data/anchor-tip";
import { IconPickerContent } from "../pickers/icon-picker";
import {
	ContextMenu,
	ContextMenuContent,
	ContextMenuItem,
	ContextMenuSub,
	ContextMenuSubContent,
	ContextMenuSubTrigger,
	ContextMenuTrigger,
} from "./context-menu";
import {
	DropdownMenu,
	DropdownMenuContent,
	DropdownMenuItem,
	DropdownMenuSub,
	DropdownMenuSubContent,
	DropdownMenuSubTrigger,
	DropdownMenuTrigger,
} from "./dropdown-menu";
import { Popover, PopoverContent, PopoverTrigger } from "./popover";
import { Tooltip, TooltipContent, TooltipProvider, TooltipTrigger } from "./tooltip";

// What each wrapped content part was given, by its data-slot.
const seen = vi.hoisted(() => new Map<string, Record<string, unknown>>());

vi.mock("radix-ui", async (importOriginal) => {
	const orig = await importOriginal<typeof import("radix-ui")>();
	// biome-ignore lint/suspicious/noExplicitAny: wraps any Radix content part.
	const record = (Part: any, name: string) =>
		// biome-ignore lint/suspicious/noExplicitAny: passes the props through untouched.
		React.forwardRef((props: any, ref) => {
			seen.set(props["data-slot"] ?? name, props);
			return React.createElement(Part, { ...props, ref });
		});
	return {
		...orig,
		Popover: { ...orig.Popover, Content: record(orig.Popover.Content, "popover") },
		DropdownMenu: {
			...orig.DropdownMenu,
			Content: record(orig.DropdownMenu.Content, "dropdown"),
			SubContent: record(orig.DropdownMenu.SubContent, "dropdown-sub"),
		},
		ContextMenu: {
			...orig.ContextMenu,
			Content: record(orig.ContextMenu.Content, "context"),
			SubContent: record(orig.ContextMenu.SubContent, "context-sub"),
		},
		Select: { ...orig.Select, Content: record(orig.Select.Content, "select") },
		Tooltip: { ...orig.Tooltip, Content: record(orig.Tooltip.Content, "tooltip") },
	};
});

(globalThis as unknown as { IS_REACT_ACT_ENVIRONMENT: boolean }).IS_REACT_ACT_ENVIRONMENT = true;

vi.mock("unicode-emoji-json/data-by-group.json", () => ({ default: [] }));

let host: HTMLDivElement;
let root: Root;

beforeEach(() => {
	seen.clear();
	host = document.createElement("div");
	document.body.appendChild(host);
	root = createRoot(host);
	vi.stubGlobal(
		"ResizeObserver",
		class {
			observe() {}
			unobserve() {}
			disconnect() {}
		},
	);
	// Radix Select scrolls the picked item into view; jsdom has no scrolling.
	Element.prototype.scrollIntoView ??= () => {};
	Element.prototype.hasPointerCapture ??= () => false;
});

afterEach(() => {
	act(() => root.unmount());
	host.remove();
	document.body.innerHTML = "";
	vi.unstubAllGlobals();
});

const q = (sel: string) => document.querySelector<HTMLElement>(sel);
const render = (node: React.ReactNode) => act(() => root.render(node));
const CAP_H = "max-h-(--radix-popper-available-height)";
const CAP_W = "max-w-(--radix-popper-available-width)";

/** Content is capped to the room on its side, both ways. */
function expectCapped(el: HTMLElement | null) {
	expect(el).not.toBeNull();
	expect(el?.className).toContain(CAP_H);
	expect(el?.className).toContain(CAP_W);
}

function expectScrolls(el: HTMLElement | null, axis: "y" | "both" = "y") {
	const cls = el?.className.split(/\s+/) ?? [];
	if (axis === "both") expect(cls).toContain("overflow-auto");
	else expect(cls).toEqual(expect.arrayContaining(["overflow-y-auto", "overflow-x-hidden"]));
	expect(cls).toContain("scrollbar-thin");
}

const rows = Array.from({ length: 40 }, (_, i) => `Row ${i + 1}`);

describe("Popover", () => {
	it("keeps the edge margin, caps and scrolls", () => {
		render(
			<Popover open>
				<PopoverTrigger>Open</PopoverTrigger>
				<PopoverContent>Body</PopoverContent>
			</Popover>,
		);
		expect(seen.get("popover-content")?.collisionPadding).toBe(FLOAT_EDGE);
		expectCapped(q('[data-slot="popover-content"]'));
		expectScrolls(q('[data-slot="popover-content"]'), "both");
	});

	it("lets the caller's margin and cap win", () => {
		render(
			<Popover open>
				<PopoverTrigger>Open</PopoverTrigger>
				<PopoverContent collisionPadding={12} className="max-h-40">
					Body
				</PopoverContent>
			</Popover>,
		);
		expect(seen.get("popover-content")?.collisionPadding).toBe(12);
		const cls = q('[data-slot="popover-content"]')?.className ?? "";
		expect(cls).toContain("max-h-40");
		expect(cls).not.toContain(CAP_H);
	});
});

describe("DropdownMenu", () => {
	it("caps the menu and its submenu, the submenu portalled out of the menu", () => {
		render(
			<DropdownMenu open>
				<DropdownMenuTrigger>Open</DropdownMenuTrigger>
				<DropdownMenuContent>
					{rows.map((r) => (
						<DropdownMenuItem key={r}>{r}</DropdownMenuItem>
					))}
					<DropdownMenuSub open>
						<DropdownMenuSubTrigger>More</DropdownMenuSubTrigger>
						<DropdownMenuSubContent>
							<DropdownMenuItem>Deep</DropdownMenuItem>
						</DropdownMenuSubContent>
					</DropdownMenuSub>
				</DropdownMenuContent>
			</DropdownMenu>,
		);
		const menu = q('[data-slot="dropdown-menu-content"]');
		const sub = q('[data-slot="dropdown-menu-sub-content"]');
		expect(seen.get("dropdown-menu-content")?.collisionPadding).toBe(FLOAT_EDGE);
		expect(seen.get("dropdown-menu-sub-content")?.collisionPadding).toBe(FLOAT_EDGE);
		expectCapped(menu);
		expectScrolls(menu);
		expectCapped(sub);
		expectScrolls(sub);
		expect(menu?.contains(sub ?? null)).toBe(false);
	});
});

describe("ContextMenu", () => {
	it("caps the menu and its submenu, the submenu portalled out of the menu", () => {
		render(
			<ContextMenu>
				<ContextMenuTrigger data-testid="area">Area</ContextMenuTrigger>
				<ContextMenuContent>
					{rows.map((r) => (
						<ContextMenuItem key={r}>{r}</ContextMenuItem>
					))}
					<ContextMenuSub open>
						<ContextMenuSubTrigger>More</ContextMenuSubTrigger>
						<ContextMenuSubContent>
							<ContextMenuItem>Deep</ContextMenuItem>
						</ContextMenuSubContent>
					</ContextMenuSub>
				</ContextMenuContent>
			</ContextMenu>,
		);
		act(() => {
			q('[data-testid="area"]')?.dispatchEvent(
				new MouseEvent("contextmenu", { bubbles: true, clientX: 5, clientY: 5 }),
			);
		});
		const menu = q('[data-slot="context-menu-content"]');
		const sub = q('[data-slot="context-menu-sub-content"]');
		expect(seen.get("context-menu-content")?.collisionPadding).toBe(FLOAT_EDGE);
		expect(seen.get("context-menu-sub-content")?.collisionPadding).toBe(FLOAT_EDGE);
		expectCapped(menu);
		expectScrolls(menu);
		expectCapped(sub);
		expect(menu?.contains(sub ?? null)).toBe(false);
	});
});

describe("Select", () => {
	it("caps the list in popper mode, the viewport scrolling", () => {
		render(
			<Select open defaultValue="Row 1">
				<SelectTrigger>
					<SelectValue />
				</SelectTrigger>
				<SelectContent>
					{rows.map((r) => (
						<SelectItem key={r} value={r}>
							{r}
						</SelectItem>
					))}
				</SelectContent>
			</Select>,
		);
		expect(seen.get("select-content")?.collisionPadding).toBe(FLOAT_EDGE);
		expectCapped(q('[data-slot="select-content"]'));
		// Radix's viewport is the scroller (flex: 1, overflow auto).
		expect(q("[data-radix-select-viewport]")).not.toBeNull();
	});
});

describe("Combobox", () => {
	it("caps the surface, the search field stays and the list scrolls", () => {
		render(
			<Combobox open>
				<ComboboxTrigger>Pick</ComboboxTrigger>
				<ComboboxContent>
					<ComboboxInput placeholder="Search" />
					<ComboboxList>
						{rows.map((r) => (
							<ComboboxItem key={r} value={r}>
								{r}
							</ComboboxItem>
						))}
					</ComboboxList>
				</ComboboxContent>
			</Combobox>,
		);
		const content = q('[data-slot="combobox-content"]');
		const list = q('[data-slot="combobox-list"]');
		expect(seen.get("combobox-content")?.collisionPadding).toBe(FLOAT_EDGE);
		expectCapped(content);
		expect(content?.className).toContain("flex-col");
		expect(list?.className).toContain("min-h-0");
		expectScrolls(list);
		expect(list?.contains(q('[data-slot="combobox-input"]'))).toBe(false);
	});
});

describe("Tooltip", () => {
	it("never grows past the room beside it", () => {
		render(
			<TooltipProvider>
				<Tooltip open>
					<TooltipTrigger>Hover</TooltipTrigger>
					<TooltipContent>A long hint</TooltipContent>
				</Tooltip>
			</TooltipProvider>,
		);
		const tip = q('[data-slot="tooltip-content"]');
		expect(seen.get("tooltip-content")?.collisionPadding).toBe(FLOAT_EDGE);
		expect(tip?.className).toContain("max-w-[min(20rem,var(--radix-popper-available-width))]");
		expect(tip?.className).toContain(CAP_H);
	});
});

describe("IconPicker", () => {
	it("caps the popover, tabs and search stay, the body scrolls", async () => {
		await act(async () => {
			root.render(
				<Popover open>
					<PopoverTrigger>Icon</PopoverTrigger>
					<IconPickerContent value="" onPick={() => {}} />
				</Popover>,
			);
			await new Promise((r) => setTimeout(r, 0));
		});
		const content = q('[data-slot="icon-picker-content"]');
		const body = q('[data-slot="icon-picker-body"]');
		expect(seen.get("icon-picker-content")?.collisionPadding).toBe(FLOAT_EDGE);
		expectCapped(content);
		expect(q('[data-slot="icon-picker"]')?.className).toContain("min-h-0");
		expect(body?.className).toContain("min-h-0");
		expectScrolls(body);
		expect(body?.contains(q('input[type="search"]'))).toBe(false);
	});
});

describe("AnchorTip", () => {
	const anchorAt = (top: number) => {
		const el = document.createElement("div");
		el.getBoundingClientRect = () =>
			({ left: 100, top, width: 20, height: 10, right: 120, bottom: top + 10 }) as DOMRect;
		document.body.appendChild(el);
		return el;
	};

	it("sits above its anchor when there is room", () => {
		render(
			<AnchorTip slot="tip" anchor={anchorAt(300)}>
				Hint
			</AnchorTip>,
		);
		const tip = q('[data-slot="tip"]');
		expect(tip?.dataset.side).toBe("top");
		expect(tip?.style.top).toBe("294px");
	});

	it("flips under its anchor at the top edge", () => {
		render(
			<AnchorTip slot="tip" anchor={anchorAt(4)}>
				Hint
			</AnchorTip>,
		);
		const tip = q('[data-slot="tip"]');
		expect(tip?.dataset.side).toBe("bottom");
		expect(tip?.style.top).toBe("20px");
		expect(tip?.className).not.toContain("-translate-y-full");
	});
});
