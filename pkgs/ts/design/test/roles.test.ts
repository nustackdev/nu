// The role formula: the TS port gives the experiment's roles (test/fixtures/roles-formula.json, dumped by
// scripts/roles.cjs from formula.cjs), every name follows the grammar of 04-roles.md, every role resolves.
import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";
import { buildColor } from "../src/color/index.ts";
import { HUES, ROLES } from "../src/color/roles.ts";
import { buildDocument, DEFAULT_CONTEXT, Resolved } from "../src/document/index.ts";
import { colorCss } from "../src/emit/format.ts";
import { foundations } from "../src/foundations/index.ts";
import {
	BARE_ROLE_HEADS,
	type DtcgColor,
	MODES,
	ROLE_FAMILIES,
	ROLE_PROPERTIES,
	type RoleFamily,
} from "../src/types.ts";

interface FormulaRole {
	name: string;
	family: RoleFamily;
	ref: [string, string, string];
	values: Record<string, string>;
}
const formula: { modes: string[]; roles: FormulaRole[] } = JSON.parse(
	readFileSync(new URL("./fixtures/roles-formula.json", import.meta.url), "utf8"),
);
const doc = buildDocument(buildColor(), foundations);

/** The counts 04-roles.md states per family. */
const SPEC_COUNTS: Record<RoleFamily, number> = {
	emphasis: 87,
	identity: 99,
	structure: 32,
	interaction: 11,
	action: 19,
	controls: 16,
	overlay: 4,
	"brand-grounds": 10,
	data: 49,
	code: 41,
	exception: 3,
};

const count = (list: readonly { family: RoleFamily }[]) => {
	const out: Partial<Record<RoleFamily, number>> = {};
	for (const r of list) out[r.family] = (out[r.family] ?? 0) + 1;
	return out;
};

describe("role formula", () => {
	it("gives 371 roles, per family as the spec and the formula count them", () => {
		expect(ROLES).toHaveLength(371);
		expect(formula.roles).toHaveLength(371);
		expect(count(ROLES)).toEqual(SPEC_COUNTS);
		expect(count(formula.roles)).toEqual(SPEC_COUNTS);
		expect(Object.keys(SPEC_COUNTS)).toEqual([...ROLE_FAMILIES]);
	});

	it("binds the same names to the same addresses as formula.cjs, in its order", () => {
		const got = ROLES.map((r) => ({ name: r.name, family: r.family, ref: [...r.ref] }));
		const want = formula.roles.map(({ values: _, ...r }) => r);
		expect(got).toEqual(want);
	});

	it("resolves every role to the formula's value in every mode, apart from one memo-order rounding", () => {
		expect([...MODES].sort()).toEqual([...formula.modes].sort());
		const apart: Record<string, string> = {};
		for (const m of MODES) {
			const r = new Resolved(doc, { ...DEFAULT_CONTEXT, mode: m });
			for (const f of formula.roles) {
				const value = r.value(r.get(`role.${f.name}`).token.$value) as DtcgColor;
				const got = colorCss(value, "srgb");
				if (got !== f.values[m]) apart[`${m} ${f.ref.join(".")}`] = `${f.values[m]} -> ${got}`;
			}
		}
		// formula.cjs reads each address lazily, in role order, from an unsealed experiment, so its gamut memo
		// rounds this one primitive a step apart from the experiment's own dump (scripts/golden.cjs). The
		// generator matches the dump, as the golden test proves; the address is the formula's.
		expect(apart).toEqual({
			"light-1 identity.goldenrod.subtler": "#fce2a2 -> #fce2a3",
			"dark-1 identity.goldenrod.text-bold": "#fce2a2 -> #fce2a3",
		});
		const golden = JSON.parse(
			readFileSync(new URL("./fixtures/color-golden.json", import.meta.url), "utf8"),
		);
		const item = (m: string, sub: string, idx: string) =>
			golden.domains.identity.groups[m]
				.find((g: { sub: string }) => g.sub === sub)
				.items.find((i: { idx: string }) => i.idx === idx).hex;
		expect(item("light-1", "goldenrod", "subtler")).toBe("#fce2a3");
		expect(item("dark-1", "goldenrod", "text-bold")).toBe("#fce2a3");
	});

	it("has no duplicate names", () => {
		const names = ROLES.map((r) => r.name);
		expect(new Set(names).size).toBe(names.length);
	});

	it("names every role {property}-{intent}-{variant}-{state}, or syntax-* and ansi-*", () => {
		const heads = new Set<string>([...ROLE_PROPERTIES, ...BARE_ROLE_HEADS]);
		for (const { name, family } of ROLES) {
			expect(name, name).toMatch(/^[a-z][a-z0-9]*(-[a-z0-9]+)+$/);
			const [head] = name.split("-");
			expect(heads.has(head as string), name).toBe(true);
			// Only the code family drops the property (rule 7).
			if ((BARE_ROLE_HEADS as readonly string[]).includes(head as string))
				expect(family, name).toBe("code");
			// No icon property; icons take text roles (rule 2).
			expect(name, name).not.toMatch(/^icon-/);
		}
	});

	it("puts a label on a fill as on plus the fill without its property (rule 3)", () => {
		const names = new Set(ROLES.map((r) => r.name));
		for (const { name } of ROLES) {
			const on = /^text-on-(.+-bold)$/.exec(name);
			if (on) expect(names.has(`bg-${on[1]}`), name).toBe(true);
		}
	});

	it("uses hue names only for identity, apart from the ANSI contract names", () => {
		const hues = new Set<string>(HUES);
		for (const { name, family } of ROLES) {
			if (family === "identity" || name.startsWith("ansi-")) continue;
			for (const part of name.split("-")) expect(hues.has(part), name).toBe(false);
		}
	});

	it("keeps hover and press as the last part wherever they are a state", () => {
		// bg-hover, bg-press and bg-press-strong are washes: there hover and press are the intent.
		const washes = new Set(["bg-hover", "bg-press", "bg-press-strong"]);
		for (const { name } of ROLES) {
			if (washes.has(name)) continue;
			const parts = name.split("-");
			parts.forEach((p, i) => {
				if (p === "hover" || p === "press") expect(i, name).toBe(parts.length - 1);
			});
		}
	});
});
