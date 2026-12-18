// The role formula (design-next 03-tokens/04-roles.md): closed vocabularies, one binding table per family, expanded
// into every role. Ported from the experiment's formula.cjs; test/fixtures/roles-formula.json is its dump, and the
// roles test proves this file gives the same names bound to the same addresses. Pure data: no engine, no mode.

import type { ColorRole, RoleFamily } from "../types.ts";

type Address = readonly [string, string, string];

// ---------- family 1: emphasis. Intents that carry a meaning or a voice, each with the same forms ----------

/** A form: its name, the role pattern, and the ladder position it binds ("label" and "dot" are not ladder steps). */
const EMPHASIS_FORMS: readonly (readonly [string, string, number | "label" | "dot"])[] = [
	["subtle", "bg-{i}-subtle", 3],
	["subtle-hover", "bg-{i}-subtle-hover", 4],
	["subtle-press", "bg-{i}-subtle-press", 5],
	["border-subtle", "border-{i}-subtle", 6],
	["border", "border-{i}", 7],
	["border-strong", "border-{i}-strong", 8],
	["bold", "bg-{i}-bold", 9],
	["bold-hover", "bg-{i}-bold-hover", 10],
	["fill-bold", "fill-{i}-bold", 9],
	["text", "text-{i}", 11],
	["text-strong", "text-{i}-strong", 12],
	["on-bold", "text-on-{i}-bold", "label"],
	["dot", "bg-{i}-dot", "dot"],
];

/** The labels on a bold fill: white, or deep slate on the bright fills (warning). */
const LABEL = {
	white: ["content", "slate", "on-solid"],
	dark: ["content", "slate", "on-bright"],
} as const satisfies Record<string, Address>;

interface Emphasis {
	/** A 12-step ladder: [domain, sub-sphere]; the position is the index. */
	ladder?: readonly [string, string];
	/** No ladder: the positions this intent binds, the rest are invalid. */
	map?: Readonly<Record<number, Address>>;
	label: keyof typeof LABEL | "identity-slate";
	dot?: Address;
}

const EMPHASIS: Readonly<Record<string, Emphasis>> = {
	brand: { ladder: ["brand", "violet"], label: "white" },
	accent: { ladder: ["brand", "azure"], label: "white" },
	success: { ladder: ["status", "green"], label: "white", dot: ["status", "green", "dot"] },
	warning: { ladder: ["status", "amber"], label: "dark", dot: ["status", "amber", "dot"] },
	danger: { ladder: ["status", "red"], label: "white", dot: ["status", "red", "dot"] },
	info: { ladder: ["status", "azure"], label: "white", dot: ["status", "azure", "dot"] },
	// Neutral has no 12-step ladder: it binds the slate positions that do its jobs and leaves the rest invalid.
	neutral: {
		map: {
			3: ["identity", "slate", "subtler"],
			4: ["identity", "slate", "subtle"],
			6: ["line", "slate", "subtle"],
			7: ["line", "slate", "default"],
			8: ["line", "slate", "strong"],
			9: ["identity", "slate", "bold"],
			11: ["content", "slate", "secondary"],
			12: ["content", "slate", "primary"],
		},
		label: "identity-slate",
		dot: ["status", "slate", "dot"],
	},
};

// ---------- family 2: identity. Hue intents for telling things apart ----------

export const HUES = [
	"red",
	"goldenrod",
	"lime",
	"emerald",
	"sky",
	"cobalt",
	"iris",
	"purple",
	"pink",
] as const;

/** A form: its name, the role pattern, and the identity step it binds ("on-bold" is the hue's label). */
const IDENTITY_FORMS: readonly (readonly [string, string, string])[] = [
	["subtlest", "bg-{h}-subtlest", "subtlest"],
	["subtler", "bg-{h}-subtler", "subtler"],
	["subtle", "bg-{h}-subtle", "subtle"],
	["border", "border-{h}", "subtle"],
	["bold", "bg-{h}-bold", "bold"],
	["fill-bold", "fill-{h}-bold", "bold"],
	["fill-subtler", "fill-{h}-subtler", "subtler"],
	["stroke-bold", "stroke-{h}-bold", "bold"],
	["text", "text-{h}", "text"],
	["text-strong", "text-{h}-strong", "text-bold"],
	["on-bold", "text-on-{h}-bold", "on-bold"],
];

type Binding = readonly [string, Address];

// ---------- family 3: neutral structure ----------

const STRUCTURE: Binding[] = [
	...["sunken", "canvas", "base", "raised", "overlay"].flatMap((l): Binding[] => [
		[`bg-surface-${l}`, ["surface", "slate", l]],
		[`fill-surface-${l}`, ["surface", "slate", l]],
	]),
	...["primary", "secondary", "tertiary", "disabled"].flatMap((t): Binding[] => [
		[`text-${t}`, ["content", "slate", t]],
		[`fill-${t}`, ["content", "slate", t]],
		[`stroke-${t}`, ["content", "slate", t]],
	]),
	...["subtle", "default", "strong", "control"].flatMap((s): Binding[] => [
		[`border-${s}`, ["line", "slate", s]],
		[`stroke-border-${s}`, ["line", "slate", s]],
	]),
	["border-control-hover", ["content", "slate", "tertiary"]],
	["bg-input", ["surface", "slate", "raised"]],
];

// ---------- family 4: interaction. States that hold on anything ----------

const INTERACTION: Binding[] = [
	["bg-hover", ["state", "slate", "hover"]],
	["bg-press", ["state", "slate", "press"]],
	["bg-press-strong", ["state", "slate", "press-strong"]],
	["bg-selected", ["state", "azure", "selection"]],
	["bg-here", ["state", "slate", "press"]],
	["bg-here-bold", ["action", "violet", "primary"]],
	["bg-active", ["action", "violet", "primary"]],
	["border-active", ["action", "violet", "primary"]],
	["ring-focus", ["action", "violet", "focus"]],
	["bg-match", ["status", "amber", "3"]],
	["border-match", ["status", "amber", "7"]],
];

// ---------- family 5: action ----------

const ACTION: Binding[] = [
	...["primary", "destructive"].flatMap((a): Binding[] => {
		const sub = a === "primary" ? "violet" : "red";
		return [
			[`bg-action-${a}`, ["action", sub, a]],
			[`bg-action-${a}-hover`, ["action", sub, `${a}-hover`]],
			[`bg-action-${a}-press`, ["action", sub, `${a}-press`]],
			[`text-on-action-${a}`, LABEL.white],
		];
	}),
	["border-action-primary", ["action", "violet", "primary-ring"]],
	["bg-action-secondary", ["action", "slate", "secondary"]],
	["bg-action-secondary-hover", ["action", "slate", "secondary-hover"]],
	["bg-action-secondary-press", ["action", "slate", "secondary-press"]],
	["border-action-secondary", ["line", "slate", "default"]],
	["text-on-action-secondary", ["content", "slate", "primary"]],
	["text-link", ["action", "violet", "link"]],
	["text-link-hover", ["action", "violet", "link-hover"]],
	["bg-disabled", ["action", "slate", "disabled"]],
	["text-on-disabled", ["action", "slate", "disabled-label"]],
	["border-disabled", ["line", "slate", "subtle"]],
];

// ---------- family 6: controls. The parts every value control is made of ----------

const CONTROLS: Binding[] = [
	...["", "-hover", "-press"].flatMap((s): Binding[] => [
		[`bg-checked${s}`, ["action", "violet", `primary${s}`]],
		[`border-checked${s}`, ["action", "violet", `primary${s}`]],
	]),
	["fill-on-checked", LABEL.white],
	["stroke-on-checked", LABEL.white],
	["bg-track", ["state", "slate", "press"]],
	["bg-track-strong", ["state", "slate", "press-strong"]],
	["stroke-track", ["line", "slate", "subtle"]],
	["fill-track", ["line", "slate", "strong"]],
	["bg-value", ["action", "violet", "primary"]],
	["fill-value", ["action", "violet", "primary"]],
	["fill-value-subtle", ["content", "slate", "tertiary"]],
	["bg-thumb", ["surface", "slate", "overlay"]],
];

// ---------- family 7: overlay ----------

const OVERLAY: Binding[] = [
	["bg-scrim", ["overlay", "slate", "scrim"]],
	["bg-scrim-media", ["overlay", "slate", "media-scrim"]],
	["bg-media-chip", ["overlay", "slate", "media-chip"]],
	["text-media", ["overlay", "slate", "media-fg"]],
];

// ---------- family 8: brand grounds. Two fixed grounds times the inks that sit on them ----------

const BRAND_GROUNDS: Binding[] = ["dark", "light"].flatMap((g): Binding[] => [
	[`bg-brand-ground-${g}`, ["brand", "slate", `ground-${g}`]],
	[`text-on-brand-ground-${g}`, ["brand", "slate", `ink-on-${g}`]],
	[`text-brand-on-brand-ground-${g}`, ["brand", "violet", `text-on-${g}`]],
	[`text-accent-on-brand-ground-${g}`, ["brand", "azure", `text-on-${g}`]],
	[`fill-mark-on-brand-ground-${g}`, ["brand", "violet", `mark-on-${g}`]],
]);

// ---------- family 9: data. Chart slots and ramps; chart chrome takes structure roles ----------

const SLOT: Readonly<Record<string, string>> = {
	c1: "cobalt",
	c2: "goldenrod",
	c3: "tomato",
	c4: "teal",
	c5: "green",
	c6: "pink",
	c7: "violet",
	c8: "cobalt",
	c9: "copper",
	c10: "slate",
};

const DATA: Binding[] = [
	...Object.entries(SLOT).flatMap(([c, s]): Binding[] => [
		[`fill-chart-${c}`, ["data", s, c]],
		[`stroke-chart-${c}`, ["data", s, c]],
	]),
	...[1, 2, 3, 4, 5, 6, 7, 8, 9].flatMap((k): Binding[] => [
		[`fill-chart-s${k}`, ["data", "cobalt", `s${k}`]],
		[`bg-chart-s${k}`, ["data", "cobalt", `s${k}`]],
	]),
	...[4, 3, 2, 1].map((n): Binding => [`fill-chart-below-${n}`, ["data", "azure", `below-${n}`]]),
	["fill-chart-center", ["data", "slate", "center"]],
	...[1, 2, 3, 4].map((n): Binding => [`fill-chart-above-${n}`, ["data", "orange", `above-${n}`]]),
	["text-delta-up", ["data", "orange", "above-4"]],
	["text-delta-down", ["data", "azure", "below-4"]],
];

// ---------- family 10: code. Names other tools read ----------

/** Syntax kinds on their own index, then the kinds that share another kind's index. */
const SYNTAX: Readonly<Record<string, string>> = {
	text: "slate",
	comment: "slate",
	keyword: "red",
	invalid: "red",
	string: "azure",
	constant: "azure",
	function: "violet",
	variable: "orange",
	tag: "green",
	heading: "cobalt",
	list: "goldenrod",
};
const SYNTAX_ALIAS: Readonly<Record<string, readonly [string, string]>> = {
	meta: ["slate", "comment"],
	punctuation: ["slate", "text"],
	type: ["orange", "variable"],
	regexp: ["green", "tag"],
};
const ANSI: Readonly<Record<string, string>> = {
	black: "slate",
	red: "red",
	green: "green",
	yellow: "goldenrod",
	blue: "azure",
	magenta: "violet",
	cyan: "cyan",
	white: "slate",
};

const CODE: Binding[] = [
	["bg-code", ["code", "slate", "ground"]],
	["bg-code-inline", ["state", "slate", "hover"]],
	...Object.entries(SYNTAX).map(([k, s]): Binding => [`syntax-${k}`, ["code", s, k]]),
	...Object.entries(SYNTAX_ALIAS).map(([k, [s, i]]): Binding => [`syntax-${k}`, ["code", s, i]]),
	...(
		[
			["added", "green"],
			["removed", "red"],
		] as const
	).flatMap(([c, s]): Binding[] => [
		[`bg-diff-${c}-line`, ["code", s, `${c}-line`]],
		[`bg-diff-${c}-word`, ["code", s, `${c}-word`]],
		[`bg-diff-${c}-gutter`, ["code", s, `${c}-gutter`]],
		[`text-diff-${c}-marker`, ["code", s, `${c}-marker`]],
	]),
	...Object.entries(ANSI).flatMap(([n, s]): Binding[] => [
		[`ansi-${n}`, ["code", s, `ansi-${n}`]],
		[`ansi-bright-${n}`, ["code", s, `ansi-bright-${n}`]],
	]),
];

// ---------- named exceptions: jobs no family covers, kept on purpose ----------

const EXCEPTIONS: readonly (readonly [string, Address, string])[] = [
	[
		"bg-divider",
		["line", "slate", "subtle"],
		"a divider drawn as a box (a 1px element, a resize rail at rest)",
	],
	["bg-scrollbar", ["line", "slate", "strong"], "scrollbar thumb"],
	["bg-scrollbar-hover", ["line", "slate", "control"], "scrollbar thumb under the pointer"],
];

// ---------- expand ----------

function emphasisAddress(b: Emphasis, pos: number | "label" | "dot"): Address | undefined {
	if (pos === "label")
		return b.label === "identity-slate" ? ["identity", "slate", "on-bold-slate"] : LABEL[b.label];
	if (pos === "dot") return b.dot;
	if (b.ladder) return [b.ladder[0], b.ladder[1], String(pos)];
	return b.map?.[pos];
}

/** Every role, in the formula's order: emphasis, identity, the listed families, then the named exceptions. */
function expand(): ColorRole[] {
	const out: ColorRole[] = [];
	const add = (family: RoleFamily, name: string, ref: Address, job?: string) =>
		out.push(job ? { name, family, ref, job } : { name, family, ref });
	for (const [i, b] of Object.entries(EMPHASIS))
		for (const [form, pattern, pos] of EMPHASIS_FORMS) {
			const ref = emphasisAddress(b, pos);
			if (ref) add("emphasis", pattern.replace("{i}", i), ref, form);
		}
	for (const h of HUES)
		for (const [form, pattern, idx] of IDENTITY_FORMS)
			add(
				"identity",
				pattern.replace("{h}", h),
				idx === "on-bold" ? ["identity", "slate", `on-bold-${h}`] : ["identity", h, idx],
				form,
			);
	const lists: [RoleFamily, Binding[]][] = [
		["structure", STRUCTURE],
		["interaction", INTERACTION],
		["action", ACTION],
		["controls", CONTROLS],
		["overlay", OVERLAY],
		["brand-grounds", BRAND_GROUNDS],
		["data", DATA],
		["code", CODE],
	];
	for (const [family, list] of lists) for (const [name, ref] of list) add(family, name, ref);
	for (const [name, ref, job] of EXCEPTIONS) add("exception", name, ref, job);
	const seen = new Set<string>();
	for (const r of out) {
		if (seen.has(r.name)) throw new Error(`role ${r.name} is defined twice`);
		seen.add(r.name);
	}
	return out;
}

/** Every color role, each bound to one address [domain, sub-sphere, index]. The mode in effect resolves it. */
export const ROLES: readonly ColorRole[] = expand();
