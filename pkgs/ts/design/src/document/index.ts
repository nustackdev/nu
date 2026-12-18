// The token document: color and every foundation merged into one DTCG tree per set.

import {
	type ColorModel,
	type FoundationSource,
	MODES,
	POINTERS,
	RAMP_STEPS,
	RAMPS,
	type TokenDocument,
	type TokenGroup,
} from "../types.ts";
import { colorTree, roleTree } from "./color.ts";
import { DEFAULT_CONTEXT, flatten, merge, Resolved } from "./tree.ts";

export { dtcgColor, PRECISION, ROLES_SOURCE, roleTree } from "./color.ts";
export * from "./tree.ts";

const empty = <K extends string>(keys: readonly K[]) =>
	Object.fromEntries(keys.map((k) => [k, {} as TokenGroup])) as Record<K, TokenGroup>;

/**
 * Colors go per mode, the formula's roles into base (an alias holds no value; the mode in effect resolves it), and each
 * foundation's base and scoped trees into the matching sets. A path defined twice anywhere throws.
 */
export function buildDocument(color: ColorModel, foundations: FoundationSource[]): TokenDocument {
	const doc: TokenDocument = {
		base: { role: roleTree() },
		scoped: { mode: empty(MODES), pointer: empty(POINTERS) },
		ramps: Object.fromEntries(
			MODES.map((m) => {
				const r = color.ramps(m);
				const sample = (n: (typeof RAMPS)[number]) =>
					Array.from({ length: RAMP_STEPS + 1 }, (_, k) => r[n](k / RAMP_STEPS));
				return [m, Object.fromEntries(RAMPS.map((n) => [n, sample(n)]))];
			}),
		) as TokenDocument["ramps"],
	};
	for (const m of MODES) doc.scoped.mode[m].color = colorTree(color, m);

	for (const source of foundations) {
		const f = typeof source === "function" ? source(color) : source;
		merge(doc.base, structuredClone(f.base), f.name);
		for (const [scope, values] of Object.entries(f.scoped ?? {})) {
			const target = doc.scoped[scope as keyof TokenDocument["scoped"]];
			for (const [value, tree] of Object.entries(values ?? {})) {
				const set = target[value as keyof typeof target];
				if (!set) throw new Error(`${f.name}: unknown ${scope} value ${value}`);
				merge(set, structuredClone(tree), `${f.name}.${scope}.${value}`);
			}
		}
	}
	check(doc);
	return doc;
}

/** No path in two sets of different scopes, and every alias resolves in the default permutation. */
function check(doc: TokenDocument): void {
	const owner = new Map<string, string>();
	const claim = (group: TokenGroup, set: string, scope: string) => {
		for (const { path } of flatten(group)) {
			const o = owner.get(path);
			if (o && o !== scope) throw new Error(`document: ${path} is in ${o} and ${set}`);
			owner.set(path, scope);
		}
	};
	claim(doc.base, "base", "base");
	for (const m of MODES) claim(doc.scoped.mode[m], `mode ${m}`, "mode");
	for (const p of POINTERS) claim(doc.scoped.pointer[p], `pointer ${p}`, "pointer");
	// A path missing from one value of its scope would keep the root's value inside that subtree.
	for (const values of Object.values(doc.scoped)) {
		const keys = Object.values(values).map((g: TokenGroup) =>
			flatten(g)
				.map((f) => f.path)
				.sort()
				.join("\n"),
		);
		if (new Set(keys).size > 1)
			throw new Error("document: a scope's values define different paths");
	}
	const r = new Resolved(doc, DEFAULT_CONTEXT);
	for (const path of r.tokens.keys()) r.value(r.get(path).token.$value);
}
