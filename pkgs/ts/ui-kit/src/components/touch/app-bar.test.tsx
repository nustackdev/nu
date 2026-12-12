// AppBar's lanes and its back: shown only while a back stays in the app.

import type * as React from "react";
import { act } from "react";
import { createRoot } from "react-dom/client";
import { beforeEach, describe, expect, it } from "vitest";
import { History, restartTrail } from "../../tree/history";
import { AppBar, AppBarAction, AppBarBack } from "./app-bar";

(globalThis as unknown as { IS_REACT_ACT_ENVIRONMENT: boolean }).IS_REACT_ACT_ENVIRONMENT = true;

function mount(node: React.ReactNode) {
	const host = document.createElement("div");
	const root = createRoot(host);
	act(() => root.render(node));
	return { host, unmount: () => act(() => root.unmount()) };
}

beforeEach(() => {
	window.history.replaceState(null, "", "/start");
	restartTrail();
});

describe("AppBar", () => {
	it("draws the title, the subtitle and the actions in their lanes", () => {
		const { host, unmount } = mount(
			<AppBar
				title="Search"
				subtitle="Desk · 2/5"
				actions={
					<>
						<AppBarAction label="Add" icon={<svg />} />
						<AppBarAction label="Done" />
					</>
				}
			/>,
		);
		expect(host.querySelector("[data-slot=app-bar-title]")?.textContent).toBe("Search");
		expect(host.querySelector("[data-slot=app-bar-subtitle]")?.textContent).toBe("Desk · 2/5");
		const actions = host.querySelectorAll("[data-slot=app-bar-end] button");
		expect(actions[0]?.getAttribute("aria-label")).toBe("Add");
		expect(actions[1]?.textContent).toBe("Done");
		unmount();
	});

	it("leaves the subtitle out when there is none", () => {
		const { host, unmount } = mount(<AppBar title="Home" />);
		expect(host.querySelector("[data-slot=app-bar-subtitle]")).toBeNull();
		unmount();
	});
});

describe("AppBarBack", () => {
	it("shows only once a back stays in the app", () => {
		const { host, unmount } = mount(<AppBar start={<AppBarBack />} title="Plane" />);
		expect(host.querySelector("[data-slot=app-bar-back]")).toBeNull();
		act(() => {
			History.push("/deeper");
		});
		const back = host.querySelector("[data-slot=app-bar-back]");
		expect(back?.getAttribute("aria-label")).toBe("Back");
		unmount();
	});
});
