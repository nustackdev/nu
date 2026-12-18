// Dumps every primitive, per domain and mode, from the color experiment the generator was ported from.
// The output (test/fixtures/color-golden.json) is the value-identical contract: the TS generator must match it hex for hex.
// usage: node scripts/golden.cjs <path to 26-color-primitives> > test/fixtures/color-golden.json
const fs = require("node:fs"),
	path = require("node:path"),
	vm = require("node:vm");
const dir = path.resolve(process.argv[2]);
const ctx = { console };
ctx.globalThis = ctx;
vm.createContext(ctx);
for (const f of require(path.join(dir, "files.js")))
	vm.runInContext(fs.readFileSync(path.join(dir, f), "utf8"), ctx, { filename: f });
const NU = ctx.NU,
	modes = NU.MODES.map((m) => m.id),
	out = {
		source: "design-next/08-research/03-experiments/26-color-primitives",
		modes,
		domains: {},
	};
for (const d of NU.DOMAINS) {
	const dom = { groups: {}, rules: [], roles: [] };
	out.domains[d.name] = dom;
	for (const m of modes)
		dom.groups[m] = NU.groups(d.name, m).map((g) => ({
			sub: g.sub,
			name: g.name,
			kind: g.kind,
			items: g.items.map((it) =>
				it.alpha
					? { idx: String(it.idx), alpha: [it.alpha[0], it.alpha[1]] }
					: { idx: String(it.idx), hex: it.hex },
			),
			...(g.fn ? { samples: [...Array(11)].map((_, i) => g.fn(i / 10)) } : {}),
		}));
	for (const r of d.rules || [])
		dom.rules.push({
			text: r.text,
			results: Object.fromEntries(
				modes.map((m) => {
					const x = r.check(m);
					return [m, { ok: !!x.ok, value: String(x.value) }];
				}),
			),
		});
	for (const r of d.roles || [])
		dom.roles.push({ role: r.role, ref: r.ref.length === 2 ? [d.name, ...r.ref] : [...r.ref] });
}
process.stdout.write(`${JSON.stringify(out, null, "\t")}\n`);
