import { existsSync, readFileSync } from "node:fs";
import { homedir } from "node:os";
import { join } from "node:path";
import { describe, expect, it } from "vitest";
import { foundations } from "../src/foundations/index.ts";
import {
	type ColorDomain,
	type ColorGroup,
	type ColorModel,
	type FoundationTokens,
	MODES,
	type ModeId,
	SCOPES,
	type ScopeName,
	type Token,
	type TokenGroup,
	type TokenType,
} from "../src/types.ts";
import golden from "./fixtures/color-golden.json" with { type: "json" };

const DOCS =
	process.env.NU_DESIGN_DOCS ??
	join(homedir(), "Projects/arkkln/go/projects/nustackdev/design-next");

// ---------- a color model stub from the golden, until the color port lands ----------

function srgbToOklch(hex: string) {
	const n = Number.parseInt(hex.slice(1), 16);
	const lin = [(n >> 16) & 255, (n >> 8) & 255, n & 255].map((c) => {
		const v = c / 255;
		return v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4;
	});
	const [r, g, b] = lin as [number, number, number];
	const l = Math.cbrt(0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b);
	const m = Math.cbrt(0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b);
	const s = Math.cbrt(0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b);
	const L = 0.2104542553 * l + 0.793617785 * m - 0.0040720468 * s;
	const A = 1.9779984951 * l - 2.428592205 * m + 0.4505937099 * s;
	const B = 0.0259040371 * l + 0.7827717662 * m - 0.808675766 * s;
	const h = (Math.atan2(B, A) * 180) / Math.PI;
	return { L, C: Math.hypot(A, B), h: h < 0 ? h + 360 : h };
}

interface GoldenDomain {
	groups: Record<ModeId, ColorGroup[]>;
}

const colorStub: ColorModel = {
	modes: MODES,
	domains: Object.entries(golden.domains as unknown as Record<string, GoldenDomain>).map(
		([name, d]): ColorDomain => ({
			name,
			job: "",
			subspheres: [],
			groups: d.groups,
			roles: [],
			rules: [],
			decisions: [],
			proposals: [],
		}),
	),
	inTube: () => ({ ok: true, off: 0, why: "" }),
	lch: srgbToOklch,
	ramps: () => ({ sequential: () => "", divergingBelow: () => "", divergingAbove: () => "" }),
};

const built: FoundationTokens[] = foundations.map((f) =>
	typeof f === "function" ? f(colorStub) : f,
);

// ---------- walking ----------

interface Found {
	path: string;
	type: TokenType | undefined;
	token: Token;
}

function isToken(node: unknown): node is Token {
	return typeof node === "object" && node !== null && "$value" in node;
}

function walk(group: TokenGroup, prefix = "", inherited?: TokenType): Found[] {
	const type = group.$type ?? inherited;
	const out: Found[] = [];
	for (const [key, node] of Object.entries(group)) {
		if (key.startsWith("$") || typeof node !== "object" || node === null) continue;
		const path = prefix ? `${prefix}.${key}` : key;
		if (isToken(node)) out.push({ path, type: node.$type ?? type, token: node });
		else out.push(...walk(node as TokenGroup, path, type));
	}
	return out;
}

/** Every tree in every foundation: base, then each scope value. */
function trees(): { where: string; foundation: string; tokens: Found[] }[] {
	const out: { where: string; foundation: string; tokens: Found[] }[] = [];
	for (const f of built) {
		out.push({ where: `${f.name} base`, foundation: f.name, tokens: walk(f.base) });
		for (const [scope, values] of Object.entries(f.scoped ?? {})) {
			for (const [value, tree] of Object.entries(values)) {
				out.push({ where: `${f.name} ${scope}=${value}`, foundation: f.name, tokens: walk(tree) });
			}
		}
	}
	return out;
}

const all = trees().flatMap((t) => t.tokens.map((x) => ({ ...x, where: t.where })));
const allPaths = new Set(all.map((t) => t.path));

// ---------- value shapes ----------

const ALIAS = /^\{[a-z0-9-]+(\.[a-z0-9-]+)*\}$/;
const isAlias = (v: unknown): v is string => typeof v === "string" && ALIAS.test(v);
const isNum = (v: unknown): v is number => typeof v === "number" && Number.isFinite(v);
const obj = (v: unknown) =>
	typeof v === "object" && v !== null ? (v as Record<string, unknown>) : null;

const SHAPES: Partial<Record<TokenType, (v: unknown) => boolean>> = {
	dimension: (v) => {
		const o = obj(v);
		return !!o && isNum(o.value) && (o.unit === "px" || o.unit === "rem");
	},
	duration: (v) => {
		const o = obj(v);
		return !!o && isNum(o.value) && o.value >= 0 && (o.unit === "ms" || o.unit === "s");
	},
	cubicBezier: (v) =>
		Array.isArray(v) &&
		v.length === 4 &&
		v.every(isNum) &&
		v[0] >= 0 &&
		v[0] <= 1 &&
		v[2] >= 0 &&
		v[2] <= 1,
	fontFamily: (v) =>
		typeof v === "string" ||
		(Array.isArray(v) && v.length > 0 && v.every((s) => typeof s === "string")),
	fontWeight: (v) => isNum(v) && v >= 1 && v <= 1000,
	number: isNum,
	color: (v) => {
		const o = obj(v);
		const c = o?.components;
		return (
			!!o &&
			o.colorSpace === "oklch" &&
			Array.isArray(c) &&
			c.length === 3 &&
			c.every(isNum) &&
			typeof o.hex === "string" &&
			/^#[0-9a-f]{6}$/.test(o.hex) &&
			(o.alpha === undefined || (isNum(o.alpha) && o.alpha >= 0 && o.alpha <= 1))
		);
	},
};

const sub = (type: TokenType, v: unknown) => isAlias(v) || (SHAPES[type]?.(v) ?? false);

SHAPES.shadow = (v) => {
	const layers = Array.isArray(v) ? v : [v];
	return (
		layers.length > 0 &&
		layers.every((l) => {
			const o = obj(l);
			return (
				!!o &&
				sub("color", o.color) &&
				["offsetX", "offsetY", "blur", "spread"].every((k) => sub("dimension", o[k])) &&
				(o.inset === undefined || typeof o.inset === "boolean")
			);
		})
	);
};

SHAPES.typography = (v) => {
	const o = obj(v);
	return (
		!!o &&
		sub("fontFamily", o.fontFamily) &&
		sub("dimension", o.fontSize) &&
		sub("fontWeight", o.fontWeight) &&
		sub("dimension", o.letterSpacing) &&
		sub("number", o.lineHeight)
	);
};

function aliasesIn(v: unknown): string[] {
	if (isAlias(v)) return [v.slice(1, -1)];
	if (Array.isArray(v)) return v.flatMap(aliasesIn);
	const o = obj(v);
	return o ? Object.values(o).flatMap(aliasesIn) : [];
}

// ---------- tests ----------

describe("foundations", () => {
	it("builds every foundation once, with tokens", () => {
		const names = built.map((f) => f.name);
		expect(new Set(names).size).toBe(names.length);
		expect(all.length).toBeGreaterThan(100);
	});

	it("gives every token a $type, own or inherited, and a value of that type's shape", () => {
		const bad = all.filter((t) => !t.type || !sub(t.type, t.token.$value));
		expect(bad.map((t) => `${t.where}: ${t.path} (${t.type})`)).toEqual([]);
	});

	it("resolves every alias to a token that exists", () => {
		const missing = all.flatMap((t) =>
			aliasesIn(t.token.$value)
				.filter((a) => !allPaths.has(a))
				.map((a) => `${t.where}: ${t.path} -> ${a}`),
		);
		expect(missing).toEqual([]);
	});

	it("puts a scoped token in every value of its scope and never in base", () => {
		const problems: string[] = [];
		for (const f of built) {
			const basePaths = new Set(walk(f.base).map((t) => t.path));
			const seen = new Set<string>();
			for (const [scope, values] of Object.entries(f.scoped ?? {})) {
				const expected = SCOPES[scope as ScopeName].values;
				expect(Object.keys(values).sort()).toEqual([...expected].sort());
				const sets = expected.map((v) => new Set(walk(values[v] ?? {}).map((t) => t.path)));
				const union = new Set(sets.flatMap((s) => [...s]));
				for (const p of union) {
					expected.forEach((v, i) => {
						if (!sets[i]?.has(p)) problems.push(`${f.name}: ${p} missing in ${scope}=${v}`);
					});
					if (basePaths.has(p)) problems.push(`${f.name}: ${p} in base and in ${scope}`);
					if (seen.has(p)) problems.push(`${f.name}: ${p} varies by two scopes`);
				}
				for (const p of union) seen.add(p);
			}
		}
		expect(problems).toEqual([]);
	});

	it("never defines a path twice across foundations", () => {
		const owner = new Map<string, string>();
		const dupes: string[] = [];
		for (const f of built) {
			const paths = new Set(
				trees()
					.filter((t) => t.foundation === f.name)
					.flatMap((t) => t.tokens.map((x) => x.path)),
			);
			for (const p of paths) {
				const prev = owner.get(p);
				if (prev && prev !== f.name) dupes.push(`${p}: ${prev} and ${f.name}`);
				owner.set(p, f.name);
			}
		}
		expect(dupes).toEqual([]);
	});

	it("gives every token a status, and proposed ones a derivation", () => {
		const bad = all.filter((t) => {
			const ext = t.token.$extensions?.["dev.nustack"];
			if (!ext || !["locked", "proposed", "draft"].includes(ext.status)) return true;
			return ext.status === "proposed" && !t.token.$description;
		});
		expect(bad.map((t) => `${t.where}: ${t.path}`)).toEqual([]);
	});

	it.skipIf(!existsSync(DOCS))("cites a source doc that exists under design-next", () => {
		const bad = all.filter((t) => {
			const source = t.token.$extensions?.["dev.nustack"].source;
			if (!source) return true;
			return !source.endsWith(".md") || !existsSync(join(DOCS, source));
		});
		expect(
			bad.map((t) => `${t.where}: ${t.path} -> ${t.token.$extensions?.["dev.nustack"].source}`),
		).toEqual([]);
	});
	it.skipIf(!existsSync(DOCS))(
		"locks a value only where its source doc is not proposed or draft",
		() => {
			const status = new Map<string, string>();
			const docStatus = (source: string) => {
				if (!status.has(source)) {
					const text = readFileSync(join(DOCS, source), "utf8");
					status.set(source, /^Status: (\w+)/m.exec(text)?.[1] ?? "");
				}
				return status.get(source);
			};
			const bad = all.filter((t) => {
				const ext = t.token.$extensions?.["dev.nustack"];
				if (ext?.status !== "locked" || !ext.source || !existsSync(join(DOCS, ext.source)))
					return false;
				return ["proposed", "draft"].includes(docStatus(ext.source) ?? "");
			});
			expect(
				bad.map((t) => `${t.where}: ${t.path} -> ${t.token.$extensions?.["dev.nustack"].source}`),
			).toEqual([]);
		},
	);
});

describe("elevation", () => {
	const elevation = built.find((f) => f.name === "elevation");
	const shadowOf = (mode: ModeId) => {
		const group = elevation?.scoped?.mode?.[mode]?.elevation as TokenGroup;
		return Object.fromEntries(
			walk(group).map((t) => [t.path, t.token.$value as Record<string, unknown>[]]),
		);
	};
	const goldenShadow = (mode: ModeId) => {
		const overlay = colorStub.domains.find((d) => d.name === "overlay");
		const item = overlay?.groups[mode]
			.find((g) => g.name === "cover")
			?.items.find((i) => i.idx === "shadow");
		return item?.alpha as readonly [string, number];
	};

	it("builds every layer from the overlay slate shadow, never above its full strength", () => {
		for (const mode of MODES) {
			const [hex, full] = goldenShadow(mode);
			for (const layers of Object.values(shadowOf(mode))) {
				const outer = layers.filter((l) => !l.inset);
				expect(outer).toHaveLength(2);
				for (const l of outer) {
					const c = l.color as { hex: string; alpha: number };
					expect(c.hex).toBe(hex);
					expect(c.alpha).toBeGreaterThan(0);
					expect(c.alpha).toBeLessThanOrEqual(full);
				}
			}
		}
	});

	it("grows with height and is heavier in dark", () => {
		const alphas = (mode: ModeId) =>
			["raised", "floating", "modal"].map((n) =>
				(shadowOf(mode)[n] ?? [])
					.filter((l) => !l.inset)
					.map((l) => (l.color as { alpha: number }).alpha),
			);
		for (const mode of MODES) {
			const [r, f, m] = alphas(mode);
			expect(f?.[1]).toBeGreaterThan(r?.[1] ?? 1);
			expect(m?.[1]).toBeGreaterThan(f?.[1] ?? 1);
		}
		const light = alphas("light-1").flat();
		const dark = alphas("dark-1").flat();
		for (const [i, a] of light.entries()) expect(dark[i]).toBeGreaterThan(a);
	});

	it("draws the lit top edge in dark only", () => {
		for (const layers of Object.values(shadowOf("dark-1"))) {
			expect(layers.filter((l) => l.inset)).toHaveLength(1);
		}
		for (const layers of Object.values(shadowOf("light-1"))) {
			expect(layers.filter((l) => l.inset)).toHaveLength(0);
		}
	});
});
