// Reading the token document: walking DTCG trees, merging them, and following aliases across sets.
// Emitters use these so none of them reimplements the format's rules.

import {
	MODES,
	type ModeId,
	POINTERS,
	type PointerId,
	SCOPES,
	type ScopeName,
	type Token,
	type TokenDocument,
	type TokenGroup,
	type TokenType,
} from "../types.ts";

export function isToken(node: unknown): node is Token {
	return typeof node === "object" && node !== null && "$value" in node;
}

export interface FlatToken {
	path: string;
	/** Own or inherited from the nearest group. */
	type: TokenType;
	token: Token;
}

/** Every token in a tree, depth first in key order, with its resolved $type. */
export function flatten(group: TokenGroup, prefix = "", inherited?: TokenType): FlatToken[] {
	const out: FlatToken[] = [];
	const type = group.$type ?? inherited;
	for (const [key, node] of Object.entries(group)) {
		if (key.startsWith("$") || typeof node !== "object" || node === null) continue;
		const path = prefix ? `${prefix}.${key}` : key;
		if (isToken(node)) {
			const t = node.$type ?? type;
			if (!t) throw new Error(`token ${path} has no $type`);
			out.push({ path, type: t, token: node });
		} else {
			out.push(...flatten(node as TokenGroup, path, type));
		}
	}
	return out;
}

/** Deep merge b into a; a token defined in both, or two different group types, is a mistake in the sources. */
export function merge(a: TokenGroup, b: TokenGroup, where = ""): TokenGroup {
	for (const [key, node] of Object.entries(b)) {
		if (node === undefined) continue;
		const path = where ? `${where}.${key}` : key;
		const have = a[key];
		if (have === undefined) {
			a[key] = node;
		} else if (key.startsWith("$")) {
			if (have !== node) throw new Error(`merge: ${path} is ${String(have)} and ${String(node)}`);
		} else if (isToken(have) || isToken(node) || typeof have !== "object") {
			throw new Error(`merge: ${path} is defined twice`);
		} else {
			merge(have as TokenGroup, node as TokenGroup, path);
		}
	}
	return a;
}

const ALIAS = /^\{([^{}]+)\}$/;

/** The target path of an alias string, or undefined for a literal. */
export function aliasOf(value: unknown): string | undefined {
	return typeof value === "string" ? ALIAS.exec(value)?.[1] : undefined;
}

/** Every alias inside a value: the value itself, or any field of a composite, or of a layer in a list. */
export function aliasesIn(value: unknown): string[] {
	const a = aliasOf(value);
	if (a) return [a];
	if (Array.isArray(value)) return value.flatMap(aliasesIn);
	if (typeof value === "object" && value !== null) return Object.values(value).flatMap(aliasesIn);
	return [];
}

// ---------- sets and contexts ----------

export interface SetRef {
	/** "base", or "{scope}-{value}" as the DTCG files are named. */
	id: string;
	scope?: ScopeName;
	value?: string;
	group: TokenGroup;
}

/** Every set in resolution order: base, then each scope's values in the order types.ts declares them. */
export function sets(doc: TokenDocument): SetRef[] {
	const out: SetRef[] = [{ id: "base", group: doc.base }];
	for (const m of MODES)
		out.push({ id: `mode-${m}`, scope: "mode", value: m, group: doc.scoped.mode[m] });
	for (const p of POINTERS)
		out.push({ id: `pointer-${p}`, scope: "pointer", value: p, group: doc.scoped.pointer[p] });
	return out;
}

export interface Context {
	mode: ModeId;
	pointer: PointerId;
}

export const DEFAULT_CONTEXT: Context = {
	mode: SCOPES.mode.default,
	pointer: SCOPES.pointer.default,
};

/** One resolved permutation: every token path to its token, as the resolver module merges them. */
export class Resolved {
	readonly tokens = new Map<string, FlatToken>();
	/** Which scope a path's own definition depends on, if any. */
	readonly scopeOf = new Map<string, ScopeName>();

	constructor(doc: TokenDocument, ctx: Context) {
		for (const s of sets(doc)) {
			if (s.scope && ctx[s.scope] !== s.value) continue;
			for (const f of flatten(s.group)) {
				this.tokens.set(f.path, f);
				if (s.scope) this.scopeOf.set(f.path, s.scope);
			}
		}
	}

	get(path: string): FlatToken {
		const t = this.tokens.get(path);
		if (!t) throw new Error(`no token ${path}`);
		return t;
	}

	/** The value with every alias replaced by its target's literal, through any depth. */
	value(v: unknown, seen: string[] = []): unknown {
		const a = aliasOf(v);
		if (a) {
			if (seen.includes(a)) throw new Error(`alias cycle: ${[...seen, a].join(" -> ")}`);
			return this.value(this.get(a).token.$value, [...seen, a]);
		}
		if (Array.isArray(v)) return v.map((x) => this.value(x, seen));
		if (typeof v === "object" && v !== null)
			return Object.fromEntries(Object.entries(v).map(([k, x]) => [k, this.value(x, seen)]));
		return v;
	}

	/** The scopes a token's value depends on through its aliases (its own set's scope excluded). */
	dependsOn(path: string, seen = new Set<string>()): Set<ScopeName> {
		const out = new Set<ScopeName>();
		if (seen.has(path)) return out;
		seen.add(path);
		for (const target of aliasesIn(this.get(path).token.$value)) {
			const s = this.scopeOf.get(target);
			if (s) out.add(s);
			for (const d of this.dependsOn(target, seen)) out.add(d);
		}
		return out;
	}
}
