// The sheet's screen variant and its history mark: open while the entry
// carries the mark, closed by leaving it, Esc, or a SheetClose.

import { act } from "react";
import { createRoot } from "react-dom/client";
import { beforeEach, describe, expect, it } from "vitest";
import { History, restartTrail } from "../../tree/history";
import { Sheet, SheetClose, SheetContent, SheetTrigger } from "./sheet";

(globalThis as unknown as { IS_REACT_ACT_ENVIRONMENT: boolean }).IS_REACT_ACT_ENVIRONMENT = true;

/** Run `go` and wait for the popstate it causes. */
function traversal(go: () => void): Promise<void> {
	return new Promise((resolve) => {
		window.addEventListener("popstate", () => resolve(), { once: true });
		go();
	});
}

function mount() {
	const host = document.createElement("div");
	document.body.append(host);
	const root = createRoot(host);
	act(() =>
		root.render(
			<Sheet variant="screen" mark="sidebar">
				<SheetTrigger>Planes</SheetTrigger>
				<SheetContent side="left" aria-label="Sidebar">
					<p>tree</p>
					<SheetClose>Close</SheetClose>
				</SheetContent>
			</Sheet>,
		),
	);
	const content = () => host.querySelector<HTMLElement>("[data-slot=sheet-content]");
	return {
		host,
		content,
		unmount: () => {
			act(() => root.unmount());
			host.remove();
		},
	};
}

beforeEach(() => {
	window.history.replaceState(null, "", "/home");
	restartTrail();
});

describe("Sheet variant screen", () => {
	it("stays mounted in place, closed off screen and inert, no scrim", () => {
		const { host, content, unmount } = mount();
		expect(content()?.dataset.state).toBe("closed");
		expect(content()?.dataset.variant).toBe("screen");
		expect(content()?.hasAttribute("inert")).toBe(true);
		expect(content()?.className).toContain("-translate-x-full");
		expect(content()?.className).toContain("--frame-bottom");
		expect(host.contains(content())).toBe(true);
		expect(document.querySelector("[data-slot=sheet-overlay]")).toBeNull();
		unmount();
	});

	it("opens with the mark and closes as the page leaves it", async () => {
		const { content, unmount } = mount();
		act(() => {
			History.pushMark("sidebar");
		});
		expect(content()?.dataset.state).toBe("open");
		expect(content()?.hasAttribute("inert")).toBe(false);
		await act(() => traversal(() => History.back()));
		expect(content()?.dataset.state).toBe("closed");
		unmount();
	});

	it("pushes the mark from its trigger and drops it on Esc", async () => {
		const { host, content, unmount } = mount();
		act(() => host.querySelector<HTMLButtonElement>("button")?.click());
		expect(History.mark("sidebar")).toBe(true);
		expect(History.canGoBack()).toBe(true);
		expect(content()?.dataset.state).toBe("open");
		await act(() =>
			traversal(() =>
				content()?.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape", bubbles: true })),
			),
		);
		expect(History.mark("sidebar")).toBeUndefined();
		expect(content()?.dataset.state).toBe("closed");
		unmount();
	});

	it("drops a mark it never pushed in place", () => {
		window.history.replaceState({ nuMarks: { sidebar: true } }, "", "/home");
		restartTrail();
		const { host, content, unmount } = mount();
		expect(content()?.dataset.state).toBe("open");
		act(() => {
			[...host.querySelectorAll("button")].find((b) => b.textContent === "Close")?.click();
		});
		expect(content()?.dataset.state).toBe("closed");
		unmount();
	});

	it("hands its node to a caller's ref and keeps its own", () => {
		const host = document.createElement("div");
		document.body.append(host);
		const root = createRoot(host);
		const caller = { current: null as HTMLDivElement | null };
		act(() =>
			root.render(
				<Sheet variant="screen" mark="sidebar">
					<SheetContent side="left" aria-label="Sidebar" ref={caller}>
						<p>tree</p>
					</SheetContent>
				</Sheet>,
			),
		);
		const content = host.querySelector<HTMLElement>("[data-slot=sheet-content]");
		expect(caller.current).toBe(content);
		// Its own ref still works: opening moves the focus in.
		act(() => History.pushMark("sidebar"));
		expect(document.activeElement).toBe(content);
		act(() => root.unmount());
		host.remove();
	});
});
