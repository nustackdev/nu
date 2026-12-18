// tailwind.css: roles and foundations mapped into Tailwind v4 theme namespaces (checked against tailwindcss 4.3).
// tailwind.strict.css: the same theme over a reset of every namespace Nu owns, so off-system utilities
// (bg-red-500, shadow-md, rounded-3xl) stop compiling.

import { aliasOf, DEFAULT_CONTEXT, flatten, Resolved, sets } from "../document/tree.ts";
import type { TokenDocument } from "../types.ts";
import { CSS_HEADER } from "./css.ts";
import { cssName, TYPO_FIELDS, valueCss } from "./format.ts";

interface Entry {
	/** The Tailwind theme variable. */
	name: string;
	/** The token path whose custom property it reads, or a ready custom property name for composite fields. */
	path?: string;
	field?: string;
	/** Write the value, not a var(): Tailwind needs a literal (container queries cannot read var()). */
	literal?: boolean;
}

/** Token path prefix to Tailwind namespace. Tailwind reads durations from --transition-duration-* and z from --z-index-*. */
const NAMESPACES: [string, string][] = [
	["role", "--color"],
	["font", "--font"],
	["weight", "--font-weight"],
	["text", "--text"],
	["leading", "--leading"],
	["tracking", "--tracking"],
	["radius", "--radius"],
	["elevation", "--shadow"],
	["ease", "--ease"],
	["duration", "--transition-duration"],
	["z", "--z-index"],
	["width", "--container"],
];

/**
 * Tailwind names that would collide with a static Tailwind utility, which always wins over the theme
 * (max-w-prose is 65ch whatever --container-prose says).
 */
const RENAMED: Record<string, string> = { "width.prose": "--container-reading" };

/** The namespaces the strict variant clears before the theme: everything Nu maps, plus Tailwind's other shadows. */
export const STRICT_RESETS = [
	"--color-*",
	"--font-*",
	"--font-weight-*",
	"--text-*",
	"--leading-*",
	"--tracking-*",
	"--radius-*",
	"--shadow-*",
	"--inset-shadow-*",
	"--drop-shadow-*",
	"--text-shadow-*",
	"--ease-*",
	"--container-*",
];

function entries(doc: TokenDocument, r: Resolved): Entry[] {
	const paths = new Set(sets(doc).flatMap((s) => flatten(s.group).map((f) => f.path)));
	const under = (head: string) =>
		[...paths].filter((p) => p.startsWith(`${head}.`)).map((p) => p.slice(head.length + 1));
	const out: Entry[] = [];
	for (const [head, ns] of NAMESPACES) {
		for (const key of under(head)) {
			if (key.includes(".")) continue;
			const path = `${head}.${key}`;
			// Container widths must be literal: @container (width < var(--x)) is not valid CSS.
			out.push({ name: RENAMED[path] ?? `${ns}-${key}`, path, literal: head === "width" });
			if (head === "text") {
				if (paths.has(`leading.${key}`))
					out.push({ name: `--text-${key}--line-height`, path: `leading.${key}` });
				if (paths.has(`tracking.${key}`))
					out.push({ name: `--text-${key}--letter-spacing`, path: `tracking.${key}` });
			}
		}
	}
	// Tailwind's defaults read these two (preflight's font-family, font-mono).
	out.push(
		{ name: "--font-sans", path: "font.interface" },
		{ name: "--font-mono", path: "font.code" },
	);
	// Text roles join the text scale with their line height, tracking and weight. A role named like a step
	// (display) keeps the step's size, lead and tracking, which the role aliases, and adds its weight.
	const steps = new Set(under("text"));
	for (const key of roleKeys(paths)) {
		const field = (f: keyof typeof TYPO_FIELDS) => `${cssName(`type.${key}`)}-${TYPO_FIELDS[f]}`;
		if (steps.has(key)) {
			const size = (r.get(`type.${key}`).token.$value as { fontSize?: unknown }).fontSize;
			if (aliasOf(size) !== `text.${key}`)
				throw new Error(`tailwind: type.${key} shares a step's name but not its size`);
		} else
			out.push(
				{ name: `--text-${key}`, field: field("fontSize") },
				{ name: `--text-${key}--line-height`, field: field("lineHeight") },
				{ name: `--text-${key}--letter-spacing`, field: field("letterSpacing") },
			);
		out.push({ name: `--text-${key}--font-weight`, field: field("fontWeight") });
	}
	// Tailwind multiplies one spacing unit (p-4 is 4 units); the 4px step makes every Nu step a utility
	// (p-px 1, p-0.5 2, p-1.5 6, p-4 16).
	out.push({ name: "--spacing", path: "space.4" });
	return out;
}

const roleKeys = (paths: Set<string>) =>
	new Set([...paths].filter((p) => p.startsWith("type.")).map((p) => p.split(".")[1] as string));

/**
 * Tailwind's --text-* carries no font family, so a role set in another face (code, kbd) gets a utility of
 * the same name that adds it: text-code is the whole role.
 */
function familyUtilities(doc: TokenDocument, r: Resolved): string[] {
	const paths = new Set(sets(doc).flatMap((s) => flatten(s.group).map((f) => f.path)));
	const out: string[] = [];
	for (const key of roleKeys(paths)) {
		const family = (r.get(`type.${key}`).token.$value as { fontFamily?: unknown }).fontFamily;
		if (aliasOf(family) === "font.interface") continue;
		out.push(
			`@utility text-${key} {\n\tfont-family: var(${cssName(`type.${key}`)}-${TYPO_FIELDS.fontFamily});\n}\n`,
		);
	}
	return out;
}

function body(doc: TokenDocument): string[] {
	const r = new Resolved(doc, DEFAULT_CONTEXT);
	const inline: string[] = [];
	const own: string[] = [];
	for (const e of entries(doc, r)) {
		const source = e.field ?? cssName(e.path as string);
		if (source !== e.name && !e.literal) {
			inline.push(`\t${e.name}: var(${source});`);
			continue;
		}
		const f = r.get(e.path as string);
		// Tailwind inlines some theme values (shadows, to splice in shadow colors, and containers), so a
		// literal here would freeze a scoped value at its default.
		if (r.scopeOf.has(f.path))
			throw new Error(`tailwind: ${f.path} is scoped and needs a literal for ${e.name}`);
		own.push(`\t${e.name}: ${valueCss(f.type, r.value(f.token.$value), "srgb")};`);
	}
	return [
		`@theme inline {\n${inline.join("\n")}\n}\n`,
		`/* Literal values: the token's own name, or a namespace Tailwind needs literal (containers). Scope-free only, so each equals tokens.css. */\n@theme {\n${own.join("\n")}\n}\n`,
		...familyUtilities(doc, r),
	];
}

/**
 * "@theme inline" maps each Tailwind name to the token's custom property, so utilities write var(--bg-canvas)
 * and re-resolve per subtree. Where Tailwind's name is the token's own name (--radius-md), a var() would
 * reference itself; those, and the container widths, go in a plain "@theme" with the value.
 */
export function emitTailwind(doc: TokenDocument): string {
	return [CSS_HEADER("Tailwind v4 theme over tokens.css; load tokens.css too"), ...body(doc)].join(
		"\n",
	);
}

/** The same theme with Tailwind's defaults cleared in every namespace Nu owns. */
export function emitTailwindStrict(doc: TokenDocument): string {
	const resets = STRICT_RESETS.map((n) => `\t${n}: initial;`).join("\n");
	return [
		CSS_HEADER(
			"strict Tailwind v4 theme over tokens.css, Tailwind's defaults cleared; load tokens.css too",
		),
		`@theme {\n${resets}\n}\n`,
		...body(doc),
	].join("\n");
}
