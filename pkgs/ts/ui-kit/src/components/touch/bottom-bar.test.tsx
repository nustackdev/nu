// BottomBar: which item is the place on screen, and how it says so.

import type * as React from "react";
import { act } from "react";
import { createRoot } from "react-dom/client";
import { beforeEach, describe, expect, it } from "vitest";
import { History } from "../../tree/history";
import { BottomBar, BottomBarItem } from "./bottom-bar";
import { itemActive } from "./bottom-bar-model";

(globalThis as unknown as { IS_REACT_ACT_ENVIRONMENT: boolean }).IS_REACT_ACT_ENVIRONMENT = true;

function mount(node: React.ReactNode) {
	const host = document.createElement("div");
	const root = createRoot(host);
	act(() => root.render(node));
	return { host, unmount: () => act(() => root.unmount()) };
}

describe("itemActive", () => {
	it("takes `active` as it is, href or not", () => {
		expect(itemActive({ active: true }, "/a")).toBe(true);
		expect(itemActive({ active: false, href: "/a" }, "/a")).toBe(false);
	});

	it("follows the href against the pathname, pages under it included", () => {
		expect(itemActive({ href: "/docs" }, "/docs")).toBe(true);
		expect(itemActive({ href: "/docs" }, "/docs/intro")).toBe(true);
		expect(itemActive({ href: "/docs", exact: true }, "/docs/intro")).toBe(false);
		expect(itemActive({ href: "/docs" }, "/search")).toBe(false);
	});

	it("never lights / for the pages under it, nor a toggle with no href", () => {
		expect(itemActive({ href: "/" }, "/home")).toBe(false);
		expect(itemActive({ href: "/" }, "/")).toBe(true);
		expect(itemActive({}, "/home")).toBe(false);
	});
});

describe("BottomBar", () => {
	beforeEach(() => {
		window.history.replaceState(null, "", "/home");
	});

	it("marks the current place and names every item by its label", () => {
		const { host, unmount } = mount(
			<BottomBar label="Places">
				<BottomBarItem label="Planes" icon={<svg />} active={false} onClick={() => {}} />
				<BottomBarItem label="Home" icon={<svg />} href="/home" />
				<BottomBarItem label="Search" icon={<svg />} href="/search" />
			</BottomBar>,
		);
		const items = host.querySelectorAll("[data-slot=bottom-bar-item]");
		expect(items[0]?.tagName).toBe("BUTTON");
		expect(items[1]?.tagName).toBe("A");
		expect([...items].map((i) => i.getAttribute("aria-label"))).toEqual([
			"Planes",
			"Home",
			"Search",
		]);
		expect([...items].map((i) => i.getAttribute("aria-current"))).toEqual([null, "page", null]);
		act(() => {
			History.push("/search");
		});
		expect(items[2]?.getAttribute("aria-current")).toBe("page");
		expect(items[1]?.getAttribute("aria-current")).toBeNull();
		expect(host.querySelector("[data-slot=bottom-bar-label]")).toBeNull();
		unmount();
	});

	it("shows labels on asking, and hides while a mode owns the screen", () => {
		const { host, unmount } = mount(
			<BottomBar label="Places" showLabels hidden>
				<BottomBarItem label="Home" icon={<svg />} href="/home" />
			</BottomBar>,
		);
		expect(host.querySelector("[data-slot=bottom-bar-label]")?.textContent).toBe("Home");
		expect(host.querySelector("nav")?.hidden).toBe(true);
		unmount();
	});
});
