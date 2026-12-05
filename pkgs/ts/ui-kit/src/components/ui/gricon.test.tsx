// Gricon: one seed, one drawing; another seed, another; and IconMark draws it.

import { act, createElement } from "react";
import { createRoot, type Root } from "react-dom/client";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { Gricon, griconSvg } from "./gricon";
import { IconMark } from "./icon-mark";

(globalThis as unknown as { IS_REACT_ACT_ENVIRONMENT: boolean }).IS_REACT_ACT_ENVIRONMENT = true;

let host: HTMLDivElement;
let root: Root;

beforeEach(() => {
	host = document.createElement("div");
	document.body.append(host);
	root = createRoot(host);
});

afterEach(() => {
	act(() => root.unmount());
	host.remove();
});

describe("gricon", () => {
	it("draws the same svg for the same seed", () => {
		const svg = griconSvg("k3Xa9P", 16);
		expect(svg.startsWith("<svg")).toBe(true);
		expect(griconSvg("k3Xa9P", 16)).toBe(svg);
	});

	it("draws different seeds differently", () => {
		const seeds = ["k3Xa9P", "b8Rt", "quiet", "7f2", "a", "b"];
		expect(new Set(seeds.map((s) => griconSvg(s, 16))).size).toBe(seeds.length);
	});

	it("renders inline at its pixel size, decorative unless labelled", () => {
		act(() => root.render(createElement(Gricon, { seed: "k3Xa9P", size: 20 })));
		const box = host.querySelector('[data-slot="gricon"]') as HTMLElement;
		expect(box.querySelector("svg")?.getAttribute("width")).toBe("20");
		expect(box.style.getPropertyValue("--gricon-size")).toBe("20px");
		expect(box.getAttribute("aria-hidden")).toBe("true");
	});

	it("is what IconMark draws for a gricon value", () => {
		act(() => root.render(createElement(IconMark, { icon: "gricon:k3Xa9P" })));
		const mark = host.querySelector('[data-slot="icon-mark"]');
		expect(mark?.getAttribute("data-kind")).toBe("gricon");
		// The DOM respells `/>` as a closing tag; the drawing is the same.
		const d = (svg: string) => [...svg.matchAll(/ d="([^"]+)"/g)].map((m) => m[1]);
		expect(mark?.querySelector("svg")?.getAttribute("width")).toBe("16");
		expect(d(mark?.innerHTML ?? "")).toEqual(d(griconSvg("k3Xa9P", 16)));
	});
});
