// The data domain: categorical (Observable 10), sequential (cobalt), diverging (azure, slate, orange).
// Anchors are Observable 10's published hexes (NU.REF.observable10); every other value comes from the solver, the sub-sphere
// geometry or the documented parameters below. Nothing here is a typed hex.
import type { ColorGroup, ModeId } from "../../types.ts";
import type { Hex } from "../engine.ts";
import * as NU from "../laws.ts";

// The continuous ramps live at module level so the package can export them; they read only the engine and the laws.
// Call them after buildColor(): the engine's gamut memo is then filled in the experiment's order, as the golden expects.

// ---------- sequential ----------
// cobalt, lightness linear in t from the ground side to the ink side (09-data.md), chroma at the cap (k 1), hue on the
// drifting spine. Low end sits near the ground so "none" reads as almost nothing; high end sits near the ink.
export const SEQ = { light: { L0: 0.95, L1: 0.33 }, dark: { L0: 0.3, L1: 0.92 }, k: 1, n: 9 };
export const seqFn = (m: ModeId): ((t: number) => Hex) => {
	const p = SEQ[NU.base(m)];
	return (t: number) => NU.at("cobalt", p.L0 + (p.L1 - p.L0) * t, { k: SEQ.k });
};

// ---------- diverging ----------
// two arms on one lightness law: L(u) = Lc + (Le - Lc) * u, u from 0 at the center to 1 at the end, the same for both
// arms. Both arms take the same chroma at the same u: the smaller of the two caps, so neither arm looks stronger; each
// tube's depth floor clamps it from below. The center is slate at Lc with the mode's tint share.
// Lc sits near the ground (the center is the quietest value); Le is 0.48 L away from it in both modes, the most the ends
// can travel while keeping chroma for color vision deficiency and dark text at Lc 60 on the overlay level.
export const DIV = {
	light: { Lc: 0.93, Le: 0.45 },
	dark: { Lc: 0.32, Le: 0.8 },
	below: "azure",
	above: "orange",
	n: 4,
};
export const divL = (m: ModeId, u: number): number => {
	const p = DIV[NU.base(m)];
	return p.Lc + (p.Le - p.Lc) * u;
};
export const divC = (m: ModeId, u: number): number => {
	const Lu = divL(m, u);
	return Math.min(...[NU.cap(DIV.below, Lu), NU.cap(DIV.above, Lu)]);
};
export const arm =
	(m: ModeId, sub: string) =>
	(u: number): Hex =>
		NU.at(sub, divL(m, u), { C: divC(m, u) });

// The experiment ran this body once as a script at load; buildColor() runs it once per build, after a reset.
export function load(): void {
	const L = (hx: Hex) => NU.lch(hx).L,
		f2 = (x: number) => x.toFixed(2),
		f3 = (x: number) => x.toFixed(3),
		f0 = (x: number) => x.toFixed(0);
	const dark = (m: ModeId) => NU.base(m) === "dark";
	const min = (a: number[]) => Math.min(...a),
		max = (a: number[]) => Math.max(...a);
	const lv = (m: ModeId) => NU.levels(m);

	// ---------- categorical ----------
	// Observable's own order. obs: index into NU.REF.observable10. sub: the sub-sphere the slot binds.
	const SLOTS = [
		{ idx: "c1", name: "blue", obs: 0, sub: "cobalt" },
		{ idx: "c2", name: "yellow", obs: 1, sub: "goldenrod" },
		{ idx: "c3", name: "red", obs: 2, sub: "tomato" },
		{ idx: "c4", name: "cyan", obs: 3, sub: "teal" },
		{ idx: "c5", name: "green", obs: 4, sub: "green" },
		{ idx: "c6", name: "pink", obs: 5, sub: "pink" },
		{ idx: "c7", name: "purple", obs: 6, sub: "violet" },
		{ idx: "c8", name: "light blue", obs: 7, sub: "cobalt" },
		{ idx: "c9", name: "brown", obs: 8, sub: "copper" },
		{ idx: "c10", name: "gray", obs: 9, sub: "slate" },
	];
	// a mark is a graphic object: WCAG 3:1 and APCA Lc 30 on every level (04-accessibility/01-baseline.md)
	const MARK = { cr: 3, lc: 30 };
	// an anchor outside its sub-sphere is replaced by the nearest in-tube value at the same lightness when that is
	// visibly the same (ΔE under VISIBLE); otherwise the exact anchor stays and a proposal names the theme change
	const VISIBLE = 2;
	const nearest = (sub: string, hx: Hex): Hex => {
		const c = NU.lch(hx),
			σ = NU.Σ[sub];
		if (σ.neutral) return NU.hex(c.L, Math.min(c.C, NU.ceil(sub, c.L)), c.h);
		const sp = NU.spine(sub, c.L),
			h = sp + Math.max(-σ.w, Math.min(σ.w, NU.angD(c.h, sp)));
		const C = Math.max(NU.floor(sub, c.L, h), Math.min(NU.cap(sub, c.L, h), c.C));
		return NU.fit(sub, NU.hex(c.L, C, h), c.L, { C, dh: h - sp });
	};
	const ANCHOR: Record<string, { hex: Hex; how: string; out?: boolean }> = {};
	SLOTS.forEach((s) => {
		const hx = NU.REF.observable10[s.obs];
		if (NU.inTube(s.sub, hx).ok) {
			ANCHOR[s.idx] = { hex: hx, how: "Observable as published" };
			return;
		}
		const n = nearest(s.sub, hx),
			d = NU.dE(hx, n);
		ANCHOR[s.idx] =
			d < VISIBLE && NU.inTube(s.sub, n).ok
				? { hex: n, how: `nearest in-tube value to Observable ${hx}, ΔE ${f2(d)}` }
				: {
						hex: hx,
						how: `Observable ${hx} as published, outside ${s.sub}: ${NU.inTube(s.sub, hx).why}`,
						out: true,
					};
	});

	// per mode: keep the anchor when it already holds MARK on every level; otherwise move lightness away from the grounds
	// (light: darker, dark: lighter) to the nearest value that holds, keeping the anchor's chroma and its hue offset
	const markCons = (m: ModeId) => [{ vs: lv(m), cr: MARK.cr, lc: MARK.lc }];
	const cat = (m: ModeId, s: (typeof SLOTS)[number]) => {
		const a = ANCHOR[s.idx],
			cons = markCons(m);
		if (NU.meets(a.hex, cons))
			return { hex: a.hex, note: `${a.how}; holds 3:1 and Lc 30 on every level as is` };
		const c = NU.lch(a.hex),
			σ = NU.Σ[s.sub],
			dh = σ.neutral ? 0 : NU.angD(c.h, NU.spine(s.sub, c.L));
		const r = NU.solve(
			s.sub,
			m,
			dark(m) ? { dir: 1, C: c.C, dh, lo: c.L, cons } : { dir: -1, C: c.C, dh, hi: c.L, cons },
		);
		return {
			hex: r.hex,
			note: `${a.how}; lightness moved ${f3(c.L)} to ${f3(L(r.hex))} for 3:1 and Lc 30 on every level${r.ok ? "" : "; UNMET"}`,
		};
	};
	const CAT = new Map<ModeId, ((typeof SLOTS)[number] & { hex: Hex; note: string })[]>();
	const catHex = (m: ModeId) => {
		if (!CAT.has(m))
			CAT.set(
				m,
				SLOTS.map((s) => ({ ...s, ...cat(m, s) })),
			);
		return CAT.get(m) as ((typeof SLOTS)[number] & { hex: Hex; note: string })[];
	};

	// ---------- sequential ----------
	const seqItems = (m: ModeId) =>
		[...Array(SEQ.n)].map((_, i) => {
			const t = i / (SEQ.n - 1);
			return {
				idx: `s${i + 1}`,
				hex: NU.fit(
					"cobalt",
					seqFn(m)(t),
					SEQ[NU.base(m)].L0 + (SEQ[NU.base(m)].L1 - SEQ[NU.base(m)].L0) * t,
					{ k: SEQ.k },
				),
				note: `t ${f3(t)}`,
			};
		});

	// ---------- diverging ----------
	const center = (m: ModeId) => NU.neutral(m, DIV[NU.base(m)].Lc);
	const armItems = (m: ModeId, sub: string, side: string) =>
		[...Array(DIV.n)].map((_, i) => {
			const u = (i + 1) / DIV.n;
			return {
				idx: `${side}-${i + 1}`,
				hex: NU.fit(sub, arm(m, sub)(u), divL(m, u), { C: divC(m, u) }),
				note: `u ${f3(u)}, L ${f3(divL(m, u))}`,
			};
		});

	// ---------- build ----------
	const build = (m: ModeId): ColorGroup[] => [
		...catHex(m).map((s) => ({
			sub: s.sub,
			name: `categorical ${s.idx} ${s.name}`,
			kind: "set" as const,
			note: s.note,
			items: [{ idx: s.idx, hex: s.hex, note: s.note }],
		})),
		{
			sub: "cobalt",
			name: "sequential",
			kind: "spectrum" as const,
			fn: seqFn(m),
			note: `continuous t 0 to 1, L ${SEQ[NU.base(m)].L0} to ${SEQ[NU.base(m)].L1} linear, chroma at the cap; ${SEQ.n} samples`,
			items: seqItems(m),
		},
		{
			sub: DIV.below,
			name: "diverging, below",
			kind: "spectrum" as const,
			fn: (t: number) => arm(m, DIV.below)(1 - t),
			note: `u 1 to 0 (left to right), L ${DIV[NU.base(m)].Le} to ${DIV[NU.base(m)].Lc}; shared chroma`,
			items: armItems(m, DIV.below, "below").reverse(),
		},
		{
			sub: "slate",
			name: "diverging, center",
			kind: "set" as const,
			note: `slate at L ${DIV[NU.base(m)].Lc}, the mode's tint share`,
			items: [{ idx: "center", hex: center(m), note: "the zero of a diverging scale" }],
		},
		{
			sub: DIV.above,
			name: "diverging, above",
			kind: "spectrum" as const,
			fn: arm(m, DIV.above),
			note: `u 0 to 1, L ${DIV[NU.base(m)].Lc} to ${DIV[NU.base(m)].Le}; shared chroma`,
			items: armItems(m, DIV.above, "above"),
		},
	];

	// ---------- rule helpers ----------
	const named = (m: ModeId) => catHex(m).map((s) => [s.idx, s.hex] as const);
	const seq = (m: ModeId) => seqItems(m).map((i) => i.hex);
	const divArm = (m: ModeId, sub: string, side: string) => armItems(m, sub, side).map((i) => i.hex);
	const pairs = (m: ModeId, k: NU.CvdKind | null, n: number) => NU.minPair(named(m).slice(0, n), k);

	const roles: NU.RoleDef[] = [
		{ role: "fill-chart-1", ref: ["cobalt", "c1"], use: "first series: bars, areas, slices" },
		{ role: "stroke-chart-1", ref: ["cobalt", "c1"], use: "first series: lines, outlines, points" },
		{ role: "fill-chart-2", ref: ["goldenrod", "c2"], use: "second series" },
		{ role: "fill-chart-3", ref: ["tomato", "c3"], use: "third series" },
		{
			role: "fill-chart-10",
			ref: ["slate", "c10"],
			use: "tenth series, or Other when series fold",
		},
		{
			role: "fill-sequential-1",
			ref: ["cobalt", "s1"],
			use: "the least: empty heatmap cells, low density",
		},
		{ role: "fill-sequential-9", ref: ["cobalt", "s9"], use: "the most" },
		{ role: "fill-diverging-below-4", ref: ["azure", "below-4"], use: "farthest below the center" },
		{
			role: "fill-diverging-center",
			ref: ["slate", "center"],
			use: "the center: zero, target, no change",
		},
		{
			role: "fill-diverging-above-4",
			ref: ["orange", "above-4"],
			use: "farthest above the center",
		},
		{
			role: "text-delta-up",
			ref: ["orange", "above-4"],
			use: "a neutral increase, with an arrow or sign",
		},
		{
			role: "text-delta-down",
			ref: ["azure", "below-4"],
			use: "a neutral decrease, with an arrow or sign",
		},
		{
			role: "stroke-chart-grid",
			ref: ["line", "slate", "subtle"],
			use: "gridlines: chrome reads line",
		},
		{ role: "stroke-chart-axis", ref: ["line", "slate", "strong"], use: "axis lines and ticks" },
		{
			role: "text-chart-label",
			ref: ["content", "slate", "tertiary"],
			use: "tick labels, axis titles, legends",
		},
	];
	// good and bad deltas are a status job: they read status green and red at the text position. Listed only when the
	// status domain is loaded, so this file never points at an address that does not exist.
	if (NU.has("status"))
		roles.splice(
			12,
			0,
			{
				role: "text-delta-good",
				ref: ["status", "green", "11"],
				use: "a change that is good, with an arrow or sign",
			},
			{
				role: "text-delta-bad",
				ref: ["status", "red", "11"],
				use: "a change that is bad, with an arrow or sign",
			},
		);

	NU.domain({
		name: "data",
		file: "domains/data.js",
		job: "Data in charts. Readable first, pretty second. Categorical tells series apart, sequential shows how much, diverging shows below and above a center.",
		subspheres: [
			{
				sub: "cobalt",
				why: "c1 blue and c8 light blue (Observable's light blue is the blue's own hue at low chroma, it sits in cobalt, not steel), and the sequential ramp",
			},
			{ sub: "goldenrod", why: "c2 yellow: Observable's amber leaning yellow" },
			{ sub: "tomato", why: "c3 red, kept apart from pink and orange" },
			{ sub: "teal", why: "c4 cyan" },
			{ sub: "green", why: "c5 green" },
			{ sub: "pink", why: "c6 pink" },
			{
				sub: "violet",
				why: "c7 purple: the brand's sub-sphere, placed late so a chart does not open in the brand color",
			},
			{ sub: "copper", why: "c9 brown: orange at low chroma" },
			{ sub: "slate", why: "c10 gray, and the diverging center" },
			{ sub: "azure", why: "diverging arm below the center, and the neutral down delta" },
			{
				sub: "orange",
				why: "diverging arm above the center, and the neutral up delta; blue against orange holds under every common color vision deficiency",
			},
		],
		build,
		roles,
		rules: [
			{
				text: "every categorical slot at least 3:1 and Lc 30 on every surface level",
				why: "a mark is a graphic object (WCAG 1.4.11, baseline chart marks)",
				check: (m) => {
					const r = catHex(m).map((s) => ({
						i: s.idx,
						c: min(lv(m).map((g) => NU.cr(s.hex, g))),
						a: min(lv(m).map((g) => NU.apca(s.hex, g))),
					}));
					const w = r.reduce((x, y) => (y.c < x.c ? y : x));
					return {
						ok: r.every((x) => x.c >= MARK.cr && x.a >= MARK.lc),
						value: `min ${f2(w.c)}:1 (${w.i}), min Lc ${f0(min(r.map((x) => x.a)))}`,
					};
				},
			},
			{
				text: "closest categorical pair at least ΔE 8.4",
				why: "ten series side by side must all be told apart",
				check: (m) => {
					const p = pairs(m, null, 10);
					return { ok: p.d >= 8.4, value: `ΔE ${f2(p.d)} (${p.pair})` };
				},
			},
			{
				text: "first two slots at least ΔE 20 apart, also under deuteranopia and protanopia",
				why: "the commonest chart has two series; they must separate for everyone without help (this decides the order)",
				check: (m) => {
					const r = ([null, "deutan", "protan"] as const).map((k) => pairs(m, k, 2));
					return {
						ok: min(r.map((x) => x.d)) >= 20,
						value: r.map((x, i) => `${["normal", "deutan", "protan"][i]} ${f2(x.d)}`).join(", "),
					};
				},
			},
			{
				text: "reported, not gated: closest pair of the first three and of all ten under deuteranopia and protanopia. Series that matter apart also differ by marker, dash or direct label",
				why: "Observable 10 is not CVD-safe past two slots; color is never the only signal (baseline)",
				check: (m) => {
					const v = [3, 10].flatMap((n) =>
						(["deutan", "protan"] as const).map((k) => {
							const p = pairs(m, k, n);
							return `${n === 3 ? "first 3" : "all 10"} ${k} ${f2(p.d)} (${p.pair})`;
						}),
					);
					return { ok: true, value: v.join("; ") };
				},
			},
			{
				text: "light-1 and dark-1 slots keep the same hue (within 4°)",
				why: "a chart keeps its identity across modes",
				check: () => {
					const o = catHex("light-1"),
						p = catHex("dark-1"),
						d = o.map((s, i) =>
							s.sub === "slate" ? 0 : Math.abs(NU.angD(NU.lch(s.hex).h, NU.lch(p[i].hex).h)),
						);
					return { ok: max(d) <= 4, value: `max Δh ${f2(max(d))}°` };
				},
			},
			{
				text: "sequential lightness monotonic, steps even (ΔL spread under 0.01)",
				why: "more must always look like more, by equal amounts",
				check: (m) => {
					const l = seq(m).map(L),
						d = l.slice(1).map((x, i) => x - l[i]),
						s = Math.sign(d[0]);
					return {
						ok:
							d.every((x) => Math.sign(x) === s) &&
							max(d.map(Math.abs)) - min(d.map(Math.abs)) < 0.01,
						value: `ΔL ${f3(min(d.map(Math.abs)))} to ${f3(max(d.map(Math.abs)))}`,
					};
				},
			},
			{
				text: "sequential steps perceptually even (ΔE between neighbors, max over min under 1.6)",
				why: "each step must look like the same amount more",
				check: (m) => {
					const a = seq(m),
						d = a.slice(1).map((x, i) => NU.dE(x, a[i]));
					return { ok: max(d) / min(d) < 1.6, value: `ΔE ${f2(min(d))} to ${f2(max(d))}` };
				},
			},
			{
				text: "sequential high end at least 3:1 on canvas",
				why: "the most must stand off the ground as a mark does",
				check: (m) => {
					const c = NU.cr(seq(m).at(-1) as Hex, NU.get("surface", m, "slate", "canvas"));
					return { ok: c >= 3, value: `${f2(c)}:1` };
				},
			},
			{
				text: "diverging arms symmetric: same lightness at every step (ΔL under 0.01), chroma within 0.012",
				why: "equal distances from the center must look equally strong",
				check: (m) => {
					const a = divArm(m, DIV.below, "below"),
						b = divArm(m, DIV.above, "above");
					const dl = max(a.map((x, i) => Math.abs(L(x) - L(b[i])))),
						dc = max(a.map((x, i) => Math.abs(NU.lch(x).C - NU.lch(b[i]).C)));
					return { ok: dl < 0.01 && dc <= 0.012, value: `ΔL ${f3(dl)}, ΔC ${f3(dc)}` };
				},
			},
			{
				text: "diverging ends stay apart under deuteranopia and protanopia (ΔE at least 15)",
				why: "below and above must never be confused, by anyone",
				check: (m) => {
					const e = [
							divArm(m, DIV.below, "below").at(-1),
							divArm(m, DIV.above, "above").at(-1),
						] as Hex[],
						r = ([null, "deutan", "protan"] as const).map((k) =>
							NU.dE(NU.sim(e[0], k), NU.sim(e[1], k)),
						);
					return { ok: min(r) >= 15, value: `normal / deutan / protan ${r.map(f2).join(" / ")}` };
				},
			},
			{
				text: "diverging center at least ΔE 3 from canvas",
				why: "zero must still be painted, so an empty cell is not mistaken for zero",
				check: (m) => {
					const d = NU.dE(center(m), NU.get("surface", m, "slate", "canvas"));
					return { ok: d >= 3, value: `ΔE ${f2(d)}` };
				},
			},
			{
				text: "neutral delta text (diverging ends) at least 4.5:1 and Lc 60 on every level",
				why: "up and down figures are text",
				check: (m) => {
					const e = [
						divArm(m, DIV.below, "below").at(-1),
						divArm(m, DIV.above, "above").at(-1),
					] as Hex[];
					const c = min(e.flatMap((x) => lv(m).map((g) => NU.cr(x, g)))),
						a = min(e.flatMap((x) => lv(m).map((g) => NU.apca(x, g))));
					return { ok: c >= 4.5 && a >= 60, value: `${f2(c)}:1, Lc ${f0(a)}` };
				},
			},
		],
		decisions: [
			"Categorical is Observable 10 in Observable's published order: blue, yellow, red, cyan, green, pink, purple, light blue, brown, gray. Blue and yellow open because the first pair is the most used, and they stay ΔE 28 or more apart under normal vision, deuteranopia and protanopia in both modes.",
			"Rejected the kit's purple-blue lead: that first pair falls to ΔE 4.4 under deuteranopia and 4.1 under protanopia, and opening every chart in violet makes series 1 read as the brand or an action.",
			"Anchors outside their sub-sphere by a hair take the nearest in-tube value at the same lightness: blue ΔE 1.05 (hue 6.2° off cobalt), red 0.96 and pink 0.52 (chroma over the ceiling), brown 0.94 (8.7° off copper, invisible at chroma 0.076). No anchor needed the outside exception.",
			"Light blue binds cobalt, not steel: Observable's light blue is the blue's own hue (259.8°) at low chroma and sits inside cobalt as published; steel is 19° away.",
			"Observable does not hold on every dark level as published: blue is 2.86:1 on the overlay level and brown Lc 26.5. Both are lifted in lightness only (both to L 0.597) so a chart in a menu or dialog still holds 3:1 and Lc 30. Red and pink take their in-tube values; the other six (yellow, cyan, green, purple, light blue, gray) are Observable's exact hexes in dark-1.",
			"Light-1 keeps each slot's hue and chroma and moves lightness down only as far as 3:1 and Lc 30 on white needs (seven slots move; purple, brown and blue already hold). Hues match dark-1 within 1.5°.",
			"Sequential is cobalt with lightness linear in t (light 0.95 to 0.33, dark 0.30 to 0.92) and chroma at the cap: equal ΔL steps of 0.077 and ΔE steps within 1.16×, monotonic, no arc-length remap needed.",
			"Diverging: azure below, slate center, orange above. One lightness law for both arms, center L 0.93 (light) or 0.32 (dark), ends 0.48 L away in both modes. Both arms take the smaller of the two caps at each step, so equal distances from the center match in lightness and chroma.",
			"The arms leave the center with a chroma step: the tubes' depth floor forbids an azure or orange near zero chroma, so the first step off the center is already tinted. The center stays a distinct slate value (ΔE 3.6 from canvas in light, 11 in dark) so zero is painted, not empty.",
			"Deltas are roles, no new primitives: good and bad read status green and red at 11; neutral up and down read the diverging ends, which also clear 4.5:1 and Lc 60 as text.",
			"Chart chrome is not data: gridlines read line subtle, axes line strong, tick labels and legends content tertiary. Nothing chart-specific was needed.",
			"Known weak pairs, carried by marker, dash or direct label: yellow and red in light-1 under deuteranopia (ΔE 3.7, both land near L 0.65), cyan and gray (1.7 deutan), red and brown (2.8 protan), cyan and pink.",
		],
		proposals: [
			'Theme, steel: data no longer picks it (light blue sits in cobalt). Update 02-theme.md: steel is picked by identity only, and its "light chart blue" reason goes.',
			"Theme, cobalt depth: in light-1 the light blue must sit near L 0.64 for 3:1, where cobalt's 15% depth forces chroma 0.135 or more; it lands at #5689e5 (C 0.149), a mid blue ΔE 9.2 from c1 instead of Observable's pale periwinkle (the kit used #7395cd, C 0.092). Ask: let cobalt's depth reach 45% under the ceiling between L 0.55 and 0.75, or accept the brighter light-1 c8.",
			"Theme, cobalt hue (optional): h0 259 to 263 with width 2.5 (the azure gap grows to 13°, indigo stays 10° or more away) would hold Observable's blue hue exactly instead of 4° bluer-cyan. Not needed: ΔE 1.05 today.",
			"Theme, copper (optional): Observable's brown sits at hue 51, 8.7° under copper's spine. Holding it exactly needs h0 near 53, past the ±6° allowance and close to orange; the in-tube value is ΔE 0.94, so no change is asked.",
			'Docs: 09-data.md categorical table changes to Observable\'s order with these bindings (c1 cobalt, c2 goldenrod, c3 tomato, c4 teal, c5 green, c6 pink, c7 violet, c8 cobalt, c9 copper, c10 slate), no off-spine moves; the "3:1 on canvas" rule becomes "3:1 and Lc 30 on every level", and the deuteranopia floor is open item resolved as reported, not gated.',
		],
	});
}
