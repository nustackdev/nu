// Shared by the emitters: CSS names, and DTCG values written as CSS text.

import { aliasOf, type FlatToken } from "../document/tree.ts";
import type { DtcgColor, DtcgDimension, DtcgDuration, TokenType } from "../types.ts";

/**
 * A token path as a CSS custom property: joined by "-", without the color. head. Roles keep theirs, so each
 * role's own variable is --role-{name} (04-roles.md rule 6).
 */
export function cssName(path: string): string {
	const parts = path.split(".");
	if (parts[0] === "color") parts.shift();
	return `--${parts.join("-")}`;
}

/** The typography fields CSS gets as separate properties, since no property takes the composite. */
export const TYPO_FIELDS = {
	fontFamily: "font-family",
	fontSize: "font-size",
	fontWeight: "font-weight",
	lineHeight: "line-height",
	letterSpacing: "letter-spacing",
} as const;

/** "srgb": hex, or rgb() with alpha, for every browser. "oklch": the canonical value, for @supports. */
export type ColorSpace = "srgb" | "oklch";

export function num(n: number): string {
	// Float noise from upstream arithmetic never reaches the output.
	return String(Math.round(n * 1e6) / 1e6);
}

export function colorCss(c: DtcgColor, space: ColorSpace): string {
	if (space === "oklch") {
		const [L, C, h] = c.components.map(num);
		return c.alpha === undefined
			? `oklch(${L} ${C} ${h})`
			: `oklch(${L} ${C} ${h} / ${num(c.alpha)})`;
	}
	if (c.alpha === undefined) return c.hex;
	const n = Number.parseInt(c.hex.slice(1), 16);
	return `rgb(${(n >> 16) & 255} ${(n >> 8) & 255} ${n & 255} / ${num(c.alpha)})`;
}

const GENERIC = new Set([
	"serif",
	"sans-serif",
	"monospace",
	"cursive",
	"fantasy",
	"system-ui",
	"ui-sans-serif",
	"ui-serif",
	"ui-monospace",
	"ui-rounded",
	"emoji",
	"math",
]);

function family(name: string): string {
	return GENERIC.has(name) || /^-?[A-Za-z][\w-]*$/.test(name) ? name : `"${name}"`;
}

interface ShadowLayer {
	color: DtcgColor | string;
	offsetX: DtcgDimension | string;
	offsetY: DtcgDimension | string;
	blur: DtcgDimension | string;
	spread: DtcgDimension | string;
	inset?: boolean;
}

/**
 * A literal or an alias as CSS. Aliases become var() of their target's name, so they re-resolve per subtree.
 * Composite types other than shadow are written per field by the caller (see TYPO_FIELDS).
 */
export function valueCss(type: TokenType, value: unknown, space: ColorSpace): string {
	const a = aliasOf(value);
	if (a) return `var(${cssName(a)})`;
	switch (type) {
		case "color":
			return colorCss(value as DtcgColor, space);
		case "dimension":
		case "duration": {
			const d = value as DtcgDimension | DtcgDuration;
			return `${num(d.value)}${d.unit}`;
		}
		case "fontFamily":
			return Array.isArray(value) ? value.map(family).join(", ") : family(String(value));
		case "fontWeight":
		case "number":
			return typeof value === "number" ? num(value) : String(value);
		case "cubicBezier":
			return `cubic-bezier(${(value as number[]).map(num).join(", ")})`;
		case "shadow": {
			const layers = (Array.isArray(value) ? value : [value]) as ShadowLayer[];
			return layers
				.map((l) => {
					const geo = [l.offsetX, l.offsetY, l.blur, l.spread].map((d) =>
						valueCss("dimension", d, space),
					);
					return `${l.inset ? "inset " : ""}${geo.join(" ")} ${valueCss("color", l.color, space)}`;
				})
				.join(", ");
		}
		default:
			throw new Error(`no CSS for a ${type} value`);
	}
}

export interface Declaration {
	name: string;
	srgb: string;
	/** Only when it differs from srgb. */
	oklch?: string;
}

/** The custom properties one token becomes: one, or one per field for typography. */
export function declarations(f: FlatToken): Declaration[] {
	const name = cssName(f.path);
	const v = f.token.$value;
	if (f.type === "typography") {
		const target = aliasOf(v);
		return Object.entries(TYPO_FIELDS).map(([field, prop]) => {
			// A whole-composite alias points each field at the target's field.
			const css = target
				? `var(${cssName(target)}-${prop})`
				: valueCss(fieldType(field), (v as Record<string, unknown>)[field], "srgb");
			return { name: `${name}-${prop}`, srgb: css };
		});
	}
	if (f.type === "border" || f.type === "transition" || f.type === "strokeStyle")
		throw new Error(`no CSS for ${f.path}: ${f.type} is not emitted yet`);
	const d: Declaration = { name, srgb: valueCss(f.type, v, "srgb") };
	const oklch = valueCss(f.type, v, "oklch");
	if (oklch !== d.srgb) d.oklch = oklch;
	return [d];
}

function fieldType(field: string): TokenType {
	switch (field) {
		case "fontFamily":
			return "fontFamily";
		case "fontWeight":
			return "fontWeight";
		case "lineHeight":
			return "number";
		default:
			return "dimension";
	}
}
