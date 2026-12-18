// Dumps every role from the role formula experiment: its family, its address and its value per mode.
// The output (test/fixtures/roles-formula.json) is the contract the TS port in src/color/roles.ts must match.
// Running the formula also rewrites its own roles.js, as `node formula.cjs` does.
// usage: node scripts/roles.cjs <path to 39-color-roles> > test/fixtures/roles-formula.json
const fs = require("node:fs"),
	path = require("node:path"),
	vm = require("node:vm");
const dir = path.resolve(process.argv[2]);
const log = console.log;
console.log = () => {};
const { roles } = require(path.join(dir, "formula.cjs"));
console.log = log;
const ctx = {};
vm.createContext(ctx);
vm.runInContext(`${fs.readFileSync(path.join(dir, "roles.js"), "utf8")}\nthis.ROLES = ROLES;`, ctx);
const modes = Object.keys(ctx.ROLES);
const out = {
	source: "design-next/08-research/03-experiments/39-color-roles/formula.cjs",
	modes,
	roles: roles.map((r) => ({
		name: r.name,
		family: r.family,
		ref: [...r.addr],
		values: Object.fromEntries(modes.map((m) => [m, ctx.ROLES[m][r.name].value])),
	})),
};
process.stdout.write(`${JSON.stringify(out, null, "\t")}\n`);
