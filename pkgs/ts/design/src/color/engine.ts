// The shared engine: color math, the 25 sub-spheres, references, and the domain registry.
// Ported from the experiment's engine.js (design-next/08-research/03-experiments/26-color-primitives), where it hung off a
// global NU object. Here it is a module; the domains import it as `NU` so their code reads as it did.
// Every expression keeps the experiment's order, iteration counts and rounding: the port is value-identical by test.
import type { ColorGroup, ColorItem, ColorRule, ModeId, TubeResult } from "../types.ts";

export type Hex = string;
export type Base = "light" | "dark";
export type CvdKind = "deutan" | "protan" | "tritan";
export interface Lch {
	L: number;
	C: number;
	h: number;
}

export const rad = (d: number): number => (d * Math.PI) / 180;
export const deg = (r: number): number => (r * 180) / Math.PI;

// ---------- OKLab / OKLCH <-> sRGB ----------
function okLin(L: number, C: number, h: number): number[] {
	const a = C * Math.cos(rad(h)),
		b = C * Math.sin(rad(h));
	const l_ = L + 0.3963377774 * a + 0.2158037573 * b,
		m_ = L - 0.1055613458 * a - 0.0638541728 * b,
		s_ = L - 0.0894841775 * a - 1.291485548 * b;
	const l = l_ ** 3,
		m = m_ ** 3,
		s = s_ ** 3;
	return [
		4.0767416621 * l - 3.3077115913 * m + 0.2309699292 * s,
		-1.2684380046 * l + 2.6097574011 * m - 0.3413193965 * s,
		-0.0041960863 * l - 0.7034186147 * m + 1.707614701 * s,
	];
}
const inG = (L: number, C: number, h: number): boolean =>
	okLin(L, C, h).every((x) => x >= -1e-4 && x <= 1.0001);
// Memo keyed by rounded L and h: the first call for a key fixes the value for every later call with that key,
// so call order matters for floating point identity. buildColor() clears it and replays the experiment's order.
const MC = new Map<string, number>();
// Sealed after buildColor()'s replay: later calls still read the replayed keys but never add one, so a ramp sample or
// inTube call off the replayed points is a pure function of its input, not of what ran before it.
let sealed = false;
export function sealEngine(): void {
	sealed = true;
}
// the most chroma sRGB holds at this lightness and hue
export function maxC(L: number, h: number): number {
	const k = `${Math.round(L * 1000)}:${Math.round(h * 10)}`;
	if (MC.has(k)) return MC.get(k) as number;
	let lo = 0,
		hi = 0.4;
	for (let i = 0; i < 22; i++) {
		const m = (lo + hi) / 2;
		if (inG(L, m, h)) lo = m;
		else hi = m;
	}
	if (!sealed) MC.set(k, lo);
	return lo;
}
export const inGamut = inG;
const enc = (c: number): number => {
	c = Math.min(1, Math.max(0, c));
	return c <= 0.0031308 ? 12.92 * c : 1.055 * c ** (1 / 2.4) - 0.055;
};
const dec = (c: number): number => (c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4);
const linHex = (l: number[]): Hex =>
	`#${l
		.map((c) =>
			Math.round(enc(c) * 255)
				.toString(16)
				.padStart(2, "0"),
		)
		.join("")}`;
const hexLin = (h: Hex): number[] =>
	[1, 3, 5].map((i) => dec(parseInt(h.slice(i, i + 2), 16) / 255));
export const hex = (L: number, C: number, h: number): Hex => linHex(okLin(L, C, h)); // OKLCH -> hex (clipped)
export function lab(hx: Hex): number[] {
	const [r, g, b] = hexLin(hx);
	let l = 0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b,
		m = 0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b,
		s = 0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b;
	[l, m, s] = [l, m, s].map(Math.cbrt);
	return [
		0.2104542553 * l + 0.793617785 * m - 0.0040720468 * s,
		1.9779984951 * l - 2.428592205 * m + 0.4505937099 * s,
		0.0259040371 * l + 0.7827717662 * m - 0.808675766 * s,
	];
}
export const lch = (hx: Hex): Lch => {
	const [L, a, b] = lab(hx);
	return { L, C: Math.hypot(a, b), h: (deg(Math.atan2(b, a)) + 360) % 360 };
};
export const angD = (a: number, b: number): number => ((((a - b) % 360) + 540) % 360) - 180;

// ---------- measures ----------
const lum = (hx: Hex): number => {
	const [r, g, b] = hexLin(hx);
	return 0.2126 * r + 0.7152 * g + 0.0722 * b;
};
export const cr = (a: Hex, b: Hex): number => {
	const A = lum(a),
		B = lum(b);
	return (Math.max(A, B) + 0.05) / (Math.min(A, B) + 0.05);
}; // WCAG 2 ratio
// APCA 0.0.98G-4g. Returns |Lc|; the docs ignore the sign for thresholds
export function apca(txt: Hex, bg: Hex): number {
	const Y = (hx: Hex) => {
		const [r, g, b] = [1, 3, 5].map((i) => parseInt(hx.slice(i, i + 2), 16) / 255);
		return 0.2126729 * r ** 2.4 + 0.7151522 * g ** 2.4 + 0.072175 * b ** 2.4;
	};
	// biome-ignore lint/suspicious/noApproximativeNumericConstant: APCA's exponent is 1.414, not the square root of 2
	const clamp = (y: number) => (y > 0.022 ? y : y + (0.022 - y) ** 1.414);
	const Yt = clamp(Y(txt)),
		Yb = clamp(Y(bg));
	if (Math.abs(Yb - Yt) < 0.0005) return 0;
	if (Yb > Yt) {
		const S = (Yb ** 0.56 - Yt ** 0.57) * 1.14;
		return S < 0.1 ? 0 : (S - 0.027) * 100;
	}
	const S = (Yb ** 0.65 - Yt ** 0.62) * 1.14;
	return S > -0.1 ? 0 : -(S + 0.027) * 100;
}
export const dE = (a: Hex, b: Hex): number => {
	const A = lab(a),
		B = lab(b);
	return Math.hypot(A[0] - B[0], A[1] - B[1], A[2] - B[2]) * 100;
}; // ΔE OK ×100
// color vision deficiency, Machado 2009 at full severity
const CVD: Record<CvdKind, number[][]> = {
	deutan: [
		[0.367322, 0.860646, -0.227968],
		[0.280085, 0.672501, 0.047413],
		[-0.01182, 0.04294, 0.968881],
	],
	protan: [
		[0.152286, 1.052583, -0.204868],
		[0.114503, 0.786281, 0.099216],
		[-0.003882, -0.048116, 1.051998],
	],
	tritan: [
		[1.255528, -0.076749, -0.178779],
		[-0.078411, 0.930809, 0.147602],
		[0.004733, 0.691367, 0.3039],
	],
};
export const sim = (hx: Hex, k?: CvdKind | null): Hex =>
	!k
		? hx
		: linHex(
				CVD[k].map((r) => {
					const l = hexLin(hx);
					return Math.min(1, Math.max(0, r[0] * l[0] + r[1] * l[1] + r[2] * l[2]));
				}),
			);
export const minPair = (
	named: (readonly [string, Hex])[],
	k?: CvdKind | null,
): { d: number; pair: string } => {
	let m = 1e9,
		p = "";
	for (let i = 0; i < named.length; i++)
		for (let j = i + 1; j < named.length; j++) {
			const d = dE(sim(named[i][1], k), sim(named[j][1], k));
			if (d < m) {
				m = d;
				p = `${named[i][0]} / ${named[j][0]}`;
			}
		}
	return { d: m, pair: p };
};
// mixes: color-mix(in oklab) for solid mixes; blend = alpha compositing as the browser does it (encoded sRGB)
export const mix = (a: Hex, b: Hex, t: number): Hex => {
	const A = lab(a),
		B = lab(b),
		[L, x, y] = A.map((v, i) => v * (1 - t) + B[i] * t);
	return hex(L, Math.hypot(x, y), deg(Math.atan2(y, x)));
};
export const blend = (under: Hex, over: Hex, alpha: number): Hex =>
	`#${[1, 3, 5]
		.map((i) =>
			Math.round(
				parseInt(under.slice(i, i + 2), 16) * (1 - alpha) +
					parseInt(over.slice(i, i + 2), 16) * alpha,
			)
				.toString(16)
				.padStart(2, "0"),
		)
		.join("")}`;

// ---------- the theme: 25 sub-spheres (02-foundations/01-color/02-theme.md) ----------
/** A sub-sphere: hue spine h0 + drift * (L - 0.6), half width w, chroma ceiling cmax peaking at L pk (null for slate). */
export interface SubSphere {
	n: string;
	h0: number;
	drift: number;
	cmax: number | null;
	pk: number | null;
	neutral: boolean;
	w: number;
	sUp?: number;
	rel?: number;
}
export interface Patch {
	h0?: number;
	drift?: number;
	cmax?: number;
	sUp?: number;
	rel?: number;
	w?: number;
	why: string;
}
const SUB_ROWS: [string, number, number, number | null, number | null][] = [
	["rose", 14, 0, 0.21, 0.6],
	["red", 25, 0, 0.21, 0.58],
	["tomato", 31, 0, 0.19, 0.62],
	["orange", 50, 4, 0.19, 0.62],
	["copper", 60, 0, 0.085, 0.52],
	["amber", 72, 10, 0.18, 0.8],
	["goldenrod", 82, 10, 0.17, 0.76],
	["yellow", 96, 14, 0.18, 0.84],
	["lime", 125, 0, 0.22, 0.84],
	["green", 150, 0, 0.17, 0.62],
	["emerald", 165, 0, 0.15, 0.65],
	["teal", 180, 0, 0.14, 0.62],
	["cyan", 206, -4, 0.13, 0.66],
	["sky", 222, -6, 0.14, 0.66],
	["cerulean", 232, -6, 0.15, 0.62],
	["steel", 242, -6, 0.13, 0.66],
	["azure", 250, -8, 0.19, 0.6],
	["cobalt", 259, -8, 0.19, 0.56],
	["slate", 266, 0, null, null],
	["indigo", 275, -4, 0.2, 0.58],
	["iris", 284, -4, 0.21, 0.56],
	["violet", 300, -4, 0.23, 0.56],
	["purple", 312, -2, 0.23, 0.58],
	["magenta", 325, 0, 0.22, 0.6],
	["pink", 355, 0, 0.2, 0.62],
];
// w is set below, after the refit; nothing reads it before
export const SUB: SubSphere[] = SUB_ROWS.map(([n, h0, drift, cmax, pk]) => ({
	n,
	h0,
	drift,
	cmax,
	pk,
	neutral: n === "slate",
	w: 0,
}));
export const Σ: Record<string, SubSphere> = Object.fromEntries(SUB.map((x) => [x.n, x]));
// the refit: what the domains asked for once their anchors (GitHub, Observable) were placed. Spine moves first, widths after
export const PATCH: Record<string, Patch> = {
	violet: {
		h0: 301,
		w: 5.7,
		sUp: 0.32,
		why: "GitHub function (light h 295, dark h 306) in one sub-sphere; dark links keep violet above L 0.85",
	},
	azure: { h0: 251.2, w: 5.8, why: "GitHub string and constant (h 244 to 259) in one sub-sphere" },
	orange: { h0: 53.5, w: 5.8, why: "GitHub variable (light h 43, dark h 60)" },
	green: {
		h0: 149.2,
		w: 3.7,
		why: "GitHub tag and diff greens; the ceiling stays, so status soft greens stay calm and the vivid GitHub dark greens fit in at up to ΔE 3.5",
	},
	steel: { h0: 239, why: "identity steel apart from the info azure" },
	copper: {
		w: 1.5,
		why: "the auto width collapsed to 0.1 where the turned amber meets copper in the darks, where neither carries chroma",
	},
	amber: {
		h0: 72,
		drift: 26,
		rel: 0.45,
		w: 2.0,
		why: "a yellow solid sits at L 0.85, where hue 74 only holds chroma 0.127; turning toward 79 there (and toward 63 in the darks) gives a vivid solid and warm darks, as yellows do in nature (Radix amber runs 84 to 64). Depth 45% instead of 15%: its borders must be able to stay quiet under a vivid solid",
	},
	goldenrod: {
		h0: 85,
		why: "steps aside for the steeper amber; Observable yellow still fits within ΔE 2",
	},
	red: { w: 4.4, why: "Atlassian red (identity) lands within 4°" },
	lime: { w: 4.5, why: "Atlassian lime (identity)" },
	emerald: { w: 5.0, why: "Atlassian green (identity) lands in emerald, 160 to 169" },
	sky: { w: 3.2, why: "Atlassian teal (identity) lands in sky, 222 to 225" },
	cobalt: { w: 3.3, why: "Atlassian blue (identity), 258 to 259" },
	slate: {
		h0: 261,
		why: "the neutral picked on the nuspace specimen: dark v3 and light l3, hue 260 to 262 in both modes",
	},
};
const PATCH_SPINE = ["h0", "drift", "cmax", "sUp", "rel"] as const;
for (const [n, p] of Object.entries(PATCH))
	for (const k of PATCH_SPINE) {
		const v = p[k];
		if (v != null) Σ[n][k] = v;
	}
export const spine = (sub: string, L: number): number => {
	const σ = Σ[sub];
	return σ.h0 + σ.drift * (L - 0.6);
};
const LS = [...Array(34)].map((_, j) => 0.15 + (0.83 * j) / 33);
for (const σ of SUB) {
	let d = σ.neutral ? 10 : 1e9;
	if (!σ.neutral)
		for (const o of SUB) {
			if (o !== σ && !o.neutral)
				for (const L of LS) d = Math.min(d, Math.abs(angD(spine(σ.n, L), spine(o.n, L))));
		}
	σ.w = Math.min(2.5, d / 4);
}
for (const [n, p] of Object.entries(PATCH)) if (p.w != null) Σ[n].w = p.w;
// The table is built once, at module load, from the literals above; nothing writes to it afterwards, so every build sees
// the same theme (the experiment patched a global at script load, which a second load would have patched again).
for (const σ of SUB) Object.freeze(σ);
Object.freeze(SUB);
Object.freeze(Σ);
// chroma ceiling of a sub-sphere at L. Bright sub-spheres (peak L 0.72 and up) spread wider below the peak so their dark steps keep tint
export const ceil = (sub: string, L: number): number => {
	const σ = Σ[sub];
	if (σ.neutral)
		return (
			0.052 - 0.018 * L
		); /* slate: room for Tailwind-strength ink (0.042) down to mid lightness */
	// chromatic sub-spheres always carry cmax and pk; only slate has null, and it returned above
	const pk = σ.pk as number,
		cmax = σ.cmax as number;
	const s = L > pk ? (σ.sUp ?? 0.27) : pk >= 0.72 ? 0.45 : 0.33;
	return cmax * Math.exp(-(((L - pk) / s) ** 2));
};
// the most chroma a value may take here: the ceiling, never past 97% of the gamut
export const cap = (sub: string, L: number, h?: number): number =>
	Math.min(ceil(sub, L), maxC(L, h ?? spine(sub, L)) * 0.97);
export const BAND = { abs: 0.012, rel: 0.15 };
export const floor = (sub: string, L: number, h?: number): number => {
	if (Σ[sub].neutral) return 0;
	const c = cap(sub, L, h);
	return Math.max(0, c - Math.max(BAND.abs, (Σ[sub].rel ?? BAND.rel) * c));
};
// membership, with slack for 8-bit hex rounding. Below chroma 0.01 every hue belongs to slate (the gray core)
export function inTube(sub: string, hx: Hex): TubeResult {
	const σ = Σ[sub],
		c = lch(hx),
		q = deg(0.0015 / Math.max(c.C, 1e-6));
	if (σ.neutral && c.C < 0.01) return { ok: true, off: 0, why: "gray core" };
	const off = angD(c.h, spine(sub, c.L)),
		hueOk = Math.abs(off) <= σ.w + q,
		top = ceil(sub, c.L) + 0.003,
		bot = σ.neutral ? 0 : floor(sub, c.L, c.h) - 0.003;
	const ok = hueOk && c.C <= top && c.C >= bot;
	return {
		ok,
		off,
		why: ok
			? ""
			: !hueOk
				? `hue ${off.toFixed(1)}° off spine (±${σ.w.toFixed(1)})`
				: c.C > top
					? `chroma ${c.C.toFixed(3)} over ceiling ${top.toFixed(3)}`
					: `chroma ${c.C.toFixed(3)} under floor ${bot.toFixed(3)}`,
	};
}
export interface AtOpts {
	dh?: number;
	k?: number;
	C?: number;
}
// the base way to make a color inside a sub-sphere: lightness, a share k of the cap (or an absolute C), a hue offset inside the width
export function at(sub: string, L: number, o: AtOpts = {}): Hex {
	const σ = Σ[sub],
		h = spine(sub, L) + Math.max(-σ.w, Math.min(σ.w, o.dh || 0)),
		cp = cap(sub, L, h);
	let C = o.C ?? cp * (o.k ?? 1);
	C = Math.min(C, cp);
	C = Math.max(C, floor(sub, L, h));
	return hex(L, C, h);
}

// ---------- modes ----------
export const MODES: { id: ModeId; base: Base }[] = [
	{ id: "light-1", base: "light" },
	{ id: "dark-1", base: "dark" },
];
export const base = (m: ModeId): Base => (MODES.find((x) => x.id === m) as { base: Base }).base;

// ---------- references: inputs a domain may start from, never outputs by themselves ----------
export interface GithubTheme {
	syntax: Record<string, Hex>;
	diff: Record<string, Hex | [Hex, number]>;
	ansi: Record<string, Hex>;
	canvas: Hex;
}
export const REF: {
	kit: Record<Base, Record<string, Hex | Hex[]>>;
	observable10: Hex[];
	atlassian: Record<Base, Record<string, Record<string, Hex>>>;
	github: Record<Base, GithubTheme>;
} = {
	// the kit today (nu/pkgs/ts/ui-kit/src/index.css)
	kit: {
		light: {
			"ground-deep": "#f7f8fa",
			ground: "#f9fafc",
			"ground-raised": "#ffffff",
			"ground-card": "#ffffff",
			"ground-overlay": "#ffffff",
			"ground-hover": "#f1f2f4",
			"line-subtle": "#e5e6e8",
			line: "#d9dadc",
			"line-strong": "#b3b4b6",
			"ink-1": "#1a1d24",
			"ink-2": "#4e5158",
			"ink-3": "#6a6d74",
			"ink-4": "#8a8e94",
			"ink-twilight": "#5758af",
			afterglow: "#8946db",
			"afterglow-hover": "#7f3ccd",
			"afterglow-pressed": "#7335bc",
			"afterglow-ring": "#6e34b3",
			"afterglow-text": "#7638c0",
			"afterglow-focus": "#7638c0",
			"afterglow-soft": "#ede5fe",
			starlight: "#1e63b8",
			"starlight-soft": "#ddebfe",
			"starlight-line": "#b1cdf4",
			aurora: "#00713f",
			"aurora-soft": "#ddf6e4",
			"aurora-soft-hover": "#cff0d9",
			"aurora-line": "#a4dab5",
			sunset: "#8d5401",
			"sunset-soft": "#ffeed4",
			"sunset-soft-hover": "#fbe4c2",
			"sunset-line": "#efc68f",
			"sunset-solid": "#f5a939",
			ember: "#bb262c",
			"ember-soft": "#fee9e7",
			"ember-soft-hover": "#fededb",
			"ember-line": "#f5b9b4",
			"ember-solid": "#bb262c",
			"ember-solid-hover": "#ae1b24",
			"ember-solid-pressed": "#a0171f",
			moonlight: "#1961aa",
			"moonlight-soft": "#e3f0ff",
			"moonlight-soft-hover": "#d5e8ff",
			"moonlight-line": "#afcef3",
			chart: [
				"#a463f2",
				"#4269d0",
				"#bf8c05",
				"#f46853",
				"#49a490",
				"#3ca951",
				"#e16f9d",
				"#7395cd",
				"#9c6b4e",
				"#91959d",
			],
			seq: ["#dee8ff", "#b6caf9", "#8aa9f1", "#5f87e7", "#3a67d0", "#234ca4", "#153470"],
			div: ["#1f3c9c", "#466fcb", "#8aace4", "#e2e5e9", "#e4bd81", "#cb7e19", "#944e00"],
		},
		dark: {
			"ground-deep": "#13161d",
			ground: "#15181f",
			"ground-raised": "#191c24",
			"ground-card": "#1e222a",
			"ground-overlay": "#292e37",
			"ground-hover": "#2e333d",
			"line-subtle": "#232831",
			line: "#2d323d",
			"line-strong": "#444a57",
			"ink-1": "#eceef4",
			"ink-2": "#bcc1cc",
			"ink-3": "#9ba2ae",
			"ink-4": "#777d8a",
			"ink-twilight": "#abb2e3",
			afterglow: "#8946db",
			"afterglow-hover": "#7f3ccd",
			"afterglow-pressed": "#7335bc",
			"afterglow-ring": "#6d37ae",
			"afterglow-text": "#cbaeff",
			"afterglow-focus": "#a274ec",
			"afterglow-soft": "#3e2a5d",
			starlight: "#8cbcff",
			"starlight-soft": "#1e3457",
			"starlight-line": "#305486",
			aurora: "#65d391",
			"aurora-soft": "#153522",
			"aurora-soft-hover": "#194029",
			"aurora-line": "#1f613c",
			sunset: "#f4b353",
			"sunset-soft": "#3f2b0d",
			"sunset-soft-hover": "#4a330f",
			"sunset-line": "#714d14",
			"sunset-solid": "#f4b353",
			ember: "#ff8781",
			"ember-soft": "#47201f",
			"ember-soft-hover": "#542725",
			"ember-line": "#813937",
			"ember-solid": "#c72c34",
			"ember-solid-hover": "#b82530",
			"ember-solid-pressed": "#a51d27",
			moonlight: "#87bffe",
			"moonlight-soft": "#15304d",
			"moonlight-soft-hover": "#1a395b",
			"moonlight-line": "#2a5685",
			chart: [
				"#a463f2",
				"#4269d0",
				"#efb118",
				"#ff725c",
				"#6cc5b0",
				"#3ca951",
				"#ff8ab7",
				"#97bbf5",
				"#9c6b4e",
				"#9498a0",
			],
			seq: ["#27365c", "#314a83", "#3d63b0", "#4b7dd9", "#669bf1", "#8cb9fe", "#bad6fe"],
			div: ["#9bbeff", "#688fe8", "#4b66a8", "#4b4d52", "#986528", "#d28a21", "#ffb845"],
		},
	},
	// Observable 10 as published (d3-scale-chromatic schemeObservable10), one set for both modes
	observable10: [
		"#4269d0",
		"#efb118",
		"#ff725c",
		"#6cc5b0",
		"#3ca951",
		"#ff8ab7",
		"#a463f2",
		"#97bbf5",
		"#9c6b4e",
		"#9498a0",
	],
	// Atlassian accent colors (@atlaskit/tokens 20.17, atlassian-light and atlassian-dark): the identity domain's step profile
	atlassian: {
		light: {
			lime: {
				subtlest: "#efffd6",
				subtler: "#d3f1a7",
				subtle: "#94c748",
				bolder: "#5b7f24",
				text: "#4c6b1f",
				"text-bolder": "#37471f",
			},
			red: {
				subtlest: "#ffeceb",
				subtler: "#ffd5d2",
				subtle: "#f87168",
				bolder: "#c9372c",
				text: "#ae2e24",
				"text-bolder": "#5d1f1a",
			},
			orange: {
				subtlest: "#fff5db",
				subtler: "#fce4a6",
				subtle: "#fca700",
				bolder: "#bd5b00",
				text: "#9e4c00",
				"text-bolder": "#693200",
			},
			yellow: {
				subtlest: "#fef7c8",
				subtler: "#f5e989",
				subtle: "#eed12b",
				bolder: "#946f00",
				text: "#7f5f01",
				"text-bolder": "#533f04",
			},
			green: {
				subtlest: "#dcfff1",
				subtler: "#baf3db",
				subtle: "#4bce97",
				bolder: "#1f845a",
				text: "#216e4e",
				"text-bolder": "#164b35",
			},
			teal: {
				subtlest: "#e7f9ff",
				subtler: "#c6edfb",
				subtle: "#6cc3e0",
				bolder: "#227d9b",
				text: "#206a83",
				"text-bolder": "#164555",
			},
			blue: {
				subtlest: "#e9f2fe",
				subtler: "#cfe1fd",
				subtle: "#669df1",
				bolder: "#1868db",
				text: "#1558bc",
				"text-bolder": "#123263",
			},
			purple: {
				subtlest: "#f8eefe",
				subtler: "#eed7fc",
				subtle: "#c97cf4",
				bolder: "#964ac0",
				text: "#803fa5",
				"text-bolder": "#48245d",
			},
			magenta: {
				subtlest: "#ffecf8",
				subtler: "#fdd0ec",
				subtle: "#e774bb",
				bolder: "#ae4787",
				text: "#943d73",
				"text-bolder": "#50253f",
			},
			gray: {
				subtlest: "#f0f1f2",
				subtler: "#dddee1",
				subtle: "#8c8f97",
				bolder: "#6b6e76",
				text: "#505258",
				"text-bolder": "#1e1f21",
			},
		},
		dark: {
			lime: {
				subtlest: "#28311b",
				subtler: "#37471f",
				subtle: "#4c6b1f",
				bolder: "#94c748",
				text: "#b3df72",
				"text-bolder": "#d3f1a7",
			},
			red: {
				subtlest: "#42221f",
				subtler: "#5d1f1a",
				subtle: "#ae2e24",
				bolder: "#f87168",
				text: "#fd9891",
				"text-bolder": "#ffd5d2",
			},
			orange: {
				subtlest: "#3a2c1f",
				subtler: "#693200",
				subtle: "#9e4c00",
				bolder: "#fca700",
				text: "#fbc828",
				"text-bolder": "#fce4a6",
			},
			yellow: {
				subtlest: "#332e1b",
				subtler: "#533f04",
				subtle: "#7f5f01",
				bolder: "#ddb30e",
				text: "#eed12b",
				"text-bolder": "#f5e989",
			},
			green: {
				subtlest: "#1c3329",
				subtler: "#164b35",
				subtle: "#216e4e",
				bolder: "#4bce97",
				text: "#7ee2b8",
				"text-bolder": "#baf3db",
			},
			teal: {
				subtlest: "#1e3137",
				subtler: "#164555",
				subtle: "#206a83",
				bolder: "#6cc3e0",
				text: "#9dd9ee",
				"text-bolder": "#c6edfb",
			},
			blue: {
				subtlest: "#1c2b42",
				subtler: "#123263",
				subtle: "#1558bc",
				bolder: "#669df1",
				text: "#8fb8f6",
				"text-bolder": "#cfe1fd",
			},
			purple: {
				subtlest: "#35243f",
				subtler: "#48245d",
				subtle: "#803fa5",
				bolder: "#c97cf4",
				text: "#d8a0f7",
				"text-bolder": "#eed7fc",
			},
			magenta: {
				subtlest: "#3d2232",
				subtler: "#50253f",
				subtle: "#943d73",
				bolder: "#e774bb",
				text: "#f797d2",
				"text-bolder": "#fdd0ec",
			},
			gray: {
				subtlest: "#303134",
				subtler: "#4b4d51",
				subtle: "#63666b",
				bolder: "#96999e",
				text: "#a9abaf",
				"text-bolder": "#e2e3e4",
			},
		},
	},
	// GitHub Primer, default light and default dark
	github: {
		light: {
			syntax: {
				comment: "#6e7781",
				constant: "#0550ae",
				entity: "#8250df",
				keyword: "#cf222e",
				string: "#0a3069",
				variable: "#953800",
				tag: "#116329",
				text: "#24292f",
				invalid: "#82071e",
				markupList: "#3b2300",
				heading: "#0550ae",
			},
			diff: {
				addLine: "#e6ffec",
				addWord: "#abf2bc",
				addGutter: "#ccffd8",
				delLine: "#ffebe9",
				delWord: "#ffcecb",
				delGutter: "#ffd7d5",
			},
			ansi: {
				black: "#24292f",
				red: "#cf222e",
				green: "#116329",
				yellow: "#4d2d00",
				blue: "#0969da",
				magenta: "#8250df",
				cyan: "#1b7c83",
				white: "#6e7781",
				brightBlack: "#57606a",
				brightRed: "#a40e26",
				brightGreen: "#1a7f37",
				brightYellow: "#633c01",
				brightBlue: "#218bff",
				brightMagenta: "#a475f9",
				brightCyan: "#3192aa",
				brightWhite: "#8c959f",
			},
			canvas: "#ffffff",
		},
		dark: {
			syntax: {
				comment: "#8b949e",
				constant: "#79c0ff",
				entity: "#d2a8ff",
				keyword: "#ff7b72",
				string: "#a5d6ff",
				variable: "#ffa657",
				tag: "#7ee787",
				text: "#c9d1d9",
				invalid: "#f85149",
				markupList: "#f2cc60",
				heading: "#1f6feb",
			},
			diff: {
				addLine: ["#2ea043", 0.15],
				addWord: ["#2ea043", 0.4],
				addGutter: ["#3fb950", 0.3],
				delLine: ["#f85149", 0.1],
				delWord: ["#f85149", 0.4],
				delGutter: ["#f85149", 0.3],
			},
			ansi: {
				black: "#484f58",
				red: "#ff7b72",
				green: "#3fb950",
				yellow: "#d29922",
				blue: "#58a6ff",
				magenta: "#bc8cff",
				cyan: "#39c5cf",
				white: "#b1bac4",
				brightBlack: "#6e7681",
				brightRed: "#ffa198",
				brightGreen: "#56d364",
				brightYellow: "#e3b341",
				brightBlue: "#79c0ff",
				brightMagenta: "#d2a8ff",
				brightCyan: "#56d4dd",
				brightWhite: "#ffffff",
			},
			canvas: "#0d1117",
		},
	},
};

// ---------- the domain registry ----------
// domain({ name, job, file, subspheres: [{ sub, why }], build(mode) -> groups, roles: [...], rules: [...], decisions: [...], proposals: [...] })
//   group:  { sub, name, kind: 'scale' | 'set' | 'spectrum', note, items: [{ idx, hex } | { idx, alpha: [hex, a] }], fn?: t => hex (spectrum only) }
//   role:   { role, ref: [domain, sub, idx] | [sub, idx] (own domain), use }
//   rule:   { text, why, check: (mode) => ({ ok, value }) }    use get inside
export interface RoleDef {
	role: string;
	ref: readonly [string, string] | readonly [string, string, string];
	use: string;
}
export interface DomainDef {
	name: string;
	job: string;
	file?: string;
	subspheres: { sub: string; why: string }[];
	build: (mode: ModeId) => ColorGroup[];
	roles: RoleDef[];
	rules: ColorRule[];
	decisions: string[];
	proposals: string[];
}
export const DOMAINS: DomainDef[] = [];
const _cache = new Map<string, ColorGroup[]>();
// registering a domain replaces one of the same name and drops every built group, as the experiment did
export const domain = (d: DomainDef): void => {
	const i = DOMAINS.findIndex((x) => x.name === d.name);
	if (i >= 0) DOMAINS.splice(i, 1);
	DOMAINS.push(d);
	_cache.clear();
};
export const groups = (name: string, mode: ModeId): ColorGroup[] => {
	const k = `${name}|${mode}`;
	if (!_cache.has(k)) {
		const d = DOMAINS.find((x) => x.name === name);
		if (!d) throw new Error(`no domain ${name}`);
		_cache.set(k, d.build(mode));
	}
	return _cache.get(k) as ColorGroup[];
};
export const item = (dom: string, mode: ModeId, sub: string, idx: string): ColorItem => {
	const g = groups(dom, mode).filter((g) => g.sub === sub);
	for (const x of g) {
		const it = x.items.find((i) => String(i.idx) === String(idx));
		if (it) return it;
	}
	throw new Error(`no ${dom}·${sub}·${idx} in ${mode}`);
};
// a solid hex for any address; alpha values are composited over `over` (default: the surface canvas)
export const get = (dom: string, mode: ModeId, sub: string, idx: string, over?: Hex): Hex => {
	const it = item(dom, mode, sub, idx);
	if (it.hex) return it.hex;
	const a = it.alpha as readonly [Hex, number];
	return blend(over ?? get("surface", mode, "slate", "canvas"), a[0], a[1]);
};
export const has = (name: string): boolean => DOMAINS.some((x) => x.name === name);
export const tok = (dom: string, sub: string, idx: string): string => `--${dom}-${sub}-${idx}`;

/** Forget every memo and every registered domain: the state of a fresh load. The sub-sphere table is not state. */
export function resetEngine(): void {
	MC.clear();
	sealed = false;
	DOMAINS.length = 0;
	_cache.clear();
}
