// Typography: faces, the eight-step ladder, weights and the text roles components name.

import type { FoundationTokens, Token, TokenGroup } from "../types.ts";
import { locked, proposed, ref, rem, round } from "./make.ts";

const FACES = "02-foundations/02-typography/01-faces.md";
const SCALE = "02-foundations/02-typography/02-scale.md";
const SETTING = "02-foundations/02-typography/03-setting.md";
const POINTER = "02-foundations/08-input/01-pointer-mode.md";

const SANS_FALLBACK = [
	"ui-sans-serif",
	"system-ui",
	"-apple-system",
	"BlinkMacSystemFont",
	"Segoe UI",
	"Roboto",
	"Helvetica Neue",
	"Arial",
	"sans-serif",
];
const MONO_FALLBACK = [
	"ui-monospace",
	"SFMono-Regular",
	"SF Mono",
	"Menlo",
	"Monaco",
	"Consolas",
	"Liberation Mono",
	"Courier New",
	"monospace",
];

/** The ladder as the scale doc writes it: px, UI line height in px, tracking in em. */
const STEPS = {
	xs: { size: 11, leading: 16, tracking: 0.01 },
	sm: { size: 12, leading: 16, tracking: 0.005 },
	base: { size: 13, leading: 20, tracking: 0 },
	lg: { size: 14, leading: 20, tracking: -0.003 },
	xl: { size: 16, leading: 24, tracking: -0.006 },
	"2xl": { size: 20, leading: 28, tracking: -0.01 },
	"3xl": { size: 24, leading: 32, tracking: -0.015 },
	display: { size: 32, leading: 40, tracking: -0.02 },
} as const;
type Step = keyof typeof STEPS;

const WEIGHTS = { regular: 400, medium: 500, semibold: 600, bold: 700 } as const;
type Weight = keyof typeof WEIGHTS;

// DTCG dimensions have no em; tracking is fixed per step, so the em value becomes rem at that step's size.
function trackingRem(em: number, sizePx: number) {
	return rem(round(em * sizePx));
}

const text: TokenGroup = { $type: "dimension" };
const leading: TokenGroup = { $type: "dimension" };
const tracking: TokenGroup = { $type: "dimension" };
for (const [step, s] of Object.entries(STEPS)) {
	text[step] = locked(rem(s.size), SCALE, { description: `${s.size}px` });
	leading[step] = locked(rem(s.leading), SCALE, {
		description: `UI line height ${s.leading}px, on the 4px grid`,
	});
	tracking[step] = locked(trackingRem(s.tracking, s.size), SCALE, {
		description: `${s.tracking}em at ${s.size}px`,
	});
}

interface Role {
	step: Step;
	weight: Weight;
	/** Line height in px, or "single" for one-line controls (line height equals the size). */
	leading: number | "single";
	family?: "interface" | "code";
	/** Tracking in em when the role overrides its step's. */
	tracking?: number;
}

function roleValue(r: Role) {
	const s = STEPS[r.step];
	const lh = r.leading === "single" ? 1 : r.leading / s.size;
	const em = r.tracking ?? (r.family === "code" ? 0 : s.tracking);
	return {
		fontFamily: ref(`font.${r.family ?? "interface"}`),
		fontSize: ref(`text.${r.step}`),
		fontWeight: ref(`weight.${r.weight}`),
		letterSpacing: trackingRem(em, s.size),
		// DTCG wants a ratio; the exact ratio of two whole px lands back on whole px.
		lineHeight: lh,
	};
}

function role(r: Role, source: string, description: string): Token {
	return locked(roleValue(r), source, { description });
}

/** A coarse role: the pointer doc that fixes it is still proposed, so the value is too. */
function coarseRole(r: Role, description: string): Token {
	return proposed(roleValue(r), POINTER, description);
}

const singleLine = "line height equals the size; the control scale sets the height";

// Roles that coarse pointer mode remaps: body and reading text and control labels go to 16,
// secondary text moves up one step and never below 13.
const pointerRoles: Record<"fine" | "coarse", TokenGroup> = {
	fine: {
		type: {
			$type: "typography",
			reading: role({ step: "lg", weight: "regular", leading: 22 }, SCALE, "authored content"),
			body: role({ step: "base", weight: "regular", leading: 20 }, SCALE, "default UI text"),
			control: role(
				{ step: "lg", weight: "medium", leading: "single" },
				SCALE,
				`button and input text at the default control size; ${singleLine}`,
			),
			small: role({ step: "sm", weight: "regular", leading: 16 }, SCALE, "secondary text"),
			caption: role({ step: "xs", weight: "regular", leading: 16 }, SCALE, "dense helper text"),
		},
	},
	coarse: {
		type: {
			$type: "typography",
			reading: coarseRole(
				{ step: "xl", weight: "regular", leading: 24 },
				"16 on touch; lead 24 as on brand and docs surfaces (scale doc, xl 16/24)",
			),
			body: coarseRole(
				{ step: "xl", weight: "regular", leading: 24 },
				"16 on touch; lead 24, the scale doc's xl lead (the pointer doc fixes only the size)",
			),
			control: coarseRole(
				{ step: "xl", weight: "medium", leading: "single" },
				`16 on touch, the lg control label; ${singleLine}`,
			),
			small: coarseRole(
				{ step: "base", weight: "regular", leading: 20 },
				"secondary text one step up, 12 to 13",
			),
			caption: coarseRole(
				{ step: "base", weight: "regular", leading: 20 },
				"one step up would be 12; the never-below-13 floor takes it to 13",
			),
		},
	},
};

const base: TokenGroup = {
	font: {
		$type: "fontFamily",
		interface: locked(["Inter", ...SANS_FALLBACK], FACES, {
			description: "Inter, self-hosted, the system UI stack as fallback",
		}),
		code: locked(["JetBrains Mono", ...MONO_FALLBACK], FACES, {
			description: "JetBrains Mono, ligatures off everywhere",
		}),
		display: locked(["nupen", ...SANS_FALLBACK], FACES, {
			description: "nupen, not shipped here: brand surfaces above 32 and the wordmark",
		}),
		emoji: proposed(
			["Apple Color Emoji", "Segoe UI Emoji", "Noto Color Emoji", "sans-serif"],
			FACES,
			"the doc asks for the platform's color emoji font; the stack names each platform's, as the kit does",
		),
	},
	weight: {
		$type: "fontWeight",
		regular: locked(WEIGHTS.regular, SCALE, { description: "body, reading, input, table values" }),
		medium: locked(WEIGHTS.medium, SCALE, { description: "controls, selected items, labels" }),
		semibold: locked(WEIGHTS.semibold, SCALE, { description: "titles 14 to 20, strong emphasis" }),
		bold: locked(WEIGHTS.bold, SCALE, { description: "titles at 24 and 32 only" }),
	},
	text,
	leading,
	tracking,
	type: {
		$type: "typography",
		display: role(
			{ step: "display", weight: "bold", leading: 40 },
			SCALE,
			"rare hero in the product",
		),
		"title-1": role({ step: "3xl", weight: "bold", leading: 32 }, SCALE, "page title, h1"),
		"title-2": role(
			{ step: "2xl", weight: "semibold", leading: 28 },
			SCALE,
			"dialog and card title, h2",
		),
		"title-3": role({ step: "xl", weight: "semibold", leading: 24 }, SCALE, "section title, h3"),
		"title-4": role({ step: "lg", weight: "semibold", leading: 20 }, SCALE, "group title, h4"),
		overline: role(
			{ step: "xs", weight: "medium", leading: 16, tracking: 0.025 },
			SETTING,
			"uppercase, +0.025em; column headers, eyebrows. Stays xs on touch: the setting doc fixes it at xs",
		),
		code: proposed(
			roleValue({ step: "sm", weight: "regular", leading: 18, family: "code" }),
			SETTING,
			"editors and logs at 12/18, unchanged on touch. Tracking 0: the doc's tracking curve is Inter's, not the mono's",
		),
		kbd: proposed(
			roleValue({ step: "xs", weight: "medium", leading: "single", family: "code" }),
			SCALE,
			`shortcut keys, xs mono 500, ${singleLine}. Tracking 0, as for code`,
		),
	},
};

export const typography: FoundationTokens = {
	name: "typography",
	base,
	scoped: { pointer: pointerRoles },
};
