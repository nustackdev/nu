// Elevation: the three shadows per mode at elevation.*, built from the overlay domain's slate shadow, and the z bands.
// A function of the color model because a shadow's color is a color value.

import type { ColorModel, DtcgColor, FoundationTokens, ModeId, TokenGroup } from "../types.ts";
import { locked, proposed, px, round } from "./make.ts";

const LEVELS = "02-foundations/05-elevation/01-levels.md";
const STACKING = "02-foundations/05-elevation/02-stacking.md";

interface Layer {
	y: number;
	blur: number;
	/** The layer's share of the shadow's full-strength alpha. */
	share: number;
}

/**
 * One geometry for both modes; the mode's full-strength alpha makes dark heavier.
 * Geometry and shares come from the kit's light shadows (ink at 0.04 to 0.12), normalized by
 * light's full strength (0.15) and rounded to 0.05, so light lands where the kit was.
 */
const RECIPE: Record<
	"raised" | "floating" | "modal",
	{ contact: Layer; ambient: Layer; edge: number }
> = {
	raised: {
		contact: { y: 1, blur: 1, share: 0.25 },
		ambient: { y: 1, blur: 3, share: 0.4 },
		edge: 0.03,
	},
	floating: {
		contact: { y: 2, blur: 4, share: 0.35 },
		ambient: { y: 6, blur: 16, share: 0.55 },
		edge: 0.05,
	},
	modal: {
		contact: { y: 4, blur: 8, share: 0.35 },
		ambient: { y: 20, blur: 48, share: 0.8 },
		edge: 0.05,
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
	// The lit top edge is the mode's primary ink, so it keeps the slate tint like every level.
	const ink = mode === "dark-1" ? find(color, mode, "content", "ink", "primary").hex : undefined;

	const group: TokenGroup = { $type: "shadow" };
	for (const [name, r] of Object.entries(RECIPE)) {
		const layer = (l: Layer) => ({
			color: dtcg(color, baseHex, full * l.share),
			offsetX: px(0),
			offsetY: px(l.y),
			blur: px(l.blur),
			spread: px(0),
		});
		const value: object[] = [layer(r.contact), layer(r.ambient)];
		let edge = "";
		if (ink) {
			value.unshift({
				color: dtcg(color, ink, r.edge),
				offsetX: px(0),
				offsetY: px(1),
				blur: px(0),
				spread: px(0),
				inset: true,
			});
			edge = ` Lit top edge: inset 0 1 0, primary ink at ${r.edge}, an absolute alpha (the kit's white edge).`;
		}
		group[name] = proposed(
			value,
			LEVELS,
			`Overlay slate shadow (full strength ${full} in ${mode}). Contact 0 ${r.contact.y} ${r.contact.blur} at ${r.contact.share} of full strength, ambient 0 ${r.ambient.y} ${r.ambient.blur} at ${r.ambient.share}. Geometry and shares from the kit's light shadows normalized by light's full strength; one recipe in both modes, the alpha makes dark heavier.${edge}`,
		);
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
