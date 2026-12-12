// Drawer: an edge panel on both devices. Sides, width, the scrim, Escape, the
// swipe back to its edge, and a history mark.

import { act } from "react";
import { createRoot, type Root } from "react-dom/client";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { TouchProvider } from "../../lib/touch";
import { History, restartTrail } from "../../tree/history";
import {
	Drawer,
	DrawerClose,
	DrawerContent,
	type DrawerProps,
	type DrawerSide,
	DrawerTitle,
	DrawerTrigger,
} from "./drawer";

(globalThis as unknown as { IS_REACT_ACT_ENVIRONMENT: boolean }).IS_REACT_ACT_ENVIRONMENT = true;

let host: HTMLDivElement;
let root: Root;

beforeEach(() => {
	window.history.replaceState(null, "", "/home");
	restartTrail();
	host = document.createElement("div");
	document.body.append(host);
	root = createRoot(host);
});

afterEach(() => {
	act(() => root.unmount());
	host.remove();
});

const content = () => document.querySelector<HTMLElement>("[data-slot=drawer-content]");

function render(
	props: DrawerProps & {
		side?: DrawerSide;
		width?: number | string;
		touch?: boolean;
		swipe?: boolean;
	} = {},
) {
	const { side, width, touch = false, swipe, ...rest } = props;
	act(() =>
		root.render(
			<TouchProvider value={touch} markDocument={false}>
				<Drawer {...rest}>
					<DrawerTrigger>Open</DrawerTrigger>
					<DrawerContent side={side} width={width} swipe={swipe}>
						<DrawerTitle>Inspector</DrawerTitle>
						<DrawerClose>Done</DrawerClose>
					</DrawerContent>
				</Drawer>
			</TouchProvider>,
		),
	);
}

const pointer = (el: Element | null, type: string, x: number, y: number) =>
	act(() => {
		el?.dispatchEvent(
			new PointerEvent(type, { bubbles: true, clientX: x, clientY: y, button: 0, pointerId: 1 }),
		);
	});

describe("Drawer", () => {
	it("opens from its trigger on the right, 440px unless set, over a scrim", () => {
		render();
		expect(content()).toBeNull();
		act(() => host.querySelector<HTMLButtonElement>("[data-slot=drawer-trigger]")?.click());
		expect(content()?.dataset.side).toBe("right");
		expect(content()?.className).toContain("w-[27.5rem]");
		expect(content()?.className).toContain("slide-in-from-right");
		expect(document.querySelector("[data-slot=drawer-overlay]")).not.toBeNull();
	});

	it("takes the left side and a width", () => {
		render({ defaultOpen: true, side: "left", width: "30rem" });
		expect(content()?.dataset.side).toBe("left");
		expect(content()?.className).toContain("slide-in-from-left");
		expect(content()?.style.width).toBe("30rem");
	});

	it("closes on Escape", () => {
		const changes: boolean[] = [];
		render({ defaultOpen: true, onOpenChange: (open) => changes.push(open) });
		act(() => {
			content()?.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape", bubbles: true }));
		});
		expect(changes).toEqual([false]);
	});

	it("closes on a DrawerClose", () => {
		const changes: boolean[] = [];
		render({ defaultOpen: true, onOpenChange: (open) => changes.push(open) });
		act(() => {
			[...document.querySelectorAll("button")].find((b) => b.textContent === "Done")?.click();
		});
		expect(changes).toEqual([false]);
	});

	it("closes on a swipe toward its own edge in touch mode, not away from it", () => {
		// Where the drawer sits as it starts to close: the exit slide starts
		// where the finger let go.
		const changes: string[] = [];
		render({
			touch: true,
			defaultOpen: true,
			onOpenChange: (open) => changes.push(`${open} ${content()?.style.transform}`),
		});
		const el = content();
		pointer(el, "pointerdown", 300, 100);
		pointer(el, "pointermove", 200, 100);
		pointer(el, "pointerup", 200, 100);
		expect(changes).toEqual([]);
		pointer(el, "pointerdown", 300, 100);
		pointer(el, "pointermove", 360, 100);
		pointer(el, "pointerup", 360, 100);
		expect(changes).toEqual(["false translateX(60px)"]);
	});

	it("ignores a mouse drag on desktop: a sideways drag selects or moves a thumb", () => {
		const changes: boolean[] = [];
		render({ defaultOpen: true, onOpenChange: (open) => changes.push(open) });
		const el = content();
		pointer(el, "pointerdown", 300, 100);
		pointer(el, "pointermove", 360, 100);
		expect(el?.style.transform).toBe("");
		pointer(el, "pointerup", 360, 100);
		expect(changes).toEqual([]);
	});

	it("does not swipe in touch mode when the swipe is off", () => {
		const changes: boolean[] = [];
		render({ touch: true, swipe: false, defaultOpen: true, onOpenChange: (o) => changes.push(o) });
		const el = content();
		pointer(el, "pointerdown", 300, 100);
		pointer(el, "pointermove", 360, 100);
		expect(el?.style.transform).toBe("");
		pointer(el, "pointerup", 360, 100);
		expect(changes).toEqual([]);
	});

	it("binds its open state to a history mark", () => {
		render({ mark: "inspector" });
		act(() => host.querySelector<HTMLButtonElement>("[data-slot=drawer-trigger]")?.click());
		expect(History.mark("inspector")).toBe(true);
		expect(content()).not.toBeNull();
	});
});
