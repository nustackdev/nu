// The form controls in touch mode: every control carries the hit area from
// the shared control recipe, FileInput asks for a tap and not a drop, and InlineEdit's pencil
// shows without a hover. Outside touch mode each renders as before.

import { act } from "react";
import { createRoot, type Root } from "react-dom/client";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { TouchProvider } from "../../lib/touch";
import { NodeView, tree } from "../../tree";
import "../../nodes";
import { Button } from "../actions/button";
import { IconButton } from "../actions/icon-button";
import { Toggle } from "../actions/toggle";
import { FileInput } from "../capture/file-input";
import { Checkbox } from "../choice/checkbox";
import { RadioGroup, RadioGroupItem } from "../choice/radio-group";
import { SegmentedControl, SegmentedControlItem } from "../choice/segmented-control";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "../choice/select";
import { Switch } from "../choice/switch";
import { NavLink } from "../nav/nav-link";
import { Tabs, TabsList, TabsTrigger } from "../nav/tabs";
import { Slider } from "../pickers/slider";
import { NumberInput } from "./number-input";

(globalThis as unknown as { IS_REACT_ACT_ENVIRONMENT: boolean }).IS_REACT_ACT_ENVIRONMENT = true;

// Radix measures its controls; jsdom does not.
globalThis.ResizeObserver ??= class {
	observe() {}
	unobserve() {}
	disconnect() {}
} as unknown as typeof ResizeObserver;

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
	tree.getState().remove([]);
});

const draw = (node: React.ReactNode, touch: boolean) =>
	act(() => root.render(<TouchProvider value={touch}>{node}</TouchProvider>));

const tapped = (slot: string) =>
	Array.from(host.querySelectorAll(`[data-slot="${slot}"]`)).every((el) =>
		el.classList.contains("nu-tap"),
	);

describe("hit areas", () => {
	it("every control carries one from the control recipe", () => {
		draw(
			<>
				<Checkbox aria-label="c" />
				<Switch aria-label="s" />
				<Toggle aria-label="t">T</Toggle>
				<RadioGroup aria-label="r">
					<RadioGroupItem value="a" aria-label="a" />
				</RadioGroup>
				<SegmentedControl aria-label="seg">
					<SegmentedControlItem value="a">A</SegmentedControlItem>
				</SegmentedControl>
				<Slider defaultValue={[10, 20]} />
				<Button>B</Button>
				<IconButton aria-label="i">I</IconButton>
				<NavLink href="#a">N</NavLink>
				<Tabs defaultValue="a">
					<TabsList>
						<TabsTrigger value="a">A</TabsTrigger>
					</TabsList>
				</Tabs>
				<Select>
					<SelectTrigger aria-label="pick">
						<SelectValue />
					</SelectTrigger>
					<SelectContent>
						<SelectItem value="a">A</SelectItem>
					</SelectContent>
				</Select>
			</>,
			true,
		);
		for (const slot of [
			"checkbox",
			"switch",
			"toggle",
			"radio-group-item",
			"segmented-control-item",
			"slider-thumb",
			"button",
			"icon-button",
			"nav-link",
			"tabs-trigger",
			"select-trigger",
		]) {
			expect(host.querySelector(`[data-slot="${slot}"]`), slot).not.toBeNull();
			expect(tapped(slot), slot).toBe(true);
		}
	});

	it("number input steppers carry one each", () => {
		draw(<NumberInput aria-label="n" value={1} />, true);
		const steppers = host.querySelectorAll(
			'button[aria-label="Decrement"], button[aria-label="Increment"]',
		);
		expect(steppers).toHaveLength(2);
		for (const b of steppers) expect(b.classList.contains("nu-tap")).toBe(true);
	});
});

describe("FileInput", () => {
	it("asks for a tap in touch mode", () => {
		draw(<FileInput onFiles={() => {}} />, true);
		expect(host.textContent).toContain("Tap to choose a file");
		draw(<FileInput multiple onFiles={() => {}} />, true);
		expect(host.textContent).toContain("Tap to choose files");
	});

	it("asks for a drop or a click on desktop", () => {
		draw(<FileInput onFiles={() => {}} />, false);
		expect(host.textContent).toContain("Drop a file or click to choose");
	});

	it("keeps the caller's prompt in touch mode", () => {
		draw(<FileInput prompt="Add a poster" onFiles={() => {}} />, true);
		expect(host.textContent).toContain("Add a poster");
	});
});

describe("InlineEdit", () => {
	const pencil = () => host.querySelector('[data-slot="inline-edit-ref"] button svg');

	it("shows the pencil without a hover in touch mode", () => {
		tree.getState().write([["n", "InlineEdit", { value: "Notes" }]]);
		draw(<NodeView path={["n"]} />, true);
		expect(pencil()?.classList.contains("opacity-100")).toBe(true);
		expect(pencil()?.classList.contains("opacity-0")).toBe(false);
	});

	it("reveals the pencil on hover on desktop", () => {
		tree.getState().write([["n", "InlineEdit", { value: "Notes" }]]);
		draw(<NodeView path={["n"]} />, false);
		expect(pencil()?.classList.contains("opacity-0")).toBe(true);
		expect(pencil()?.classList.contains("group-hover:opacity-100")).toBe(true);
	});
});
