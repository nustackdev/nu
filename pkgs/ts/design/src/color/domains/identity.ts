// The identity domain: colors that tell tags, labels, avatars, people and projects apart without meaning anything.
// Picked on the identity specimen (color 14): Atlassian's accent progression, fitted into our sub-spheres.
//   Six Atlassian hues land within 5° of a sub-sphere and keep Atlassian's own lightness and chroma per step, hue held inside
//   the sub-sphere: red, lime, green (our emerald), teal (our sky), blue (our cobalt), purple. Orange, yellow and magenta fell out.
//   Three of ours join on Atlassian's median steps, the best-separated additions: goldenrod, iris, pink.
//   Slate is the neutral on Atlassian's gray steps, at our slate hue.
// Six steps per hue and mode, named after Atlassian's: subtlest, subtler, subtle, bold, text, text-bold; plus the label on bold.
import type { ModeId } from "../../types.ts";
import type { Hex } from "../engine.ts";
import * as NU from "../laws.ts";

// The experiment ran this body once as a script at load; buildColor() runs it once per build, after a reset.
export function load(): void {
	const f0 = (x: number) => x.toFixed(0),
		f1 = (x: number) => x.toFixed(1),
		f2 = (x: number) => x.toFixed(2),
		min = (a: number[]) => Math.min(...a);
	const AT = NU.REF.atlassian;

	// ---------- parameters ----------
	const HUES = ["red", "goldenrod", "lime", "emerald", "sky", "cobalt", "iris", "purple", "pink"];
	const NEUTRAL = "slate",
		ALL = [...HUES, NEUTRAL];
	// which Atlassian accent each fitted hue takes its steps from; the rest take the median of Atlassian's chromatic hues
	const SRC: Record<string, string> = {
		red: "red",
		lime: "lime",
		emerald: "green",
		sky: "teal",
		cobalt: "blue",
		purple: "purple",
		slate: "gray",
	};
	const MEDIAN_OF = [
		"red",
		"orange",
		"yellow",
		"lime",
		"green",
		"teal",
		"blue",
		"purple",
		"magenta",
	];
	const STEPS: Record<string, string> = {
		subtlest: "subtlest",
		subtler: "subtler",
		subtle: "subtle",
		bold: "bolder",
		text: "text",
		"text-bold": "text-bolder",
	};
	const JOB: Record<string, string> = {
		subtlest: "calendar events, large quiet areas",
		subtler: "tag and chip fill",
		subtle: "tag hover, tag edge, emphasized chip",
		bold: "avatar, project dot, bold tag; carries its label",
		text: "tag text on subtlest and subtler, also text on any ground",
		"text-bold": "text on subtle",
		"on-bold": "the label on bold: white, or dark where bold is light (dark mode)",
	};
	const B = (m: ModeId) => NU.base(m);

	// ---------- builders ----------
	const memo = new Map<string, unknown>(),
		once = <T>(k: string, f: () => T): T => {
			if (!memo.has(k)) memo.set(k, f());
			return memo.get(k) as T;
		};
	const median = (a: number[]) => {
		const b = [...a].sort((x, y) => x - y);
		return b[Math.floor(b.length / 2)];
	};
	// a value inside sub-sphere `sub`: lightness L, hue held within the sub-sphere's width, chroma clamped into its band
	// cobalt and iris converge in dark mode once bold lifts for its dark label: each leans to the far edge of its width, away from the other
	const LEAN: Record<string, number> = { cobalt: -1, iris: 1 };
	const inSub = (sub: string, L: number, C: number, h: number): Hex => {
		const σ = NU.Σ[sub],
			sp = NU.spine(sub, L),
			hh = LEAN[sub]
				? sp + LEAN[sub] * (σ.w - 0.2)
				: sp + Math.max(-σ.w, Math.min(σ.w, NU.angD(h, sp)));
		const c = Math.max(
			NU.floor(sub, L, hh) + 0.0015,
			Math.min(C, NU.cap(sub, L, hh) - 0.0015, NU.maxC(L, hh) * 0.98),
		);
		return NU.hex(L, c, hh);
	};
	// the source value for a step: Atlassian's lightness and chroma, placed in our sub-sphere
	const source = (sub: string, m: ModeId, i: string): Hex =>
		once(`src${sub}${m}${i}`, () => {
			const key = STEPS[i];
			if (sub === NEUTRAL) {
				const x = NU.lch(AT[B(m)].gray[key]);
				return NU.neutral(m, x.L, { band: "l" });
			}
			if (SRC[sub]) {
				const x = NU.lch(AT[B(m)][SRC[sub]][key]);
				return inSub(sub, x.L, x.C, x.h);
			}
			const hs = MEDIAN_OF.map((a) => NU.lch(AT[B(m)][a][key])),
				L = median(hs.map((x) => x.L)),
				k = median(hs.map((x) => x.C / Math.max(NU.maxC(x.L, x.h), 1e-4)));
			const h = NU.spine(sub, L);
			return inSub(sub, L, k * NU.maxC(L, h), h);
		});
	// the same chroma share and hue at another lightness
	const at = (sub: string, m: ModeId, hx: Hex, L: number): Hex => {
		const c = NU.lch(hx);
		return sub === NEUTRAL
			? NU.neutral(m, L, { band: "l" })
			: inSub(sub, L, c.C * Math.min(1, NU.maxC(L, c.h) / Math.max(NU.maxC(c.L, c.h), 1e-4)), c.h);
	};
	// move a value along lightness (dir +1 lighter, -1 darker) until test holds; Atlassian's value when it already does
	const lift = (sub: string, m: ModeId, hx: Hex, dir: number, test: (v: Hex) => boolean): Hex => {
		let L = NU.lch(hx).L,
			v = hx;
		for (let n = 0; n < 120 && !test(v); n++) {
			L = Math.max(0.05, Math.min(0.99, L + dir * 0.004));
			v = at(sub, m, hx, L);
		}
		return v;
	};
	const reads = (t: Hex, gs: Hex[]) => gs.every((g) => NU.cr(t, g) >= 4.5 && NU.apca(t, g) >= 60.5);
	const away = (m: ModeId) => (NU.base(m) === "dark" ? 1 : -1);
	// Atlassian's steps, then the rules: text is solved to read on subtlest and subtler; bold text on subtle (subtle moves toward
	// the ground when even the deepest bold text cannot reach it); bold moves away from its label until the label reads.
	// every step name above returns; the experiment had no fallthrough either
	const value = (sub: string, m: ModeId, i: string): Hex =>
		once(sub + m + i, () => {
			if (["subtlest", "subtler"].includes(i)) return source(sub, m, i);
			if (i === "text")
				return lift(sub, m, source(sub, m, "text"), away(m), (v) =>
					reads(v, [source(sub, m, "subtlest"), source(sub, m, "subtler")]),
				);
			if (i === "subtle") {
				const deep = at(sub, m, source(sub, m, "text-bold"), away(m) > 0 ? 0.97 : 0.2);
				return lift(sub, m, source(sub, m, "subtle"), -away(m), (v) => reads(deep, [v]));
			}
			if (i === "text-bold")
				return lift(sub, m, source(sub, m, "text-bold"), away(m), (v) =>
					reads(v, [value(sub, m, "subtle")]),
				);
			if (i === "bold") {
				const b0 = source(sub, m, "bold"),
					w = NU.get("content", m, "slate", "on-solid"),
					d = NU.get("content", m, "slate", "on-bright"),
					lab = NU.cr(w, b0) >= NU.cr(d, b0) ? w : d;
				return lift(sub, m, b0, lab === w ? -1 : 1, (v) => reads(lab, [v]));
			}
		}) as Hex;
	const onBold = (sub: string, m: ModeId) => {
		const b = source(sub, m, "bold"),
			w = NU.get("content", m, "slate", "on-solid"),
			d = NU.get("content", m, "slate", "on-bright");
		return NU.cr(w, b) >= NU.cr(d, b) ? w : d;
	};

	// ---------- assignment order: the cyclic order of the nine that keeps neighbours furthest apart under red-green blindness ----------
	const ORDER = (): { sc: number; p: string[] } =>
		once("order", () => {
			const bold = (s: string) => value(s, "light-1", "bold"),
				d = (a: string, b: string) =>
					min(
						(["deutan", "protan"] as const).map((k) =>
							NU.dE(NU.sim(bold(a), k), NU.sim(bold(b), k)),
						),
					);
			// greedy from each start, keep the best ring
			let best: { sc: number; p: string[] } | null = null;
			for (const start of HUES) {
				const ring = [start],
					left = HUES.filter((x) => x !== start);
				while (left.length) {
					const last = ring[ring.length - 1];
					left.sort((a, b) => d(last, b) - d(last, a));
					ring.push(left.shift() as string);
				}
				const sc = min(ring.map((x, i) => d(x, ring[(i + 1) % ring.length])));
				if (!best || sc > best.sc) best = { sc, p: ring };
			}
			return best as { sc: number; p: string[] };
		});

	// ---------- measures ----------
	const levels = (m: ModeId) => NU.LEVELS.map((l) => NU.get("surface", m, "slate", l));
	const id = (m: ModeId, s: string, i: string) => NU.get("identity", m, s, i);
	// pairs: [text, ground, name]
	const worst = (pairs: string[][], cr: number, lc: number) => {
		let wc = 1e9,
			wl = 1e9,
			at = "";
		for (const [t, g, n] of pairs) {
			const c = NU.cr(t, g),
				l = NU.apca(t, g);
			if (c < wc) {
				wc = c;
				at = n;
			}
			wl = Math.min(wl, l);
		}
		return { ok: wc >= cr && wl >= lc, value: `${f2(wc)}:1 (${at}), Lc ${f0(wl)}` };
	};

	NU.domain({
		name: "identity",
		job: "Tell tags, labels, avatars, people and projects apart. Says which, never how it went. Nine hues to assign, slate as the neutral, each on Atlassian's six-step progression.",
		subspheres: [
			{
				sub: "red",
				why: "Atlassian red, within 4° of red. A red label is a label: tags carry their name, danger carries its glyph",
			},
			{
				sub: "goldenrod",
				why: "ours on Atlassian's median steps: the clean yellow-side hue (Atlassian's yellow and orange fall outside our sub-spheres)",
			},
			{ sub: "lime", why: "Atlassian lime; a reserve sub-sphere now picked" },
			{
				sub: "emerald",
				why: "Atlassian green lands in emerald (160 to 169), apart from success green",
			},
			{ sub: "sky", why: "Atlassian teal lands in sky (222 to 225)" },
			{ sub: "cobalt", why: "Atlassian blue (258 to 259)" },
			{
				sub: "iris",
				why: "ours on Atlassian's median steps, between cobalt and purple; a reserve sub-sphere now picked",
			},
			{ sub: "purple", why: "Atlassian purple, inside as is; a reserve sub-sphere now picked" },
			{
				sub: "pink",
				why: "ours on Atlassian's median steps; replaces Atlassian's magenta, which sits 14° outside ours",
			},
			{
				sub: "slate",
				why: "the neutral on Atlassian's gray steps: no color chosen; never assigned by hash",
			},
		],
		build(m) {
			return [
				...ALL.map((s) => ({
					sub: s,
					name: s,
					kind: "set" as const,
					note:
						s === NEUTRAL
							? "neutral, never assigned"
							: `assignment slot ${ORDER().p.indexOf(s) + 1} of ${HUES.length}; ${SRC[s] ? `Atlassian ${SRC[s]} steps` : "Atlassian median steps"}`,
					items: Object.keys(STEPS).map((i) => ({ idx: i, hex: value(s, m, i), note: JOB[i] })),
				})),
				{
					sub: "slate",
					name: "labels on bold",
					kind: "set",
					note: JOB["on-bold"],
					items: ALL.map((s) => ({
						idx: `on-bold-${s}`,
						hex: onBold(s, m),
						note: `on ${s} bold`,
					})),
				},
			];
		},
		roles: [
			{
				role: "bg-tag-{hue}",
				ref: ["cobalt", "subtler"],
				use: "tag and chip fill (shown for cobalt)",
			},
			{
				role: "bg-tag-{hue}-hover",
				ref: ["cobalt", "subtle"],
				use: "hover and selected interactive tag",
			},
			{ role: "border-tag-{hue}", ref: ["cobalt", "subtle"], use: "outlined tag" },
			{
				role: "text-tag-{hue}",
				ref: ["cobalt", "text"],
				use: "tag text on its fill, also colored text",
			},
			{ role: "bg-tag-{hue}-bold", ref: ["cobalt", "bold"], use: "bold tag" },
			{
				role: "text-on-tag-bold-{hue}",
				ref: ["slate", "on-bold-cobalt"],
				use: "label on a bold tag or avatar",
			},
			{ role: "bg-avatar-{hue}", ref: ["pink", "bold"], use: "avatar fill (shown for pink)" },
			{
				role: "icon-identity-{hue}",
				ref: ["emerald", "bold"],
				use: "project dot, label swatch (shown for emerald)",
			},
			{
				role: "bg-event-{hue}",
				ref: ["sky", "subtlest"],
				use: "calendar event, large quiet area (shown for sky)",
			},
			{ role: "bg-tag-neutral", ref: ["slate", "subtler"], use: "tag with no color chosen" },
			{ role: "text-tag-neutral", ref: ["slate", "text"], use: "its text" },
		],
		rules: [
			{
				text: "tag text at least 4.5:1 and Lc 60 on subtlest and subtler",
				why: "a tag is read",
				check: (m) =>
					worst(
						ALL.flatMap((s) =>
							["subtlest", "subtler"].map((f) => [id(m, s, "text"), id(m, s, f), `${s} on ${f}`]),
						),
						4.5,
						60,
					),
			},
			{
				text: "bold text at least 4.5:1 and Lc 60 on subtle",
				why: "a hovered or emphasized tag is still read",
				check: (m) =>
					worst(
						ALL.map((s) => [id(m, s, "text-bold"), id(m, s, "subtle"), s]),
						4.5,
						60,
					),
			},
			{
				text: "the label at least 4.5:1 and Lc 60 on bold",
				why: "initials on an avatar, a bold tag's name",
				check: (m) =>
					worst(
						ALL.map((s) => [id(m, "slate", `on-bold-${s}`), id(m, s, "bold"), s]),
						4.5,
						60,
					),
			},
			{
				text: "colored text at least 4.5:1 on every surface level",
				why: "a name in its color must read anywhere",
				check: (m) =>
					worst(
						ALL.flatMap((s) =>
							levels(m).map((g, i) => [id(m, s, "text"), g, `${s} on ${NU.LEVELS[i]}`]),
						),
						4.5,
						0,
					),
			},
			{
				text: "bold at least 3:1 on every surface level",
				why: "an avatar or project dot must be seen (WCAG 1.4.11)",
				check: (m) =>
					worst(
						HUES.flatMap((s) =>
							levels(m).map((g, i) => [id(m, s, "bold"), g, `${s} on ${NU.LEVELS[i]}`]),
						),
						3,
						0,
					),
			},
			{
				text: "closest pair of bold hues at least ΔE 5 (deuteranopia reported, not gated)",
				why: "nine hues must still tell apart; under red-green blindness the name carries it",
				check: (m) => {
					const p = NU.minPair(HUES.map((s) => [s, id(m, s, "bold")])),
						d = NU.minPair(
							HUES.map((s) => [s, id(m, s, "bold")]),
							"deutan",
						);
					return {
						ok: p.d >= 5,
						value: `ΔE ${f1(p.d)} (${p.pair}); deutan ${f1(d.d)} (${d.pair})`,
					};
				},
			},
			{
				text: "every step moves one way from subtlest to bold",
				why: "a progression, not a set of picks",
				check: (m) => {
					const bad = ALL.filter((s) => {
						const L = ["subtlest", "subtler", "subtle", "bold"].map((i) => NU.lch(id(m, s, i)).L);
						return !L.every((v, i) => !i || (NU.base(m) === "light" ? v < L[i - 1] : v > L[i - 1]));
					});
					return {
						ok: !bad.length,
						value: bad.length ? `not monotonic: ${bad.join(", ")}` : "holds",
					};
				},
			},
		],
		decisions: [
			"Atlassian's accent progression, picked by eye on the identity specimen: six steps per hue and mode, from subtlest to bold, plus text and bold text. In dark mode bold turns light and carries a dark label, as Atlassian's does.",
			"Hues are ours: every value sits inside a sub-sphere and takes its name. Atlassian's green, teal and blue land in our emerald, sky and cobalt; its orange, yellow and magenta fall outside and are dropped.",
			"Five sub-spheres widened to hold Atlassian's hues: red ±4.4, lime ±4.5, emerald ±5.0, sky ±3.2, cobalt ±3.3.",
			"Goldenrod, iris and pink join on Atlassian's median steps: the best-separated additions to the six.",
			"Red, emerald, cobalt and purple sit near danger, success, info and the brand. Accepted, as in Atlassian: a label never carries status, and status always carries its glyph.",
			"Slate returns as the neutral tag, on Atlassian's gray steps; never assigned by hash.",
			"Assignment: store the hue on the object when it is made; by default FNV-1a over its stable id into the order: " +
				ORDER().p.join(", ") +
				".",
			"Cobalt and iris lean to the far edges of their widths, away from each other: in dark mode bold lifts for its dark label and the two converged (ΔE 4.4).",
			"Under deuteranopia nine hues cannot all stay apart (closest about ΔE 1.2, as in Atlassian): a tag always shows its name and an avatar its initials.",
		],
		proposals: [
			"08-identity.md: rewrite for the nine hues, the six steps and the Atlassian lineage.",
			"Cobalt at ±3.3 touches azure (±5.8) by about 1° at dark lightness; tighten azure if a collision ever shows.",
		],
	});
}
