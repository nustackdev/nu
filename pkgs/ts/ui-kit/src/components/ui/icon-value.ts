// Icon value: the stored spelling of an icon, and the one reader of it. No React.
//
// An icon is stored as one string:
//
//   "lucide:<name>"   any lucide glyph, by lucide's own kebab name
//   "emoji:<char>"    an emoji, drawn as text
//   "gricon:<seed>"   a generated mark drawn from the seed (../../lib/gricon.ts)
//   "" or absent      no icon
//
// A bare name, no prefix, is a lucide one, the way a node names its icon on
// the wire. A name lucide does not have, or any other prefix, reads as no
// icon, so the caller falls back to whatever it shows by default. The kit
// Icon (./icon.tsx) draws every kind.

import { isIconName } from "../../lib/icons";

export const LUCIDE_PREFIX = "lucide:";
export const EMOJI_PREFIX = "emoji:";
export const GRICON_PREFIX = "gricon:";

/** An icon, read: a lucide glyph by name, an emoji by its character, or a gricon by its seed. */
export type IconValue =
	| { kind: "lucide"; name: string }
	| { kind: "emoji"; char: string }
	| { kind: "gricon"; seed: string };

/** `FileText`, `fileText` and `file-text` are one name; so are `Gamepad2` and `gamepad-2`. */
function kebab(name: string): string {
	return name
		.trim()
		.replace(/([a-z0-9])([A-Z])/g, "$1-$2")
		.replace(/([a-zA-Z])(\d)/g, "$1-$2")
		.toLowerCase();
}

/** The icon a stored value names, or null for none (empty, unknown, not a string). */
export function parseIcon(raw: unknown): IconValue | null {
	if (typeof raw !== "string") return null;
	const value = raw.trim();
	if (!value) return null;
	if (value.startsWith(EMOJI_PREFIX)) {
		const char = value.slice(EMOJI_PREFIX.length).trim();
		return char ? { kind: "emoji", char } : null;
	}
	if (value.startsWith(GRICON_PREFIX)) {
		const seed = value.slice(GRICON_PREFIX.length).trim();
		return seed ? { kind: "gricon", seed } : null;
	}
	let name = value;
	if (value.startsWith(LUCIDE_PREFIX)) name = value.slice(LUCIDE_PREFIX.length);
	else if (value.includes(":")) return null;
	name = kebab(name);
	return isIconName(name) ? { kind: "lucide", name } : null;
}

/** The stored spelling of an icon, "" for none. */
export function formatIcon(icon: IconValue | null): string {
	if (!icon) return "";
	if (icon.kind === "emoji") return `${EMOJI_PREFIX}${icon.char}`;
	if (icon.kind === "gricon") return `${GRICON_PREFIX}${icon.seed}`;
	return `${LUCIDE_PREFIX}${icon.name}`;
}

/** A stored value in its one spelling: "FileText" reads "lucide:file-text", junk reads "". */
export function normalizeIcon(raw: unknown): string {
	return formatIcon(parseIcon(raw));
}
