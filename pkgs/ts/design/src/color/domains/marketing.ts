// Marketing: color on brand surfaces, the site, covers, slides, social and the pattern on them. Never in product UI.
// Four hues picked by eye, eight steps by one law: a step aims at one lightness and one chroma in all four hues, then takes
// the nearest value inside its sub-sphere. Fixed in every mode, like the brand grounds. The button and the mark stay brand's.
import type { ModeId } from "../../types.ts";
import type { Hex } from "../engine.ts";
import * as NU from "../laws.ts";

export function load(): void {
	const f1 = (x: number) => x.toFixed(1),
		f0 = (x: number) => x.toFixed(0),
		min = (a: number[]) => Math.min(...a);
	const WHITE = NU.LABEL.solid;

	// ---------- parameters ----------
	const HUES: [sub: string, h: number, why: string][] = [
		[
			"cobalt",
			262,
			"the blue of brand surfaces; azure stays the system's voice in the product. Runs along cobalt's violet edge",
		],
		["violet", 296, "the brand hue, leaning to blue so it stays apart from magenta"],
		["magenta", 328, "the step between violet and pink; out of reserve for this domain"],
		["pink", 352, "the warm end; any closer to red it would read as danger"],
	];
	const STEPS: [idx: string, L: number, C: number, job: string][] = [
		["1", 0.94, 0.03, "pale ground, pale tone of the pattern"],
		["2", 0.86, 0.07, "strong text on dark"],
		["3", 0.78, 0.11, "text on dark, dots of the pattern"],
		["4", 0.7, 0.155, "large text on dark"],
		["5", 0.62, 0.2, "the color itself, bold tone of the pattern"],
		["6", 0.54, 0.18, "a fill under white text of any size"],
		["7", 0.46, 0.16, "text on light, deep tone of the pattern"],
		["8", 0.38, 0.13, "ink on 1, dark fields"],
	];
	// kept off the very edge of a sub-sphere, so 8-bit rounding cannot push a hue out
	const EDGE = 0.1;

	// ---------- builder ----------
	const step = (sub: string, h: number, L: number, C: number): Hex => {
		const w = NU.Σ[sub].w - EDGE,
			dh = Math.max(-w, Math.min(w, NU.angD(h, NU.spine(sub, L))));
		// one chroma for the step: what the weakest of the four hues can hold
		const target = min([C, ...HUES.map(([, x]) => NU.maxC(L, x))]);
		return NU.at(sub, L, { dh, C: target });
	};

	// ---------- helpers for rules ----------
	const g = (m: ModeId, sub: string, idx: string) => NU.get("marketing", m, sub, idx);
	const ground = (m: ModeId, k: "dark" | "light") => NU.get("brand", m, "slate", `ground-${k}`);
	/** The worst of the four hues for a text and ground pair, against a floor. */
	const worst = (pair: (sub: string) => [Hex, Hex], cr: number, lc: number) => {
		const p = HUES.map(([s]) => pair(s)),
			c = min(p.map(([t, b]) => NU.cr(t, b))),
			a = min(p.map(([t, b]) => NU.apca(t, b)));
		return { ok: c >= cr && a >= lc, value: `${f1(c)}:1, Lc ${f0(a)}` };
	};
	const both = (...r: { ok: boolean; value: string }[]) => ({
		ok: r.every((x) => x.ok),
		value: r.map((x) => x.value).join("; "),
	});

	NU.domain({
		name: "marketing",
		job: "Color on brand surfaces: the site, covers, slides, social and the pattern on them. Never in product UI.",
		subspheres: HUES.map(([sub, , why]) => ({ sub, why })),
		build: () =>
			HUES.map(([sub, h]) => ({
				sub,
				name: sub,
				kind: "scale" as const,
				note: "fixed points: the same in every mode",
				items: STEPS.map(([idx, L, C, job]) => ({ idx, hex: step(sub, h, L, C), note: job })),
			})),
		rules: [
			{
				text: "every value is identical in both modes",
				why: "a brand surface looks the same everywhere, like the grounds it sits on",
				check: (m) => {
					const bad = HUES.flatMap(([s]) =>
						STEPS.filter(([i]) => NU.MODES.some((x) => g(x.id, s, i) !== g(m, s, i))).map(
							([i]) => `${s} ${i}`,
						),
					);
					return { ok: !bad.length, value: bad.length ? `differs: ${bad.join(", ")}` : "holds" };
				},
			},
			{
				text: "white on 6 and 7 at least 4.5:1 and Lc 60",
				why: "words on a fill, at any size",
				check: (m) =>
					both(
						worst((s) => [WHITE, g(m, s, "6")], 4.5, 60),
						worst((s) => [WHITE, g(m, s, "7")], 4.5, 60),
					),
			},
			{
				text: "white on 5 at least 3:1 and Lc 45",
				why: "large titles on the color itself",
				check: (m) => worst((s) => [WHITE, g(m, s, "5")], 3, 45),
			},
			{
				text: "on ground-dark: 3 at least 4.5:1 and Lc 60, 2 at least 7:1 and Lc 75",
				why: "colored words on the dark ground",
				check: (m) =>
					both(
						worst((s) => [g(m, s, "3"), ground(m, "dark")], 4.5, 60),
						worst((s) => [g(m, s, "2"), ground(m, "dark")], 7, 75),
					),
			},
			{
				text: "4 on ground-dark at least 3:1 and Lc 45",
				why: "large colored titles",
				check: (m) => worst((s) => [g(m, s, "4"), ground(m, "dark")], 3, 45),
			},
			{
				text: "on ground-light: 7 at least 4.5:1 and Lc 75, 6 at least 4.5:1 and Lc 60",
				why: "colored words on the light ground",
				check: (m) =>
					both(
						worst((s) => [g(m, s, "7"), ground(m, "light")], 4.5, 75),
						worst((s) => [g(m, s, "6"), ground(m, "light")], 4.5, 60),
					),
			},
			{
				text: "8 on 1 and 1 on 8 at least 7:1 and Lc 75",
				why: "body text on a colored field",
				check: (m) =>
					both(
						worst((s) => [g(m, s, "8"), g(m, s, "1")], 7, 75),
						worst((s) => [g(m, s, "1"), g(m, s, "8")], 7, 75),
					),
			},
			{
				text: "5 at least 3:1 and Lc 30 on both grounds",
				why: "the figures of the pattern are seen on either",
				check: (m) =>
					both(
						worst((s) => [g(m, s, "5"), ground(m, "dark")], 3, 30),
						worst((s) => [g(m, s, "5"), ground(m, "light")], 3, 30),
					),
			},
			{
				text: "neighbours on step 5 at least ΔE 8 apart (deuteranopia reported, not gated)",
				why: "four colors, not three; under deuteranopia cobalt and violet meet, so hue is never the only signal",
				check: (m) => {
					const v = HUES.map(([s]) => g(m, s, "5")),
						d = min(v.slice(1).map((x, i) => NU.dE(x, v[i]))),
						dd = min(v.slice(1).map((x, i) => NU.dE(NU.sim(x, "deutan"), NU.sim(v[i], "deutan"))));
					return { ok: d >= 8, value: `ΔE ${f1(d)}, deutan ${f1(dd)}` };
				},
			},
			{
				text: "pink 5 and 6 at least ΔE 8 from status red 9",
				why: "a brand color must not read as an error",
				check: (m) => {
					const d = min(
						["5", "6"].map((i) => NU.dE(g(m, "pink", i), NU.get("status", m, "red", "9"))),
					);
					return { ok: d >= 8, value: `ΔE ${f1(d)}` };
				},
			},
		],
		decisions: [
			"Hues are picked by eye, not at equal degrees: blue to violet stays bluish for 50 degrees, pink turns red within 20.",
			"One lightness and one chroma per step make four hues one family. Each value is then the nearest one in its sub-sphere, at most ΔE 1.9 from the target, so no sub-sphere changes for this domain.",
			"Eight steps, not the twelve of the step law: those are product jobs (hover, press, borders) solved per mode.",
		],
		proposals: [],
	});
}
