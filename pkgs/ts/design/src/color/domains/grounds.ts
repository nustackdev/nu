// The five ground domains: surface, content, line, state, overlay. All slate, except state's selection on azure.
// Every value comes from the neutral law and the solver in laws.js; nothing here is a typed hex except pure white,
// which is the top of slate's gray core and the label of every solid.
import type { ModeId } from "../../types.ts";
import type { Hex } from "../engine.ts";
import * as NU from "../laws.ts";

// The experiment ran this body once as a script at load; buildColor() runs it once per build, after a reset.
export function load(): void {
	const L = (hx: Hex) => NU.lch(hx).L,
		f2 = (x: number) => x.toFixed(2),
		f3 = (x: number) => x.toFixed(3),
		f0 = (x: number) => x.toFixed(0);
	const dark = (m: ModeId) => NU.base(m) === "dark";
	const lv = (m: ModeId) => NU.LEVELS.map((l) => NU.get("surface", m, "slate", l));
	const ink = (m: ModeId, i: string) => NU.get("content", m, "slate", i);
	const min = (a: number[]) => Math.min(...a);
	// composite of a state wash over a ground
	const over = (m: ModeId, w: string, g: Hex) => NU.get("state", m, "slate", w, g);
	const washed = (m: ModeId) => lv(m).flatMap((g) => ["hover", "press"].map((w) => over(m, w, g)));
	const textOn = (hx: Hex, grounds: Hex[], cr: number, lc: number) => {
		const c = min(grounds.map((g) => NU.cr(hx, g))),
			a = min(grounds.map((g) => NU.apca(hx, g)));
		return { ok: c >= cr && a >= lc, value: `${f2(c)}:1, Lc ${f0(a)}` };
	};

	// ---------- surface ----------
	const LEVEL_JOB: Record<string, string> = {
		sunken: "wells, sidebars, status bars, inset code",
		canvas: "the page, the outermost paint",
		base: "the app main: the document beside a sidebar",
		raised: "cards, panels, inputs",
		overlay: "menus, popovers, dialogs, tooltips",
	};
	NU.domain({
		name: "surface",
		job: "What everything sits on, by level. Five slate levels, higher is lighter in both modes; in dark the levels carry elevation.",
		subspheres: [
			{
				sub: "slate",
				why: "the one neutral: a single tint on every ground, so no surface reads as dirt next to another",
			},
		],
		build: (m) => [
			{
				sub: "slate",
				name: "levels",
				kind: "scale",
				note: `neutral law: canvas L ${NU.NEUTRAL[NU.base(m)].canvas}, step ${NU.NEUTRAL[NU.base(m)].step}, growth ${NU.NEUTRAL[NU.base(m)].g}`,
				items: NU.LEVELS.map((l) => ({
					idx: l,
					hex: NU.level(m, l),
					note: `${LEVEL_JOB[l]}; L ${f3(NU.levelL(m, l))}`,
				})),
			},
		],
		roles: [
			{
				role: "bg-sunken",
				ref: ["slate", "sunken"],
				use: "sidebars, wells, disabled inputs, inset code",
			},
			{ role: "bg-canvas", ref: ["slate", "canvas"], use: "the page" },
			{ role: "bg-base", ref: ["slate", "base"], use: "the app main beside a sidebar" },
			{ role: "bg-surface-raised", ref: ["slate", "raised"], use: "cards, panels" },
			{ role: "bg-input", ref: ["slate", "raised"], use: "text fields, selects" },
			{ role: "bg-surface-overlay", ref: ["slate", "overlay"], use: "menus, popovers, dialogs" },
			{ role: "bg-tooltip", ref: ["slate", "overlay"], use: "tooltips (same level as menus)" },
		],
		rules: [
			{
				text: "each level at least 0.01 L above the one below",
				why: "levels read by lightness alone where shadows are faint",
				check: (m) => {
					const d = lv(m)
						.slice(1)
						.map((h, i) => L(h) - L(lv(m)[i]));
					return { ok: min(d) >= 0.01, value: `min ΔL ${f3(min(d))}` };
				},
			},
			{
				text: "each level at least ΔE 1.0 from its neighbour",
				why: "a level you cannot tell from the next is not a level",
				check: (m) => {
					const d = lv(m)
						.slice(1)
						.map((h, i) => NU.dE(h, lv(m)[i]));
					return { ok: min(d) >= 1, value: `min ΔE ${f2(min(d))}` };
				},
			},
			{
				text: "higher is lighter, in both modes",
				why: "light comes from above: what is closer to you catches more",
				check: (m) => {
					const ok = lv(m).every((h, i, a) => !i || L(h) > L(a[i - 1]));
					return { ok, value: ok ? "holds" : "breaks" };
				},
			},
			{
				text: "dark steps grow upward; light steps are equal",
				why: "in dark a menu must clear a card by more than a card clears the page; in light shadows do that job",
				check: (m) => {
					const a = lv(m),
						d = a.slice(2).map((h, i) => L(h) - L(a[i + 1]));
					const ok = dark(m)
						? d.every((x, i) => !i || x >= d[i - 1] - 0.002)
						: Math.max(...d) - min(d) <= 0.003;
					return { ok, value: d.map(f3).join(" ") };
				},
			},
			{
				text: "every level carries the slate tint (chroma at least 0.002 below the white top)",
				why: "an untinted gray beside a tinted one reads as dirt",
				check: (m) => {
					const a = lv(m).filter((h) => h !== "#ffffff"),
						c = min(a.map((h) => NU.lch(h).C));
					return { ok: c >= 0.002, value: `min C ${f3(c)}` };
				},
			},
		],
		decisions: [
			"Five levels by one law: canvas anchors, each level above adds a step, sunken sits one step below. Equal steps in light (0.0115 L), growing steps in dark (0.019 L, ×1.3 each), because dark levels replace shadows.",
			"Light overlay is pure white and raised is one step under it, so menus and cards are no longer the same white; the light stack spans 0.955 to 1.0 instead of the kit's three whites.",
			"Light canvas sits at L 0.966, a visible step under the document: a page reads as paper on a desk, and sunken sidebars read as recessed.",
			"Dark canvas at L 0.208 keeps the kit's depth; overlay at 0.284 clears raised by 0.032 L, the largest step, so menus stand off cards without a shadow.",
			"Inputs sit on raised in both modes: a field reads as a filled, slightly lifted object on canvas and base, and its control line does the rest.",
			"One tint share per mode (light 0.42, dark 0.62 of the slate ceiling): grounds near black carry more tint than near white, as the slate ceiling intends.",
		],
		proposals: [
			"Theme: bright sub-spheres (amber, goldenrod, yellow, lime) have ceilings near 0.014 below L 0.3, so their dark-mode steps 1 to 7 read brown-gray. A wider spread below the peak (s 0.45 instead of 0.33) for these four would let dark warning backgrounds carry visible tint.",
			"check.cjs: alpha items skip the tube check; checking the alpha base color too would catch an untinted scrim or wash.",
			"Docs: 04-grounds.md should take this domain's indices (line strong, content on-solid and on-bright) and its laws; 11-laws.md should replace the step table with NU.STEPS (targets, not lightnesses).",
		],
	});

	// ---------- content ----------
	NU.domain({
		name: "content",
		job: "Text and icons on surfaces. Four positions in equal APCA notches, held on every level and on hover and press washes.",
		subspheres: [
			{ sub: "slate", why: "ink of the same tint as the ground, so text never looks pasted on" },
		],
		build: (m) => [
			{
				sub: "slate",
				name: "ink",
				kind: "set",
				note: "placed by APCA and WCAG targets against the worst level, never by lightness",
				items: [
					...Object.keys(NU.INK).map((i) => {
						const t = NU.INK[i],
							lc = typeof t.lc === "object" ? t.lc[NU.base(m)] : t.lc;
						const ow = t.onWash && (t.onWash.light ? t.onWash[NU.base(m)] : t.onWash);
						return {
							idx: i,
							hex: NU.ink(m, i),
							note: `${t.job}; target Lc ${lc} and ${t.cr}:1 on every level${ow ? `, Lc ${ow.lc} and ${ow.cr}:1 on hover and press` : ""}`,
						};
					}),
					{
						idx: "on-solid",
						hex: NU.LABEL.solid,
						note: "label on chromatic solids (step 9, 10); the same in both modes",
					},
					{
						idx: "on-bright",
						hex: NU.LABEL.bright,
						note: "label on bright solids (amber, goldenrod, yellow, lime); the same in both modes",
					},
				],
			},
		],
		roles: [
			{ role: "text-primary", ref: ["slate", "primary"], use: "body, headings" },
			{ role: "text-secondary", ref: ["slate", "secondary"], use: "supporting text, metadata" },
			{
				role: "text-tertiary",
				ref: ["slate", "tertiary"],
				use: "labels, hints, timestamps, placeholders",
			},
			{ role: "text-disabled", ref: ["slate", "disabled"], use: "disabled controls" },
			{ role: "icon-default", ref: ["slate", "secondary"], use: "icons beside text" },
			{ role: "icon-muted", ref: ["slate", "tertiary"], use: "decorative and trailing icons" },
			{
				role: "text-on-solid",
				ref: ["slate", "on-solid"],
				use: "labels on violet, red, green, azure solids",
			},
			{
				role: "text-on-bright",
				ref: ["slate", "on-bright"],
				use: "labels on amber and yellow solids",
			},
		],
		rules: [
			{
				text: "primary at least 12:1 on canvas",
				why: "body text read for hours; margin above AAA",
				check: (m) => {
					const c = NU.cr(ink(m, "primary"), NU.get("surface", m, "slate", "canvas"));
					return { ok: c >= 12, value: `${f2(c)}:1` };
				},
			},
			{
				text: "primary at least 7:1 and Lc 90 on every level",
				why: "body text holds its APCA target wherever it sits, not only on the page",
				check: (m) => textOn(ink(m, "primary"), lv(m), 7, 90),
			},
			{
				text: "secondary at least 7:1 and Lc 75 on every level",
				why: "supporting text must still read as text",
				check: (m) => textOn(ink(m, "secondary"), lv(m), 7, 75),
			},
			{
				text: "tertiary at least 4.5:1 and Lc 60 on every level",
				why: "labels and hints, the AA floor and the APCA muted floor",
				check: (m) => textOn(ink(m, "tertiary"), lv(m), 4.5, 60),
			},
			{
				text: "disabled at least 3:1 and Lc 45 on every level",
				why: "exempt in WCAG, but a disabled control must still say what it is",
				check: (m) => textOn(ink(m, "disabled"), lv(m), 3, 45),
			},
			{
				text: "primary keeps 7:1 and Lc 75 on hover and press over every level",
				why: "a selected or hovered row is still being read",
				check: (m) => textOn(ink(m, "primary"), washed(m), 7, 75),
			},
			{
				text: "secondary and tertiary keep 4.5:1 and Lc 60 on hover and press over every level",
				why: "a selected row still shows its metadata",
				check: (m) => {
					const a = textOn(ink(m, "secondary"), washed(m), 4.5, 60),
						b = textOn(ink(m, "tertiary"), washed(m), 4.5, 60);
					return { ok: a.ok && b.ok, value: `sec ${a.value}; ter ${b.value}` };
				},
			},
			{
				text: "adjacent positions at least ΔE 5 apart",
				why: "each position must read one notch quieter, or it is not a position",
				check: (m) => {
					const a = Object.keys(NU.INK).map((i) => ink(m, i)),
						d = a.slice(1).map((h, i) => NU.dE(h, a[i]));
					return { ok: min(d) >= 5, value: `ΔE ${d.map(f2).join(" / ")}` };
				},
			},
			{
				text: "on-solid at least 4.5:1 and Lc 60 on azure, red, green, violet 9",
				why: "words on a fill; the step law places 9 for this label",
				check: (m) => {
					const a = ["azure", "red", "green", "violet"].map((s) => NU.scale(s, m)[8].hex);
					return textOn(ink(m, "on-solid"), a, 4.5, 60);
				},
			},
			{
				text: "on-bright at least 4.5:1 and Lc 60 on amber, yellow, goldenrod, lime 9 and 10",
				why: "bright solids carry the dark label; white on them fails",
				check: (m) => {
					const a = ["amber", "yellow", "goldenrod", "lime"].flatMap((s) =>
						NU.scale(s, m)
							.slice(8, 10)
							.map((x) => x.hex),
					);
					return textOn(ink(m, "on-bright"), a, 4.5, 60);
				},
			},
		],
		decisions: [
			"Ink is solved, not picked: each position is the lightest (light) or darkest (dark) slate that meets its targets on the worst level, sunken in light and overlay in dark.",
			"Dark notches are Lc 90 / 75 / 60 / 45. Light primary goes to Lc 95: dark ink on a light ground does not bloom, so body takes the crispest value; light text on dark halates, so dark primary stops at 90.",
			"Text also holds on hover and press over every level. Tertiary keeps Lc 60 there (light L 0.535 to 0.495, dark 0.782 to 0.807). Light secondary keeps its full Lc 75 there too, which spaces the four light positions evenly (ΔE 13.5 / 13.5 / 13.9).",
			"Dark positions are closer (ΔE 7.7 / 5.6 / 11.2): the APCA dark gate on the overlay level and its washes squeezes them, so dark secondary keeps only the Lc 60 floor on washes. Raising it would push it into primary.",
			"Tertiary meets Lc 60, not the Lc 75 the baseline asks for 11 and 12px labels: at 75 it would merge with secondary. Small labels use secondary.",
			"Disabled holds 3:1 and Lc 45 on every level: still legible, clearly quieter. In light it lands on the control line value by the same 3:1 target; they stay separate indices because their laws differ.",
			"Labels on solids are part of content: on-solid is pure white, on-bright is a deep slate (L 0.2), both fixed across modes because a solid is the same object in both.",
		],
		proposals: [],
	});

	// ---------- line ----------
	NU.domain({
		name: "line",
		job: "Borders and dividers. Three grouping lines by ratio on raised, one control line that holds 3:1 everywhere.",
		subspheres: [
			{
				sub: "slate",
				why: "lines of the ground's own tint; a gray line on a tinted ground reads as a crease",
			},
		],
		build: (m) => [
			{
				sub: "slate",
				name: "lines",
				kind: "scale",
				note: "solid, never alpha: a solid line keeps one value on every level",
				items: Object.keys(NU.LINE).map((i) => {
					const t = NU.LINE[i];
					return {
						idx: i,
						hex: NU.line(m, i),
						note: `${t.job}; ${t.cr}:1${t.lc ? ` and Lc ${t.lc}` : ""} vs ${t.vs === "levels" ? "every level" : t.vs}`,
					};
				}),
			},
		],
		roles: [
			{
				role: "border-subtle",
				ref: ["slate", "subtle"],
				use: "hairlines inside a surface, table rows",
			},
			{
				role: "border-default",
				ref: ["slate", "default"],
				use: "cards, panels, dividers between regions",
			},
			{ role: "border-strong", ref: ["slate", "strong"], use: "emphasis dividers, table headers" },
			{
				role: "border-control",
				ref: ["slate", "control"],
				use: "inputs, checkboxes, radios, outline buttons",
			},
			{ role: "divider", ref: ["slate", "subtle"], use: "menu separators, list dividers" },
			{ role: "scrollbar-thumb", ref: ["slate", "strong"], use: "thin scrollbars at rest" },
			{
				role: "scrollbar-thumb-hover",
				ref: ["slate", "control"],
				use: "thin scrollbars under the pointer",
			},
		],
		rules: [
			{
				text: "control at least 3:1 on raised",
				why: "a control's edge is how you find it (WCAG 1.4.11)",
				check: (m) => {
					const c = NU.cr(
						NU.get("line", m, "slate", "control"),
						NU.get("surface", m, "slate", "raised"),
					);
					return { ok: c >= 3, value: `${f2(c)}:1` };
				},
			},
			{
				text: "control at least 3:1 and Lc 30 on every level",
				why: "inputs sit in sidebars, on cards and in dialogs",
				check: (m) => textOn(NU.get("line", m, "slate", "control"), lv(m), 3, 30),
			},
			{
				text: "subtle, default, strong, control rise in contrast on every level",
				why: "a stronger line must never read weaker on some surface",
				check: (m) => {
					const ls = Object.keys(NU.LINE).map((i) => NU.get("line", m, "slate", i));
					const ok = lv(m).every((g) =>
						ls.every((h, i) => !i || NU.cr(h, g) > NU.cr(ls[i - 1], g)),
					);
					return { ok, value: ok ? "holds" : "breaks" };
				},
			},
			{
				text: "subtle at least ΔE 3 from every level",
				why: "a hairline must show on every surface it crosses, menus included",
				check: (m) => {
					const d = min(lv(m).map((g) => NU.dE(NU.get("line", m, "slate", "subtle"), g)));
					return { ok: d >= 3, value: `min ΔE ${f2(d)}` };
				},
			},
			{
				text: "subtle, default and strong carry no contrast minimum",
				why: "they group, they do not identify",
				check: (m) => ({
					ok: true,
					value: `${Object.keys(NU.LINE)
						.slice(0, 3)
						.map((i) =>
							f2(NU.cr(NU.get("line", m, "slate", i), NU.get("surface", m, "slate", "raised"))),
						)
						.join(" / ")} on raised`,
				}),
			},
		],
		decisions: [
			"Grouping lines are ratios against raised (1.25, 1.5, 2.1), where most bordered things live; on other levels they move a little and keep their order.",
			"Control is solved against every level at 3:1 and Lc 30. In dark the APCA gate is stricter and puts it at L 0.595; in light WCAG decides at L 0.634. Both are firmer than the kit's line-strong, which failed 3:1.",
			"Strong sits between default and control for emphasis and scrollbar thumbs, so the control line is not overloaded with jobs that do not need 3:1.",
			"Lines stay solid, not alpha: a solid value keeps the measured ratio on every level instead of shifting with the ground under it.",
		],
		proposals: [],
	});

	// ---------- state ----------
	// selection: the most visible azure (lowest L in light, highest in dark) where tertiary ink still reads 4.5:1 and Lc 60,
	// so every text position keeps reading on a selected row or selected text
	const SEL = { k: 1 };
	const selection = (m: ModeId) =>
		NU.solve("azure", m, {
			dir: dark(m) ? -1 : 1,
			k: SEL.k,
			cons: [{ vs: [NU.ink(m, "tertiary")], cr: 4.55, lc: 60.5 }],
		}).hex; // a hair over the floor so 8-bit rounding never lands under it
	NU.domain({
		name: "state",
		job: "Interaction washes (hover, press, press-strong) made of primary ink at alpha, and selection on azure.",
		subspheres: [
			{ sub: "slate", why: "washes of the ink keep the ground's tint and stack on any level" },
			{
				sub: "azure",
				why: "selecting is information, not an intent; violet stays for action. Azure here runs its own short path, the brand and status scales are built later",
			},
		],
		build: (m) => [
			{
				sub: "slate",
				name: "washes",
				kind: "set",
				note: `primary ink at alpha; ΔL over base ${["hover", "press", "press-strong"].map((w) => f3(NU.washDL(m, w))).join(" / ")}`,
				items: ["hover", "press", "press-strong"].map((w) => ({
					idx: w,
					alpha: NU.wash(m, w),
					note: `moves base by ${f3(NU.washDL(m, w))} L`,
				})),
			},
			{
				sub: "azure",
				name: "selection",
				kind: "set",
				note: "opaque; the most visible azure that keeps tertiary ink at 4.5:1 and Lc 60",
				items: [{ idx: "selection", hex: selection(m), note: "selected text, cells, rows" }],
			},
		],
		roles: [
			{
				role: "bg-hover",
				ref: ["slate", "hover"],
				use: "every hover; a row holding keyboard focus",
			},
			{
				role: "bg-press",
				ref: ["slate", "press"],
				use: "pressed, active tab, current nav, toggles on, selected rows in lists",
			},
			{
				role: "bg-press-strong",
				ref: ["slate", "press-strong"],
				use: "press on something already washed at rest",
			},
			{
				role: "bg-soft-hover",
				ref: ["slate", "press"],
				use: "soft controls: rest on hover, hover on press",
			},
			{ role: "bg-soft-press", ref: ["slate", "press-strong"], use: "soft controls pressed" },
			{
				role: "bg-selection",
				ref: ["azure", "selection"],
				use: "selected text, selected table cells",
			},
			{
				role: "bg-selection-row",
				ref: ["azure", "selection"],
				use: "multi-select rows in tables and trees",
			},
		],
		rules: [
			{
				text: "washes step evenly: press and press-strong each one equal step past hover",
				why: "rest, hover, press always move the same way by the same amount",
				check: (m) => {
					const b = NU.get("surface", m, "slate", "base"),
						d = ["hover", "press", "press-strong"].map((w) => Math.abs(L(b) - L(over(m, w, b)))),
						s1 = d[1] - d[0],
						s2 = d[2] - d[1];
					return { ok: Math.abs(s1 - s2) <= 0.005, value: `ΔL ${d.map(f3).join(" / ")}` };
				},
			},
			{
				text: "hover moves every level by at least 0.025 L",
				why: "a hover you cannot see on a menu or a sidebar is no hover",
				check: (m) => {
					const d = min(lv(m).map((g) => Math.abs(L(g) - L(over(m, "hover", g)))));
					return { ok: d >= 0.025, value: `min ΔL ${f3(d)}` };
				},
			},
			{
				text: "press reads apart from hover on every level (ΔE at least 2.5)",
				why: "pressing must visibly answer, not just hold the hover",
				check: (m) => {
					const d = min(lv(m).map((g) => NU.dE(over(m, "hover", g), over(m, "press", g))));
					return { ok: d >= 2.5, value: `min ΔE ${f2(d)}` };
				},
			},
			{
				text: "primary text at least 7:1 and Lc 75 on selection",
				why: "selected text is still being read",
				check: (m) => textOn(ink(m, "primary"), [NU.get("state", m, "azure", "selection")], 7, 75),
			},
			{
				text: "secondary and tertiary at least 4.5:1 and Lc 60 on selection",
				why: "a selected row keeps its metadata",
				check: (m) => {
					const s = [NU.get("state", m, "azure", "selection")],
						a = textOn(ink(m, "secondary"), s, 4.5, 60),
						b = textOn(ink(m, "tertiary"), s, 4.5, 60);
					return { ok: a.ok && b.ok, value: `sec ${a.value}; ter ${b.value}` };
				},
			},
			{
				text: "selection at least ΔE 5 from canvas and from every level",
				why: "a selection you cannot see is no selection",
				check: (m) => {
					const s = NU.get("state", m, "azure", "selection"),
						d = min(lv(m).map((g) => NU.dE(s, g)));
					return {
						ok: d >= 5,
						value: `canvas ${f2(NU.dE(s, NU.get("surface", m, "slate", "canvas")))}, min ${f2(d)}`,
					};
				},
			},
			{
				text: "selection at least ΔE 5 from press over base",
				why: "selected and pressed are different states and must not be confused",
				check: (m) => {
					const b = NU.get("surface", m, "slate", "base"),
						d = NU.dE(NU.get("state", m, "azure", "selection"), over(m, "press", b));
					return { ok: d >= 5, value: `ΔE ${f2(d)}` };
				},
			},
		],
		decisions: [
			"Washes are primary ink at alpha with alphas solved for a lightness move over base: light 0.030 then +0.028 per step, dark 0.046 then +0.030. Equal steps keep rest, hover, press, press-strong evenly spaced.",
			"Dark hover starts larger because dark levels sit up to 0.032 L apart; a hover smaller than a level step would read as a surface, not a state.",
			"Washes are composited the way the browser does it (encoded sRGB), so the measured ΔL is what the screen shows.",
			"Selection is not a fixed step of an azure scale: step 4 in light sat ΔE 2.5 from press, step 5 dropped tertiary to 4.3:1. It is solved as the strongest azure where tertiary still reads, which every text position then clears.",
			"Selection is opaque so text on it is measured exactly; selected text keeps its own ink.",
		],
		proposals: [],
	});

	// ---------- overlay ----------
	// the deepest slate, at full tint share: scrims and shadows keep the ground's temperature
	const DEEP = NU.neutral("dark-1", 0.12, { k: 1 });
	const solveA = (pass: (a: number) => boolean, lo = 0, hi = 0.95) => {
		for (let i = 0; i < 30; i++) {
			const a = (lo + hi) / 2;
			if (pass(a)) hi = a;
			else lo = a;
		}
		return Math.ceil(hi * 100) / 100;
	};
	// scrim: the least alpha at which primary text behind it drops to Lc 45, the large-text floor: still there, no longer competing
	const scrimA = (m: ModeId) =>
		solveA(
			(a) =>
				NU.apca(
					NU.blend(NU.ink(m, "primary"), DEEP, a),
					NU.blend(NU.level(m, "canvas"), DEEP, a),
				) <= 45,
		);
	// shadow: the alpha that darkens canvas by a fixed lightness at full strength (light 0.10, dark 0.05; dark has little room below)
	const SHADOW = { light: 0.1, dark: 0.05 };
	const shadowA = (m: ModeId) => {
		const c = NU.level(m, "canvas");
		return solveA((a) => L(c) - L(NU.blend(c, DEEP, a)) >= SHADOW[NU.base(m)]);
	};
	// media: what sits on a picture is the same in both modes. Media scrim: least alpha at which white reads 4.5:1 and Lc 60 over a white picture
	const MEDIA_A = solveA((a) => {
		const g = NU.blend("#ffffff", DEEP, a);
		return NU.cr("#ffffff", g) >= 4.5 && NU.apca("#ffffff", g) >= 60;
	});
	NU.domain({
		name: "overlay",
		job: "What covers the product: the scrim behind a modal, the shadow color, and what sits on pictures and video.",
		subspheres: [
			{
				sub: "slate",
				why: "a tinted scrim and shadow keep the ground's temperature; a black one looks pasted on",
			},
		],
		build: (m) => [
			{
				sub: "slate",
				name: "cover",
				kind: "set",
				note: `deep slate ${DEEP} at alpha, solved per mode`,
				items: [
					{
						idx: "scrim",
						alpha: [DEEP, scrimA(m)],
						note: "behind a modal; primary text behind it drops to Lc 45",
					},
					{
						idx: "shadow",
						alpha: [DEEP, shadowA(m)],
						note: `shadow color at full strength; darkens canvas by ${SHADOW[NU.base(m)]} L`,
					},
				],
			},
			{
				sub: "slate",
				name: "media",
				kind: "set",
				note: "the picture is the same in both modes, so these values are too",
				items: [
					{
						idx: "media-scrim",
						alpha: [DEEP, MEDIA_A],
						note: "under controls on a picture; white holds 4.5:1 even over white",
					},
					{
						idx: "media-chip",
						hex: NU.level("dark-1", "overlay"),
						note: "chips and menus on a picture: the dark overlay level",
					},
					{ idx: "media-fg", hex: "#ffffff", note: "text and glyphs on a picture" },
				],
			},
		],
		roles: [
			{ role: "scrim", ref: ["slate", "scrim"], use: "behind modals and drawers" },
			{ role: "shadow-color", ref: ["slate", "shadow"], use: "base color for elevation shadows" },
			{
				role: "media-scrim",
				ref: ["slate", "media-scrim"],
				use: "legibility layer under video controls and captions",
			},
			{ role: "media-chip", ref: ["slate", "media-chip"], use: "chips and menus on a picture" },
			{ role: "media-fg", ref: ["slate", "media-fg"], use: "text and icons on a picture" },
			{
				role: "bg-modal-backdrop",
				ref: ["slate", "scrim"],
				use: "command palette and dialog backdrop",
			},
		],
		rules: [
			{
				text: "primary text behind the scrim drops to Lc 45 or less",
				why: "what is behind a modal stays visible but stops competing for the eye",
				check: (m) => {
					const [x, a] = NU.item("overlay", m, "slate", "scrim").alpha as readonly [Hex, number],
						v = NU.apca(
							NU.blend(ink(m, "primary"), x, a),
							NU.blend(NU.get("surface", m, "slate", "canvas"), x, a),
						);
					return { ok: v <= 45.5, value: `Lc ${f0(v)} at ${a}` };
				},
			},
			{
				text: "a dialog on the overlay level sits at least 0.05 L above the scrimmed canvas",
				why: "the modal must lift off what it covers, in dark too where shadows barely show",
				check: (m) => {
					const d =
						L(NU.get("surface", m, "slate", "overlay")) - L(NU.get("overlay", m, "slate", "scrim"));
					return { ok: d >= 0.05, value: `ΔL ${f3(d)}` };
				},
			},
			{
				text: "media-fg at least 4.5:1 and Lc 60 on media-scrim over a white picture",
				why: "controls on video must read over the brightest frame",
				check: (m) =>
					textOn(
						NU.get("overlay", m, "slate", "media-fg"),
						[NU.get("overlay", m, "slate", "media-scrim", "#ffffff")],
						4.5,
						60,
					),
			},
			{
				text: "media-fg at least 7:1 and Lc 75 on media-chip",
				why: "chip labels on a picture are body-size text",
				check: (m) =>
					textOn(
						NU.get("overlay", m, "slate", "media-fg"),
						[NU.get("overlay", m, "slate", "media-chip")],
						7,
						75,
					),
			},
			{
				text: "media values identical in both modes",
				why: "the picture does not change with the mode",
				check: (m) => {
					const o = m === "light-1" ? "dark-1" : "light-1",
						ks = ["media-scrim", "media-chip", "media-fg"];
					const ok = ks.every(
						(k) =>
							JSON.stringify(NU.item("overlay", m, "slate", k)) ===
							JSON.stringify(NU.item("overlay", o, "slate", k)),
					);
					return { ok, value: ok ? "holds" : "differs" };
				},
			},
			{
				text: "scrim and shadow color is tinted slate (inside the tube, chroma at least 0.02)",
				why: "a tinted shadow keeps the ground's temperature",
				check: () => {
					const c = NU.lch(DEEP).C,
						t = NU.inTube("slate", DEEP).ok;
					return { ok: t && c >= 0.02, value: `${DEEP} C ${f3(c)}` };
				},
			},
		],
		decisions: [
			`One deep slate (${DEEP}, L 0.12, full tint) under every scrim and shadow in both modes; the alphas carry the mode.`,
			"Scrim alpha is solved, not picked: the least alpha at which body text behind it falls to Lc 45. Light needs more alpha than the kit's 24% ink because the kit's scrim left body text at Lc 70.",
			"Shadow alpha darkens canvas by 0.10 L in light and 0.05 L in dark; dark has little room below its canvas, which is why dark elevation lives in the surface levels.",
			"Media scrim is the least alpha at which white text holds 4.5:1 and Lc 60 over a pure white frame, the worst picture there is.",
			"Media chip is the dark overlay level in both modes, so a chip on a video looks the same as a dark menu.",
		],
		proposals: [
			"The elevation foundation should read shadow-color plus its own blur and offset per level; this domain owns only the color and its strongest alpha.",
		],
	});
}
