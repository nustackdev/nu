// The tray stack's free windows in a real browser: one dragged half off the
// bottom of the window is clipped there, never growing the page's scroll.
// jsdom lays nothing out, so this runs in Firefox. The browser project runs
// without the Tailwind build, so the few classes the layout rests on are
// given here.

import { act } from "react";
import { createRoot, type Root } from "react-dom/client";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { TooltipProvider } from "../overlays/tooltip";
import { Tray, TrayContent, TrayStack, useTrayStack } from "./tray";
import type { TrayStackState } from "./tray-stack-model";

(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;

let host: HTMLDivElement;
let root: Root;
let css: HTMLStyleElement;

beforeEach(() => {
	css = document.createElement("style");
	css.textContent =
		"html,body{margin:0}.absolute{position:absolute}.inset-0{inset:0}.flex{display:flex}";
	document.head.append(css);
	host = document.createElement("div");
	host.style.cssText = "position:relative;width:100vw;height:100vh";
	document.body.append(host);
	root = createRoot(host);
});

afterEach(async () => {
	await act(async () => root.unmount());
	host.remove();
	css.remove();
});

function Stack({ initial }: { initial: Partial<TrayStackState> }) {
	const [state, setState] = useTrayStack({ initial });
	return (
		<TooltipProvider>
			<TrayStack state={state} onStateChange={setState}>
				<Tray id="a" title="A">
					<TrayContent>body</TrayContent>
				</Tray>
			</TrayStack>
		</TooltipProvider>
	);
}

const frames = (n: number) =>
	act(async () => {
		for (let i = 0; i < n; i++) await new Promise<void>((r) => requestAnimationFrame(() => r()));
	});

describe("TrayStack free windows in a browser", () => {
	it("clips a window run off the bottom and the right, the page never scrolling", async () => {
		const doc = document.documentElement;
		const before = { h: doc.scrollHeight, w: doc.scrollWidth };
		act(() =>
			root.render(
				<Stack
					initial={{
						mode: "free",
						order: ["a"],
						open: ["a"],
						sizes: { a: { width: 600, height: 900 } },
						positions: { a: { corner: "top-left", x: 99999, y: 99999 } },
					}}
				/>,
			),
		);
		await frames(3);
		const tray = host.querySelector<HTMLElement>("[data-slot=tray]");
		const frame = host.querySelector<HTMLElement>("[data-slot=tray-frame]");
		const r = tray?.getBoundingClientRect();
		// The window runs past the bottom (only its header has to stay in) ...
		expect(r && r.bottom > window.innerHeight).toBe(true);
		expect(r && r.top <= window.innerHeight - 40).toBe(true);
		// ... and wholly inside across.
		expect(r && r.right <= window.innerWidth).toBe(true);
		// The box it draws in is held over the window and clips it.
		expect(frame && getComputedStyle(frame).position).toBe("fixed");
		expect(frame && getComputedStyle(frame).overflow).toBe("clip");
		// Nothing around it grew: the page scrolls no further than before.
		expect(doc.scrollHeight).toBe(before.h);
		expect(doc.scrollWidth).toBe(before.w);
		expect(doc.scrollHeight).toBeLessThanOrEqual(window.innerHeight);
	});
});
