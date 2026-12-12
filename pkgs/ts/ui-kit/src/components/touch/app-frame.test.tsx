// AppFrame's slots: the screen in its main, the overlay, then the bottom bar
// as a direct child (the frame's `--frame-bottom` rule keys on that). The
// main pads by `--frame-tray`, the tray bar's room (../../index.css).

import { act, createRef } from "react";
import { createRoot } from "react-dom/client";
import { describe, expect, it } from "vitest";
import { AppBar } from "./app-bar";
import { AppFrame, AppFrameBody } from "./app-frame";
import { BottomBar, BottomBarItem } from "./bottom-bar";

(globalThis as unknown as { IS_REACT_ACT_ENVIRONMENT: boolean }).IS_REACT_ACT_ENVIRONMENT = true;

describe("AppFrame", () => {
	it("places the screen, the overlay and the bottom bar", () => {
		const host = document.createElement("div");
		const root = createRoot(host);
		act(() =>
			root.render(
				<AppFrame
					overlay={<aside data-testid="overlay" />}
					bottomBar={
						<BottomBar label="Places">
							<BottomBarItem label="Home" icon={<svg />} active onClick={() => {}} />
						</BottomBar>
					}
				>
					<AppBar title="Home" />
					<AppFrameBody>content</AppFrameBody>
				</AppFrame>,
			),
		);
		const frame = host.querySelector("[data-slot=app-frame]");
		const kids = [...(frame?.children ?? [])].map(
			(el) => el.getAttribute("data-slot") ?? el.getAttribute("data-testid"),
		);
		expect(kids).toEqual(["app-frame-main", "overlay", "bottom-bar"]);
		const main = host.querySelector("[data-slot=app-frame-main]");
		expect([...(main?.children ?? [])].map((el) => el.getAttribute("data-slot"))).toEqual([
			"app-bar",
			"app-frame-body",
		]);
		expect(main?.className).toContain("pb-(--frame-tray)");
		act(() => root.unmount());
	});

	it("hands its element to a ref, for an app's link catcher", () => {
		const host = document.createElement("div");
		const root = createRoot(host);
		const ref = createRef<HTMLDivElement>();
		act(() => root.render(<AppFrame ref={ref}>screen</AppFrame>));
		expect(ref.current?.getAttribute("data-slot")).toBe("app-frame");
		act(() => root.unmount());
	});
});
