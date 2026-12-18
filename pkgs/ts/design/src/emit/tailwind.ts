// tailwind.css: roles and foundations mapped into Tailwind v4 theme namespaces (checked against tailwindcss 4.3).
// Each role lands in the namespace of its property only, so the class is the role name (04-roles.md rule 6).
// tailwind.strict.css: the same theme over a reset of every namespace Nu owns, so off-system utilities
// (bg-red-500, shadow-md, rounded-3xl) stop compiling.

import { aliasOf, DEFAULT_CONTEXT, flatten, Resolved, sets } from "../document/tree.ts";
import { BARE_ROLE_HEADS, type RoleProperty, type TokenDocument } from "../types.ts";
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
 * A role's property (the first part of its name) to the Tailwind namespaces its class reads. bg-surface-canvas
 * becomes --background-color-surface-canvas, so bg-surface-canvas paints a background and text-surface-canvas
 * does not compile. Text roles also color the caret (caret-primary); border roles also color outlines and
 * rings (outline-subtle, ring-subtle); ring roles also color outlines (outline-focus).
 */
const ROLE_NAMESPACES: Record<RoleProperty, string[]> = {
	bg: ["--background-color"],
	text: ["--text-color", "--caret-color"],
	border: ["--border-color", "--outline-color", "--ring-color"],
	ring: ["--ring-color", "--outline-color"],
	fill: ["--fill"],
	stroke: ["--stroke"],
};

const isBare = (role: string) =>
	(BARE_ROLE_HEADS as readonly string[]).includes(role.split("-")[0] as string);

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
	for (const role of under("role")) {
		if (isBare(role)) continue;
		const [property, ...rest] = role.split("-");
		const spaces = ROLE_NAMESPACES[property as RoleProperty];
		if (!spaces || !rest.length) throw new Error(`tailwind: role ${role} names no property`);
		for (const ns of spaces) out.push({ name: `${ns}-${rest.join("-")}`, path: `role.${role}` });
	}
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
	const names = new Set<string>();
	for (const e of out) {
		if (names.has(e.name)) throw new Error(`tailwind: ${e.name} is mapped twice`);
		names.add(e.name);
	}
	// text-{x} reads --text-color-x for a color and --text-x for a size; a role and a text step of one name
	// would both apply.
	for (const e of out)
		if (e.name.startsWith("--text-color-") && names.has(`--text-${e.name.slice(13)}`))
			throw new Error(
				`tailwind: ${e.name} shares its class with the text size --text-${e.name.slice(13)}`,
			);
	return out;
}

/** syntax-* and ansi-* keep their names as classes (rule 7): each is a utility that sets the text color. */
function bareRoleUtilities(doc: TokenDocument): string[] {
	const paths = sets(doc).flatMap((s) => flatten(s.group).map((f) => f.path));
	return paths
		.filter((p) => p.startsWith("role.") && isBare(p.slice(5)))
		.map((p) => `@utility ${p.slice(5)} {\n\tcolor: var(${cssName(p)});\n}\n`);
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
		...bareRoleUtilities(doc),
	];
}

/**
 * "@theme inline" maps each Tailwind name to the token's custom property, so utilities write var(--role-bg-input)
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
