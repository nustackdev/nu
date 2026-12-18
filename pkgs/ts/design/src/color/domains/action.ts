// Action: where to act. Buttons (primary on violet, secondary on slate, destructive on red), links, the focus ring and the
// disabled state. Every value comes from the solver in laws.js against the grounds, under the parameters in ACT below;
// nothing here is a typed hex. Labels on fills are content's (on-solid white, primary ink), referenced, not copied.
import type { ModeId } from "../../types.ts";
import type { Hex } from "../engine.ts";
import * as NU from "../laws.ts";

// The experiment ran this body once as a script at load; buildColor() runs it once per build, after a reset.
export function load(): void {
	const f2 = (x: number) => x.toFixed(2),
		f3 = (x: number) => x.toFixed(3),
		f0 = (x: number) => x.toFixed(0);
	const Lof = (hx: Hex) => NU.lch(hx).L,
		min = (a: number[]) => Math.min(...a);
	const dark = (m: ModeId) => NU.base(m) === "dark",
		away = (m: ModeId) => (dark(m) ? 1 : -1); // away from the grounds: darker in light, lighter in dark
	const W = NU.LABEL.solid;

	// ---------- parameters, the only knobs ----------
	const ACT = {
		// a white-label fill at rest meets the baseline's "text on a fill" targets, not just its floor (4.5, Lc 60)
		fill: { cr: 5, lc: 75 },
		// rest to hover to press: one equal lightness step, darker in both modes, so the white label only gains
		step: 0.035,
		// secondary steps like the state washes (about 0.03 L), so primary ink keeps Lc 75 on its press
		secStep: 0.03,
		// the primary ring: a hairline edge, the line law's subtle ratio (about 1.2:1) against every primary state
		ring: 1.2,
		// focus ring: the baseline's target for a focus ring (3:1 floor, Lc 45 target) on every level and every wash
		focus: { cr: 3, lc: 45 },
		// link: body text minimum where paragraphs sit (canvas, base); secondary text minimum on every other level and wash
		link: { body: { cr: 4.5, lc: 75 }, any: { cr: 4.5, lc: 60 }, k: 0.95 },
		// link hover: one APCA notch (10) past the link where paragraphs sit, and AAA on every level
		linkHover: { body: { lc: 85 }, any: { cr: 7 }, k: 0.85 },
		// secondary: a slate fill that stands off every level by the step law's component-background ratio (about 1.12:1)
		secondary: 1.12,
		// disabled: a quieter slate fill (1.05:1 off every level) and a label that keeps content's disabled floor on it
		disabled: 1.05,
		disabledLabel: { cr: 3, lc: 45 },
	};

	// ---------- solves ----------
	const memo = new Map<string, unknown>(),
		once = <T>(k: string, f: () => T): T => {
			if (!memo.has(k)) memo.set(k, f());
			return memo.get(k) as T;
		};
	const lv = (m: ModeId) => NU.levels(m),
		wg = (m: ModeId) => NU.washGrounds(m),
		body = (m: ModeId) => [NU.level(m, "canvas"), NU.level(m, "base")];
	// NEUTRAL has no share in either mode, so this is undefined and fit falls back to its own k; kept for value identity
	const slateK = (m: ModeId) => NU.NEUTRAL[NU.base(m)].share;
	// a value one lightness step past another, kept inside its sub-sphere
	const stepFrom = (sub: string, m: ModeId, L: number, n: number, s = ACT.step): Hex => {
		const L1 = L - n * s,
			spec = sub === "slate" ? { k: slateK(m) } : {};
		return NU.fit(sub, sub === "slate" ? NU.neutral(m, L1) : NU.at(sub, L1), L1, spec, m);
	};
	// white-label fills: identical in both modes, because a solid button is the same object everywhere
	const fill = (sub: string): Hex[] =>
		once(`fill${sub}`, () => {
			const r = NU.solve(sub, "light-1", {
				dir: -1,
				cons: [{ vs: [W], cr: ACT.fill.cr, lc: ACT.fill.lc }],
			});
			return [r.hex, stepFrom(sub, "light-1", r.L, 1), stepFrom(sub, "light-1", r.L, 2)];
		});
	const ring = (): Hex =>
		once(
			"ring",
			() =>
				NU.solve("violet", "light-1", { dir: -1, cons: [{ vs: fill("violet"), cr: ACT.ring }] })
					.hex,
		);
	const focus = (m: ModeId): Hex =>
		once(
			`focus${m}`,
			() =>
				NU.solve("violet", m, {
					dir: away(m),
					cons: [{ vs: [...lv(m), ...wg(m)], cr: ACT.focus.cr, lc: ACT.focus.lc }],
				}).hex,
		);
	const link = (m: ModeId): Hex =>
		once(
			`link${m}`,
			() =>
				NU.solve("violet", m, {
					dir: away(m),
					k: ACT.link.k,
					cons: [
						{ vs: body(m), ...ACT.link.body },
						{ vs: [...lv(m), ...wg(m)], ...ACT.link.any },
					],
				}).hex,
		);
	const linkHover = (m: ModeId): Hex =>
		once(
			`linkh${m}`,
			() =>
				NU.solve("violet", m, {
					dir: away(m),
					k: ACT.linkHover.k,
					cons: [
						{ vs: body(m), lc: ACT.linkHover.body.lc },
						{ vs: lv(m), cr: ACT.linkHover.any.cr },
					],
				}).hex,
		);
	// secondary moves away from the grounds (darker in light, lighter in dark), the way every slate state does
	const secondary = (m: ModeId): Hex[] =>
		once(`sec${m}`, () => {
			const r = NU.solve("slate", m, { dir: away(m), cons: [{ vs: lv(m), cr: ACT.secondary }] });
			return [
				r.hex,
				stepFrom("slate", m, r.L, -away(m), ACT.secStep),
				stepFrom("slate", m, r.L, -2 * away(m), ACT.secStep),
			];
		});
	const disabled = (m: ModeId): Hex =>
		once(
			`dis${m}`,
			() => NU.solve("slate", m, { dir: away(m), cons: [{ vs: lv(m), cr: ACT.disabled }] }).hex,
		);
	const disabledLabel = (m: ModeId): Hex =>
		once(
			`disl${m}`,
			() =>
				NU.solve("slate", m, { dir: away(m), cons: [{ vs: [disabled(m)], ...ACT.disabledLabel }] })
					.hex,
		);

	// ---------- reading back ----------
	const A = (m: ModeId, sub: string, idx: string) => NU.get("action", m, sub, idx);
	const states = (m: ModeId, sub: string, name: string) =>
		["", "-hover", "-press"].map((s) => A(m, sub, name + s));
	const prim = (m: ModeId) => states(m, "violet", "primary"),
		dest = (m: ModeId) => states(m, "red", "destructive"),
		sec = (m: ModeId) => states(m, "slate", "secondary");
	const ink = (m: ModeId, i: string) => NU.get("content", m, "slate", i);
	const surf = (m: ModeId) => NU.LEVELS.map((l) => NU.get("surface", m, "slate", l));
	const washes = (m: ModeId) =>
		surf(m).flatMap((g) => ["hover", "press"].map((w) => NU.get("state", m, "slate", w, g)));
	const textOn = (hx: Hex, grounds: Hex[], cr: number, lc: number) => {
		const c = min(grounds.map((g) => NU.cr(hx, g))),
			a = min(grounds.map((g) => NU.apca(hx, g)));
		return { ok: c >= cr && a >= lc, value: `${f2(c)}:1, Lc ${f0(a)}` };
	};
	const oneWay = (a: Hex[], dirSign: number) => {
		const d = a.slice(1).map((h, i) => (Lof(a[i]) - Lof(h)) * dirSign);
		return { ok: min(d) >= 0.02, d };
	};

	NU.domain({
		name: "action",
		file: "domains/action.js",
		job: "Where to act: primary on violet, secondary on slate, destructive on red, links, the focus ring and disabled. Brand keeps expression, status keeps meaning.",
		subspheres: [
			{
				sub: "violet",
				why: "act here, this is ours. One violet path for the primary fill, its edge, links and the focus ring, so everything you can act on reads as one intent",
			},
			{
				sub: "slate",
				why: "secondary and disabled buttons: the neutral, so the one violet button per view keeps the eye",
			},
			{
				sub: "red",
				why: 'harm. The sub-sphere status danger uses: "this will do harm" and "this went wrong" share one red, learned once',
			},
		],
		build: (m) => [
			{
				sub: "violet",
				name: "primary",
				kind: "scale",
				note: `white label ${ACT.fill.cr}:1 and Lc ${ACT.fill.lc} at rest; each state ${ACT.step} L darker; same in both modes`,
				items: [
					{
						idx: "primary",
						hex: fill("violet")[0],
						note: `rest; white ${f2(NU.cr(W, fill("violet")[0]))}:1, Lc ${f0(NU.apca(W, fill("violet")[0]))}`,
					},
					{ idx: "primary-hover", hex: fill("violet")[1], note: `hover; ${ACT.step} L darker` },
					{
						idx: "primary-press",
						hex: fill("violet")[2],
						note: `press; ${ACT.step} L darker again`,
					},
					{
						idx: "primary-ring",
						hex: ring(),
						note: `edge around the fill; ${ACT.ring}:1 against every primary state`,
					},
				],
			},
			{
				sub: "violet",
				name: "link",
				kind: "set",
				note: `text: ${ACT.link.body.cr}:1 and Lc ${ACT.link.body.lc} on canvas and base, ${ACT.link.any.cr}:1 and Lc ${ACT.link.any.lc} on every level and wash`,
				items: [
					{
						idx: "link",
						hex: link(m),
						note: "inline and standalone links; always underlined or otherwise marked",
					},
					{
						idx: "link-hover",
						hex: linkHover(m),
						note: `Lc ${ACT.linkHover.body.lc} on canvas and base, ${ACT.linkHover.any.cr}:1 on every level`,
					},
				],
			},
			{
				sub: "violet",
				name: "focus",
				kind: "set",
				note: `2px ring, 2px outside, the gap is the surface itself; ${ACT.focus.cr}:1 and Lc ${ACT.focus.lc} on every level and wash`,
				items: [
					{
						idx: "focus",
						hex: focus(m),
						note: "keyboard focus only; the same ring on every button, field and row",
					},
				],
			},
			{
				sub: "slate",
				name: "secondary",
				kind: "scale",
				note: `${ACT.secondary}:1 off every level; hover and press ${ACT.secStep} L further from the grounds; label primary ink`,
				items: ["", "-hover", "-press"].map((s, i) => ({
					idx: `secondary${s}`,
					hex: secondary(m)[i],
					note: ["rest", "hover", "press"][i],
				})),
			},
			{
				sub: "red",
				name: "destructive",
				kind: "scale",
				note: `white label ${ACT.fill.cr}:1 and Lc ${ACT.fill.lc} at rest; each state ${ACT.step} L darker; same in both modes`,
				items: ["", "-hover", "-press"].map((s, i) => ({
					idx: `destructive${s}`,
					hex: fill("red")[i],
					note: ["rest", "hover", "press"][i],
				})),
			},
			{
				sub: "slate",
				name: "disabled",
				kind: "set",
				note: `one look for every disabled button: fill ${ACT.disabled}:1 off every level, label ${ACT.disabledLabel.cr}:1 and Lc ${ACT.disabledLabel.lc} on it`,
				items: [
					{
						idx: "disabled",
						hex: disabled(m),
						note: "fill of a disabled primary, secondary or destructive button",
					},
					{
						idx: "disabled-label",
						hex: disabledLabel(m),
						note: "its label; disabled links and ghost buttons use content disabled",
					},
				],
			},
		],
		roles: [
			{ role: "bg-primary", ref: ["violet", "primary"], use: "the one primary button per view" },
			{
				role: "bg-primary-hover",
				ref: ["violet", "primary-hover"],
				use: "primary under the pointer",
			},
			{
				role: "border-primary",
				ref: ["violet", "primary-ring"],
				use: "1px edge inside a primary fill",
			},
			{
				role: "text-on-primary",
				ref: ["content", "slate", "on-solid"],
				use: "label and icon on primary and destructive fills",
			},
			{ role: "bg-secondary", ref: ["slate", "secondary"], use: "the default button" },
			{
				role: "text-on-secondary",
				ref: ["content", "slate", "primary"],
				use: "label on secondary and ghost buttons",
			},
			{ role: "bg-destructive", ref: ["red", "destructive"], use: "delete, discard, revoke" },
			{
				role: "bg-destructive-press",
				ref: ["red", "destructive-press"],
				use: "destructive pressed",
			},
			{
				role: "bg-ghost-hover",
				ref: ["state", "slate", "hover"],
				use: "ghost (quiet) button: transparent at rest, the state wash on hover",
			},
			{ role: "text-link", ref: ["violet", "link"], use: "links, underlined" },
			{ role: "text-link-hover", ref: ["violet", "link-hover"], use: "link under the pointer" },
			{ role: "ring-focus", ref: ["violet", "focus"], use: "keyboard focus on any control" },
			{ role: "bg-disabled", ref: ["slate", "disabled"], use: "any disabled button fill" },
			{
				role: "text-on-disabled",
				ref: ["slate", "disabled-label"],
				use: "label on a disabled button",
			},
		],
		rules: [
			{
				text: "white label at least 4.5:1 on primary and destructive, at rest, hover and press",
				why: "a button's label is its meaning",
				check: (m) => {
					const c = min([...prim(m), ...dest(m)].map((h) => NU.cr(W, h)));
					return { ok: c >= 4.5, value: `${f2(c)}:1 min` };
				},
			},
			{
				text: "white label at least Lc 75 (APCA target for text on a fill) on every primary and destructive state",
				why: "button labels are short and often small; the floor Lc 60 is not enough at 13px",
				check: (m) => {
					const c = min([...prim(m), ...dest(m)].map((h) => NU.apca(W, h)));
					return { ok: c >= 75, value: `Lc ${f0(c)} min` };
				},
			},
			{
				text: "primary ink at least 7:1 and Lc 75 on secondary, at rest, hover and press",
				why: "the most common button must read best",
				check: (m) => textOn(ink(m, "primary"), sec(m), 7, 75),
			},
			{
				text: "rest, hover and press move one way, each at least 0.02 L apart (primary, destructive darker; secondary away from the grounds)",
				why: "pressing must be felt, and never look like letting go",
				check: (m) => {
					const r = [oneWay(prim(m), 1), oneWay(dest(m), 1), oneWay(sec(m), -away(m))];
					return { ok: r.every((x) => x.ok), value: `min ΔL ${f3(min(r.flatMap((x) => x.d)))}` };
				},
			},
			{
				text: "primary and destructive at least ΔE 8 apart in every state pair",
				why: "a wrong guess here deletes things",
				check: (m) => {
					const d = min(prim(m).flatMap((p) => dest(m).map((q) => NU.dE(p, q))));
					return { ok: d >= 8, value: `ΔE ${f2(d)}` };
				},
			},
			{
				text: "primary and destructive at least ΔE 8 apart under deuteranopia and protanopia",
				why: "one in twelve men sees red and violet closer; the label says it too, but the color must not lie",
				check: (m) => {
					const r = (["deutan", "protan"] as const).map((k) =>
						min(prim(m).flatMap((p) => dest(m).map((q) => NU.dE(NU.sim(p, k), NU.sim(q, k))))),
					);
					return { ok: min(r) >= 8, value: `deutan ${f2(r[0])}, protan ${f2(r[1])}` };
				},
			},
			{
				text: "link at least 4.5:1 and Lc 75 on canvas and base, 4.5:1 and Lc 60 on every level and wash",
				why: "a link is text, often inside body text",
				check: (m) => {
					const a = textOn(A(m, "violet", "link"), body(m), 4.5, 75),
						b = textOn(A(m, "violet", "link"), [...surf(m), ...washes(m)], 4.5, 60);
					return { ok: a.ok && b.ok, value: `body ${a.value}; any ${b.value}` };
				},
			},
			{
				text: "link hover reads stronger than link on every level, and at least 7:1",
				why: "the pointer must get an answer, in the direction of more contrast",
				check: (m) => {
					const l = A(m, "violet", "link"),
						h = A(m, "violet", "link-hover"),
						ok = surf(m).every((g) => NU.apca(h, g) > NU.apca(l, g)),
						c = min(surf(m).map((g) => NU.cr(h, g)));
					return { ok: ok && c >= 7, value: `${f2(c)}:1 min, ΔE to link ${f2(NU.dE(l, h))}` };
				},
			},
			{
				text: "link at least ΔE 8 from primary ink, and also underlined or otherwise marked",
				why: "color is never the only signal, but it should still be a signal",
				check: (m) => {
					const d = NU.dE(A(m, "violet", "link"), ink(m, "primary"));
					return { ok: d >= 8, value: `ΔE ${f2(d)}; underline by component` };
				},
			},
			{
				text: "focus ring at least 3:1 and Lc 30 on every surface level and every hover and press wash (Lc 45 targeted)",
				why: "the ring is how keyboard users know where they are (WCAG 1.4.11, 2.4.13), in a hovered row too",
				check: (m) => textOn(A(m, "violet", "focus"), [...surf(m), ...washes(m)], 3, 30),
			},
			{
				text: "focus gap on a violet or red button: the gap is the surface, so the ring holds 3:1 against it on every level, and the gap stands at least ΔE 15 off every fill state",
				why: "ring, gap and fill must read as three bands, never as a fatter button",
				check: (m) => {
					const f = A(m, "violet", "focus"),
						c = min(surf(m).map((g) => NU.cr(f, g))),
						d = min(surf(m).flatMap((g) => [...prim(m), ...dest(m)].map((h) => NU.dE(g, h))));
					return { ok: c >= 3 && d >= 15, value: `ring ${f2(c)}:1, gap ΔE ${f2(d)}` };
				},
			},
			{
				text: "secondary stands at least ΔE 3 off every surface level",
				why: "a button you cannot find on a card or in a dialog is not a button",
				check: (m) => {
					const d = min(surf(m).map((g) => NU.dE(sec(m)[0], g)));
					return { ok: d >= 3, value: `min ΔE ${f2(d)}` };
				},
			},
			{
				text: "disabled label at least 3:1 and Lc 45 on the disabled fill",
				why: "exempt in WCAG, but a disabled button must still say what it is",
				check: (m) => textOn(A(m, "slate", "disabled-label"), [A(m, "slate", "disabled")], 3, 45),
			},
			{
				text: "disabled is quieter than every live button: its fill sits nearer every level than secondary, its label under the secondary label's contrast, its fill ΔE 15+ from primary and destructive",
				why: "disabled must never glow or look pressable; a faded violet still says act here",
				check: (m) => {
					const d = A(m, "slate", "disabled"),
						s = sec(m)[0],
						near = surf(m).every((g) => NU.dE(d, g) < NU.dE(s, g)),
						lab = NU.cr(A(m, "slate", "disabled-label"), d) < NU.cr(ink(m, "primary"), s),
						dc = min([...prim(m), ...dest(m)].map((h) => NU.dE(d, h)));
					return {
						ok: near && lab && dc >= 15,
						value: `nearer ${near ? "yes" : "no"}, ΔE to fills ${f2(dc)}, min ΔE to levels ${f2(min(surf(m).map((g) => NU.dE(d, g))))}`,
					};
				},
			},
			{
				text: "primary ring at least 1.2:1 against every primary state",
				why: "the edge keeps the fill crisp on any ground, at rest and pressed",
				check: (m) => {
					const c = min(prim(m).map((h) => NU.cr(A(m, "violet", "primary-ring"), h)));
					return { ok: c >= 1.2 - 0.005, value: `${f2(c)}:1 min` };
				},
			},
		],
		decisions: [
			`Primary and destructive fills are solved for the white label at the baseline's targets (${ACT.fill.cr}:1, Lc ${ACT.fill.lc}), not its floor; violet lands within ΔE 2 of the kit's afterglow, red a touch lighter than ember-solid.`,
			"Primary and destructive fills are the same in both modes: a solid button is the same object everywhere, and its white label fixes its lightness. In dark it still stands ΔE 35 off every level.",
			`Hover and press are one equal step of ${ACT.step} L darker in both modes, so the white label only gains (press reaches about 7:1).`,
			"The primary ring is a hairline edge one subtle-line ratio darker than the press state, never lighter: a light edge in dark would read as a focus ring at rest.",
			"Focus ring: 2px, drawn 2px outside with a transparent offset, so the gap is always the surface the control sits on. The ring is solved against every level and every wash at 3:1 and Lc 45, which makes the gap hold on any surface without a gap color of its own.",
			"Focus is lighter than the primary fill in both modes (light L 0.62, dark L 0.73); the white or dark gap between them keeps three bands.",
			"Links meet body text (Lc 75) on canvas and base where paragraphs sit, and the secondary text floor elsewhere. In dark that puts the link pale (L 0.86): APCA leaves violet little chroma that high, so the underline carries more of the signal.",
			"Link hover is one APCA notch (10) past the link rather than the step law's 12 (Lc 90): at 90 the light hover goes near black and the dark hover turns into body ink.",
			"Secondary is a slate fill 1.12:1 off every level, so it shows on canvas, cards and dialogs without a border; hover and press move away from the grounds like every slate state.",
			"Ghost (quiet) buttons add no primitives: transparent at rest, the state washes on hover and press, primary ink as label.",
			"Disabled: one slate look for every intent, a fill 1.05:1 off every level with its own label held at 3:1 and Lc 45. A faded primary was rejected: a pale violet still says act here, and a faded label on violet fails the label rule.",
			"Labels on fills are content's values (on-solid white, primary ink), referenced by role so a label has one address.",
		],
		proposals: [
			"Docs 06-action.md: replace the open items with these decisions (disabled as one slate look, transparent focus offset, link targets), and add the APCA, deuteranopia and protanopia rules.",
			"Docs 04-accessibility/02-focus.md: say the 2px offset is transparent, so the gap is the surface; the ring then needs 3:1 against every level and wash, nothing more.",
			"Theme: violet above L 0.85 has a ceiling under 0.06, so dark-mode link hover sits under ΔE 5 from body ink. A slower ceiling fall above the peak for violet (s 0.32 instead of 0.27) would keep dark links more violet.",
		],
	});
}
