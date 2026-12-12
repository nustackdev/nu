// The registry, and the registration side effect.
//
// The count pins the shipped types: a type that quietly falls out of a
// barrel takes the count with it.

import { describe, expect, it } from "vitest";
import { registry } from "../tree";
import { nodeEntries } from ".";

describe("node registry", () => {
	it("ships every type", () => {
		expect(Object.keys(nodeEntries)).toHaveLength(91);
	});

	it("names each type after its kit component, with no Ref suffix", () => {
		expect(nodeEntries.Section).toBeDefined();
		expect(nodeEntries.Dialog).toBeDefined();
		expect(nodeEntries.Text).toBeDefined();
		expect(Object.keys(nodeEntries).filter((type) => type.endsWith("Ref"))).toEqual([]);
	});

	it("gives every type a component", () => {
		const missing = Object.entries(nodeEntries)
			.filter(([, entry]) => !entry.component)
			.map(([type]) => type);
		expect(missing).toEqual([]);
	});

	it("registers on import", () => {
		for (const type of Object.keys(nodeEntries)) {
			expect(registry[type]).toBe(nodeEntries[type]);
		}
	});
});
