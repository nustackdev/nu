// The tray stack's free windows in a real browser: one dragged half off the
// bottom of the window is clipped there, never growing the page's scroll.
// jsdom lays nothing out, so this runs in Firefox. The browser project runs
// without the Tailwind build, so the few classes the layout rests on are
// given here.

import { act, useRef } from "react";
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

describe("TrayStack docked box in a browser", () => {
	// A stage starting at a fractional x and ending flush with the stack's
	// right edge, as a sidebar sized in % leaves it mid resize.
	function Docked({ width }: { width: string }) {
		const [state, setState] = useTrayStack({ initial: { mode: "bottom" } });
		const stage = useRef<HTMLDivElement>(null);
		return (
			<TooltipProvider>
				<div data-testid="box" style={{ position: "relative", width, height: 200.4 }}>
					<div
						ref={stage}
						style={{ position: "absolute", top: 0.6, bottom: 0, left: 100.6, right: 0 }}
					/>
					<TrayStack state={state} onStateChange={setState} bounds={{ docked: stage }} />
				</div>
			</TooltipProvider>
		);
	}

	it("draws the docked frame inside the stack at fractional edges, settling as it resizes", async () => {
		host.style.cssText = "position:fixed;inset:0;overflow:auto";
		act(() => root.render(<Docked width="360.2px" />));
		await frames(3);
		const layer = host.querySelector<HTMLElement>("[data-slot=tray-stack]");
		const frame = host.querySelector<HTMLElement>("[data-slot=tray-frame]");
		// Each change of the frame's box is a measure the stack took again.
		let moves = 0;
		const seen = new MutationObserver(() => moves++);
		if (frame) seen.observe(frame, { attributes: true, attributeFilter: ["style"] });
		for (const width of ["300.2px", "255.4px", "380.8px", "360.2px"]) {
			act(() => root.render(<Docked width={width} />));
			await frames(3);
			const l = layer?.getBoundingClientRect();
			const f = frame?.getBoundingClientRect();
			// The frame ends on the stack's edges as the stack measures itself
			// (to the pixel), never a pixel past them ...
			expect(f && l && f.right <= Math.round(l.right) && f.bottom <= Math.round(l.bottom)).toBe(
				true,
			);
			// ... so nothing around it scrolls.
			expect(host.scrollWidth).toBe(host.clientWidth);
			expect(host.scrollHeight).toBe(host.clientHeight);
		}
		seen.disconnect();
		// One measure per resize, not one per frame.
		expect(moves).toBeLessThanOrEqual(4);
	});
});
