// Icon: one primitive for every kind. A lucide component, a stored lucide,
// emoji or gricon value, the fallback, and the gricon drawing itself.

import { Rocket } from "lucide-react";
import { act } from "react";
import { createRoot, type Root } from "react-dom/client";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { griconShapes, griconSvg } from "../../lib/gricon";
import { hasIcon, Icon } from "./icon";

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

const icons = () => [...host.querySelectorAll<HTMLElement>('[data-slot="icon"]')];
const kinds = () => icons().map((el) => el.getAttribute("data-kind"));
// The DOM respells `/>` as a closing tag; the drawing is the same.
const paths = (svg: string) => [...svg.matchAll(/ d="([^"]+)"/g)].map((m) => m[1]);

describe("gricon drawing", () => {
	it("draws the same svg for the same seed", () => {
		const svg = griconSvg("k3Xa9P", 16);
		expect(svg.startsWith("<svg")).toBe(true);
		expect(griconSvg("k3Xa9P", 16)).toBe(svg);
	});

	it("draws different seeds differently", () => {
		const seeds = ["k3Xa9P", "b8Rt", "quiet", "7f2", "a", "b"];
		expect(new Set(seeds.map((s) => griconSvg(s, 16))).size).toBe(seeds.length);
	});

	it("hands out the shapes without the svg around them", () => {
		const shapes = griconShapes("k3Xa9P", 16);
		expect(shapes.startsWith("<path")).toBe(true);
		expect(shapes).not.toContain("<svg");
	});
});

describe("Icon", () => {
	it("draws a lucide component, a bare name and a prefixed one as lucide svg", () => {
		act(() =>
			root.render(
				<>
					<Icon icon={Rocket} />
					<Icon icon="folder" />
					<Icon icon="lucide:FileText" />
				</>,
			),
		);
		expect(kinds()).toEqual(["lucide", "lucide", "lucide"]);
		for (const el of icons()) expect(el.tagName.toLowerCase()).toBe("svg");
		expect(icons()[2].getAttribute("class")).toContain("lucide-file-text");
	});

	it("draws an emoji as text sized to the box", () => {
		act(() => root.render(<Icon icon="emoji:🌱" size="lg" label="Seedling" />));
		const [el] = icons();
		expect(el.getAttribute("data-kind")).toBe("emoji");
		expect(el.textContent).toBe("🌱");
		expect(el.className).toContain("size-5");
		expect(el.className).toContain("text-2xl");
		expect(el.className).toContain("leading-none");
		expect(el.getAttribute("role")).toBe("img");
		expect(el.getAttribute("aria-label")).toBe("Seedling");
	});

	it("draws a gricon as svg at the box's pixel size, in its own colors", () => {
		act(() => root.render(<Icon icon="gricon:k3Xa9P" size="lg" tone="accent" />));
		const [el] = icons();
		expect(el.tagName.toLowerCase()).toBe("svg");
		expect(el.getAttribute("data-kind")).toBe("gricon");
		expect(el.getAttribute("viewBox")).toBe("0 0 20 20");
		expect(el.getAttribute("class")).toContain("size-5");
		expect(el.getAttribute("aria-hidden")).toBe("true");
		expect(paths(el.innerHTML)).toEqual(paths(griconSvg("k3Xa9P", 20)));
		expect(el.innerHTML).toContain('fill="#');
	});

	it("draws every kind at each size in the same box", () => {
		const sizes = [
			["xs", "size-3"],
			["sm", "size-3.5"],
			["md", "size-4"],
			["lg", "size-5"],
			["xl", "size-6"],
			["2xl", "size-8"],
			["3xl", "size-12"],
		] as const;
		act(() =>
			root.render(
				<>
					{sizes.map(([size]) =>
						["lucide:rocket", "emoji:🌱", "gricon:b8Rt"].map((icon) => (
							<Icon key={size + icon} icon={icon} size={size} />
						)),
					)}
				</>,
			),
		);
		const all = icons();
		expect(all).toHaveLength(sizes.length * 3);
		sizes.forEach(([, box], i) => {
			for (const el of all.slice(i * 3, i * 3 + 3)) {
				expect(el.getAttribute("class")?.split(" ")).toContain(box);
			}
		});
	});

	it("frames and inlines any kind", () => {
		act(() =>
			root.render(
				<>
					<Icon icon="gricon:k3Xa9P" framed tone="ok" />
					<Icon icon="emoji:🐱" inline />
				</>,
			),
		);
		const frame = host.querySelector('[data-slot="icon-frame"]');
		expect(frame?.className).toContain("bg-status-ok-wash");
		expect(frame?.querySelector('[data-kind="gricon"]')).not.toBeNull();
		const emoji = host.querySelector('[data-kind="emoji"]');
		expect(emoji?.className).toContain("size-[1em]");
		expect(emoji?.className).toContain("text-[1em]");
	});

	it("draws the fallback for junk, and nothing with no fallback", () => {
		act(() =>
			root.render(
				<>
					<Icon icon="nope:x" fallback="emoji:🐱" />
					<Icon icon="" fallback={Rocket} />
					<Icon icon="nope:x" />
					<Icon icon={undefined} />
				</>,
			),
		);
		expect(kinds()).toEqual(["emoji", "lucide"]);
		expect(icons()[0].textContent).toBe("🐱");
	});

	it("reaches the drawn element through its ref", () => {
		const seen: Element[] = [];
		act(() =>
			root.render(
				<>
					<Icon icon="emoji:🌱" ref={(el) => void (el && seen.push(el))} />
					<Icon icon="gricon:a" ref={(el) => void (el && seen.push(el))} />
				</>,
			),
		);
		expect(seen.map((el) => el.getAttribute("data-kind"))).toEqual(["emoji", "gricon"]);
	});

	it("knows what draws", () => {
		expect(hasIcon(Rocket)).toBe(true);
		expect(hasIcon("gricon:a")).toBe(true);
		expect(hasIcon("emoji:🌱")).toBe(true);
		expect(hasIcon("folder")).toBe(true);
		expect(hasIcon("🌱")).toBe(false);
		expect(hasIcon("")).toBe(false);
		expect(hasIcon(undefined)).toBe(false);
	});
});
