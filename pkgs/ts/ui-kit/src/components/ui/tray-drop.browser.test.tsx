// The tray stack as a drop target and its trays as drag sources, in a real
// browser: native drag events carry a real `DataTransfer`, which jsdom does
// not have. The events are dispatched (a test cannot hold a native drag), so
// this checks what the stack does with them, not the browser's drag itself.

import { act } from "react";
import { createRoot, type Root } from "react-dom/client";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { TooltipProvider } from "./tooltip";
import { Tray, TrayContent, type TrayDrag, type TrayDrop, TrayStack, useTrayStack } from "./tray";
import type { TrayStackState } from "./tray-stack-model";

(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;

const KIND = "application/x-test-thing";

let host: HTMLDivElement;
let root: Root;

beforeEach(() => {
	host = document.createElement("div");
	host.style.cssText = "position:relative;width:800px;height:600px";
	document.body.append(host);
	root = createRoot(host);
});

afterEach(async () => {
	await act(async () => root.unmount());
	host.remove();
});

function Stack({
	initial,
	drop,
	drag,
}: {
	initial: Partial<TrayStackState>;
	drop?: TrayDrop;
	drag?: TrayDrag;
}) {
	const [state, setState] = useTrayStack({ initial });
	return (
		<TooltipProvider>
			<TrayStack state={state} onStateChange={setState} drop={drop}>
				{["a", "b"].map((id) => (
					<Tray key={id} id={id} title={id.toUpperCase()} drag={drag}>
						<TrayContent>body {id}</TrayContent>
					</Tray>
				))}
			</TrayStack>
		</TooltipProvider>
	);
}

function render(node: React.ReactNode) {
	act(() => root.render(node));
}

const q = (sel: string) => host.querySelector<HTMLElement>(sel);
const bar = () => q("[data-slot=tray-bar]");
const slot = () => q("[data-slot=tray-drop-slot]");
const item = (id: string) => q(`[data-tray-item="${id}"]`);
const window_ = (id: string) => q(`[data-slot=tray][data-tray-id="${id}"]`);

/** A transfer carrying `types`, each with some data. */
function transfer(...types: string[]): DataTransfer {
	const data = new DataTransfer();
	for (const t of types) data.setData(t, `${t}-data`);
	return data;
}

/** Dispatch a drag event at `el`; whether it was taken (its default prevented). */
function fire(el: Element, type: string, data: DataTransfer): boolean {
	const e = new DragEvent(type, { bubbles: true, cancelable: true, dataTransfer: data });
	let taken = false;
	act(() => {
		taken = !el.dispatchEvent(e);
	});
	return taken;
}

function dropOf(over: Partial<TrayDrop> = {}): TrayDrop & { onDrop: ReturnType<typeof vi.fn> } {
	return {
		accepts: (types) => types.includes(KIND),
		onDrop: vi.fn(),
		label: "Open here",
		...over,
	} as TrayDrop & { onDrop: ReturnType<typeof vi.fn> };
}

describe("TrayStack drop", () => {
	it("shows an empty bar with its slot while a drag it takes is on, and only then", () => {
		const drop = dropOf();
		render(<Stack initial={{}} drop={drop} />);
		expect(bar()?.dataset.state).toBe("closed");
		fire(document.body, "dragenter", transfer("text/plain"));
		expect(bar()?.dataset.state).toBe("closed");
		fire(document.body, "dragenter", transfer(KIND));
		expect(bar()?.dataset.state).toBe("open");
		expect(slot()?.textContent).toBe("Open here");
		// Nothing to lay out or close in a bar up for a drag alone.
		expect(q("[data-slot=tray-bar-close-all]")).toBeNull();
		fire(document.body, "dragend", transfer(KIND));
		expect(bar()?.dataset.state).toBe("closed");
		expect(slot()).toBeNull();
	});

	it("takes a drop on the bar, marked with the slot while it hovers", () => {
		const drop = dropOf();
		render(<Stack initial={{ order: ["a"], open: [] }} drop={drop} />);
		const b = bar() as HTMLElement;
		expect(fire(b, "dragover", transfer("text/plain"))).toBe(false);
		expect(b.hasAttribute("data-drop-over")).toBe(false);
		const data = transfer(KIND);
		expect(fire(b, "dragover", data)).toBe(true);
		expect(b.hasAttribute("data-drop-over")).toBe(true);
		expect(slot()).not.toBeNull();
		expect(fire(b, "drop", data)).toBe(true);
		expect(drop.onDrop).toHaveBeenCalledTimes(1);
		expect(drop.onDrop.mock.calls[0][0].getData(KIND)).toBe(`${KIND}-data`);
		expect(drop.onDrop.mock.calls[0][1]).toEqual({ tray: null });
		expect(b.hasAttribute("data-drop-over")).toBe(false);
		expect(slot()).toBeNull();
	});

	it("marks the item of the tray the drag stands for instead of a slot", () => {
		const drop = dropOf({ trayOf: () => "a" });
		render(<Stack initial={{ order: ["a", "b"], open: [] }} drop={drop} />);
		fire(bar() as HTMLElement, "dragover", transfer(KIND));
		expect(item("a")?.hasAttribute("data-drop-over")).toBe(true);
		expect(item("b")?.hasAttribute("data-drop-over")).toBe(false);
		expect(slot()).toBeNull();
	});

	it("clears the hover when the drag leaves the bar", () => {
		const drop = dropOf();
		render(<Stack initial={{ order: ["a"], open: [] }} drop={drop} />);
		const b = bar() as HTMLElement;
		fire(b, "dragover", transfer(KIND));
		const leave = new DragEvent("dragleave", { bubbles: true, relatedTarget: document.body });
		act(() => {
			b.dispatchEvent(leave);
		});
		expect(b.hasAttribute("data-drop-over")).toBe(false);
	});

	it("takes drops on an open window only with `windows`", () => {
		const off = dropOf();
		render(<Stack initial={{ mode: "free", order: ["a"], open: ["a"] }} drop={off} />);
		expect(fire(window_("a") as HTMLElement, "dragover", transfer(KIND))).toBe(false);

		const on = dropOf({ windows: true });
		render(<Stack key="on" initial={{ mode: "free", order: ["a"], open: ["a"] }} drop={on} />);
		const w = window_("a") as HTMLElement;
		const data = transfer(KIND);
		expect(fire(w, "dragover", data)).toBe(true);
		expect(w.hasAttribute("data-drop-over")).toBe(true);
		fire(w, "drop", data);
		expect(on.onDrop.mock.calls[0][1]).toEqual({ tray: "a" });
		expect(w.hasAttribute("data-drop-over")).toBe(false);
	});

	it("leaves a drag a window's content took to that content", () => {
		const drop = dropOf({ windows: true });
		render(<Stack initial={{ mode: "free", order: ["a"], open: ["a"] }} drop={drop} />);
		const body = window_("a")?.querySelector("[data-slot=tray-body]") as HTMLElement;
		const own = (e: Event) => e.preventDefault();
		body.addEventListener("drop", own);
		fire(body, "drop", transfer(KIND));
		expect(drop.onDrop).not.toHaveBeenCalled();
	});
});

describe("Tray drag", () => {
	it("drags out by its bar item", () => {
		const drag = { onDragStart: vi.fn(), onDragEnd: vi.fn() };
		render(<Stack initial={{ order: ["a"], open: [] }} drag={drag} />);
		const button = item("a")?.querySelector("[data-slot=tray-item-button]") as HTMLElement;
		expect(button.getAttribute("draggable")).toBe("true");
		fire(button, "dragstart", new DataTransfer());
		fire(button, "dragend", new DataTransfer());
		expect(drag.onDragStart).toHaveBeenCalledTimes(1);
		expect(drag.onDragEnd).toHaveBeenCalledTimes(1);
	});

	it("drags out by the side header, never by the free one", () => {
		const drag = { onDragStart: vi.fn() };
		render(<Stack initial={{ mode: "side", order: ["a"], side: "a" }} drag={drag} />);
		const header = window_("a")?.querySelector("[data-slot=tray-header]") as HTMLElement;
		expect(header.getAttribute("draggable")).toBe("true");
		fire(header, "dragstart", new DataTransfer());
		expect(drag.onDragStart).toHaveBeenCalledTimes(1);

		render(<Stack key="free" initial={{ mode: "free", order: ["a"], open: ["a"] }} drag={drag} />);
		const free = window_("a")?.querySelector("[data-slot=tray-header]") as HTMLElement;
		expect(free.hasAttribute("draggable")).toBe(false);
	});

	it("draws nothing draggable without `drag`", () => {
		render(<Stack initial={{ order: ["a"], open: [] }} />);
		const button = item("a")?.querySelector("[data-slot=tray-item-button]") as HTMLElement;
		expect(button.hasAttribute("draggable")).toBe(false);
	});
});
