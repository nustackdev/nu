// Writes test/fixtures/color-golden.json from the TS generator, in the shape scripts/golden.cjs dumped from the experiment.
// Run it only for an intended color change, after reading what moved in the failing golden test.
// usage: node scripts/golden.ts
import { writeFileSync } from "node:fs";
import { buildColor } from "../src/color/index.ts";

const model = buildColor();
const out = {
	source: "pkgs/ts/design/src/color",
	modes: [...model.modes],
	domains: Object.fromEntries(
		model.domains.map((d) => [
			d.name,
			{
				groups: Object.fromEntries(
					model.modes.map((m) => [
						m,
						d.groups[m].map((g) => ({
							sub: g.sub,
							name: g.name,
							kind: g.kind,
							items: g.items.map((it) =>
								it.alpha
									? { idx: String(it.idx), alpha: [it.alpha[0], it.alpha[1]] }
									: { idx: String(it.idx), hex: it.hex },
							),
							...(g.fn
								? { samples: [...Array(11)].map((_, i) => (g.fn as (t: number) => string)(i / 10)) }
								: {}),
						})),
					]),
				),
				rules: d.rules.map((r) => ({
					text: r.text,
					results: Object.fromEntries(
						model.modes.map((m) => {
							const x = r.check(m);
							return [m, { ok: !!x.ok, value: String(x.value) }];
						}),
					),
				})),
				roles: d.roles.map((r) => ({ role: r.role, ref: [...r.ref] })),
			},
		]),
	),
};
const path = new URL("../test/fixtures/color-golden.json", import.meta.url);
writeFileSync(path, `${JSON.stringify(out, null, "\t")}\n`);
console.log(`wrote ${path.pathname}`);
