// Elevation: the three shadows per mode at elevation.*, built from the overlay domain's slate shadow, and the z bands.
// A function of the color model because a shadow's color is a color value.

import type { ColorModel, DtcgColor, FoundationTokens, ModeId, TokenGroup } from "../types.ts";
import { locked, px, round } from "./make.ts";

const STACKING = "02-foundations/05-elevation/02-stacking.md";
const DECISION = "07-decisions/ddr-006-elevation.md";

interface Layer {
	y: number;
	blur: number;
	alpha: number;
}

type Level = "raised" | "floating" | "modal";

/**
 * The three shadows, per mode, as decided in ddr-006 on the elevation specimen (40-elevation).
 * Raised and floating are the kit's, by eye; modal is the kit's eased to "calm": its widest blur is twice
 * floating's, the same step raised to floating takes in reach. Dark is heavier at every level because the
 * same alpha disappears on a dark ground. No lit top edge: in dark the lighter overlay level and the line
 * carry the edge.
 */
const RECIPE: Record<ModeId, Record<Level, Layer[]>> = {
	"light-1": {
		raised: [
			{ y: 1, blur: 1, alpha: 0.04 },
			{ y: 1, blur: 3, alpha: 0.06 },
		],
		floating: [
			{ y: 2, blur: 4, alpha: 0.05 },
			{ y: 6, blur: 16, alpha: 0.08 },
		],
		modal: [
			{ y: 3, blur: 6, alpha: 0.05 },
			{ y: 12, blur: 32, alpha: 0.09 },
		],
	},
	"dark-1": {
		raised: [{ y: 1, blur: 2, alpha: 0.3 }],
		floating: [
			{ y: 2, blur: 4, alpha: 0.24 },
			{ y: 8, blur: 20, alpha: 0.3 },
		],
		modal: [
			{ y: 4, blur: 8, alpha: 0.24 },
			{ y: 16, blur: 36, alpha: 0.28 },
		],
	},
};

function find(color: ColorModel, mode: ModeId, domain: string, group: string, idx: string) {
	const item = color.domains
		.find((d) => d.name === domain)
		?.groups[mode].find((g) => g.name === group)
		?.items.find((i) => i.idx === idx);
	if (!item) throw new Error(`elevation: no ${domain}.${group}.${idx} in ${mode}`);
	return item;
}

function dtcg(color: ColorModel, hex: string, alpha: number): DtcgColor {
	const { L, C, h } = color.lch(hex);
	return {
		colorSpace: "oklch",
		components: [round(L, 4), round(C, 4), round(h, 2)],
		alpha: round(alpha, 4),
		hex,
	};
}

function shadows(color: ColorModel, mode: ModeId): TokenGroup {
	const shadow = find(color, mode, "overlay", "cover", "shadow");
	if (!shadow.alpha) throw new Error(`elevation: overlay shadow in ${mode} has no alpha`);
	const [baseHex, full] = shadow.alpha;
	const group: TokenGroup = { $type: "shadow" };
	for (const [name, layers] of Object.entries(RECIPE[mode])) {
		for (const l of layers) {
			// the overlay domain owns the shadow color and its strongest alpha; no layer may pass it
			if (l.alpha > full)
				throw new Error(`elevation: ${name} in ${mode} above full strength ${full}`);
		}
		const value = layers.map((l) => ({
			color: dtcg(color, baseHex, l.alpha),
			offsetX: px(0),
			offsetY: px(l.y),
			blur: px(l.blur),
			spread: px(0),
		}));
		group[name] = locked(value, DECISION, {
			description: `Overlay slate shadow, ${layers.map((l) => `0 ${l.y} ${l.blur} at ${l.alpha}`).join(", ")}.`,
		});
	}
	// elevation.*, not shadow.*: Tailwind's shadow-* utilities inline the theme value, so they must map
	// --shadow-raised to a differently named custom property that each mode block sets (as the kit did).
	return { elevation: group };
}

const BANDS: [string, number, string][] = [
	["content", 0, "the page and its content"],
	["in-content", 10, "sticky headers, pinned columns, drop lines, box select"],
	["stage", 20, "non-modal windows, drop regions over them"],
	["chrome", 30, "fixed app bars and navigation, the scrim under a chrome sheet"],
	["chrome-sheet", 40, "navigation sheets on narrow screens, banners"],
	["overlay", 50, "menus, popovers, tooltips, dialogs, drawers, sheets, command palette"],
	["toast", 60, "toasts, above modals"],
];

export function elevation(color: ColorModel): FoundationTokens {
	const z: TokenGroup = { $type: "number" };
	for (const [name, value, holds] of BANDS) {
		z[name] = locked(value, STACKING, { description: holds });
	}
	const mode: Record<string, TokenGroup> = {};
	for (const m of color.modes) mode[m] = shadows(color, m);
	return { name: "elevation", base: { z }, scoped: { mode } };
}
