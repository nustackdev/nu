// The contract files: one DTCG 2025.10 file per set, and a resolver document that combines them.

import { sets } from "../document/tree.ts";
import { SCOPES, type ScopeName, type TokenDocument } from "../types.ts";

export const RESOLVER_FILE = "nu.resolver.json";
export const tokensFile = (setId: string) => `${setId}.tokens.json`;

const json = (v: unknown) => `${JSON.stringify(v, null, "\t")}\n`;

const SCOPE_TEXT: Record<ScopeName, string> = {
	mode: "Color mode: every color primitive per mode, and the shadows built from them.",
	pointer:
		"Pointer mode: control sizes, rows, text roles and hit targets for fine and coarse pointers.",
};

/**
 * The resolver per the Design Tokens Resolver Module 2025.10 (https://www.designtokens.org/tr/2025.10/resolver/):
 * root properties per 4.1 (version "2025.10"), one set for the base (4.1.4), one modifier per scope with a
 * context per value and its default (4.1.5), and resolutionOrder base, then each modifier (4.1.6). Modifiers
 * are orthogonal (2.1): no token is defined by two of them. Roles in base alias mode tokens, which is valid
 * because aliases resolve only after the order is flattened (6.3).
 */
function resolver(doc: TokenDocument): object {
	const all = sets(doc);
	const modifiers: Record<string, object> = {};
	for (const name of Object.keys(SCOPES) as ScopeName[]) {
		const scope = SCOPES[name];
		modifiers[name] = {
			description: `${SCOPE_TEXT[name]} Switched on a subtree by the ${scope.attribute} attribute.`,
			contexts: Object.fromEntries(
				all.filter((s) => s.scope === name).map((s) => [s.value, [{ $ref: tokensFile(s.id) }]]),
			),
			default: scope.default,
		};
	}
	return {
		$schema: "https://www.designtokens.org/schemas/2025.10/resolver.json",
		name: "Nu",
		version: "2025.10",
		description:
			"The Nu design language: color primitives and roles, and every foundation. Roles are aliases of primitives.",
		sets: {
			base: {
				description: "Scope-free tokens: the roles and every foundation value that does not vary.",
				sources: [{ $ref: tokensFile("base") }],
			},
		},
		modifiers,
		resolutionOrder: [
			{ $ref: "#/sets/base" },
			...Object.keys(SCOPES).map((n) => ({ $ref: `#/modifiers/${n}` })),
		],
	};
}

/** File name to content, relative to generated/tokens/. */
export function emitDtcg(doc: TokenDocument): Record<string, string> {
	const out: Record<string, string> = {};
	for (const s of sets(doc)) out[tokensFile(s.id)] = json(s.group);
	out[RESOLVER_FILE] = json(resolver(doc));
	return out;
}
