// The checker as build test: every rule holds, every opaque value sits in its sub-sphere, every role resolves.
import { describe, expect, it } from "vitest";
import { type CheckKind, checkColor } from "../src/color/check.ts";
import { buildColor } from "../src/color/index.ts";
import type { ColorRole } from "../src/types.ts";

const model = buildColor();

const cases: [CheckKind, string][] = [
	["rule", "every rule holds"],
	["tube", "every opaque value is inside its sub-sphere"],
];

describe("color checker", () => {
	for (const d of model.domains) {
		describe(d.name, () => {
			for (const m of model.modes) {
				const failures = checkColor(model, { domain: d.name, mode: m });
				for (const [kind, title] of cases)
					it(`${m}: ${title}`, () => {
						expect(failures.filter((f) => f.kind === kind).map((f) => f.message)).toEqual([]);
					});
			}
		});
	}

	for (const m of model.modes)
		it(`${m}: every role resolves`, () => {
			const failures = checkColor(model, { mode: m }).filter((f) => f.kind === "role");
			expect(failures.map((f) => f.message)).toEqual([]);
		});

	it("fails a role whose address does not exist, in every mode", () => {
		const bad: ColorRole = { name: "bg-nowhere", family: "exception", ref: ["line", "slate", "x"] };
		const failures = checkColor(model, {}, [bad]).filter((f) => f.kind === "role");
		expect(failures.map((f) => f.mode)).toEqual([...model.modes]);
	});
});
