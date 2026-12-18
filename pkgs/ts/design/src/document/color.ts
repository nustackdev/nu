// Color in the token document: every primitive per mode at color.{domain}.{sub}.{idx}, and the roles as aliases.

import type { ColorItem, ColorModel, DtcgColor, ModeId, Token, TokenGroup } from "../types.ts";

/**
 * Digits kept per OKLCH component. 4/4/1 is the least that converts back to the generator's hex for every
 * color (3/3/1 misses 26); h keeps one more for margin. The emit tests prove the round trip.
 */
export const PRECISION = { L: 4, C: 4, h: 2 } as const;

const round = (n: number, digits: number) => {
	const f = 10 ** digits;
	return Math.round(n * f) / f + 0;
};

/** A DTCG color from a generator hex: OKLCH canonical at PRECISION, the hex kept as the sRGB fallback. */
export function dtcgColor(color: ColorModel, hex: string, alpha?: number): DtcgColor {
	const { L, C, h } = color.lch(hex);
	const c = round(C, PRECISION.C);
	// An achromatic color has no meaningful hue; 0 keeps float noise out of the output.
	const value: DtcgColor = {
		colorSpace: "oklch",
		components: [round(L, PRECISION.L), c, c === 0 ? 0 : round(h, PRECISION.h)],
		hex,
	};
	if (alpha !== undefined) value.alpha = alpha;
	return value;
}

/** The design doc each domain's values come from; the five ground domains share one. */
const SOURCE: Record<string, string> = {
	surface: "04-grounds.md",
	content: "04-grounds.md",
	line: "04-grounds.md",
	state: "04-grounds.md",
	overlay: "04-grounds.md",
	brand: "05-brand.md",
	action: "06-action.md",
	status: "07-status.md",
	identity: "08-identity.md",
	data: "09-data.md",
	code: "10-code.md",
};

export function colorSource(domain: string): string {
	const f = SOURCE[domain];
	if (!f) throw new Error(`color: no doc for domain ${domain}`);
	return `02-foundations/01-color/${f}`;
}

function itemToken(color: ColorModel, item: ColorItem, source: string, note?: string): Token {
	const value = item.hex
		? dtcgColor(color, item.hex)
		: item.alpha
			? dtcgColor(color, item.alpha[0], item.alpha[1])
			: undefined;
	if (!value) throw new Error(`color: item ${item.idx} has no hex and no alpha`);
	const t: Token = { $value: value };
	const description = item.note ?? note;
	if (description) t.$description = description;
	// The values ddr-005 locked by eye; the docs state them.
	t.$extensions = { "dev.nustack": { status: "locked", source } };
	return t;
}

/** color.{domain}.{sub}.{idx} for one mode. Several groups can share a sub-sphere; their indexes never collide. */
export function colorTree(color: ColorModel, mode: ModeId): TokenGroup {
	const root: TokenGroup = { $type: "color" };
	for (const d of color.domains) {
		const source = colorSource(d.name);
		const dom: TokenGroup = { $description: d.job };
		for (const g of d.groups[mode]) {
			if (!dom[g.sub]) dom[g.sub] = {};
			const sub = dom[g.sub] as TokenGroup;
			const what = g.note ? `${g.name}: ${g.note}` : g.name;
			for (const item of g.items) {
				if (item.idx in sub) throw new Error(`color: ${d.name}.${g.sub}.${item.idx} defined twice`);
				// Spectrum items are samples of a continuous ramp; the ramp itself lives in the TS output.
				sub[item.idx] = itemToken(color, item, source, item.note ? undefined : what);
			}
		}
		root[d.name] = dom;
	}
	return root;
}

export interface RoleEntry {
	role: string;
	ref: readonly [string, string, string];
	use: string;
	domain: string;
}

/**
 * The roles, with "{hue}" templates expanded over the identity hues (DTCG names cannot hold braces).
 * A template's example address names one hue, as its sub-sphere or as the tail of its index
 * ("on-bold-cobalt"); each hue takes that place.
 */
export function roleList(color: ColorModel): RoleEntry[] {
	const identity = color.domains.find((d) => d.name === "identity");
	const hues = identity
		? [...new Set(identity.groups[color.modes[0] as ModeId].map((g) => g.sub))].filter(
				(s) => s !== "slate",
			)
		: [];
	const out: RoleEntry[] = [];
	for (const d of color.domains) {
		for (const r of d.roles) {
			if (!r.role.includes("{hue}")) {
				out.push({ role: r.role, ref: r.ref, use: r.use, domain: d.name });
				continue;
			}
			const [dom, sub, idx] = r.ref;
			const tail = hues.find((h) => idx.endsWith(`-${h}`));
			for (const hue of hues) {
				const ref = tail
					? ([dom, sub, `${idx.slice(0, -tail.length)}${hue}`] as const)
					: ([dom, hue, idx] as const);
				out.push({ role: r.role.replace("{hue}", hue), ref, use: r.use, domain: d.name });
			}
		}
	}
	const seen = new Set<string>();
	for (const r of out) {
		if (seen.has(r.role)) throw new Error(`role ${r.role} is defined twice`);
		seen.add(r.role);
	}
	return out;
}

/** role.{role} as aliases. Mode-free: the mode in effect resolves the address (01-model.md). */
export function roleTree(color: ColorModel): TokenGroup {
	const root: TokenGroup = { $type: "color" };
	for (const r of roleList(color)) {
		root[r.role] = {
			$value: `{color.${r.ref.join(".")}}`,
			$description: r.use,
			$extensions: { "dev.nustack": { status: "draft", source: colorSource(r.domain) } },
		};
	}
	return root;
}
