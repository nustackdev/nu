// The contracts between the parts of the package: the color generator, the foundations, the document and the emitters.
// See README.md for what each part owns.

// ---------- scopes ----------

export const MODES = ["light-1", "dark-1"] as const;
export type ModeId = (typeof MODES)[number];
export const DEFAULT_MODE: ModeId = "dark-1";

export const POINTERS = ["fine", "coarse"] as const;
export type PointerId = (typeof POINTERS)[number];
export const DEFAULT_POINTER: PointerId = "fine";

/** A scope a value can depend on, and the attribute that switches it on a subtree. */
export interface Scope<V extends string = string> {
	name: string;
	attribute: string;
	values: readonly V[];
	default: V;
}

export const SCOPES = {
	mode: { name: "mode", attribute: "data-mode", values: MODES, default: DEFAULT_MODE },
	pointer: {
		name: "pointer",
		attribute: "data-pointer",
		values: POINTERS,
		default: DEFAULT_POINTER,
	},
} as const satisfies Record<string, Scope>;
export type ScopeName = keyof typeof SCOPES;

// ---------- color generator output ----------

/** A color as the generator writes it: an opaque hex, or a base hex with an alpha (never composited). */
export interface ColorItem {
	idx: string;
	hex?: string;
	alpha?: readonly [string, number];
	note?: string;
}

export interface ColorGroup {
	sub: string;
	name: string;
	kind: "scale" | "set" | "spectrum";
	note?: string;
	items: ColorItem[];
	/** Spectrum groups only: the continuous ramp, t in [0, 1]. */
	fn?: (t: number) => string;
}

// ---------- color roles (design-next 03-tokens/04-roles.md) ----------

/** What a role name starts with: the CSS property family it paints. */
export const ROLE_PROPERTIES = ["bg", "text", "border", "ring", "fill", "stroke"] as const;
export type RoleProperty = (typeof ROLE_PROPERTIES)[number];

/** The two families that drop the property; their names are a contract code tools read. Both are text colors. */
export const BARE_ROLE_HEADS = ["syntax", "ansi"] as const;

/** The families the formula crosses, in its order. */
export const ROLE_FAMILIES = [
	"emphasis",
	"identity",
	"structure",
	"interaction",
	"action",
	"controls",
	"overlay",
	"brand-grounds",
	"data",
	"code",
	"exception",
] as const;
export type RoleFamily = (typeof ROLE_FAMILIES)[number];

/** A role from the formula: a name bound to one address. */
export interface ColorRole {
	name: string;
	family: RoleFamily;
	/** The full address: [domain, sub-sphere, index]. */
	ref: readonly [string, string, string];
	/** The form within the family (emphasis, identity), or the job of a named exception. */
	job?: string;
}

export interface RuleResult {
	ok: boolean;
	value: string;
}

export interface ColorRule {
	text: string;
	why: string;
	check: (mode: ModeId) => RuleResult;
}

export interface ColorDomain {
	name: string;
	job: string;
	subspheres: { sub: string; why: string }[];
	groups: Record<ModeId, ColorGroup[]>;
	rules: ColorRule[];
	decisions: string[];
	proposals: string[];
}

export interface TubeResult {
	ok: boolean;
	off: number;
	why: string;
}

/** What `buildColor()` returns: every domain built in every mode, plus the theme's membership test. */
export interface ColorModel {
	modes: readonly ModeId[];
	/** In the docs' order: surface, content, line, state, overlay, brand, action, status, identity, data, code. */
	domains: ColorDomain[];
	inTube: (sub: string, hex: string) => TubeResult;
	/** OKLCH of an sRGB hex, as the engine measures it. */
	lch: (hex: string) => { L: number; C: number; h: number };
	/** The continuous data ramps of a mode, t in [0, 1]. */
	ramps: (mode: ModeId) => Ramps;
}

/** The continuous data ramps: sequential, and the two arms of the diverging ramp, each left to right. */
export const RAMPS = ["sequential", "divergingBelow", "divergingAbove"] as const;
export type RampName = (typeof RAMPS)[number];
export type Ramps = Record<RampName, (t: number) => string>;

/** Samples per ramp, minus one: t = k / RAMP_STEPS. 200 lands on every t = i / 10 the golden samples. */
export const RAMP_STEPS = 200;

// ---------- the token document (DTCG 2025.10) ----------

export type TokenType =
	| "color"
	| "dimension"
	| "fontFamily"
	| "fontWeight"
	| "duration"
	| "cubicBezier"
	| "number"
	| "strokeStyle"
	| "border"
	| "transition"
	| "shadow"
	| "typography";

export interface DtcgColor {
	colorSpace: "oklch";
	components: [number, number, number];
	alpha?: number;
	hex: string;
}

export interface DtcgDimension {
	value: number;
	unit: "px" | "rem";
}

export interface DtcgDuration {
	value: number;
	unit: "ms" | "s";
}

export type TokenStatus = "locked" | "proposed" | "draft";

export interface NuExtension {
	status: TokenStatus;
	/** The design doc that decides this value, relative to design-next, e.g. "02-foundations/03-space/01-spacing.md". */
	source?: string;
}

export interface Token<V = unknown> {
	$type?: TokenType;
	/** A literal, or an alias "{path.to.token}". */
	$value: V | string;
	$description?: string;
	$extensions?: { "dev.nustack": NuExtension };
}

export interface TokenGroup {
	$type?: TokenType;
	$description?: string;
	[key: string]: Token | TokenGroup | string | undefined;
}

/**
 * A foundation's tokens: a base tree (scope-free values) and, per scope value, the tokens that change there.
 * A token that varies by a scope appears in every value of that scope, never only in some.
 */
export interface FoundationTokens {
	name: string;
	base: TokenGroup;
	scoped?: Partial<Record<ScopeName, Record<string, TokenGroup>>>;
}

/** A foundation's source: tokens, or a function of the color model for foundations whose values take colors (elevation). */
export type FoundationSource = FoundationTokens | ((color: ColorModel) => FoundationTokens);

// ---------- the built document ----------

/** One DTCG tree per set: a scope-free base and, per scope, one tree per value. Emitters only translate this. */
export interface TokenDocument {
	base: TokenGroup;
	scoped: { mode: Record<ModeId, TokenGroup>; pointer: Record<PointerId, TokenGroup> };
	/** The data ramps per mode, sampled at t = k / RAMP_STEPS, so outputs carry them without the generator. */
	ramps: Record<ModeId, Record<RampName, string[]>>;
}
