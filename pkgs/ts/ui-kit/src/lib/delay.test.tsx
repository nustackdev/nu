// Waiting without flashing: a delayed skeleton shows only after its wait, and
// at once when it takes over from one that just left.

import { act } from "react";
import { createRoot } from "react-dom/client";
import { afterAll, beforeAll, beforeEach, describe, expect, it, vi } from "vitest";
import { Skeleton } from "../components/status/skeleton";
import { HANDOFF_MS, isHandoff, SKELETON_DELAY_MS } from "./delay";

(globalThis as unknown as { IS_REACT_ACT_ENVIRONMENT: boolean }).IS_REACT_ACT_ENVIRONMENT = true;

describe("isHandoff", () => {
	it("takes over only right after another left", () => {
		expect(isHandoff(1000, 1000 - HANDOFF_MS + 1)).toBe(true);
		expect(isHandoff(1000, 1000 - HANDOFF_MS)).toBe(false);
		expect(isHandoff(1000, Number.NEGATIVE_INFINITY)).toBe(false);
	});
});

describe("Skeleton delay", () => {
	// One fake clock for the file, so it only goes forward: each test starts
	// well clear of any skeleton an earlier one left.
	beforeAll(() => {
		vi.useFakeTimers();
	});
	beforeEach(() => {
		vi.advanceTimersByTime(HANDOFF_MS * 10);
	});
	afterAll(() => {
		vi.useRealTimers();
	});

	const mount = (node: React.ReactNode) => {
		const host = document.createElement("div");
		const root = createRoot(host);
		act(() => root.render(node));
		const waiting = () => host.querySelector("[data-slot=skeleton]")?.hasAttribute("data-waiting");
		return { root, waiting };
	};

	it("shows at once with its delay off", () => {
		const { root, waiting } = mount(<Skeleton delay={false} />);
		expect(waiting()).toBe(false);
		act(() => root.unmount());
	});

	it("waits the kit's delay by default", () => {
		const { root, waiting } = mount(<Skeleton />);
		expect(waiting()).toBe(true);
		act(() => vi.advanceTimersByTime(SKELETON_DELAY_MS - 1));
		expect(waiting()).toBe(true);
		act(() => vi.advanceTimersByTime(1));
		expect(waiting()).toBe(false);
		act(() => root.unmount());
	});

	it("keeps its room unseen until the wait has run, then hands over at once", () => {
		vi.advanceTimersByTime(HANDOFF_MS * 2);
		const first = mount(<Skeleton delay />);
		expect(first.waiting()).toBe(true);
		act(() => vi.advanceTimersByTime(SKELETON_DELAY_MS));
		expect(first.waiting()).toBe(false);
		act(() => first.root.unmount());
		const next = mount(<Skeleton delay={1000} />);
		expect(next.waiting()).toBe(false);
		act(() => next.root.unmount());
		vi.advanceTimersByTime(HANDOFF_MS * 2);
		const late = mount(<Skeleton delay={1000} />);
		expect(late.waiting()).toBe(true);
		act(() => late.root.unmount());
	});
});
