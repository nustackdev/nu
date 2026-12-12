// The sheet's drawer variant: a side panel over the page that keeps its width
// on a phone, taps closed on its scrim, and swipes closed toward its edge.

import { act } from "react";
import { createRoot, type Root } from "react-dom/client";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { TouchProvider } from "../../lib/touch";
import { Sheet, SheetContent, SheetTitle } from "./sheet";

(globalThis as unknown as { IS_REACT_ACT_ENVIRONMENT: boolean }).IS_REACT_ACT_ENVIRONMENT = true;

let host: HTMLDivElement;
let root: Root;
let closed: number;

beforeEach(() => {
	host = document.createElement("div");
	document.body.appendChild(host);
	root = createRoot(host);
	closed = 0;
});

afterEach(() => {
	act(() => root.unmount());
	host.remove();
	document.body.innerHTML = "";
});

const drawer = (width?: number) => (
	<TouchProvider value={true}>
		<Sheet variant="drawer" defaultOpen onOpenChange={(open) => (open ? null : closed++)}>
			<SheetContent side="left" width={width} showClose={false}>
				<SheetTitle>Left</SheetTitle>
			</SheetContent>
		</Sheet>
	</TouchProvider>
);

const content = () => document.querySelector<HTMLElement>('[data-slot="sheet-content"]');

/** A pointer event jsdom can dispatch: a MouseEvent carrying a pointer id. */
function pointer(type: string, x: number): Event {
	const e = new MouseEvent(type, { bubbles: true, clientX: x, clientY: 100, button: 0 });
	Object.defineProperty(e, "pointerId", { value: 1 });
	return e;
}

describe("Sheet variant drawer", () => {
	it("keeps its width in touch mode, with a scrim and no pad", () => {
		act(() => root.render(drawer(280)));
		const el = content();
		expect(el?.dataset.variant).toBe("drawer");
		expect(el?.style.width).toBe("280px");
		expect(el?.className).not.toContain("w-full");
		expect(el?.className).toContain("p-0");
		expect(el?.className).toContain("max-w-[calc(100vw-3rem)]");
		expect(document.querySelector('[data-slot="sheet-overlay"]')).not.toBeNull();
	});

	it("is 20rem wide unless told", () => {
		act(() => root.render(drawer()));
		expect(content()?.className).toContain("w-80");
	});

	it("swipes closed toward its edge", () => {
		act(() => root.render(drawer(280)));
		const el = content() as HTMLElement;
		act(() => {
			el.dispatchEvent(pointer("pointerdown", 200));
			el.dispatchEvent(pointer("pointermove", 150));
			el.dispatchEvent(pointer("pointermove", 60));
			el.dispatchEvent(pointer("pointerup", 60));
		});
		expect(closed).toBe(1);
	});

	it("springs back from a swipe away from its edge", () => {
		act(() => root.render(drawer(280)));
		const el = content() as HTMLElement;
		act(() => {
			el.dispatchEvent(pointer("pointerdown", 60));
			el.dispatchEvent(pointer("pointermove", 120));
			el.dispatchEvent(pointer("pointermove", 200));
			el.dispatchEvent(pointer("pointerup", 200));
		});
		expect(closed).toBe(0);
	});
});
