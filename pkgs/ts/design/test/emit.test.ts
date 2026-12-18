import { existsSync, readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";
import { hex } from "../src/color/engine.ts";
import { buildColor, ramps as generatorRamps } from "../src/color/index.ts";
import { ROLES } from "../src/color/roles.ts";
import {
	buildDocument,
	type Context,
	DEFAULT_CONTEXT,
	flatten,
	isToken,
	Resolved,
	ROLES_SOURCE,
	sets,
} from "../src/document/index.ts";
import { declarations, TYPO_FIELDS } from "../src/emit/format.ts";
import { cssName, emitAll, RESOLVER_FILE, redeclared, TOKENS_DIR } from "../src/emit/index.ts";
import { foundations } from "../src/foundations/index.ts";
import { rampSamples, ramps, values } from "../src/generated/tokens.ts";
import {
	type DtcgColor,
	MODES,
	RAMP_STEPS,
	RAMPS,
	SCOPES,
	type ScopeName,
	type TokenGroup,
} from "../src/types.ts";

const ROOT = join(import.meta.dirname, "..");
const color = buildColor();
const doc = buildDocument(color, foundations);
const outputs = emitAll(doc);
const css = outputs["generated/tokens.css"] as string;
const tailwind = outputs["generated/tailwind.css"] as string;

/** Every color value anywhere in a tree, including the layers of a shadow. */
function colorsIn(v: unknown, out: DtcgColor[] = []): DtcgColor[] {
	if (Array.isArray(v)) for (const x of v) colorsIn(x, out);
	else if (typeof v === "object" && v !== null) {
		if ((v as DtcgColor).colorSpace === "oklch") out.push(v as DtcgColor);
		else for (const x of Object.values(v)) colorsIn(x, out);
	}
	return out;
}

/** Declared custom property names per top-level CSS block selector (the @supports copies merged in). */
function blocks(text: string): Map<string, Set<string>> {
	const out = new Map<string, Set<string>>();
	for (const m of text.matchAll(/^\t?(:root|\[[^\]]+\]) \{\n([\s\S]*?)\n\t?\}/gm)) {
		const names = out.get(m[1] as string) ?? new Set<string>();
		for (const d of (m[2] as string).matchAll(/^\s*(--[\w-]+):/gm)) names.add(d[1] as string);
		out.set(m[1] as string, names);
	}
	return out;
}

describe("outputs", () => {
	it("are up to date with the source (run npm run build)", () => {
		for (const [rel, content] of Object.entries(outputs)) {
			const file = join(ROOT, rel);
			expect(existsSync(file), rel).toBe(true);
			expect(readFileSync(file, "utf8") === content, `${rel} is stale`).toBe(true);
		}
		const onDisk = readdirSync(join(ROOT, TOKENS_DIR)).map((f) => `${TOKENS_DIR}/${f}`);
		expect(onDisk.sort()).toEqual(
			Object.keys(outputs)
				.filter((k) => k.startsWith(`${TOKENS_DIR}/`))
				.sort(),
		);
	});

	it("are deterministic", () => {
		expect(emitAll(buildDocument(buildColor(), foundations))).toEqual(outputs);
	});
});

describe("color in the document", () => {
	const all = sets(doc).flatMap((s) => colorsIn(s.group));

	it("converts every OKLCH value back to its hex", () => {
		expect(all.length).toBeGreaterThan(500);
		const off = all.filter((c) => hex(...c.components) !== c.hex);
		expect(off).toEqual([]);
	});

	it("writes every primitive in every mode, with the same addresses", () => {
		const paths = MODES.map((m) =>
			flatten(doc.scoped.mode[m])
				.filter((f) => f.path.startsWith("color."))
				.map((f) => f.path),
		);
		const items = color.domains.flatMap((d) => d.groups[MODES[0]].flatMap((g) => g.items));
		expect(paths[0]?.length).toBe(items.length);
		expect(paths[1]).toEqual(paths[0]);
	});

	it("keeps alpha on alpha items and never on opaque ones", () => {
		for (const d of color.domains)
			for (const m of MODES)
				for (const g of d.groups[m])
					for (const i of g.items) {
						const t = (doc.scoped.mode[m].color as Record<string, Record<string, TokenGroup>>)[
							d.name
						]?.[g.sub]?.[i.idx];
						expect(isToken(t)).toBe(true);
						const v = (t as { $value: DtcgColor }).$value;
						expect(v.alpha).toBe(i.alpha?.[1]);
						expect(v.hex).toBe(i.hex ?? i.alpha?.[0]);
					}
	});
});

describe("roles", () => {
	const roles = flatten(doc.base).filter((f) => f.path.startsWith("role."));

	it("are the formula's roles, in its order, under valid DTCG names", () => {
		expect(roles.map((f) => f.path.slice(5))).toEqual(ROLES.map((r) => r.name));
		for (const f of roles) expect(f.path.slice(5)).toMatch(/^[a-z0-9-]+$/);
	});

	it("alias the address the formula binds", () => {
		for (const [i, f] of roles.entries())
			expect(f.token.$value).toBe(`{color.${ROLES[i]?.ref.join(".")}}`);
	});

	it("alias a color primitive that exists in every mode, and hold no value of their own", () => {
		for (const m of MODES) {
			const r = new Resolved(doc, { ...DEFAULT_CONTEXT, mode: m });
			for (const f of roles) {
				expect(f.token.$value).toMatch(/^\{color\.[^{}]+\}$/);
				const target = (f.token.$value as string).slice(1, -1);
				expect(r.get(target).type).toBe("color");
				expect(r.scopeOf.get(target)).toBe("mode");
			}
		}
	});

	it("are locked, citing the roles doc", () => {
		for (const f of roles)
			expect(f.token.$extensions?.["dev.nustack"]).toEqual({
				status: "locked",
				source: ROLES_SOURCE,
			});
	});
});

describe("tokens.css", () => {
	const declared = blocks(css);

	it("maps every token to a distinct custom property", () => {
		const r = new Resolved(doc, DEFAULT_CONTEXT);
		const names = [...r.tokens.values()].flatMap((f) => declarations(f).map((d) => d.name));
		expect(new Set(names).size).toBe(names.length);
	});

	it("gives each role its own variable --role-{name}, in every mode block", () => {
		for (const sel of [":root", ...MODES.map((m) => `[data-mode="${m}"]`)])
			for (const { name } of ROLES)
				expect(declared.get(sel)?.has(`--role-${name}`), `${sel} ${name}`).toBe(true);
	});

	it("declares every token on :root", () => {
		const r = new Resolved(doc, DEFAULT_CONTEXT);
		const root = declared.get(":root") as Set<string>;
		for (const f of r.tokens.values())
			for (const d of declarations(f)) expect(root.has(d.name), d.name).toBe(true);
	});

	it("declares every scoped alias again in each block of its scope", () => {
		const again = redeclared(doc);
		// The roles reach mode values, so they must be among them.
		expect(again.mode.length).toBeGreaterThanOrEqual(ROLES.length);
		for (const s of Object.keys(SCOPES) as ScopeName[]) {
			for (const v of SCOPES[s].values) {
				const block = declared.get(`[${SCOPES[s].attribute}="${v}"]`);
				expect(block, `${s} ${v}`).toBeDefined();
				const set = sets(doc).find((x) => x.scope === s && x.value === v)?.group as TokenGroup;
				for (const f of [...flatten(set), ...again[s]])
					for (const d of declarations(f)) expect(block?.has(d.name), `${v}: ${d.name}`).toBe(true);
			}
		}
	});

	it("only references custom properties it declares", () => {
		const root = declared.get(":root") as Set<string>;
		for (const m of css.matchAll(/var\((--[\w-]+)\)/g)) expect(root.has(m[1] as string)).toBe(true);
	});

	it("sets color-scheme per mode, and paints the generated hex, never a re-rounded oklch()", () => {
		expect(css).toMatch(/\[data-mode="light-1"\] \{\n\tcolor-scheme: light;/);
		expect(css).toMatch(/\[data-mode="dark-1"\] \{\n\tcolor-scheme: dark;/);
		expect(css).not.toMatch(/oklch\(/);
		expect(css).not.toMatch(/@supports/);
	});
});

describe("tailwind.css", () => {
	it("never maps a theme name to a custom property of the same name", () => {
		for (const m of tailwind.matchAll(/^\t(--[\w-]+): var\((--[\w-]+)\);$/gm))
			expect(m[1]).not.toBe(m[2]);
	});

	it("only reads custom properties tokens.css declares", () => {
		const root = blocks(css).get(":root") as Set<string>;
		for (const m of tailwind.matchAll(/var\((--[\w-]+)\)/g))
			expect(root.has(m[1] as string)).toBe(true);
	});

	it("maps each role into the namespaces of its property only, never into --color", () => {
		const spaces: Record<string, string[]> = {
			bg: ["--background-color"],
			text: ["--text-color", "--caret-color"],
			border: ["--border-color", "--outline-color", "--ring-color"],
			ring: ["--ring-color", "--outline-color"],
			fill: ["--fill"],
			stroke: ["--stroke"],
		};
		for (const { name } of ROLES) {
			const [head, ...rest] = name.split("-");
			const reads =
				tailwind.match(new RegExp(`^\\t--[\\w-]+: var\\(--role-${name}\\);$`, "gm")) ?? [];
			if (head === "syntax" || head === "ansi") {
				expect(reads, name).toEqual([]);
				expect(tailwind, name).toContain(`@utility ${name} {\n\tcolor: var(--role-${name});\n}`);
				continue;
			}
			const want = (spaces[head as string] ?? []).map(
				(ns) => `\t${ns}-${rest.join("-")}: var(--role-${name});`,
			);
			expect(reads.sort(), name).toEqual(want.sort());
		}
		expect(tailwind).not.toMatch(/^\t--color-/m);
	});
});

describe("DTCG files", () => {
	const files = Object.fromEntries(
		Object.entries(outputs)
			.filter(([k]) => k.startsWith(`${TOKENS_DIR}/`))
			.map(([k, v]) => [k.slice(TOKENS_DIR.length + 1), JSON.parse(v)]),
	) as Record<string, TokenGroup>;

	it("give every token a $type, own or inherited, and a $value, under valid names", () => {
		for (const [file, tree] of Object.entries(files)) {
			if (file === RESOLVER_FILE) continue;
			const walk = (g: TokenGroup, type: string | undefined, path: string) => {
				for (const [k, node] of Object.entries(g)) {
					if (k.startsWith("$")) continue;
					expect(k, `${file} ${path}`).toMatch(/^[^{}.$][^{}.]*$/);
					if (isToken(node)) {
						expect(node.$type ?? g.$type ?? type, `${file} ${path}.${k}`).toBeDefined();
					} else walk(node as TokenGroup, g.$type ?? type, `${path}.${k}`);
				}
			};
			walk(tree, undefined, "");
		}
	});

	it("have a resolver whose references all exist", () => {
		const res = files[RESOLVER_FILE] as unknown as {
			version: string;
			sets: Record<string, { sources: { $ref: string }[] }>;
			modifiers: Record<string, { contexts: Record<string, { $ref: string }[]>; default: string }>;
			resolutionOrder: { $ref: string }[];
		};
		expect(res.version).toBe("2025.10");
		const refs = [
			...Object.values(res.sets).flatMap((s) => s.sources),
			...Object.values(res.modifiers).flatMap((m) => Object.values(m.contexts).flat()),
		];
		for (const { $ref } of refs) expect(files[$ref], $ref).toBeDefined();
		for (const [name, m] of Object.entries(res.modifiers)) {
			expect(Object.keys(m.contexts).length).toBeGreaterThanOrEqual(2);
			expect(m.contexts[m.default], name).toBeDefined();
		}
		for (const { $ref } of res.resolutionOrder) {
			const [, kind, name] = $ref.split("/");
			expect(
				(res as unknown as Record<string, Record<string, unknown>>)[kind as string]?.[
					name as string
				],
			).toBeDefined();
		}
	});

	it("resolve every alias in every permutation", () => {
		for (const mode of SCOPES.mode.values)
			for (const pointer of SCOPES.pointer.values) {
				const r = new Resolved(doc, { mode, pointer } as Context);
				for (const f of r.tokens.values()) expect(() => r.value(f.token.$value)).not.toThrow();
			}
	});
});

/** Every declaration of a top-level block (never the @supports copy), as name to value. */
function declared(text: string, selector: string): Map<string, string> {
	const out = new Map<string, string>();
	const head = `\n${selector} {\n`;
	const i = text.indexOf(head);
	const body = text.slice(i + head.length, text.indexOf("\n}", i + head.length));
	for (const d of body.matchAll(/^\t(--[\w-]+): (.*);$/gm)) out.set(d[1] as string, d[2] as string);
	return out;
}

/** A custom property's value inside a scope block, var() resolved as the browser would (block, then :root). */
function cssResolve(scope: Map<string, string>, name: string): string {
	const root = declared(`\n${css}`, ":root");
	const look = (n: string): string => {
		const v = scope.get(n) ?? root.get(n);
		if (v === undefined) throw new Error(`${n} is not declared`);
		return v.replace(/var\((--[\w-]+)\)/g, (_, x: string) => look(x));
	};
	return look(name);
}

describe("generated tokens.ts", () => {
	it("gives the generator's hex on every ramp sample, and stays within 2/255 between them", () => {
		const ch = (h: string) => [1, 3, 5].map((i) => Number.parseInt(h.slice(i, i + 2), 16));
		for (const m of MODES) {
			const exact = generatorRamps(m);
			for (const n of RAMPS) {
				expect(rampSamples[m][n]).toHaveLength(RAMP_STEPS + 1);
				for (let i = 0; i <= 10; i++) expect(ramps(m)[n](i / 10)).toBe(exact[n](i / 10));
				for (let k = 0; k <= 1000; k++) {
					const t = k / 1000 + 0.00037;
					if (t > 1) continue;
					const d = ch(ramps(m)[n](t)).map((v, j) => Math.abs(v - (ch(exact[n](t))[j] as number)));
					expect(Math.max(...d), `${m} ${n} ${t}`).toBeLessThanOrEqual(2);
				}
			}
		}
	});

	it("gives the generator ramps the same value for a t whatever was sampled before", () => {
		const ts = Array.from({ length: 401 }, (_, k) => k / 400 + 0.0013).filter((t) => t <= 1);
		const sweep = (order: number[]) => {
			buildColor();
			return MODES.flatMap((m) => {
				const r = generatorRamps(m);
				const got = new Map(order.map((t) => [t, RAMPS.map((n) => r[n](t)).join(" ")]));
				return ts.map((t) => got.get(t));
			});
		};
		expect(sweep([...ts].reverse())).toEqual(sweep(ts));
	});

	it("gives each scope value its own foundation values, as tokens.css resolves them", () => {
		const check = (selector: string, vals: Record<string, unknown>) => {
			const scope = declared(css, selector);
			for (const [path, v] of Object.entries(vals)) {
				if (typeof v === "string") expect(v, path).toBe(cssResolve(scope, cssName(path)));
				else
					for (const [k, field] of Object.entries(TYPO_FIELDS))
						expect((v as Record<string, string>)[k], `${path} ${k}`).toBe(
							cssResolve(scope, `${cssName(path)}-${field}`),
						);
			}
		};
		for (const m of MODES) check(`[data-mode="${m}"]`, values.mode[m]);
		for (const p of SCOPES.pointer.values) check(`[data-pointer="${p}"]`, values.pointer[p]);
		expect(values.pointer.coarse["size.md.height"]).toBe("2.75rem");
		expect(values.mode["dark-1"]["elevation.raised"]).not.toBe(
			values.mode["light-1"]["elevation.raised"],
		);
	});

	it("names custom properties the way tokens.css does", () => {
		expect(cssName("color.status.red.9")).toBe("--status-red-9");
		expect(cssName("role.bg-surface-canvas")).toBe("--role-bg-surface-canvas");
		expect(cssName("space.4")).toBe("--space-4");
	});
});
