// Brand: who we are. Violet is the brand color (act, ours), azure the accent (the system's voice), and two fixed slate
// grounds the mark and brand surfaces sit on. Buttons, links and focus are action; status keeps meaning.
// Every value comes from the step law, the neutral law or the solver in laws.js; nothing here is a typed hex output.
// The one reference input is NU.REF.kit afterglow (#8946db), the violet people already know as ours.
import type { ModeId } from "../../types.ts";
import type { Hex } from "../engine.ts";
import * as NU from "../laws.ts";

// The experiment ran this body once as a script at load; buildColor() runs it once per build, after a reset.
export function load(): void {
	const f2 = (x: number) => x.toFixed(2),
		f0 = (x: number) => x.toFixed(0),
		min = (a: number[]) => Math.min(...a);
	const MODES = () => NU.MODES.map((m) => m.id);
	const AFTERGLOW = NU.REF.kit.light.afterglow as Hex;
	const WHITE = NU.LABEL.solid;

	// ---------- parameters ----------
	// Violet 9 is the brand violet: one object in both modes, like a label on a solid. The dark row of the step law puts it
	// at 5.3:1 against white, ΔE 1.5 from afterglow. The light row (4.6:1) would land ΔE 3.7 away, a visibly lighter violet.
	// So light takes the dark row's target for 9, and its hover 10 keeps the light row's own 9 to 10 ratio above that.
	const V9 = NU.STEPS.dark[8].cr;
	const V10 = +((V9 * NU.STEPS.light[9].cr) / NU.STEPS.light[8].cr).toFixed(2);
	const VIOLET = { light: { targets: { "9": { cr: V9 }, "10": { cr: V10 } } }, dark: {} };
	const violetOpts = (m: ModeId) => VIOLET[NU.base(m)];
	// The two grounds: the neutral law's canvas anchors, so a product screenshot sits on a brand surface with no seam.
	const GROUND = {
		dark: () => NU.level("dark-1", "canvas"),
		light: () => NU.level("light-1", "canvas"),
	};
	// The mark on ground-dark: violet 9 there reads Lc 25, under the graphics floor. The mark lifts to the least violet that
	// holds 3:1 and Lc 30 on ground-dark. Lc 45 would need L 0.69, a lavender ΔE 14.7 from the brand violet.
	const MARK = { cr: 3, lc: 30 };
	const markOnDark = () =>
		NU.solve("violet", "dark-1", { dir: 1, k: 1, cons: [{ vs: [GROUND.dark()], ...MARK }] }).hex;

	// ---------- helpers for rules ----------
	const lv = (m: ModeId) => NU.LEVELS.map((l) => NU.get("surface", m, "slate", l));
	const g = (m: ModeId, sub: string, idx: string) => NU.get("brand", m, sub, idx);
	const textOn = (hx: Hex, grounds: Hex[], cr: number, lc: number) => {
		const c = min(grounds.map((x) => NU.cr(hx, x))),
			a = min(grounds.map((x) => NU.apca(hx, x)));
		return { ok: c >= cr && a >= lc, value: `${f2(c)}:1, Lc ${f0(a)}` };
	};
	const FIXED = [
		["slate", "ground-dark"],
		["slate", "ground-light"],
		["slate", "ink-on-dark"],
		["slate", "ink-on-light"],
		["violet", "mark-on-dark"],
		["violet", "mark-on-light"],
		["violet", "text-on-dark"],
		["violet", "text-on-light"],
		["azure", "text-on-dark"],
		["azure", "text-on-light"],
	];

	NU.domain({
		name: "brand",
		job: "Who we are: violet acts and is ours, azure is the system's voice, both on two fixed slate grounds the mark and brand surfaces sit on.",
		subspheres: [
			{
				sub: "violet",
				why: "the brand color: rare and decisive. Its 9 is the brand violet, kept within ΔE 2 of the afterglow people know",
			},
			{
				sub: "azure",
				why: "the accent, the voice of the system; it shows and never asks you to act. Shared with status info on its own path",
			},
			{
				sub: "slate",
				why: "the one neutral: the two brand grounds and the ink on them, fixed in every mode so the mark looks the same everywhere",
			},
		],
		build: (m) => {
			const vs = NU.scale("violet", m, violetOpts(m)),
				as = NU.scale("azure", m);
			const d = "dark-1",
				l = "light-1";
			return [
				{
					sub: "violet",
					name: "violet",
					kind: "scale",
					note:
						NU.base(m) === "light"
							? `step law; 9 and 10 take WCAG ${V9} and ${V10} against white so 9 is the same brand violet in both modes`
							: "step law, unchanged",
					items: vs.map((x) => ({ idx: x.idx, hex: x.hex, note: x.note })),
				},
				{ sub: "azure", name: "azure", kind: "scale", note: "step law, unchanged", items: as },
				{
					sub: "slate",
					name: "grounds",
					kind: "set",
					note: "fixed points: the same in every mode",
					items: [
						{
							idx: "ground-dark",
							hex: GROUND.dark(),
							note: `dark brand ground; the neutral law's dark canvas, L ${NU.NEUTRAL.dark.canvas}`,
						},
						{
							idx: "ground-light",
							hex: GROUND.light(),
							note: `light brand ground; the neutral law's light canvas, L ${NU.NEUTRAL.light.canvas}`,
						},
						{
							idx: "ink-on-dark",
							hex: NU.ink(d, "primary"),
							note: "words on ground-dark: the dark primary ink",
						},
						{
							idx: "ink-on-light",
							hex: NU.ink(l, "primary"),
							note: "words on ground-light: the light primary ink",
						},
					],
				},
				{
					sub: "violet",
					name: "on the grounds",
					kind: "set",
					note: "fixed points: the same in every mode",
					items: [
						{
							idx: "mark-on-light",
							hex: NU.scale("violet", l, violetOpts(l))[8].hex,
							note: "the mark on ground-light: the brand violet, violet 9",
						},
						{
							idx: "mark-on-dark",
							hex: markOnDark(),
							note: `the mark on ground-dark: least lift from violet 9 that holds ${MARK.cr}:1 and Lc ${MARK.lc}`,
						},
						{
							idx: "text-on-light",
							hex: NU.scale("violet", l, violetOpts(l))[10].hex,
							note: "brand words on ground-light: light violet 11",
						},
						{
							idx: "text-on-dark",
							hex: NU.scale("violet", d, violetOpts(d))[10].hex,
							note: "brand words on ground-dark: dark violet 11",
						},
					],
				},
				{
					sub: "azure",
					name: "on the grounds",
					kind: "set",
					note: "fixed points: the same in every mode",
					items: [
						{
							idx: "text-on-light",
							hex: NU.scale("azure", l)[10].hex,
							note: "accent words on ground-light: light azure 11",
						},
						{
							idx: "text-on-dark",
							hex: NU.scale("azure", d)[10].hex,
							note: "accent words on ground-dark: dark azure 11",
						},
					],
				},
			];
		},
		roles: [
			{
				role: "bg-brand",
				ref: ["violet", "9"],
				use: "brand fills: a brand badge, the hero chip, a highlighted plan",
			},
			{
				role: "text-brand",
				ref: ["violet", "11"],
				use: "brand words on any surface: product name, an emphasized term",
			},
			{
				role: "bg-brand-soft",
				ref: ["violet", "3"],
				use: 'a quiet brand tint behind a callout or a "new" badge',
			},
			{
				role: "border-brand-subtle",
				ref: ["violet", "6"],
				use: "the edge of a brand-soft callout",
			},
			{
				role: "border-brand",
				ref: ["violet", "11"],
				use: "a brand outline that must be found: a featured card (the text position: it clears 3:1 on every level in both modes; 8 is a strong border, under 3:1 by the step law)",
			},
			{
				role: "text-accent",
				ref: ["azure", "11"],
				use: 'the system speaking: an inline note, a "from nu" tag',
			},
			{ role: "bg-accent-soft", ref: ["azure", "3"], use: "a system callout ground" },
			{
				role: "bg-brand-ground-dark",
				ref: ["slate", "ground-dark"],
				use: "dark brand surfaces: OG images, banners, deck slides, the site hero",
			},
			{
				role: "bg-brand-ground-light",
				ref: ["slate", "ground-light"],
				use: "light brand surfaces: docs headers, print, light slides",
			},
			{
				role: "text-on-brand-ground-dark",
				ref: ["slate", "ink-on-dark"],
				use: "words on ground-dark",
			},
			{
				role: "fill-mark-on-dark",
				ref: ["violet", "mark-on-dark"],
				use: "the mark on ground-dark",
			},
			{
				role: "fill-mark-on-light",
				ref: ["violet", "mark-on-light"],
				use: "the mark on ground-light",
			},
		],
		rules: [
			{
				text: "white on violet 9 and 10 at least 4.5:1 and Lc 60",
				why: "words set on a brand fill (baseline: text on a brand fill)",
				check: (m) => textOn(WHITE, [g(m, "violet", "9"), g(m, "violet", "10")], 4.5, 60),
			},
			{
				text: "violet 9 is the same in both modes and within ΔE 2 of afterglow #8946db",
				why: "the brand violet is one object; people already know it as ours",
				check: (m) => {
					const a = MODES().map((x) => g(x, "violet", "9")),
						d = NU.dE(g(m, "violet", "9"), AFTERGLOW);
					return { ok: a.every((x) => x === a[0]) && d <= 2, value: `${a[0]}, ΔE ${f2(d)}` };
				},
			},
			{
				text: "violet 11 at least 4.5:1 and Lc 60 on every level and on violet 1 to 3",
				why: "brand text on any surface and on its own soft fills",
				check: (m) =>
					textOn(
						g(m, "violet", "11"),
						[...lv(m), ...["1", "2", "3"].map((i) => g(m, "violet", i))],
						4.5,
						60,
					),
			},
			{
				text: "violet 12 at least 7:1 and Lc 90 on every level",
				why: "high-contrast brand text can carry body copy",
				check: (m) => textOn(g(m, "violet", "12"), lv(m), 7, 90),
			},
			{
				text: "azure 11 at least 4.5:1 and Lc 60 on every level and on azure 1 to 3",
				why: "the accent as text, wherever it sits",
				check: (m) =>
					textOn(
						g(m, "azure", "11"),
						[...lv(m), ...["1", "2", "3"].map((i) => g(m, "azure", i))],
						4.5,
						60,
					),
			},
			{
				text: "white on azure 9 at least 4.5:1 and Lc 60",
				why: "an accent fill can carry a label",
				check: (m) => textOn(WHITE, [g(m, "azure", "9")], 4.5, 60),
			},
			{
				text: "violet 11 and azure 11 at least 3:1 and Lc 30 on every surface level, as outlines",
				why: "a brand border that identifies must be found (WCAG 1.4.11); step 8 is a strong border by the step law, under 3:1, and a white-label solid is too dark on dark grounds, so must-find outlines take the text position",
				check: (m) => {
					const lv = NU.LEVELS.map((l) => NU.get("surface", m, "slate", l)),
						a = textOn(g(m, "violet", "11"), lv, 3, 30),
						b = textOn(g(m, "azure", "11"), lv, 3, 30);
					return { ok: a.ok && b.ok, value: `violet ${a.value}; azure ${b.value}` };
				},
			},
			{
				text: "steps 1 to 8 rise in contrast against the ground end (light: overlay, dark: sunken), each at least ΔE 1 from the last",
				why: "equal positions must read as a ladder, never as two of the same",
				check: (m) => {
					const cv = NU.get("surface", m, "slate", NU.base(m) === "light" ? "overlay" : "sunken");
					let ok = true,
						dm = 1e9;
					for (const s of ["violet", "azure"]) {
						const a = ["1", "2", "3", "4", "5", "6", "7", "8"].map((i) => g(m, s, i));
						a.forEach((h, i) => {
							if (!i) return;
							const d = NU.dE(h, a[i - 1]);
							dm = Math.min(dm, d);
							if (d < 1 || NU.cr(h, cv) + 1e-9 < NU.cr(a[i - 1], cv) - 0.02) ok = false;
						});
					}
					return { ok, value: `min ΔE ${f2(dm)}` };
				},
			},
			{
				text: "violet 9 and azure 9 at least ΔE 8 apart (deuteranopia reported, not gated)",
				why: "act and voice must never be mistaken for each other; they never pair as the only signal, so color blindness is carried by role and word",
				check: (m) => {
					const a = g(m, "violet", "9"),
						b = g(m, "azure", "9"),
						d = NU.dE(a, b),
						dd = NU.dE(NU.sim(a, "deutan"), NU.sim(b, "deutan"));
					return { ok: d >= 8, value: `ΔE ${f2(d)}, deutan ${f2(dd)}` };
				},
			},
			{
				text: "grounds, inks, marks and words on the grounds are identical in both modes",
				why: "the mark is drawn on them; it must look the same everywhere",
				check: (m) => {
					const o = MODES().find((x) => x !== m) as ModeId,
						bad = FIXED.filter(([s, i]) => g(m, s, i) !== g(o, s, i));
					return {
						ok: !bad.length,
						value: bad.length ? `differs: ${bad.map((x) => x.join(" ")).join(", ")}` : "holds",
					};
				},
			},
			{
				text: "each ground matches its product canvas and carries the slate tint (chroma at least 0.002)",
				why: "a product screenshot on a brand surface shows no seam; an untinted ground reads as dirt",
				check: (m) => {
					const gd = g(m, "slate", "ground-dark"),
						gl = g(m, "slate", "ground-light"),
						ok =
							gd === NU.get("surface", "dark-1", "slate", "canvas") &&
							gl === NU.get("surface", "light-1", "slate", "canvas") &&
							min([gd, gl].map((x) => NU.lch(x).C)) >= 0.002;
					return { ok, value: `C ${NU.lch(gd).C.toFixed(3)} / ${NU.lch(gl).C.toFixed(3)}` };
				},
			},
			{
				text: "ink on each ground at least 12:1 and Lc 90",
				why: "brand surfaces carry headlines and body copy",
				check: (m) => {
					const a = textOn(g(m, "slate", "ink-on-dark"), [g(m, "slate", "ground-dark")], 12, 90),
						b = textOn(g(m, "slate", "ink-on-light"), [g(m, "slate", "ground-light")], 12, 90);
					return { ok: a.ok && b.ok, value: `dark ${a.value}; light ${b.value}` };
				},
			},
			{
				text: "the mark at least 3:1 and Lc 30 on its ground, and within ΔE 5 of violet 9",
				why: "the mark is a large graphic: it must hold the graphics floor and still be the brand violet",
				check: (m) => {
					const a = textOn(
							g(m, "violet", "mark-on-dark"),
							[g(m, "slate", "ground-dark")],
							MARK.cr,
							MARK.lc,
						),
						b = textOn(
							g(m, "violet", "mark-on-light"),
							[g(m, "slate", "ground-light")],
							MARK.cr,
							MARK.lc,
						),
						d = NU.dE(g(m, "violet", "mark-on-dark"), g(m, "violet", "9"));
					return {
						ok: a.ok && b.ok && d <= 5,
						value: `dark ${a.value}; light ${b.value}; lift ΔE ${f2(d)}`,
					};
				},
			},
			{
				text: "violet and azure words on each ground at least 4.5:1 and Lc 60",
				why: "brand and accent words on a banner read like text",
				check: (m) => {
					const r = [
						["dark", "ground-dark"],
						["light", "ground-light"],
					].flatMap(([k, gr]) =>
						["violet", "azure"].map((s) =>
							textOn(g(m, s, `text-on-${k}`), [g(m, "slate", gr)], 4.5, 60),
						),
					);
					const c = min(r.map((x) => +x.value.split(":")[0]));
					return {
						ok: r.every((x) => x.ok),
						value: `min ${f2(c)}:1, Lc ${f0(min(r.map((x) => +x.value.split("Lc ")[1])))}`,
					};
				},
			},
		],
		decisions: [
			`Violet 9 is pinned by target, not by hex: light takes the dark row's ${V9}:1 against white, so 9 is the same violet in both modes and sits ΔE 1.5 from afterglow. The plain light row (4.6:1) gave a lighter violet ΔE 3.7 away.`,
			`Light violet 10 keeps the law's 9 to 10 ratio above the pinned 9 (${V10}:1), so hover still deepens by the same step.`,
			"Violet steps 1 to 8, 11, 12 and all of azure follow the step law untouched: brand weighs the same as every other ladder.",
			"Azure is not pinned to starlight #1e63b8: starlight sits 5.4° outside azure. Azure 11 in light lands ΔE 3.3 from it, close in feel and inside the theme.",
			"The two grounds are the neutral law's canvas anchors (dark L 0.208, light L 0.966), fixed in both modes, so a product screenshot sits on a brand surface with no seam.",
			"Brand surfaces get fixed inks, marks and words per ground, because a role that resolves by mode would put dark ink on ground-dark in light mode.",
			"The mark is violet 9 on ground-light and a lift of ΔE 3.9 on ground-dark (Lc 30). Violet 9 reads Lc 25 there; the graphics target Lc 45 would turn it lavender.",
			"Under deuteranopia light violet 9 and azure 9 sit ΔE 3.7 apart (same lightness, hue collapses). Hue offsets inside both widths reach only 5.3, so the law is kept: brand and accent never carry a distinction alone.",
			"No gradient or glow spectrum: visual principle 3 says flat and solid, no gradients anywhere. Brand expression on marketing surfaces is violet 9 and the mark on a ground.",
		],
		proposals: [
			`Action: primary rest should read brand violet 9 (or the same light target, WCAG ${V9}), so the button and the brand fill are one violet in both modes.`,
			"Engine: a fixed flag on groups (same values in every mode), so check.cjs verifies identity and the CSS emits them once instead of per mode.",
			"Accessibility: name the mark explicitly in the baseline (a large graphic: Lc 30 minimum, Lc 45 for small icons), so the mark lift has a written floor.",
			"Docs: 05-brand.md should take the fixed indices (ink, mark and words on each ground) and record the pinned violet 9; the white-on-violet-9 measure becomes 5.3, not 5.5.",
			"Theme: if starlight #1e63b8 must stay recognizable, azure would need its width at about ±6° near L 0.5 (or h0 shifted by about 4°); the brand does not require it.",
		],
	});
}
