// A crumb's icon: before its text, in its own slot, there only when given.

import type * as React from "react";
import { act } from "react";
import { createRoot } from "react-dom/client";
import { describe, expect, it } from "vitest";
import {
	Breadcrumb,
	BreadcrumbItem,
	BreadcrumbLink,
	BreadcrumbList,
	BreadcrumbPage,
	BreadcrumbSeparator,
} from "./breadcrumb";

(globalThis as unknown as { IS_REACT_ACT_ENVIRONMENT: boolean }).IS_REACT_ACT_ENVIRONMENT = true;

function mount(node: React.ReactNode) {
	const host = document.createElement("div");
	const root = createRoot(host);
	act(() => root.render(node));
	return { host, unmount: () => act(() => root.unmount()) };
}

describe("BreadcrumbItem", () => {
	it("leads with its icon in a slot that never shrinks, none when left out", () => {
		const { host, unmount } = mount(
			<Breadcrumb>
				<BreadcrumbList>
					<BreadcrumbItem>
						<BreadcrumbLink href="#">Home</BreadcrumbLink>
					</BreadcrumbItem>
					<BreadcrumbSeparator />
					<BreadcrumbItem icon={<svg data-testid="glyph" />}>
						<BreadcrumbPage>Notes</BreadcrumbPage>
					</BreadcrumbItem>
				</BreadcrumbList>
			</Breadcrumb>,
		);
		const items = host.querySelectorAll('[data-slot="breadcrumb-item"]');
		expect(items[0].querySelector('[data-slot="breadcrumb-icon"]')).toBeNull();
		const slot = items[1].firstElementChild as HTMLElement;
		expect(slot.dataset.slot).toBe("breadcrumb-icon");
		expect(slot.className).toContain("shrink-0");
		expect(slot.querySelector('[data-testid="glyph"]')).not.toBeNull();
		expect(slot.nextElementSibling?.textContent).toBe("Notes");
		unmount();
	});
});
