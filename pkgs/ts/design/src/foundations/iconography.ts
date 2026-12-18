// Iconography: the one size scale for lucide, gricons and emoji.

import type { FoundationTokens, TokenGroup } from "../types.ts";
import { locked, rem } from "./make.ts";

const GLYPHS = "02-foundations/06-iconography/02-glyphs.md";

const SIZES: [string, number, string][] = [
	["xs", 12, "chevrons in trees, tag remove, badges; beside 11 text"],
	["sm", 14, "compact toolbars, pills; beside 12 text"],
	["md", 16, "default: buttons, menus, tabs, rows; beside 13 and 14 text"],
	["lg", 20, "touch chrome, sheet rows, prominent controls; beside 16 text"],
	["xl", 24, "section headers; beside 20 text"],
	["2xl", 32, "empty states, dialog leads; beside 24 text"],
	["3xl", 48, "page headers; beside 32 text"],
];

const icon: TokenGroup = { $type: "dimension" };
for (const [name, value, use] of SIZES) {
	icon[name] = locked(rem(value), GLYPHS, { description: `${value}px, ${use}` });
}

export const iconography: FoundationTokens = { name: "iconography", base: { icon } };
