// tailwind.css and tailwind.strict.css compiled with the real Tailwind: the utilities a kit writes come out
// as Nu values, and the strict variant drops Tailwind's defaults.
import { compile } from "@tailwindcss/node";
import { describe, expect, it } from "vitest";
import { buildColor } from "../src/color/index.ts";
import { buildDocument } from "../src/document/index.ts";
import { emitAll } from "../src/emit/index.ts";
import { foundations } from "../src/foundations/index.ts";

const outputs = emitAll(buildDocument(buildColor(), foundations));
const BASE = import.meta.dirname;

async function build(file: string, candidates: string[]): Promise<string> {
	const theme = outputs[file] as string;
	const c = await compile(`@import "tailwindcss";\n${theme}`, { base: BASE, onDependency() {} });
	return c.build(candidates);
}

/** The body of every rule for one utility class, joined. */
function rule(css: string, cls: string): string {
	const sel = `.${cls.replace(/[@:.]/g, (m) => `\\${m}`)} {`;
	const out: string[] = [];
	for (let i = css.indexOf(sel); i >= 0; i = css.indexOf(sel, i + 1)) {
		let depth = 0;
		let j = i + sel.length - 1;
		for (; j < css.length; j++) {
			if (css[j] === "{") depth++;
			else if (css[j] === "}" && --depth === 0) break;
		}
		out.push(css.slice(i + sel.length, j));
	}
	return out.join("\n");
}

describe("tailwind.css compiled", async () => {
	const css = await build("generated/tailwind.css", [
		"@max-stack:flex-col",
		"@form:grid",
		"max-w-reading",
		"max-w-prose",
		"text-display",
		"text-code",
		"text-title-1",
	]);

	it("turns width tokens into container queries", () => {
		expect(rule(css, "@max-stack:flex-col")).toContain("@container (width < 35rem)");
		expect(rule(css, "@form:grid")).toContain("@container (width >= 30rem)");
	});

	it("gives Nu's prose width as max-w-reading; max-w-prose stays Tailwind's", () => {
		expect(rule(css, "max-w-reading")).toContain("var(--container-reading)");
		expect(css).toMatch(/--container-reading: 40rem;/);
		expect(rule(css, "max-w-prose")).toContain("65ch");
	});

	it("carries every text role's weight, and a code face where the role has one", () => {
		expect(rule(css, "text-display")).toContain("font-weight");
		expect(rule(css, "text-title-1")).toContain("font-weight");
		expect(rule(css, "text-code")).toContain("font-family: var(--type-code-font-family)");
	});
});

describe("tailwind.strict.css compiled", async () => {
	const off = [
		"bg-red-500",
		"text-gray-500",
		"shadow-md",
		"rounded-3xl",
		"font-normal",
		"@md:flex",
	];
	const on = ["bg-bg-canvas", "shadow-raised", "rounded-md", "text-body", "font-mono", "p-4"];
	const css = await build("generated/tailwind.strict.css", [...off, ...on]);

	it("drops Tailwind's default theme", () => {
		for (const c of off) expect(rule(css, c), c).toBe("");
	});

	it("keeps every Nu utility", () => {
		for (const c of on) expect(rule(css, c), c).not.toBe("");
	});
});
