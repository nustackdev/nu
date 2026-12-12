// Content nodes over the real tree store: Text and Heading type,
// Link looks, EmptyState's icon and way out, Alert's dismiss,
// Waterfall's selection, Badge's brand tones and sizes, Separator's
// label align.

import { OPS, type TreeFrame } from "@nustackdev/ui-core";
import { act } from "react";
import { createRoot, type Root } from "react-dom/client";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { NodeView, tree } from "../../tree";
import "..";
import { clampLines } from "./text";

(globalThis as unknown as { IS_REACT_ACT_ENVIRONMENT: boolean }).IS_REACT_ACT_ENVIRONMENT = true;

let host: HTMLDivElement;
let root: Root;
let sent: TreeFrame[];

beforeEach(() => {
	host = document.createElement("div");
	document.body.appendChild(host);
	root = createRoot(host);
	sent = [];
	tree.getState().setSender((frame) => sent.push(frame));
});

afterEach(() => {
	act(() => root.unmount());
	host.remove();
	tree.getState().remove([]);
	tree.getState().setSender(null);
});

function mount(type: string, props: Record<string, unknown>) {
	tree.getState().write([["n", type, props]]);
	act(() => root.render(<NodeView path={["n"]} />));
}

function dispatch(op: string, payload: unknown) {
	act(() => tree.getState().dispatch({ op, ref: ["n"], payload }));
}

const slot = (name: string) => host.querySelector<HTMLElement>(`[data-slot=${name}]`);
const cls = (el: Element | null) => el?.className.split(/\s+/) ?? [];

describe("Text", () => {
	it("draws the defaults when no style prop is set", () => {
		mount("Text", { value: "hi" });
		const p = slot("text");
		expect(p?.tagName).toBe("P");
		expect(cls(p)).toEqual(expect.arrayContaining(["text-base", "text-text-primary"]));
	});

	it("takes tone, size, weight, mono and align", () => {
		mount("Text", {
			value: "v0.6",
			tone: "muted",
			size: "sm",
			weight: "semibold",
			mono: true,
			align: "center",
		});
		expect(cls(slot("text"))).toEqual(
			expect.arrayContaining([
				"text-text-muted",
				"text-sm",
				"font-semibold",
				"font-mono",
				"text-center",
				"w-full",
			]),
		);
	});

	it("reads an unknown tone as primary and end as end", () => {
		mount("Text", { value: "x", tone: "loud", align: "end" });
		expect(cls(slot("text"))).toEqual(expect.arrayContaining(["text-text-primary", "text-end"]));
	});

	it("keeps the style it had through a value write", () => {
		mount("Text", { value: "a", tone: "accent" });
		dispatch(OPS.write, { value: "b" });
		expect(slot("text")?.textContent).toBe("b");
		expect(cls(slot("text"))).toContain("text-accent-text");
		dispatch(OPS.write, { tone: "danger" });
		expect(cls(slot("text"))).toContain("text-status-danger");
	});

	it("clamps to one line with an ellipsis, or to n lines", () => {
		mount("Text", { value: "long", lines: 1 });
		expect(cls(slot("text"))).toEqual(
			expect.arrayContaining(["text-ellipsis", "whitespace-nowrap"]),
		);
		expect(cls(slot("text"))).not.toContain("whitespace-pre-wrap");
		expect(clampLines(3).style?.WebkitLineClamp).toBe(3);
		expect(clampLines(0)).toEqual({});
	});

	it("is a bare run in a Line, carrying only what it sets", () => {
		tree.getState().write([
			["n", "Line", {}],
			["t", "Text", { value: "run", tone: "muted" }],
		]);
		tree.getState().write([
			["n", "Line", {}],
			["u", "Text", { value: "plain" }],
		]);
		act(() => root.render(<NodeView path={["n"]} />));
		const [muted, plain] = host.querySelectorAll<HTMLElement>("span[data-slot=text]");
		expect(muted.className).toBe("text-text-muted");
		expect(plain.className).toBe("");
	});
});

describe("Text write", () => {
	it("merges an object and drops a bare value", () => {
		mount("Text", { value: "a" });
		dispatch(OPS.write, { value: "b", tone: "muted" });
		expect(slot("text")?.textContent).toBe("b");
		dispatch(OPS.write, "c");
		expect(slot("text")?.textContent).toBe("b");
	});
});

describe("Heading", () => {
	it("takes the level's size by default and display apart from the tag", () => {
		mount("Heading", { label: "Plans", level: 2 });
		expect(cls(slot("heading"))).toContain("text-2xl");
		dispatch(OPS.write, { size: "display", level: 1 });
		const h = slot("heading");
		expect(h?.tagName).toBe("H1");
		expect(cls(h)).toEqual(expect.arrayContaining(["text-display", "font-bold"]));
	});

	it("keeps the display size under a tone", () => {
		mount("Heading", { label: "Hero", size: "display", tone: "secondary" });
		expect(cls(slot("heading"))).toEqual(
			expect.arrayContaining(["text-display", "text-text-secondary"]),
		);
	});

	it("reads muted as primary: muted ink is for labels and hints", () => {
		mount("Heading", { label: "Quiet", tone: "muted" });
		expect(cls(slot("heading"))).not.toContain("text-text-muted");
	});

	it("groups an eyebrow and a subtitle with the heading, sharing its align", () => {
		mount("Heading", {
			label: "Pricing",
			eyebrow: "Plans",
			subtitle: "Pick one",
			align: "center",
		});
		const group = slot("heading-group");
		expect(group?.tagName).toBe("HGROUP");
		expect(cls(group)).toContain("text-center");
		expect(slot("heading-eyebrow")?.textContent).toBe("Plans");
		expect(slot("heading-subtitle")?.textContent).toBe("Pick one");
	});

	it("reads start and takes an object write only", () => {
		mount("Heading", { label: "a", align: "start" });
		expect(cls(slot("heading"))).toContain("text-start");
		dispatch(OPS.write, { label: "b" });
		expect(slot("heading")?.textContent).toBe("b");
		dispatch(OPS.write, "c");
		expect(slot("heading")?.textContent).toBe("b");
	});
});

describe("Link", () => {
	it("is a text link with the hand cursor by default", () => {
		mount("Link", { href: "/docs", label: "Docs" });
		const a = slot("link");
		expect(a?.getAttribute("data-variant")).toBe("text");
		expect(cls(a)).toEqual(expect.arrayContaining(["text-accent-2", "cursor-pointer"]));
	});

	it("draws a muted link in the secondary ink", () => {
		mount("Link", { href: "/a", label: "a", variant: "muted" });
		expect(cls(slot("link"))).toContain("text-text-secondary");
	});

	it("has no button looks: a button variant draws as a text link", () => {
		mount("Link", { href: "/start", label: "Start", variant: "button", size: "lg" });
		const a = slot("link");
		expect(a?.tagName).toBe("A");
		expect(a?.getAttribute("href")).toBe("/start");
		expect(a?.getAttribute("data-variant")).toBe("text");
		expect(cls(a)).toContain("text-accent-2");
		expect(cls(a)).not.toContain("bg-accent");
	});

	it("draws a leading icon and a trailing arrow in place of the external glyph", () => {
		mount("Link", {
			href: "https://example.com",
			label: "Out",
			icon: "sparkles",
			arrow: true,
			target: "_blank",
		});
		const svgs = [...(slot("link")?.querySelectorAll("svg") ?? [])];
		expect(svgs.map((s) => s.classList.contains("lucide-arrow-right"))).toEqual([false, true]);
		expect(slot("link")?.querySelector(".lucide-external-link")).toBeNull();
	});
});

describe("EmptyState", () => {
	it("draws the icon and a way out that sends action", () => {
		mount("EmptyState", { label: "No planes", icon: "folder", action: "New plane" });
		const empty = slot("empty-state");
		expect(empty?.querySelector("svg")).not.toBeNull();
		const btn = slot("button");
		expect(btn?.tagName).toBe("BUTTON");
		expect(btn?.textContent).toBe("New plane");
		act(() => btn?.click());
		expect(sent).toEqual([{ op: OPS.notify, ref: ["n"], payload: { event: "action" } }]);
	});

	it("makes the way out a link with an href", () => {
		mount("EmptyState", { label: "None", action: "Docs", action_href: "/docs" });
		const a = slot("button");
		expect(a?.tagName).toBe("A");
		expect(a?.getAttribute("href")).toBe("/docs");
	});

	it("draws no button without an action", () => {
		mount("EmptyState", { label: "None" });
		expect(slot("button")).toBeNull();
	});
});

describe("Alert", () => {
	it("sends dismiss from its X", () => {
		mount("Alert", { title: "Saved", dismissible: true });
		act(() => host.querySelector<HTMLButtonElement>("[aria-label=dismiss]")?.click());
		expect(sent).toEqual([{ op: OPS.notify, ref: ["n"], payload: { event: "dismiss" } }]);
	});
});

describe("Waterfall", () => {
	const spans = [
		{ id: "q", label: "query", start: 0, end: 40 },
		{ id: "db", label: "db", start: 5, end: 30, parent: "q", tone: "ok" },
	];

	function read(id: string): unknown {
		act(() => tree.getState().dispatch({ op: OPS.read, ref: ["n"], payload: null, id }));
		return sent.find((f) => f.op === OPS.read && f.id === id)?.payload;
	}

	it("keeps a clicked row selected, sends change and reads it back", () => {
		mount("Waterfall", { spans, selectable: true });
		expect(read("r0")).toBe("");
		const rows = host.querySelectorAll<HTMLButtonElement>("[data-slot=waterfall-row] button");
		act(() => rows[1]?.click());
		expect(rows[1]?.getAttribute("aria-pressed")).toBe("true");
		expect(sent.at(-1)).toEqual({
			op: OPS.notify,
			ref: ["n"],
			payload: {
				event: "change",
				value: "db",
				label: "db",
				start: 5,
				end: 30,
				tone: "ok",
				parent: "q",
			},
		});
		expect(read("r1")).toBe("db");
	});

	it("sends nothing when not selectable", () => {
		mount("Waterfall", { spans });
		expect(host.querySelector("[data-slot=waterfall-row] button")).toBeNull();
	});
});

describe("Badge", () => {
	it("draws the brand and secondary chips and a size", () => {
		mount("Badge", { label: "New", variant: "brand", size: "lg" });
		expect(cls(slot("badge"))).toEqual(expect.arrayContaining(["bg-accent-soft", "text-sm"]));
		dispatch(OPS.write, { variant: "secondary" });
		expect(cls(slot("badge"))).toContain("bg-accent-2-wash");
	});
});

describe("Separator", () => {
	it("pulls the label to the start edge", () => {
		mount("Separator", { label: "Older", align: "start" });
		const [lead, tail] = slot("separator-labeled")?.querySelectorAll("[aria-hidden]") ?? [];
		expect(cls(lead)).toContain("w-4");
		expect(cls(tail)).toContain("flex-1");
	});

	it("reads end and centers by default", () => {
		mount("Separator", { label: "x", align: "end" });
		const [lead, tail] = slot("separator-labeled")?.querySelectorAll("[aria-hidden]") ?? [];
		expect(cls(lead)).toContain("flex-1");
		expect(cls(tail)).toContain("w-4");
	});
});
