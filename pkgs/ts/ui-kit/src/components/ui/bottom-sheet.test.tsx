// The bottom sheet holds what it showed open while it slides closed.
//
// jsdom runs no exit animation, so a closed sheet's content unmounts at once
// here; the hold is read through the hook the content uses, inside the root.

import { act } from "react";
import { createRoot } from "react-dom/client";
import { describe, expect, it } from "vitest";
import { BottomSheet, useHeldWhileClosing } from "./bottom-sheet";

(globalThis as unknown as { IS_REACT_ACT_ENVIRONMENT: boolean }).IS_REACT_ACT_ENVIRONMENT = true;

function Probe({ value }: { value: string }) {
	return <p>{useHeldWhileClosing(value)}</p>;
}

describe("BottomSheetContent's hold", () => {
	it("follows the content while open and keeps the last open one while closed", () => {
		const host = document.createElement("div");
		const root = createRoot(host);
		const render = (open: boolean, value: string) =>
			act(() =>
				root.render(
					<BottomSheet open={open}>
						<Probe value={value} />
					</BottomSheet>,
				),
			);
		render(true, "restart");
		expect(host.textContent).toBe("restart");
		render(true, "delete");
		expect(host.textContent).toBe("delete");
		render(false, "");
		expect(host.textContent).toBe("delete");
		render(true, "copy");
		expect(host.textContent).toBe("copy");
		act(() => root.unmount());
	});

	it("tracks an uncontrolled sheet's own open state", () => {
		const host = document.createElement("div");
		const root = createRoot(host);
		act(() =>
			root.render(
				<BottomSheet defaultOpen>
					<Probe value="held" />
				</BottomSheet>,
			),
		);
		expect(host.textContent).toBe("held");
		act(() => root.unmount());
	});
});
