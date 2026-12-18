// Status: meaning. success (green), warning (amber), danger (red), info (azure), and the runtime dots.
// Every ladder comes from the step law (NU.scale); options below are the only tuning, each with its reason.
// Dots are solved against every ground level. Labels on solids are content's two labels (on-solid, on-bright).
import type { ModeId } from "../../types.ts";
import type { Hex } from "../engine.ts";
import * as NU from "../laws.ts";

// The experiment ran this body once as a script at load; buildColor() runs it once per build, after a reset.
export function load(): void {
	const f0 = (x: number) => x.toFixed(0),
		f1 = (x: number) => x.toFixed(1),
		f2 = (x: number) => x.toFixed(2);
	const dark = (m: ModeId) => NU.base(m) === "dark";
	const min = (a: number[]) => Math.min(...a),
		max = (a: number[]) => Math.max(...a);
	const lv = (m: ModeId) => NU.LEVELS.map((l) => NU.get("surface", m, "slate", l));
	const INTENT: Record<string, string> = {
		success: "green",
		warning: "amber",
		danger: "red",
		info: "azure",
	};
	const HUES = Object.values(INTENT);

	// ---------- tuning ----------
	// Pass and fail apart under red-green color blindness: at equal luminance (the step law) green and red 9 fall to ΔE 7.0
	// under deuteranopia. Turning green toward its blue edge and red toward its yellow edge pulls them apart on the one axis
	// a deutan eye keeps (blue-yellow). Both stay inside their width; the shift is under ΔE 1.5 in normal vision.
	const DH: Record<string, number> = { green: 3.1, red: 1.4 }; // green holds h 152.3 after the refit moved its spine to 149.2
	// Amber's label is 11 to 12px badge text, which the baseline puts one APCA row up: Lc 75 for the dark label on the solid.
	// The law's amber solid (WCAG 10 vs the label) gives Lc 69, so the solid's ratio is solved for Lc 75; the hover keeps the
	// law's ratio to its solid (light deepens by 8.6/10, dark lifts by 11.5/10).
	const LABEL_LC = 75;
	const amberCr = (() => {
		let lo = 0.6,
			hi = 0.97;
		for (let i = 0; i < 40; i++) {
			const L = (lo + hi) / 2;
			if (NU.apca(NU.LABEL.bright, NU.at("amber", L)) >= LABEL_LC) hi = L;
			else lo = L;
		}
		return Math.ceil(NU.cr(NU.LABEL.bright, NU.at("amber", hi)) * 100) / 100;
	})();
	const AMBER_T = (m: ModeId) => ({
		"9": { cr: amberCr },
		"10": { cr: Math.round(amberCr * (dark(m) ? 11.5 / 10 : 8.6 / 10) * 100) / 100 },
	});
	// Light soft fills (3) take the full chroma share instead of the law's 0.7: step 3 lands at the lightness of the sunken
	// level, so chroma is all that tells a soft badge from a sidebar. Dark 3 sits well above every level and keeps the law.
	const K = (m: ModeId) => (dark(m) ? undefined : { "3": 1 });
	const opts = (sub: string, m: ModeId): NU.ScaleOpts =>
		Object.assign(
			{ k: K(m) },
			sub === "amber" ? { targets: AMBER_T(m) } : {},
			DH[sub] ? { dh: DH[sub] } : {},
		);
	const scale = (sub: string, m: ModeId) => NU.scale(sub, m, opts(sub, m));

	// ---------- dots ----------
	// An 8px runtime dot is a graphic object: at least 3:1 (WCAG 1.4.11) and Lc 45 (the baseline's icon target) on every
	// level. It is the solid (9) wherever the solid holds that; otherwise the value nearest the solid that does.
	// Failed holds one notch more (Lc 50): it is the one state that needs you, so it may outweigh running, never the reverse.
	// In dark that lift also keeps the failed and running dots apart under deuteranopia.
	const DOT = { cr: 3, lc: 45 },
		DOT_FAILED = { cr: 3, lc: 50 };
	const dotOf = (sub: string, m: ModeId) => {
		const t = sub === "red" ? DOT_FAILED : DOT,
			cons = [{ vs: lv(m), cr: t.cr, lc: t.lc }];
		if (sub === "slate")
			return {
				hex: NU.solve("slate", m, { dir: dark(m) ? 1 : -1, cons }).hex,
				how: "solved slate",
			};
		const s9 = scale(sub, m)[8].hex;
		if (NU.meets(s9, cons)) return { hex: s9, how: "the solid, step 9" };
		return {
			hex: NU.solve(sub, m, { dir: dark(m) ? 1 : -1, k: 1, dh: DH[sub] || 0, cons }).hex,
			how: "solved: step 9 is under target here",
		};
	};
	// runtime states reuse the four meanings: red only when something is broken and needs you
	const STATES = [
		{ state: "running", sub: "green", shape: "filled circle", motion: "" },
		{ state: "starting", sub: "azure", shape: "filled circle", motion: "pulse" },
		{ state: "idle", sub: "slate", shape: "hollow circle", motion: "" },
		{ state: "stopped", sub: "slate", shape: "filled square", motion: "" },
		{ state: "invalid", sub: "amber", shape: "filled triangle", motion: "" },
		{ state: "failed", sub: "red", shape: "filled diamond", motion: "" },
	];
	const GLYPH = {
		success: "circle-check",
		warning: "triangle-alert",
		danger: "octagon-alert",
		info: "info",
	};

	const S = (m: ModeId, sub: string, i: string) => NU.get("status", m, sub, i);
	const label = (sub: string) => (NU.isBright(sub) ? NU.LABEL.bright : NU.LABEL.solid);
	const textOn = (hx: Hex, grounds: Hex[]) => ({
		c: min(grounds.map((g) => NU.cr(hx, g))),
		a: min(grounds.map((g) => NU.apca(hx, g))),
	});
	const cvd = (a: Hex, b: Hex) =>
		(["deutan", "protan"] as const).map((k) => NU.dE(NU.sim(a, k), NU.sim(b, k)));

	NU.domain({
		name: "status",
		job: "Meaning: something succeeded, needs attention, failed, or is worth knowing. Four 12-step ladders by one law, so equal steps weigh equally, plus the runtime dots.",
		subspheres: [
			{
				sub: "green",
				why: "success and running. Green is the near-universal pass; the ladder turns toward its blue edge so it stays apart from red under deuteranopia",
			},
			{
				sub: "amber",
				why: "warning and invalid. A bright sub-sphere: its solid sits light (L 0.85) with the dark label, because amber at the other solids' lightness turns brown",
			},
			{
				sub: "red",
				why: "danger and failed. One red with destructive action, so harm and failure are learned once; turned toward its yellow edge for deuteranopia",
			},
			{
				sub: "azure",
				why: 'info and starting. Blue reads as "for your information" and is the one status hue every color vision keeps apart from red, green and amber',
			},
			{
				sub: "slate",
				why: "idle and stopped dots. At rest or stopped by choice is normal, so it takes no meaning color; a dashboard of stopped workers must not look like an outage",
			},
		],
		build: (m) => [
			...HUES.map((sub) => ({
				sub,
				name: Object.keys(INTENT).find((k) => INTENT[k] === sub) as string,
				kind: "scale" as const,
				note:
					sub === "amber"
						? `step law, bright: solid solved to WCAG ${amberCr} vs the dark label (Lc ${LABEL_LC}), hover keeps the law's ratio`
						: DH[sub]
							? `step law, hue offset +${DH[sub]}° inside the width (deuteranopia)`
							: "step law, on the spine",
				items: scale(sub, m),
			})),
			...["green", "azure", "amber", "red", "slate"].map((sub) => {
				const d = dotOf(sub, m);
				return {
					sub,
					name:
						"dot · " +
						STATES.filter((s) => s.sub === sub)
							.map((s) => s.state)
							.join(", "),
					kind: "set" as const,
					note: `runtime dot: 3:1 and Lc 45 on every level; ${d.how}`,
					items: [
						{
							idx: "dot",
							hex: d.hex,
							note: STATES.filter((s) => s.sub === sub)
								.map((s) => `${s.state}: ${s.shape}${s.motion ? `, ${s.motion}` : ""}`)
								.join("; "),
						},
					],
				};
			}),
		],
		roles: [
			{
				role: "bg-success-soft",
				ref: ["green", "3"],
				use: "success badge, banner, field message background",
			},
			{ role: "text-success", ref: ["green", "11"], use: "success text and its glyph" },
			{ role: "text-warning", ref: ["amber", "11"], use: "warning text and its glyph" },
			{
				role: "bg-warning-solid",
				ref: ["amber", "9"],
				use: "solid warning badge, carries the dark label",
			},
			{
				role: "text-on-warning-solid",
				ref: ["content", "slate", "on-bright"],
				use: "label on the amber solid",
			},
			{
				role: "bg-danger-soft",
				ref: ["red", "3"],
				use: "error banner, invalid field message background",
			},
			{ role: "border-danger", ref: ["red", "7"], use: "border of a danger banner or callout" },
			{ role: "bg-danger-solid", ref: ["red", "9"], use: "solid error badge, count of failures" },
			{
				role: "text-on-danger-solid",
				ref: ["content", "slate", "on-solid"],
				use: "label on red, green and azure solids",
			},
			{ role: "text-danger", ref: ["red", "11"], use: "error text, invalid field message" },
			{ role: "text-info", ref: ["azure", "11"], use: "info text and its glyph" },
			{ role: "dot-running", ref: ["green", "dot"], use: "running: filled circle" },
			{ role: "dot-starting", ref: ["azure", "dot"], use: "starting: filled circle, pulsing" },
			{
				role: "dot-idle",
				ref: ["slate", "dot"],
				use: "idle: hollow circle; stopped takes the same value as a filled square",
			},
			{ role: "dot-invalid", ref: ["amber", "dot"], use: "invalid: filled triangle" },
			{ role: "dot-failed", ref: ["red", "dot"], use: "failed: filled diamond" },
		],
		rules: [
			{
				text: "every 11 at least 4.5:1 and Lc 60 on every surface level",
				why: "status text in messages and fields sits on any surface",
				check: (m) => {
					const r = HUES.map((s) => textOn(S(m, s, "11"), lv(m)));
					const c = min(r.map((x) => x.c)),
						a = min(r.map((x) => x.a));
					return {
						ok: c >= 4.5 && a >= 60,
						value: `min ${f2(c)}:1, Lc ${f0(a)}; canvas ${f2(min(HUES.map((s) => NU.cr(S(m, s, "11"), lv(m)[1]))))}:1`,
					};
				},
			},
			{
				text: "every 11 at least 4.5:1 and Lc 60 on its own soft 3",
				why: "the text of a soft badge or banner sits on that badge",
				check: (m) => {
					const r = HUES.map((s) => textOn(S(m, s, "11"), [S(m, s, "3")]));
					const c = min(r.map((x) => x.c)),
						a = min(r.map((x) => x.a));
					return { ok: c >= 4.5 && a >= 60, value: `min ${f2(c)}:1, Lc ${f0(a)}` };
				},
			},
			{
				text: "every label on its 9 at least 4.5:1 and Lc 75: white, or the dark label on amber",
				why: "badge labels are 11 to 12px; the baseline asks one APCA row up for small text on a fill",
				check: (m) => {
					const r = HUES.map((s) => textOn(label(s), [S(m, s, "9")]));
					const c = min(r.map((x) => x.c)),
						a = min(r.map((x) => x.a));
					return { ok: c >= 4.5 && a >= 75, value: `min ${f2(c)}:1, Lc ${f0(a)}` };
				},
			},
			{
				text: "every label on its 10 (hover) at least 4.5:1 and Lc 60",
				why: "the label stays readable while the pointer is on it",
				check: (m) => {
					const r = HUES.map((s) => textOn(label(s), [S(m, s, "10")]));
					const c = min(r.map((x) => x.c)),
						a = min(r.map((x) => x.a));
					return { ok: c >= 4.5 && a >= 60, value: `min ${f2(c)}:1, Lc ${f0(a)}` };
				},
			},
			{
				text: "equal steps weigh equally: green, red, azure 9 within 0.15:1 against white; all four 11 within 0.15:1 on canvas",
				why: "a red badge and a green badge must look equally strong, or one meaning shouts",
				check: (m) => {
					const a = ["green", "red", "azure"].map((s) => NU.cr(S(m, s, "9"), "#ffffff")),
						b = HUES.map((s) => NU.cr(S(m, s, "11"), lv(m)[1]));
					const da = max(a) - min(a),
						db = max(b) - min(b);
					return { ok: da <= 0.15 && db <= 0.15, value: `9 spread ${f2(da)}, 11 spread ${f2(db)}` };
				},
			},
			{
				text: "green 9 and red 9 at least ΔE 8 apart",
				why: "pass and fail must never be confused",
				check: (m) => {
					const d = NU.dE(S(m, "green", "9"), S(m, "red", "9"));
					return { ok: d >= 8, value: `ΔE ${f1(d)}` };
				},
			},
			{
				text: "green 9 and red 9 at least ΔE 8 apart under deuteranopia and protanopia",
				why: "one man in twelve sees red and green close; the solids still differ for him, and the glyph and word carry the rest",
				check: (m) => {
					const [d, p] = cvd(S(m, "green", "9"), S(m, "red", "9"));
					return { ok: min([d, p]) >= 8, value: `deutan ${f1(d)}, protan ${f1(p)}` };
				},
			},
			{
				text: "running and failed dots at least ΔE 6 apart under deuteranopia and protanopia",
				why: "a dot has no word beside it; hue helps where it can, and the circle versus diamond carries it always",
				check: (m) => {
					const [d, p] = cvd(S(m, "green", "dot"), S(m, "red", "dot"));
					return { ok: min([d, p]) >= 6, value: `deutan ${f1(d)}, protan ${f1(p)}` };
				},
			},
			{
				text: "every dot at least 3:1 and Lc 45 on every surface level; failed at least Lc 50",
				why: "an 8px shape is a graphic object (WCAG 1.4.11) and sits in sidebars, cards and menus; failed is the state that needs you",
				check: (m) => {
					const r = [...HUES, "slate"].map((s) => textOn(S(m, s, "dot"), lv(m))),
						f = textOn(S(m, "red", "dot"), lv(m));
					const c = min(r.map((x) => x.c)),
						a = min(r.map((x) => x.a));
					return {
						ok: c >= 3 && a >= 45 && f.a >= 50,
						value: `min ${f2(c)}:1, Lc ${f0(a)}; failed Lc ${f0(f.a)}`,
					};
				},
			},
			{
				text: "every soft 3 at least ΔE 2 (one noticeable step) from every surface level",
				why: "a soft badge must show as a shape before its text is read, on a sidebar too",
				check: (m) => {
					const d = min(HUES.flatMap((s) => lv(m).map((g) => NU.dE(S(m, s, "3"), g))));
					return {
						ok: d >= 2,
						value:
							"min ΔE " +
							f2(d) +
							", canvas " +
							f2(min(HUES.map((s) => NU.dE(S(m, s, "3"), lv(m)[1])))),
					};
				},
			},
			{
				text: "never color alone: each intent has its own glyph, each runtime state its own shape",
				why: "the accessibility baseline: a word, glyph or shape goes with every status, and red and green are never the only pass and fail pair",
				check: () => {
					const g = new Set(Object.values(GLYPH)),
						sh = new Set(STATES.map((s) => s.shape + (s.motion ? ` + ${s.motion}` : "")));
					const ok = g.size === 4 && sh.size === STATES.length;
					return {
						ok,
						value: `${g.size} glyphs for 4 intents, ${sh.size} shape and motion pairs for ${STATES.length} states`,
					};
				},
			},
		],
		decisions: [
			"All four ladders come from the shared step law with targets in contrast, so a green, red and azure 9 have the same luminance under a white label and every 11 has the same ratio on canvas.",
			`Green runs +${DH.green}° and red +${DH.red}° off their spines, inside the width: under deuteranopia green 9 and red 9 move from ΔE 7.0 to over 8, at a cost of ΔE 1.1 or less per step in normal vision.`,
			`Amber's solid is solved for Lc ${LABEL_LC} under the dark label (WCAG ${amberCr}, L about 0.85), not the law's 10:1 (Lc 69): badge labels are small text. Its hover keeps the law's ratio to the solid and holds Lc 60 or more.`,
			"White-label solids already clear Lc 75 (76 to 81), so the open APCA question for labels on solids closes for green, red and azure without moving them.",
			"Dots are the solid where the solid holds 3:1 and Lc 45 on every level, else the nearest value that does: in light green, red and azure keep 9 and amber deepens to L 0.64; in dark green, red and azure lift off their solids (dark 9 is 2.7:1 on the overlay level) and amber keeps 9.",
			"Failed holds Lc 50, one notch over the other dots: the state that needs you may outweigh running, never the reverse. In dark it also lifts the deutan distance between failed and running from ΔE 5.2 to 7.8.",
			"Light soft fills (3) take the full chroma share: step 3 lands at the sunken level's lightness, so chroma alone tells a soft badge from a sidebar (min ΔE 1.4 at the law's share, 2.1 now).",
			"Idle and stopped share the slate dot, solved to the same 3:1 and Lc 45; the hollow circle and the filled square tell them apart.",
			"Soft fills (3) are quiet by the law; in light success and danger soft fills sit close (ΔE under 4), which is fine because their 11 text and glyph say which is which.",
			"Labels are not new values: text-on-*-solid point at content's on-solid (white) and on-bright (deep slate), so every solid in the product carries one of two labels.",
		],
		proposals: [
			"Laws: in dark the step law puts 8 (strong border, Lc 30 vs soft) at L 0.56 and 9 at L 0.51, so the strong border is lighter than the solid. 8 should cap at the solid's lightness or 9 should target Lc 30 on the levels too.",
			"Laws: light step 3 (WCAG 1.15 vs white) coincides with the light sunken level (L 0.955), so soft fills on a sidebar hold only ΔE 2.1. The light anchor for steps 1 to 7 should be the sunken level, or 3 should step past it.",
			'Laws: for bright sub-spheres the solid target should be "dark label at Lc 75" rather than WCAG 10, so goldenrod, yellow and lime get the same small-text label as amber here.',
			'Docs, 07-status.md: amber solid L 0.85 (not 0.84); dark dots lift off the solid; the deutan ΔE for green vs red 9 now clears 8 in light-1 and dark-1, so the "deutan mode must move them" open item narrows to soft fills and text, which carry words.',
			"Modes: a light-deutan-1 mode should still move green 11 and red 11 apart in lightness (dark 11 sits at ΔE under 3 under deuteranopia); text always has a word, so this is comfort, not a gate.",
		],
	});
}
