// The port is value-identical: every primitive, spectrum sample and rule result equals the experiment's golden dump.
import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";
import { buildColor } from "../src/color/index.ts";
import { MODES, type ModeId } from "../src/types.ts";

interface GoldenItem {
	idx: string;
	hex?: string;
	alpha?: [string, number];
}
interface GoldenGroup {
	sub: string;
	name: string;
	kind: string;
	items: GoldenItem[];
	samples?: string[];
}
interface GoldenDomain {
	groups: Record<ModeId, GoldenGroup[]>;
	rules: { text: string; results: Record<ModeId, { ok: boolean; value: string }> }[];
	roles: { role: string; ref: [string, string, string] }[];
}
const golden: { modes: ModeId[]; domains: Record<string, GoldenDomain> } = JSON.parse(
	readFileSync(new URL("./fixtures/color-golden.json", import.meta.url), "utf8"),
);
const model = buildColor();

describe("color golden", () => {
	it("has the golden's modes and domains, in order", () => {
		expect([...model.modes]).toEqual(golden.modes);
		expect([...MODES]).toEqual(golden.modes);
		expect(model.domains.map((d) => d.name)).toEqual(Object.keys(golden.domains));
	});

	for (const d of model.domains) {
		const g = golden.domains[d.name];
		describe(d.name, () => {
			for (const m of model.modes) {
				it(`${m}: every group and item equals the golden`, () => {
					const got = d.groups[m].map((x) => ({
						sub: x.sub,
						name: x.name,
						kind: x.kind,
						items: x.items.map((it) =>
							it.alpha
								? { idx: String(it.idx), alpha: [it.alpha[0], it.alpha[1]] }
								: { idx: String(it.idx), hex: it.hex },
						),
					}));
					const want = g.groups[m].map(({ samples: _, ...x }) => x);
					expect(got, `${d.name} ${m} groups`).toEqual(want);
				});

				it(`${m}: spectrum samples at t = 0, 0.1, ..., 1 equal the golden`, () => {
					d.groups[m].forEach((x, i) => {
						const want = g.groups[m][i].samples;
						expect(Boolean(x.fn), `${d.name} ${m} ${x.sub} ${x.name} has a ramp`).toBe(
							Boolean(want),
						);
						if (!x.fn || !want) return;
						const fn = x.fn;
						const got = [...Array(11)].map((_, k) => fn(k / 10));
						expect(got, `${d.name} ${m} ${x.sub} ${x.name} samples`).toEqual(want);
					});
				});

				it(`${m}: every rule's result equals the golden`, () => {
					expect(d.rules.map((r) => r.text)).toEqual(g.rules.map((r) => r.text));
					d.rules.forEach((r, i) => {
						const x = r.check(m);
						expect({ ok: x.ok, value: x.value }, `${d.name} ${m} rule "${r.text}"`).toEqual(
							g.rules[i].results[m],
						);
					});
				});
			}

			it("roles equal the golden, as full refs", () => {
				expect(d.roles.map((r) => ({ role: r.role, ref: [...r.ref] }))).toEqual(g.roles);
			});
		});
	}

	it("a second build gives the same values", () => {
		// ramps are fresh closures per build, so compare what they produce, not the functions
		const values = (ds: typeof model.domains) =>
			ds.map((d) =>
				model.modes.map((m) =>
					d.groups[m].map(({ fn, ...g }) => ({ ...g, samples: fn ? [0, 0.5, 1].map(fn) : null })),
				),
			);
		const first = values(model.domains);
		expect(values(buildColor().domains)).toEqual(first);
	});
});
