// The shared laws: the neutral law (slate grounds by level) and the step law (12-step chromatic scales by target contrast).
// Ported from the experiment's laws.js, which extended the global NU after engine.js. Re-exports the engine, so a domain
// imports one module as `NU`. Every domain places its values through these.
//
// API (mode is a mode id: 'light-1' | 'dark-1')
//   LEVELS                         ['sunken', 'canvas', 'base', 'raised', 'overlay'], lowest to highest
//   NEUTRAL[base]                  the neutral law's parameters per mode base ('light' | 'dark')
//   neutral(mode, L, o?)           a slate hex at lightness L in the mode's band (o.band 'g' | 'l' | 'i', else by lightness); o.k uses a share of the ceiling instead
//   levelL(mode, level)            the lightness of a ground level
//   level(mode, level)             the hex of a ground level
//   LABEL                          { solid: hex, bright: hex } the two labels a solid can carry, the same in every mode
//   solve(sub, mode, spec)         the general solver: lightness closest to the start side that meets every constraint
//   STEPS[base]                    the step law's target table, 12 rows per mode base (printable)
//   isBright(sub)                  true when a sub-sphere's solid must be light with a dark label
//   scale(sub, mode, opts?)        12 items { idx: '1'..'12', hex, note }
//   scaleReport(sub, mode, opts?)  per step: L, C, h, WCAG and APCA against its constraint grounds, ΔE to the previous step
import type { ModeId } from "../types.ts";
import {
	apca,
	at,
	type Base,
	base,
	blend,
	cr,
	dE,
	type Hex,
	hex,
	inTube,
	lch,
	maxC,
	Σ,
} from "./engine.ts";

export * from "./engine.ts";

const B = (m: ModeId | Base): Base => (m === "light" || m === "dark" ? m : base(m));

// ---------- the neutral law ----------
// Grounds: five levels on slate. Higher is lighter in both modes (light comes from above).
// L(canvas) is the anchor; a level i above canvas sits at canvas + step * (1 + g + ... + g^(i-1)); sunken sits one step below.
// Light: equal steps (g = 1), because shadows carry elevation there. Dark: growing steps (g > 1), because shadows are faint
// and the levels themselves carry elevation, so a menu must clear a card by more than a card clears the page.
// Tint (picked on the nuspace specimen, color 11: dark v3, light l3): one slate at hue 260 to 262 in both modes, in three bands.
//   grounds: dark a constant chroma 0.031; light follows Tailwind slate's own chroma curve, so the lightest level is nearly white and the
//            sidebar carries visible slate. No level is pure white; every level is its own value.
//   lines:   dark 0.028, light 0.020.
//   ink:     dark 0.012 (cool white, not blue), light 0.042 (deep slate text, Tailwind slate-900's chroma).
// A value's band comes from its lightness in that mode (grounds at the mode's own end, ink at the far end, lines between) unless
// the caller names one. Why bands, not one share: in light mode the ink carries the slate and the grounds stay airy; in dark mode the
// grounds carry it and the ink stays clean.
export const LEVELS: string[] = ["sunken", "canvas", "base", "raised", "overlay"];
export type Band = "g" | "l" | "i";
interface NeutralLight {
	Ls: number[];
	gh: number;
	l: [number, number];
	i: [number, number];
	canvas?: undefined;
	step?: undefined;
	g?: undefined;
	gC?: undefined;
	/** never set; action reads it and gets undefined (see action.ts) */
	share?: undefined;
}
interface NeutralDark {
	Ls?: undefined;
	canvas: number;
	step: number;
	g: number;
	gC: number;
	gh: number;
	l: [number, number];
	i: [number, number];
	share?: undefined;
}
export const NEUTRAL: { light: NeutralLight; dark: NeutralDark } = {
	light: { Ls: [0.947, 0.959, 0.971, 0.983, 0.995], gh: 260, l: [0.02, 261], i: [0.042, 262] },
	dark: {
		canvas: 0.208,
		step: 0.019,
		g: 1.3,
		gC: 0.031,
		gh: 260,
		l: [0.028, 260],
		i: [0.012, 262],
	},
};
// Tailwind v4 slate as declared, chroma by lightness: the light grounds' curve
const TWC = [
	[0.929, 0.013],
	[0.968, 0.007],
	[0.984, 0.003],
	[1, 0.0045],
];
const twc = (L: number): number => {
	if (L <= TWC[0][0]) return TWC[0][1];
	for (let i = 1; i < TWC.length; i++)
		if (L <= TWC[i][0]) {
			const [a, b] = [TWC[i - 1], TWC[i]];
			return a[1] + ((b[1] - a[1]) * (L - a[0])) / (b[0] - a[0]);
		}
	return 0.002;
};
export const bandOf = (mode: ModeId | Base, L: number): Band =>
	B(mode) === "dark"
		? L < 0.33
			? "g"
			: L < 0.65
				? "l"
				: "i"
		: L > 0.9
			? "g"
			: L > 0.6
				? "l"
				: "i";
export const neutral = (
	mode: ModeId | Base,
	L: number,
	o: { k?: number; band?: Band } = {},
): Hex => {
	if (o.k != null) return at("slate", L, { k: o.k });
	const p = NEUTRAL[B(mode)],
		band = o.band || bandOf(mode, L);
	// gC exists on the dark law, and the light branch never reads it
	const [C, h] = band === "g" ? [B(mode) === "light" ? twc(L) : (p.gC as number), p.gh] : p[band];
	return hex(L, Math.min(C, maxC(L, h) * 0.98), h);
};
export function levelL(mode: ModeId | Base, level: string): number {
	const p = NEUTRAL[B(mode)],
		i = LEVELS.indexOf(level) - 1;
	if (i < -1) throw new Error(`no level ${level}`);
	if (p.Ls) return p.Ls[i + 1];
	if (i === -1) return p.canvas - p.step;
	let L = p.canvas;
	for (let j = 0; j < i; j++) L += p.step * p.g ** j;
	return Math.min(1, L);
}
export const level = (mode: ModeId | Base, level: string): Hex =>
	neutral(mode, levelL(mode, level), { band: "g" });
export const levels = (mode: ModeId): Hex[] => LEVELS.map((l) => level(mode, l));

// labels on solid fills, the same in every mode (a solid is the same object in both modes)
export const LABEL: { solid: Hex; bright: Hex } = {
	solid: "#ffffff",
	bright: at("slate", 0.2, { k: 0.6 }),
};

// ---------- the solver ----------
// spec: { cons: [{ vs: [hex], cr?, lc? }], dir: -1 (darker) | +1 (lighter), k?, dh?, C?, lo?, hi? }
// Finds the lightness nearest the start side (the light end for dir -1, the dark end for dir +1) where every constraint
// holds against every ground in its vs list: WCAG ratio >= cr and APCA |Lc| >= lc. Chroma and hue come from at.
export interface Constraint {
	vs: Hex[];
	cr?: number;
	lc?: number;
}
export interface SolveSpec {
	cons: Constraint[];
	dir: number;
	k?: number;
	dh?: number;
	C?: number;
	lo?: number;
	hi?: number;
	band?: Band;
}
export interface Solved {
	hex: Hex;
	L: number;
	ok: boolean;
}
export const meets = (hx: Hex, cons: Constraint[]): boolean =>
	cons.every((c) =>
		c.vs.every((v) => (c.cr == null || cr(hx, v) >= c.cr) && (c.lc == null || apca(hx, v) >= c.lc)),
	);
export function solve(sub: string, mode: ModeId, spec: SolveSpec): Solved {
	const mk = (L: number) =>
		sub === "slate" && spec.k == null && spec.C == null
			? neutral(mode, L, { band: spec.band })
			: at(sub, L, { k: spec.k, dh: spec.dh, C: spec.C });
	// contrast is symmetric, so the search stays on the far side of every ground it is measured against
	const gl = spec.cons.flatMap((c) => c.vs.map((v) => lch(v).L)),
		dir = spec.dir;
	let lo = spec.lo ?? (dir > 0 ? Math.max(0.06, ...gl) : 0.06),
		hi = spec.hi ?? (dir < 0 ? Math.min(0.995, ...gl) : 0.995);
	// dir -1: feasible at low L; find the highest feasible. dir +1: feasible at high L; find the lowest feasible.
	const ok = (L: number) => meets(mk(L), spec.cons);
	if (dir < 0 ? !ok(lo) : !ok(hi))
		return { hex: mk(dir < 0 ? lo : hi), L: dir < 0 ? lo : hi, ok: false };
	if (dir < 0 ? ok(hi) : ok(lo))
		return { hex: mk(dir < 0 ? hi : lo), L: dir < 0 ? hi : lo, ok: true };
	for (let i = 0; i < 40; i++) {
		const m = (lo + hi) / 2;
		if (ok(m) === dir < 0) lo = m;
		else hi = m;
	}
	const L = dir < 0 ? lo : hi;
	// biome-ignore lint/suspicious/noFocusedTests: fit is the tube fit below, not a focused test
	return { hex: fit(sub, mk(L), L, spec, mode), L, ok: true };
}
// 8-bit rounding can push a low-chroma value out of its tube by hue. fit keeps the lightness (and the constraints) and
// searches chroma share, hue inside the width and a hair of lightness for the nearest hex that stays inside.
// The experiment passed the mode as a fifth argument and never read it; callers still pass it.
export function fit(
	sub: string,
	hex: Hex,
	L: number,
	spec: Partial<SolveSpec> = {},
	_mode?: ModeId,
): Hex {
	if (inTube(sub, hex).ok) return hex;
	const w = Σ[sub].w,
		cons = spec.cons || [];
	for (const dL of [0, 0.002, -0.002, 0.004, -0.004])
		for (const k of [spec.k ?? 1, 1, 0.97, 0.94, 0.9])
			for (const f of [0, 0.5, -0.5, 1, -1]) {
				const hx = at(sub, L + dL * (spec.dir || 1), { k, dh: (spec.dh || 0) + f * w });
				if (inTube(sub, hx).ok && meets(hx, cons)) return hx;
			}
	return hex;
}

// ---------- the neutral law, part 2: ink, lines, washes ----------
// Ink: four positions in APCA steps of 15 (dark 90, 75, 60, 45), each also holding a WCAG floor, measured against every
// ground level, so text holds on the worst level (sunken in light, overlay in dark), not just on canvas. Each position
// reads one notch quieter than the last. Light primary goes to Lc 95: dark ink on a light ground does not bloom, so body
// takes the crispest ink; dark primary holds at 90, because brighter text halates on a dark ground.
// onWash: what the position keeps on the hover and press washes over every level (a selected row still shows its
// metadata). Tertiary keeps its full target; secondary keeps it in light, where that spaces the four positions evenly,
// and keeps the Lc 60 floor in dark, where its full target would push it into primary. Primary is solved first, without washes, because the washes
// are made of it; it keeps the body minimum (Lc 75) on them.
interface Target {
	lc: number;
	cr: number;
}
interface InkPosition {
	lc: number | Record<Base, number>;
	cr: number;
	onWash?:
		| (Target & { light?: undefined; dark?: undefined })
		| { light: Target; dark: Target; lc?: undefined; cr?: undefined };
	job: string;
}
export const INK: Record<string, InkPosition> = {
	primary: { lc: { light: 95, dark: 90 }, cr: 12, job: "body, headings" },
	secondary: {
		lc: 75,
		cr: 7,
		onWash: { light: { lc: 75, cr: 7 }, dark: { lc: 60, cr: 4.5 } },
		job: "supporting text, metadata",
	},
	tertiary: {
		lc: 60,
		cr: 4.5,
		onWash: { lc: 60, cr: 4.5 },
		job: "labels, hints, timestamps; never body",
	},
	disabled: { lc: 45, cr: 3, job: "disabled controls; exempt, still says what it is" },
};
// Lines: subtle, default and strong are WCAG ratios against the raised level (where most bordered things live) and carry
// no minimum elsewhere; control holds 3:1 and Lc 30 on every level, because a control's edge is how you find it.
export const LINE: Record<string, { vs: string; cr: number; lc?: number; job: string }> = {
	subtle: { vs: "raised", cr: 1.25, job: "hairlines inside a surface" },
	default: { vs: "raised", cr: 1.5, job: "dividers, card and panel borders" },
	strong: { vs: "raised", cr: 2.1, job: "emphasis dividers, scrollbar thumbs" },
	control: { vs: "levels", cr: 3, lc: 30, job: "inputs, checkboxes, outline buttons" },
};
// Washes: primary ink at alpha, composited as the browser does. Alphas are solved so the wash moves the base level by an
// even run of lightness: hover first, then press and press-strong one equal step each further.
// Dark starts higher: its levels sit up to 0.03 apart, and a hover that small would read as a level, not a state.
export const WASH: Record<Base, { hover: number; step: number }> = {
	light: { hover: 0.03, step: 0.028 },
	dark: { hover: 0.046, step: 0.032 },
};
const memo = new Map<string, unknown>();
const once = <T>(k: string, f: () => T): T => {
	if (!memo.has(k)) memo.set(k, f());
	return memo.get(k) as T;
};
const per = <T>(v: T | Record<Base, T> | undefined, mode: ModeId): T | undefined =>
	v != null && typeof v === "object" ? (v as Record<Base, T>)[B(mode)] : (v as T | undefined);
export const washGrounds = (mode: ModeId): Hex[] =>
	levels(mode).flatMap((l) =>
		["hover", "press"].map((w) => {
			const [x, a] = wash(mode, w);
			return blend(l, x, a);
		}),
	);
export const ink = (mode: ModeId, idx: string): Hex =>
	once(`ink${mode}${idx}`, () => {
		const t = INK[idx];
		if (!t) throw new Error(`no ink ${idx}`);
		const cons: Constraint[] = [{ vs: levels(mode), cr: per(t.cr, mode), lc: per(t.lc, mode) }];
		const ow = t.onWash && (t.onWash.light ? t.onWash[B(mode)] : t.onWash);
		if (ow) cons.push({ vs: washGrounds(mode), cr: ow.cr, lc: ow.lc });
		return solve("slate", mode, { dir: B(mode) === "dark" ? 1 : -1, band: "i", cons }).hex;
	});
export const line = (mode: ModeId, idx: string): Hex =>
	once(`line${mode}${idx}`, () => {
		const t = LINE[idx];
		if (!t) throw new Error(`no line ${idx}`);
		const vs = t.vs === "levels" ? levels(mode) : [level(mode, t.vs)];
		return solve("slate", mode, {
			dir: B(mode) === "dark" ? 1 : -1,
			band: idx === "control" ? "l" : "l",
			cons: [{ vs, cr: t.cr, lc: t.lc }],
		}).hex;
	});
export const washDL = (mode: ModeId, idx: string): number => {
	const p = WASH[B(mode)];
	return p.hover + p.step * ["hover", "press", "press-strong"].indexOf(idx);
};
export const wash = (mode: ModeId, idx: string): [Hex, number] =>
	once(`wash${mode}${idx}`, () => {
		const ink0 = ink(mode, "primary"),
			base = level(mode, "base"),
			L0 = lch(base).L,
			dl = washDL(mode, idx);
		let lo = 0,
			hi = 0.6;
		for (let i = 0; i < 30; i++) {
			const a = (lo + hi) / 2;
			if (Math.abs(lch(blend(base, ink0, a)).L - L0) < dl) lo = a;
			else hi = a;
		}
		return [ink0, Math.round(hi * 1000) / 1000];
	});

// ---------- the step law ----------
// Each position is a job and a target. Targets are contrast, never lightness, so equal positions weigh equally across hues:
// a red 9 and a green 9 have the same luminance against the same white label.
//   vs 'anchor': WCAG ratio against the mode's ground end (light: the top level, white; dark: the sunken level).
//                Positions 1-7 step away from it in a geometric run, so the run reads even (gaps grow the way the eye
//                expects near white in light; nearly flat in dark, where small steps vanish).
//   vs 'soft':   against the mode's canvas and the scale's own steps 1-2 (borders around its own soft fills)
//   vs 'text':   against every ground level and the scale's own steps 1-3 (text on any surface and on its own badges)
//   vs 'label':  against the label the solid carries: white, or the dark label for bright sub-spheres
// Direction: away from the grounds (light: darker, dark: lighter); for solids, away from the label.
// Positions 1 to 8 are one geometric run from the anchor, so lightness always moves one way up to the solid. The solid (9) sits
// past 8 in every hue: a white-label solid is about 4.5:1 from the light top and 3.2:1 from the dark sunken level, so 8 stops
// under both. Step 8 is a strong border, not a control edge: control edges are the neutral's control line (3:1, Lc 30).
// Bright sub-spheres take a gentler and quieter 6 to 8 (lower chroma share), so their borders stay amber, never brown, and never outshine the solid.
// k: share of the sub-sphere's chroma cap; the sub-sphere's depth floor clamps it from below.
export type StepVs = "anchor" | "soft" | "text" | "label";
export interface StepTarget {
	cr: number;
	lc?: number;
	vs: StepVs;
	k: number;
}
export interface StepRow extends StepTarget {
	idx: string;
	job: string;
	bright?: Partial<StepTarget>;
}
export const STEPS: Record<Base, StepRow[]> = {
	light: [
		{ idx: "1", job: "app background", vs: "anchor", cr: 1.035, k: 0.5 },
		{ idx: "2", job: "subtle background", vs: "anchor", cr: 1.08, k: 0.6 },
		{ idx: "3", job: "component background", vs: "anchor", cr: 1.19, k: 0.7 },
		{ idx: "4", job: "component hover", vs: "anchor", cr: 1.25, k: 0.8 },
		{
			idx: "5",
			job: "component press, selected",
			vs: "anchor",
			cr: 1.41,
			k: 0.85,
			bright: { k: 0.62 },
		},
		{
			idx: "6",
			job: "subtle border",
			vs: "anchor",
			cr: 1.67,
			k: 0.9,
			bright: { cr: 1.5, k: 0.55 },
		},
		{
			idx: "7",
			job: "default border",
			vs: "anchor",
			cr: 2.12,
			k: 0.92,
			bright: { cr: 1.8, k: 0.6 },
		},
		{
			idx: "8",
			job: "strong border",
			vs: "anchor",
			cr: 2.75,
			k: 0.95,
			bright: { cr: 2.2, k: 0.65 },
		},
		{ idx: "9", job: "solid fill", vs: "label", cr: 4.6, lc: 60, k: 1, bright: { cr: 10 } },
		{
			idx: "10",
			job: "solid hover, deepens away from the ground",
			vs: "label",
			cr: 5.4,
			lc: 60,
			k: 1,
			bright: { cr: 8.6 },
		},
		{ idx: "11", job: "text", vs: "text", cr: 5.6, lc: 60, k: 0.95 },
		{ idx: "12", job: "high-contrast text", vs: "text", cr: 7, lc: 90, k: 0.85 },
	],
	dark: [
		{ idx: "1", job: "app background", vs: "anchor", cr: 1.03, k: 0.6 },
		{ idx: "2", job: "subtle background", vs: "anchor", cr: 1.11, k: 0.6 },
		{ idx: "3", job: "component background", vs: "anchor", cr: 1.23, k: 0.7 },
		{ idx: "4", job: "component hover", vs: "anchor", cr: 1.4, k: 0.75 },
		{ idx: "5", job: "component press, selected", vs: "anchor", cr: 1.6, k: 0.8 },
		{ idx: "6", job: "subtle border", vs: "anchor", cr: 1.9, k: 0.85 },
		{ idx: "7", job: "default border", vs: "anchor", cr: 2.25, k: 0.9 },
		{ idx: "8", job: "strong border", vs: "anchor", cr: 2.7, k: 0.95 },
		{ idx: "9", job: "solid fill", vs: "label", cr: 5.3, lc: 60, k: 1, bright: { cr: 10 } },
		{
			idx: "10",
			job: "solid hover, lifts toward the eye",
			vs: "label",
			cr: 4.6,
			lc: 60,
			k: 1,
			bright: { cr: 11.5 },
		},
		{ idx: "11", job: "text", vs: "text", cr: 4.5, lc: 66, k: 0.9 },
		{ idx: "12", job: "high-contrast text", vs: "text", cr: 7, lc: 90, k: 0.8 },
	],
};
// bright: the sub-sphere is most vivid above L 0.72, so at a white-label lightness it turns brown. Its solid goes light
// and carries the dark label instead (amber, goldenrod, yellow, lime).
export const isBright = (sub: string): boolean => !Σ[sub].neutral && (Σ[sub].pk as number) >= 0.72;

// opts: { dh: hue offset inside the width (number, or { pos: dh }),
//         k: chroma share multiplier (number) or per position ({ pos: share }),
//         targets: { pos: { cr?, lc?, vs? } } overrides merged over the law's row,
//         bright: force the bright rule on or off,
//         grounds: extra hexes every 'text' and 'soft' constraint must also hold on }
export interface ScaleOpts {
	dh?: number | Record<string, number>;
	k?: number | Record<string, number>;
	targets?: Record<string, Partial<StepTarget>>;
	bright?: boolean;
	grounds?: Hex[];
}
export interface ScaleStep {
	idx: string;
	hex: Hex;
	L: number;
	vs: Hex[];
	t: StepRow;
	ok: boolean;
	note: string;
}
export function scale(
	sub: string,
	mode: ModeId,
	opts: ScaleOpts = {},
): { idx: string; hex: Hex; note: string }[] {
	return _scale(sub, mode, opts).map(({ idx, hex, note }) => ({ idx, hex, note }));
}
export function _scale(sub: string, mode: ModeId, opts: ScaleOpts = {}): ScaleStep[] {
	const b = B(mode),
		dark = b === "dark",
		bright = opts.bright ?? isBright(sub);
	const anchor = dark ? level(mode, "sunken") : level(mode, "overlay");
	const lvs = levels(mode),
		extra = opts.grounds || [],
		out: ScaleStep[] = [];
	const pick = (v: number | Record<string, number> | undefined, pos: string, d: number): number =>
		v == null ? d : typeof v === "number" ? v : (v[pos] ?? d);
	for (const row0 of STEPS[b]) {
		const t: StepRow = Object.assign(
			{},
			row0,
			bright && row0.bright ? row0.bright : {},
			// biome-ignore lint/complexity/useOptionalChain: kept as the experiment wrote it
			(opts.targets || {})[row0.idx] || {},
		);
		// every row's vs is one of the four below, so both are always assigned; the initial values are never read
		let vs: Hex[] = [],
			dir = 0;
		if (t.vs === "anchor") {
			vs = [anchor];
			dir = dark ? 1 : -1;
		} else if (t.vs === "soft") {
			vs = [level(mode, "canvas"), out[0].hex, out[1].hex, ...extra];
			dir = dark ? 1 : -1;
		} else if (t.vs === "text") {
			vs = [...lvs, out[0].hex, out[1].hex, out[2].hex, ...extra];
			dir = dark ? 1 : -1;
		} else if (t.vs === "label") {
			const lab = bright ? LABEL.bright : LABEL.solid;
			vs = [lab];
			dir = bright ? 1 : -1;
		}
		const k = typeof opts.k === "number" ? t.k * opts.k : pick(opts.k, t.idx, t.k);
		const r = solve(sub, mode, {
			dir,
			k,
			dh: pick(opts.dh, t.idx, 0),
			cons: [{ vs, cr: t.cr, lc: t.lc }],
		});
		const lab = t.vs === "label" ? (bright ? "dark label" : "white label") : t.vs;
		out.push({
			idx: t.idx,
			hex: r.hex,
			L: r.L,
			vs,
			t,
			ok: r.ok,
			note: `${t.job}; target WCAG ${t.cr}${t.lc ? ` and Lc ${t.lc}` : ""} vs ${lab}${r.ok ? "" : "; UNMET"}`,
		});
	}
	return out;
}
export function scaleReport(sub: string, mode: ModeId, opts?: ScaleOpts) {
	return _scale(sub, mode, opts).map((s, i, a) => {
		const c = lch(s.hex);
		return {
			idx: s.idx,
			hex: s.hex,
			L: c.L,
			C: c.C,
			h: c.h,
			cr: Math.min(...s.vs.map((v) => cr(s.hex, v))),
			lc: Math.min(...s.vs.map((v) => apca(s.hex, v))),
			dE: i ? dE(s.hex, a[i - 1].hex) : null,
			ok: s.ok,
			tube: inTube(sub, s.hex).ok,
		};
	});
}

/** Forget the law's memo and place the dark label again, as a fresh load does. Call after resetEngine(). */
export function resetLaws(): void {
	memo.clear();
	LABEL.bright = at("slate", 0.2, { k: 0.6 });
}
