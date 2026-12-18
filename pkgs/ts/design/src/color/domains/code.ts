// The code domain: syntax, diff, terminal. GitHub Primer's default light and default dark themes, placed on our grounds.
// Every value starts from a GitHub anchor (NU.REF.github). Three documented moves are the only edits:
//   lift: the least lightness move away from the code ground, at GitHub's own hue and chroma, until a rule holds
//   fit:  the nearest value inside the bound sub-sphere at the same lightness, used when it is within ΔE NEAR of the anchor
//   keep: the anchor stays exact when its nearest in-tube value is visibly different; a proposal names the theme change it needs
// Grays are GitHub's lightness on slate under the neutral law (the grounds' tint share), so code text matches the product's ink.
import type { ColorGroup, ColorItem, ModeId } from "../../types.ts";
import type { Hex } from "../engine.ts";
import * as NU from "../laws.ts";

// The experiment ran this body once as a script at load; buildColor() runs it once per build, after a reset.
export function load(): void {
	const GH = NU.REF.github,
		f0 = (x: number) => x.toFixed(0),
		f1 = (x: number) => x.toFixed(1),
		f2 = (x: number) => x.toFixed(2),
		f3 = (x: number) => x.toFixed(3);
	const dark = (m: ModeId) => NU.base(m) === "dark",
		gh = (m: ModeId) => GH[NU.base(m)];
	const L = (hx: Hex) => NU.lch(hx).L,
		min = (a: number[]) => Math.min(...a);

	// ---------- parameters ----------
	const NEAR = 8; // ΔE under which a nearest in-tube value counts as the GitHub color
	const TEXT = { cr: 4.5, lc: 60 }; // every syntax and ANSI color on the code ground
	const DIM = { cr: 4.5, lc: 45 }; // ANSI bright black in dark: the dim gray of autosuggestions and faint output
	const GAP = 5; // ANSI bright vs normal, ΔE: a bright that is not visibly apart is not a second color
	const SYN_GAP = 6; // syntax colors pairwise, and invalid vs keyword, ΔE (GitHub dark's closest pair is 6.3)
	const MARK = { cr: 4.5, lc: 60 }; // diff markers (+, -) on their own line wash
	const BODY = { cr: 7, lc: 75 }; // code text on every diff wash: it is the body being read
	// the code ground: light is white (GitHub's own), dark is the sunken level (nearest to GitHub's #0d1117 and the darkest level)
	const GROUND: Record<NU.Base, string> = { light: "overlay", dark: "sunken" };
	const ground = (m: ModeId) => NU.level(m, GROUND[NU.base(m)]);

	// ---------- the three moves ----------
	type Ok = (h: Hex) => boolean;
	type Alpha = readonly [Hex, number];
	type Placed = { hex: Hex; how: string; d: number };
	type Outside = {
		sub: string;
		idx: string;
		hex: Hex;
		L: number;
		C: number;
		off: number;
		d: number;
	};
	const passes = (hx: Hex, vs: Hex[], t: { cr: number; lc: number }) =>
		vs.every((v) => NU.cr(hx, v) >= t.cr && NU.apca(hx, v) >= t.lc);
	const atL = (hx: Hex, l: number) => {
		const c = NU.lch(hx);
		return NU.hex(l, Math.min(c.C, NU.maxC(l, c.h) * 0.97), c.h);
	};
	// lift: least move away from the ground (dark: lighter, light: darker) until ok holds; mk makes the value at a lightness
	const lift = (hx: Hex, m: ModeId, ok: Ok, mk = (l: number) => atL(hx, l)): Hex => {
		if (ok(hx)) return hx;
		const l0 = L(hx),
			d = dark(m) ? 1 : -1,
			far = d > 0 ? 0.995 - l0 : l0 - 0.06;
		if (!ok(mk(l0 + d * far))) return mk(l0 + d * far);
		let lo = 0,
			hi = far;
		for (let i = 0; i < 40; i++) {
			const x = (lo + hi) / 2;
			if (ok(mk(l0 + d * x))) hi = x;
			else lo = x;
		}
		return mk(l0 + d * hi);
	};
	// fit: the anchor if inside; else the nearest in-tube value at the same lightness if within NEAR; else the anchor, logged
	const OUT: Record<ModeId, Outside[]> = { "light-1": [], "dark-1": [] };
	const fit = (sub: string, hx: Hex, m: ModeId, idx: string): Placed => {
		if (NU.inTube(sub, hx).ok) return { hex: hx, how: "in", d: 0 };
		const c = NU.lch(hx),
			n0 = NU.at(sub, c.L, { C: c.C, dh: NU.angD(c.h, NU.spine(sub, c.L)) }),
			n = NU.fit(sub, n0, c.L),
			d = NU.dE(hx, n);
		if (d <= NEAR && NU.inTube(sub, n).ok) return { hex: n, how: "fit", d };
		OUT[m].push({ sub, idx, hex: hx, L: c.L, C: c.C, off: NU.angD(c.h, NU.spine(sub, c.L)), d });
		return { hex: hx, how: "keep", d };
	};
	// place: GitHub's value (fitted or kept) when it meets ok; otherwise it moves anyway, so it lifts inside the tube,
	// at GitHub's chroma and hue offset clamped to the sub-sphere
	const place = (sub: string, a: Hex, m: ModeId, ok: Ok, idx: string): Placed => {
		const OUT0 = OUT[m].length,
			// biome-ignore lint/suspicious/noFocusedTests: fit is this domain's anchor fit, not a focused test
			r = fit(sub, a, m, idx);
		if (ok(r.hex)) return r;
		OUT[m].length = OUT0;
		const c = NU.lch(a),
			mk = (l: number) =>
				NU.fit(sub, NU.at(sub, l, { C: c.C, dh: NU.angD(c.h, NU.spine(sub, l)) }), l);
		const h = lift(mk(c.L), m, ok, mk);
		return { hex: h, how: "lift", d: NU.dE(a, h) };
	};
	const how = (r: Placed) =>
		r.how === "in"
			? "GitHub exact, inside"
			: r.how === "fit"
				? `GitHub fitted into the tube, ΔE ${f2(r.d)}`
				: r.how === "keep"
					? `GitHub exact, ΔE ${f2(r.d)} to the tube, see proposals`
					: `moved ΔE ${f2(r.d)} from GitHub to meet its rule`;
	const gray = (hx: Hex, m: ModeId, ok: Ok) =>
		lift(NU.neutral(m, L(hx)), m, ok, (l: number) => NU.neutral(m, l));

	// ---------- the bindings ----------
	// syntax index -> [sub-sphere, GitHub key]
	const SYN: Record<string, [string, string]> = {
		keyword: ["red", "keyword"],
		string: ["azure", "string"],
		constant: ["azure", "constant"],
		function: ["violet", "entity"],
		variable: ["orange", "variable"],
		tag: ["green", "tag"],
		heading: ["cobalt", "heading"],
		list: ["goldenrod", "markupList"],
	};
	// ANSI color -> sub-sphere
	const ANSI: Record<string, string> = {
		red: "red",
		green: "green",
		yellow: "goldenrod",
		blue: "azure",
		magenta: "violet",
		cyan: "cyan",
	};
	const cap = (s: string) => s[0].toUpperCase() + s.slice(1);

	// ---------- build ----------
	const MEMO = new Map<ModeId, ColorGroup[]>();
	const build = (m: ModeId): ColorGroup[] => {
		if (MEMO.has(m)) return MEMO.get(m) as ColorGroup[];
		OUT[m] = [];
		const g = ground(m),
			R = gh(m),
			A = R.ansi,
			D = R.diff,
			out: Record<string, ColorItem> = {};
		const put = (sub: string, idx: string, hex: Hex, note: string) => {
			out[`${sub}|${idx}`] = { idx, hex, note };
			return hex;
		};
		const cn = (h: Hex) => `${f2(NU.cr(h, g))}:1, Lc ${f0(NU.apca(h, g))}`;

		// diff washes first: syntax must also read on the line washes
		const diff: Record<string, ColorItem> = {};
		for (const [side, sub, k] of [
			["added", "green", "add"],
			["removed", "red", "del"],
		])
			for (const [part, kk] of [
				["line", "Line"],
				["word", "Word"],
				["gutter", "Gutter"],
			]) {
				const v = D[k + kk],
					idx = `${side}-${part}`;
				if (Array.isArray(v)) {
					// biome-ignore lint/suspicious/noFocusedTests: fit is this domain's anchor fit, not a focused test
					const r = fit(sub, v[0], m, `${idx} base`);
					diff[idx] = {
						idx,
						alpha: [r.hex, v[1]],
						note: `GitHub ${v[0]} at ${v[1]} over the code ground; base: ${how(r)}`,
					};
				} else {
					// biome-ignore lint/suspicious/noFocusedTests: fit is this domain's anchor fit, not a focused test
					const r = fit(sub, v, m, idx);
					diff[idx] = { idx, hex: r.hex, note: `GitHub ${v}; ${how(r)}` };
				}
			}
		const solid = (it: ColorItem) =>
			it.hex ?? NU.blend(g, (it.alpha as Alpha)[0], (it.alpha as Alpha)[1]);
		const lines = [solid(diff["added-line"]), solid(diff["removed-line"])];
		// syntax: TEXT on the code ground and 4.5:1 on both line washes
		const okSyn = (h: Hex) => passes(h, [g], TEXT) && passes(h, lines, { cr: TEXT.cr, lc: 0 });
		const okText = (h: Hex) => passes(h, [g], TEXT);

		for (const [idx, [sub, key]] of Object.entries(SYN)) {
			const r = place(sub, R.syntax[key], m, okSyn, idx);
			put(sub, idx, r.hex, `GitHub ${key} ${R.syntax[key]}; ${how(r)}; ${cn(r.hex)}`);
		}
		// invalid: further from the ground than keyword by SYN_GAP, so an error never reads as a keyword
		{
			const kw = out["red|keyword"].hex as Hex,
				further = (h: Hex) => (dark(m) ? L(h) > L(kw) : L(h) < L(kw));
			const r = place(
				"red",
				R.syntax.invalid,
				m,
				(h) => okSyn(h) && further(h) && NU.dE(h, kw) >= SYN_GAP,
				"invalid",
			);
			put(
				"red",
				"invalid",
				r.hex,
				`GitHub ${R.syntax.invalid}; ${how(r)}; ${cn(r.hex)}, ΔE ${f1(NU.dE(r.hex, kw))} past keyword`,
			);
		}
		put("slate", "ground", g, `the ${GROUND[NU.base(m)]} level; GitHub's is ${R.canvas}`);
		for (const key of ["text", "comment"]) {
			const a = R.syntax[key],
				h = gray(
					a,
					m,
					key === "text" ? (x: Hex) => passes(x, [g, ...lines], BODY) && okSyn(x) : okSyn,
				);
			put("slate", key, h, `GitHub ${a} lightness on slate, ΔE ${f2(NU.dE(a, h))}; ${cn(h)}`);
		}

		// ANSI chromatic: normal and bright, bright lighter in both modes
		for (const [name, sub] of Object.entries(ANSI)) {
			let an = A[name],
				ab = A[`bright${cap(name)}`],
				sw = false;
			if (!dark(m) && L(ab) < L(an)) {
				[an, ab] = [ab, an];
				sw = true;
			} // light: GitHub's pair sorted by lightness (only red flips)
			let n: Placed, b: Placed;
			if (dark(m)) {
				n = place(sub, an, m, okText, `ansi-${name}`);
				b = place(
					sub,
					ab,
					m,
					(h) => okText(h) && L(h) > L(n.hex) && NU.dE(h, n.hex) >= GAP,
					`ansi-bright-${name}`,
				);
			} else {
				b = place(sub, ab, m, okText, `ansi-bright-${name}`);
				n = place(
					sub,
					an,
					m,
					(h) => okText(h) && L(h) < L(b.hex) && NU.dE(h, b.hex) >= GAP,
					`ansi-${name}`,
				);
			}
			put(
				sub,
				`ansi-${name}`,
				n.hex,
				`GitHub ${an}${sw ? " (GitHub bright red)" : ""}; ${how(n)}; ${cn(n.hex)}`,
			);
			put(
				sub,
				`ansi-bright-${name}`,
				b.hex,
				`GitHub ${ab}${sw ? " (GitHub normal red)" : ""}; ${how(b)}; ${cn(b.hex)}; ΔE ${f1(NU.dE(n.hex, b.hex))} from normal`,
			);
		}
		// ANSI grays on slate. Exempt by name: dark black and light bright white are the ground's own color
		const grays: Record<string, [Hex, Ok, string]> = dark(m)
			? {
					black: [A.black, () => true, "exempt, black is the ground color"],
					"bright-black": [A.brightBlack, (h) => passes(h, [g], DIM), "dim text, 4.5:1 and Lc 45"],
					white: [A.white, okText, "text floor"],
					"bright-white": [A.brightWhite, okText, "text floor"],
				}
			: {
					black: [A.black, okText, "text floor"],
					"bright-black": [A.brightBlack, okText, "text floor"],
					white: [A.white, okText, "text floor"],
					"bright-white": [A.brightWhite, () => true, "exempt, white is the ground color"],
				};
		for (const [k, [a, ok, why]] of Object.entries(grays)) {
			const h = gray(a, m, ok);
			put(
				"slate",
				`ansi-${k}`,
				h,
				`GitHub ${a} lightness on slate, ΔE ${f2(NU.dE(a, h))}; ${why}; ${cn(h)}`,
			);
		}

		// markers (+, -): light takes GitHub's markup inserted and deleted text (equal to tag and invalid), dark GitHub's bright green
		// and bright red; each must read on its own line wash
		for (const [side, sub, key, a] of [
			[
				"added",
				"green",
				dark(m) ? "ansi brightGreen" : "tag",
				dark(m) ? A.brightGreen : R.syntax.tag,
			],
			[
				"removed",
				"red",
				dark(m) ? "ansi brightRed" : "invalid",
				dark(m) ? A.brightRed : R.syntax.invalid,
			],
		]) {
			const w = solid(diff[`${side}-line`]),
				r = place(sub, a, m, (h) => passes(h, [w, g], MARK), `${side}-marker`);
			diff[`${side}-marker`] = {
				idx: `${side}-marker`,
				hex: r.hex,
				note: `GitHub ${key} ${a}; ${how(r)}; ${f2(NU.cr(r.hex, w))}:1, Lc ${f0(NU.apca(r.hex, w))} on its line wash`,
			};
		}

		const item = (sub: string, idx: string) => out[`${sub}|${idx}`];
		const groups: ColorGroup[] = [
			{
				sub: "slate",
				name: "ground and text",
				kind: "set" as const,
				note: `code ground is the ${GROUND[NU.base(m)]} level; grays are GitHub's lightness under the neutral law`,
				items: ["ground", "text", "comment"].map((i) => item("slate", i)),
			},
			{
				sub: "red",
				name: "syntax",
				kind: "set" as const,
				note: "keyword is red, as in GitHub; invalid sits further from the ground",
				items: ["keyword", "invalid"].map((i) => item("red", i)),
			},
			...Object.entries(SYN)
				.filter(([i]) => i !== "keyword")
				.map(([i, [sub, key]]) => ({
					sub,
					name: `syntax ${i}`,
					kind: "set" as const,
					note: `GitHub ${key}`,
					items: [item(sub, i)],
				})),
			{
				sub: "green",
				name: "diff added",
				kind: "set" as const,
				note: dark(m) ? "alpha washes over the code ground" : "solid washes",
				items: ["line", "word", "gutter", "marker"].map((p) => diff[`added-${p}`]),
			},
			{
				sub: "red",
				name: "diff removed",
				kind: "set" as const,
				note: dark(m) ? "alpha washes over the code ground" : "solid washes",
				items: ["line", "word", "gutter", "marker"].map((p) => diff[`removed-${p}`]),
			},
			...Object.entries(ANSI).map(([n, sub]) => ({
				sub,
				name: `ansi ${n}`,
				kind: "set" as const,
				note: "normal, bright",
				items: [item(sub, `ansi-${n}`), item(sub, `ansi-bright-${n}`)],
			})),
			{
				sub: "slate",
				name: "ansi grays",
				kind: "set" as const,
				note: "black, bright black, white, bright white",
				items: ["black", "bright-black", "white", "bright-white"].map((k) =>
					item("slate", `ansi-${k}`),
				),
			},
		];
		MEMO.set(m, groups);
		return groups;
	};

	// ---------- proposals from what had to stay outside ----------
	for (const x of NU.MODES) build(x.id);
	const proposals = (() => {
		const by: Record<string, (Outside & { m: ModeId })[]> = {};
		for (const x of NU.MODES)
			for (const o of OUT[x.id]) {
				by[o.sub] = by[o.sub] || [];
				by[o.sub].push({ ...o, m: x.id });
			}
		// every value this domain binds to a sub-sphere, both modes (alpha bases included), to size a width change honestly
		const all = (sub: string) =>
			NU.MODES.flatMap((x) =>
				build(x.id)
					.filter((g) => g.sub === sub)
					.flatMap((g) => g.items.map((it) => it.hex ?? (it.alpha as Alpha)[0])),
			);
		return Object.entries(by).map(([sub, os]) => {
			const σ = NU.Σ[sub],
				parts: string[] = [];
			const offs = all(sub).map((h) => {
					const c = NU.lch(h);
					return NU.angD(c.h, NU.spine(sub, c.L));
				}),
				lo = Math.min(...offs),
				hi = Math.max(...offs);
			if (os.some((o) => Math.abs(o.off) > σ.w + 0.3))
				parts.push(
					`hue: code's values span ${f1(lo)}° to +${f1(hi)}° around the spine; width ±${f1(Math.max(-lo, hi))} at h0 ${σ.h0} (now ±${f1(σ.w)}), or h0 ${f1(σ.h0 + (lo + hi) / 2)} with ±${f1(Math.max(σ.w, (hi - lo) / 2))}`,
				);
			const cn = os.filter((o) => o.C > NU.ceil(sub, o.L) + 0.003);
			if (cn.length) {
				// spread above the peak that lifts the ceiling over every kept value (cmax raised first where a value passes it)
				const cm = Math.max(σ.cmax as number, ...cn.map((o) => o.C + 0.006)),
					sAbove = Math.max(
						0.27,
						...cn
							.filter((o) => o.L > (σ.pk as number))
							.map((o) => (o.L - (σ.pk as number)) / Math.sqrt(Math.log(cm / (o.C - 0.003)))),
					);
				const below = cn
						.filter((o) => o.L <= (σ.pk as number))
						.map((o) => ((σ.pk as number) - o.L) / Math.sqrt(Math.log(cm / (o.C - 0.003)))),
					sBelow = below.length ? Math.max(0.33, ...below) : null;
				parts.push(
					`chroma: ${cn.map((o) => `${o.idx} C ${f3(o.C)} at L ${f3(o.L)} (ceiling ${f3(NU.ceil(sub, o.L))})`).join(", ")}; covered by ${[cm > (σ.cmax as number) ? `cmax ${f2(σ.cmax as number)} to ${f3(cm)}` : "", sAbove > 0.275 ? `spread above the peak 0.27 to ${f2(sAbove)}` : "", (sBelow as number) > 0.335 ? `spread below the peak 0.33 to ${f2(sBelow as number)}` : ""].filter(Boolean).join(" and ")}`,
				);
			}
			return `Theme, ${sub}: GitHub kept exact for ${os.map((o) => `${o.idx} ${o.hex} (${o.m}, nearest in-tube ΔE ${f2(o.d)})`).join(", ")}. ${parts.join(". ")}.`;
		});
	})();

	// ---------- rules ----------
	const gnd = (m: ModeId) => NU.get("code", m, "slate", "ground");
	const syn = (m: ModeId): [string, Hex][] => [
		...Object.entries(SYN).map(([i, [s]]): [string, Hex] => [i, NU.get("code", m, s, i)]),
		["invalid", NU.get("code", m, "red", "invalid")],
		["text", NU.get("code", m, "slate", "text")],
		["comment", NU.get("code", m, "slate", "comment")],
	];
	const ansiChrom = (m: ModeId) =>
		Object.entries(ANSI).flatMap(([n, s]): [string, Hex][] => [
			[`ansi-${n}`, NU.get("code", m, s, `ansi-${n}`)],
			[`ansi-bright-${n}`, NU.get("code", m, s, `ansi-bright-${n}`)],
		]);
	const worst = (named: [string, Hex][], g: Hex) => {
		let w: { k: string; c: number; a: number; s: number } | null = null;
		for (const [k, h] of named) {
			const c = NU.cr(h, g),
				a = NU.apca(h, g);
			if (!w || c / 4.5 + a / 60 < w.s) w = { k, c, a, s: c / 4.5 + a / 60 };
		}
		return w as { k: string; c: number; a: number; s: number };
	};
	const wash = (m: ModeId, side: string, part: string) =>
		NU.get("code", m, side === "added" ? "green" : "red", `${side}-${part}`, gnd(m));
	const allWash = (m: ModeId) =>
		["added", "removed"].flatMap((s) =>
			["line", "word", "gutter"].map((p): [string, Hex] => [`${s}-${p}`, wash(m, s, p)]),
		);

	NU.domain({
		name: "code",
		job: "Code on screen: syntax, diff, terminal. GitHub's default light and default dark themes on our code ground, moved only where a rule or a sub-sphere forces it.",
		subspheres: [
			{
				sub: "slate",
				why: "code ground (a surface level), text, comment and the four ANSI grays: GitHub's grays are blue-gray, slate at the grounds' tint is within ΔE 1.3 of them",
			},
			{ sub: "red", why: "keyword (GitHub's red keyword), invalid, diff removal, ANSI red" },
			{
				sub: "azure",
				why: "string, constant and ANSI blue: GitHub's blues; string and constant stay apart by lightness, as in GitHub",
			},
			{
				sub: "cobalt",
				why: "markdown heading: GitHub light's #0550ae sits inside cobalt, and the lifted dark heading stays a deeper blue than constant",
			},
			{
				sub: "violet",
				why: "function and ANSI magenta: GitHub's entity is violet in light (h 295) and lavender in dark (h 306); GitHub's magenta is the same violet",
			},
			{ sub: "orange", why: "variable: GitHub's brown-orange in light, orange in dark" },
			{ sub: "green", why: "tag and regexp, diff addition, ANSI green" },
			{
				sub: "goldenrod",
				why: "markdown list and ANSI yellow: GitHub's yellow is brown-gold (h 68 to 90), far from the yellow sub-sphere (h 96)",
			},
			{
				sub: "cyan",
				why: "ANSI cyan: GitHub's cyan is h 202 to 218 and fits cyan, kept apart from ANSI blue",
			},
		],
		build,
		roles: [
			{ role: "bg-code", ref: ["slate", "ground"], use: "code blocks, editor, terminal" },
			{ role: "syntax-text", ref: ["slate", "text"], use: "identifiers, punctuation, plain code" },
			{ role: "syntax-comment", ref: ["slate", "comment"], use: "comments, docstrings" },
			{ role: "syntax-keyword", ref: ["red", "keyword"], use: "keywords, storage, operators" },
			{ role: "syntax-string", ref: ["azure", "string"], use: "strings" },
			{
				role: "syntax-constant",
				ref: ["azure", "constant"],
				use: "numbers, constants, attributes, properties",
			},
			{
				role: "syntax-function",
				ref: ["violet", "function"],
				use: "functions, classes, types (GitHub entity)",
			},
			{ role: "syntax-variable", ref: ["orange", "variable"], use: "parameters, variables" },
			{ role: "syntax-tag", ref: ["green", "tag"], use: "HTML and JSX tags" },
			{
				role: "syntax-regexp",
				ref: ["green", "tag"],
				use: "regular expressions (GitHub reuses the tag green)",
			},
			{ role: "syntax-invalid", ref: ["red", "invalid"], use: "invalid and deprecated code" },
			{ role: "bg-diff-added-line", ref: ["green", "added-line"], use: "added line" },
			{
				role: "bg-diff-removed-word",
				ref: ["red", "removed-word"],
				use: "removed characters inside a line",
			},
			{ role: "text-diff-added-marker", ref: ["green", "added-marker"], use: "the + sign" },
			{ role: "ansi-red", ref: ["red", "ansi-red"], use: "terminal red" },
			{ role: "ansi-bright-red", ref: ["red", "ansi-bright-red"], use: "terminal bright red" },
		],
		rules: [
			{
				text: "every syntax color at least 4.5:1 and Lc 60 on the code ground",
				why: "code is text read for hours; the muted-text floor holds for the quietest color, the comment",
				check: (m) => {
					const w = worst(syn(m), gnd(m));
					return {
						ok: w.c >= 4.5 && w.a >= 60,
						value: `weakest ${w.k} ${f2(w.c)}:1, Lc ${f0(w.a)}`,
					};
				},
			},
			{
				text: "code text at least 7:1 and Lc 75 on the code ground",
				why: "plain code is body text",
				check: (m) => {
					const h = NU.get("code", m, "slate", "text");
					const c = NU.cr(h, gnd(m)),
						a = NU.apca(h, gnd(m));
					return { ok: c >= 7 && a >= 75, value: `${f2(c)}:1, Lc ${f0(a)}` };
				},
			},
			{
				text: `syntax colors pairwise at least ΔE ${SYN_GAP} apart`,
				why: "two token kinds that look the same carry no information",
				check: (m) => {
					const p = NU.minPair(syn(m).filter(([k]) => k !== "heading" && k !== "list"));
					return { ok: p.d >= SYN_GAP, value: `closest ${p.pair} ΔE ${f1(p.d)}` };
				},
			},
			{
				text: "invalid sits further from the ground than keyword",
				why: "both are red; the error must be the louder one",
				check: (m) => {
					const k = NU.get("code", m, "red", "keyword"),
						i = NU.get("code", m, "red", "invalid"),
						g = gnd(m),
						ok = NU.cr(i, g) > NU.cr(k, g);
					return { ok, value: `${f2(NU.cr(i, g))} vs ${f2(NU.cr(k, g))}:1` };
				},
			},
			{
				text: "every ANSI color at least 4.5:1 and Lc 60, except black in dark and bright white in light (exempt) and bright black in dark (4.5:1, Lc 45)",
				why: "terminal output is text; black and white are named for the ground, and bright black is the dim gray of faint output",
				check: (m) => {
					const g = gnd(m),
						gr = (k: string) => NU.get("code", m, "slate", `ansi-${k}`),
						named = [
							...ansiChrom(m),
							...(dark(m) ? ["white", "bright-white"] : ["black", "bright-black", "white"]).map(
								(k): [string, Hex] => [`ansi-${k}`, gr(k)],
							),
						],
						w = worst(named, g);
					const dim = dark(m) ? passes(gr("bright-black"), [g], DIM) : true;
					return {
						ok: w.c >= 4.5 && w.a >= 60 && dim,
						value: `weakest ${w.k} ${f2(w.c)}:1, Lc ${f0(w.a)}${dark(m) ? `; bright black ${f2(NU.cr(gr("bright-black"), g))}:1, Lc ${f0(NU.apca(gr("bright-black"), g))}` : ""}`,
					};
				},
			},
			{
				text: "exempt grays still show: at least 2:1 on the code ground",
				why: "a program that prints black or white text expects it to be there, faintly",
				check: (m) => {
					const k = dark(m) ? "black" : "bright-white",
						c = NU.cr(NU.get("code", m, "slate", `ansi-${k}`), gnd(m));
					return { ok: c >= 2, value: `${k} ${f2(c)}:1` };
				},
			},
			{
				text: `each ANSI bright is lighter than its normal and at least ΔE ${GAP} from it`,
				why: "programs pick bright expecting a second, lighter color; the grays keep the names literal",
				check: (m) => {
					const r = Object.entries(ANSI).map(([n, s]): [string, boolean, number] => {
						const a = NU.get("code", m, s, `ansi-${n}`),
							b = NU.get("code", m, s, `ansi-bright-${n}`);
						return [n, L(b) > L(a), NU.dE(a, b)];
					});
					const w = r.reduce((x, y) => (y[2] < x[2] ? y : x));
					return {
						ok: r.every((x) => x[1] && x[2] >= GAP),
						value: `closest ${w[0]} ΔE ${f1(w[2])}`,
					};
				},
			},
			{
				text: `ANSI blue and cyan at least ΔE ${SYN_GAP} apart, in both normal and bright`,
				why: "ANSI names are a contract: cyan must read cyan next to blue",
				check: (m) => {
					const d = ["ansi-", "ansi-bright-"].map((p) =>
						NU.dE(NU.get("code", m, "azure", `${p}blue`), NU.get("code", m, "cyan", `${p}cyan`)),
					);
					return { ok: min(d) >= SYN_GAP, value: d.map(f1).join(" / ") };
				},
			},
			{
				text: "code text at least 7:1 and Lc 75 on line washes, 4.5:1 and Lc 60 on word and gutter washes",
				why: "a changed line is body text; a word highlight is a short span and the gutter holds line numbers, and GitHub dark's 40% and 30% washes are kept",
				check: (m) => {
					const t = NU.get("code", m, "slate", "text");
					const r = allWash(m).map(
							([k, h]): [string, number, number, { cr: number; lc: number }] => {
								const tg = k.endsWith("line") ? BODY : TEXT;
								return [k, NU.cr(t, h), NU.apca(t, h), tg];
							},
						),
						x = r.reduce((a, b) =>
							b[1] / b[3].cr + b[2] / b[3].lc < a[1] / a[3].cr + a[2] / a[3].lc ? b : a,
						);
					return {
						ok: r.every((y) => y[1] >= y[3].cr && y[2] >= y[3].lc),
						value: `weakest on ${x[0]} ${f2(x[1])}:1, Lc ${f0(x[2])}`,
					};
				},
			},
			{
				text: "every syntax color at least 4.5:1 on the diff line washes",
				why: "syntax highlighting stays on inside a diff",
				check: (m) => {
					const ws = ["added", "removed"].map((s) => wash(m, s, "line"));
					let w = 99,
						k = "";
					for (const [n, h] of syn(m))
						for (const g of ws) {
							const c = NU.cr(h, g);
							if (c < w) {
								w = c;
								k = n;
							}
						}
					return { ok: w >= 4.5, value: `weakest ${k} ${f2(w)}:1` };
				},
			},
			{
				text: "markers (+, -) at least 4.5:1 and Lc 60 on their line wash",
				why: "the sign carries added vs removed for every reader, color blind included",
				check: (m) => {
					const r = ["added", "removed"].map((s) => {
						const h = NU.get("code", m, s === "added" ? "green" : "red", `${s}-marker`),
							w = wash(m, s, "line");
						return [NU.cr(h, w), NU.apca(h, w)];
					});
					return {
						ok: r.every(([c, a]) => c >= MARK.cr && a >= MARK.lc),
						value: r.map(([c, a]) => `${f2(c)}:1 Lc ${f0(a)}`).join(" / "),
					};
				},
			},
			{
				text: "word wash at least ΔE 3 from its line wash",
				why: "the changed characters must stand out of the changed line",
				check: (m) => {
					const d = ["added", "removed"].map((s) => NU.dE(wash(m, s, "word"), wash(m, s, "line")));
					return { ok: min(d) >= 3, value: d.map(f1).join(" / ") };
				},
			},
			{
				text: "added vs removed is carried by the +/- sign; under deuteranopia the markers stay at least ΔE 3 apart",
				why: "green and red are the classic deutan pair: GitHub's washes fall to ΔE 2 under it, so the sign and its color carry the difference",
				check: (m) => {
					const mk = (s: string) =>
							NU.sim(NU.get("code", m, s === "added" ? "green" : "red", `${s}-marker`), "deutan"),
						d = NU.dE(mk("added"), mk("removed"));
					const w = NU.dE(
							NU.sim(wash(m, "added", "word"), "deutan"),
							NU.sim(wash(m, "removed", "word"), "deutan"),
						),
						l = NU.dE(
							NU.sim(wash(m, "added", "line"), "deutan"),
							NU.sim(wash(m, "removed", "line"), "deutan"),
						);
					return { ok: d >= 3, value: `markers ΔE ${f1(d)}; washes word ${f1(w)}, line ${f1(l)}` };
				},
			},
		],
		decisions: [
			"GitHub's default light and default dark are the code colors (owner's decision). Every value starts from a GitHub hex; the only moves are lift (contrast), fit (into the tube, ΔE 2 or less) and keep (with a proposal).",
			"Code ground: white in light-1 (the overlay level, GitHub's own canvas); the sunken level in dark-1, the darkest ground and nearest to GitHub's #0d1117, so the APCA dark gate costs the least and inset code reads recessed. It is a primitive here because a role cannot point at two different levels per mode.",
			"Grays (text, comment, ANSI black and white) take GitHub's lightness on slate at the grounds' tint share; GitHub's grays sit 15° bluer than slate but within ΔE 1.3, and code ink then matches the product's ink.",
			"Dark syntax and ANSI lift to Lc 60: GitHub dark puts keyword and every ANSI normal at Lc 52, comment at Lc 43, heading at Lc 30. A value that must move anyway moves inside its sub-sphere, at GitHub's chroma and hue offset clamped to the tube, by the least lightness that passes.",
			"Light comment deepens ΔE 3.3 from GitHub's so it holds 4.5:1 on the diff line washes too (GitHub's sits at 4.2:1 there).",
			"Keyword stays red as in GitHub, so red is not reserved for errors in code. Invalid sits further from the ground than keyword: darker in light (GitHub's own), lighter and paler in dark, since at Lc 60 GitHub's #f85149 would land on the keyword value.",
			"Function binds violet in both modes; GitHub's dark entity is 6.7° off the violet spine and stays exact with a width proposal. String, constant and ANSI blue bind azure; GitHub light's constant #0550ae is 7° off azure and stays exact with a proposal. Heading binds cobalt, where GitHub light's #0550ae sits inside.",
			"ANSI magenta binds violet and ANSI yellow binds goldenrod, because GitHub's magenta is violet and its yellow is brown-gold; programs asking for them get what GitHub users see.",
			"ANSI bright is lighter than normal in both modes. In light the pair is GitHub's sorted by lightness, so red takes GitHub's #a40e26 as normal and #cf222e as bright; brights that fail 4.5:1 (blue, magenta, cyan) go to the 4.5:1 edge and their normals deepen until ΔE 5 apart.",
			"In dark, normals lift to Lc 60 and brights keep GitHub's value unless that sits closer than ΔE 5 to the lifted normal, then lift too.",
			"Exempt by name: dark black (the ground color) and light bright white (white on a white ground); both still hold 2:1. Dark bright black is the dim gray and holds 4.5:1 and Lc 45, since Lc 60 would merge it with white.",
			"Diff: light keeps GitHub's solid washes, dark keeps GitHub's alpha washes composited on the code ground. Markers (+, -) carry added vs removed under deuteranopia; the washes differ mostly by hue.",
			"Regexp reuses the tag green, as GitHub does: a role, not a primitive.",
			"Dark ANSI green normal lifts inside green and comes out paler than GitHub's bright green, which stays exact: the green ceiling above its peak is too low for GitHub's greens (see the green proposal).",
		],
		proposals: [
			...proposals,
			'Doc 10-code.md: replace the syntax table with these bindings (keyword red, string and constant azure, function violet, variable orange, tag green, heading cobalt, list goldenrod), ANSI yellow goldenrod, blue azure, magenta violet; drop "red only for invalid".',
			"Theme: code no longer picks sky, indigo, teal, yellow or magenta and now picks cobalt and goldenrod; the theme table's \"picked by\" column should follow (sky's stated reason, syntax functions, goes away).",
			"Editor: invalid code should also carry a squiggle or a red wash, as GitHub's invalid.illegal carries a background; in dark the color alone is a paler red than keyword.",
			"Editor search and selection highlights: take state's selection for the selected range and an amber wash for search matches, measured against syntax colors; not part of this domain yet.",
		],
	});
}
