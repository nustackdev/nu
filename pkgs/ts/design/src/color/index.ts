// The color generator: the engine, the laws and the eleven domains, built for every mode.
import { type ColorDomain, type ColorModel, MODES, type ModeId, type Ramps } from "../types.ts";
import * as action from "./domains/action.ts";
import * as brand from "./domains/brand.ts";
import * as code from "./domains/code.ts";
import * as data from "./domains/data.ts";
import { arm, DIV, seqFn } from "./domains/data.ts";
import * as grounds from "./domains/grounds.ts";
import * as identity from "./domains/identity.ts";
import * as status from "./domains/status.ts";
import { DOMAINS, groups, inTube, lch, resetEngine, sealEngine } from "./engine.ts";
import { resetLaws } from "./laws.ts";

export type { Hex, Lch, Patch, SubSphere } from "./engine.ts";
export { inTube, lch, PATCH, SUB, Σ } from "./engine.ts";

// The experiment's load order (files.js): grounds first, everyone measures against them. Several domains compute at
// load (status solves the amber ratio, identity its assignment order, data its anchors, code builds both modes), and
// those calls fill the engine's gamut memo, so the order is part of the values.
const LOADERS = [grounds, brand, action, status, identity, data, code];

/**
 * Build every domain in every mode. Each call starts from a fresh engine and replays the experiment: load the domains in
 * files.js order, then for each domain build both modes (sampling its spectra) and run its rules, the order the golden
 * was dumped in. The gamut memo keeps the first value per rounded key; after this replay it is sealed, so any later
 * call (a rule check, a spectrum sample, inTube) sees the memo the golden did, and an input the replay never reached
 * returns the same value whatever ran before it.
 */
export function buildColor(): ColorModel {
	resetEngine();
	resetLaws();
	for (const d of LOADERS) d.load();
	for (const d of DOMAINS) {
		for (const m of MODES)
			for (const g of groups(d.name, m)) if (g.fn) for (let i = 0; i < 11; i++) g.fn(i / 10);
		for (const r of d.rules) for (const m of MODES) r.check(m);
	}
	sealEngine();
	const domains: ColorDomain[] = DOMAINS.map((d) => ({
		name: d.name,
		job: d.job,
		subspheres: d.subspheres,
		groups: Object.fromEntries(MODES.map((m) => [m, groups(d.name, m)])) as Record<
			ModeId,
			ColorDomain["groups"][ModeId]
		>,
		roles: d.roles.map((r) => ({
			role: r.role,
			ref: r.ref.length === 2 ? ([d.name, r.ref[0], r.ref[1]] as const) : r.ref,
			use: r.use,
		})),
		rules: d.rules,
		decisions: d.decisions,
		proposals: d.proposals,
	}));
	return { modes: MODES, domains, inTube, lch, ramps };
}

/** The continuous data ramps for a mode, t in [0, 1], left to right as the spectrum groups draw them. Call after buildColor(). */
export function ramps(m: ModeId): Ramps {
	return {
		sequential: seqFn(m),
		divergingBelow: (t: number) => arm(m, DIV.below)(1 - t),
		divergingAbove: arm(m, DIV.above),
	};
}
