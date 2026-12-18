// Space: the spacing steps, the control and row sizes (remapped by pointer mode) and the layout widths.

import type { FoundationTokens, TokenGroup } from "../types.ts";
import { locked, proposed, px, ref, rem } from "./make.ts";

const SPACING = "02-foundations/03-space/01-spacing.md";
const SIZES = "02-foundations/03-space/02-sizes.md";
const LAYOUT = "02-foundations/03-space/03-layout.md";
const SCALE = "02-foundations/02-typography/02-scale.md";
const RADIUS = "02-foundations/04-shape/01-radius.md";
const GLYPHS = "02-foundations/06-iconography/02-glyphs.md";
const POINTER = "02-foundations/08-input/01-pointer-mode.md";

const SPACE_TIERS: [number[], string][] = [
	[[2, 6, 10], "half step, inside a control only: pad-y, pad-x, icon to label"],
	[[4], "inside a control: tightest gap, chip padding"],
	[[8, 12], "inside a component: small groups, row padding, form row gap"],
	[[16], "component: card padding, dialog sections, small-screen keyline"],
	[[20, 24], "between components: section gap in a panel, dialog body"],
	[[32, 40, 48], "page: gutters, large section breaks"],
	[[64, 80, 96], "brand surfaces: gaps between sections"],
];

const spaceSteps: TokenGroup = {
	$type: "dimension",
	// 1 stays px: it is a hairline gap, 1 CSS px on every display.
	"1": locked(px(1), SPACING, {
		description: "only the gap that keeps two adjacent fills apart",
	}),
};
for (const n of SPACE_TIERS.flatMap(([steps]) => steps).sort((a, b) => a - b)) {
	const tier = SPACE_TIERS.find(([steps]) => steps.includes(n))?.[1] ?? "";
	spaceSteps[String(n)] = locked(rem(n), SPACING, { description: `${n}px, ${tier}` });
}

const STEPS = ["xs", "sm", "md", "lg"] as const;

/** One control step as fine mode draws it. */
const FINE = {
	xs: { height: 20, padX: 6, glyph: "xs", label: "xs", radius: "sm", gap: 4 },
	sm: { height: 24, padX: 8, glyph: "sm", label: "sm", radius: "sm", gap: 8 },
	md: { height: 32, padX: 10, glyph: "md", label: "lg", radius: "md", gap: 8 },
	lg: { height: 44, padX: 12, glyph: "lg", label: "xl", radius: "md", gap: 8 },
} as const;

function fineStep(step: (typeof STEPS)[number]): TokenGroup {
	const s = FINE[step];
	const g: TokenGroup = {
		height: locked(rem(s.height), SIZES, { type: "dimension", description: `${s.height}px` }),
		"pad-x":
			step === "xs"
				? proposed(
						rem(s.padX),
						SIZES,
						"6px. The doc gives field side padding only for sm, md, lg (8, 10, 12); xs takes the next spacing step down, a half step allowed inside a control",
						{ type: "dimension" },
					)
				: locked(rem(s.padX), SIZES, {
						type: "dimension",
						description: `${s.padX}px, a field's side padding at ${step}`,
					}),
		glyph: locked(ref(`icon.${s.glyph}`), GLYPHS, {
			type: "dimension",
			description: "a control of size X holds a glyph of size X",
		}),
		gap: locked(rem(s.gap), GLYPHS, {
			type: "dimension",
			description: `icon to label, ${s.gap}px (4 at xs, 8 at sm and up)`,
		}),
		radius: locked(ref(`radius.${s.radius}`), RADIUS, {
			type: "dimension",
			description: `radius follows height: ${s.height}px takes ${s.height < 28 ? 6 : 8}`,
		}),
	};
	if (step === "md") {
		g.label = locked(ref("text.lg"), SCALE, {
			type: "dimension",
			description: "the control role: lg (14) at the default control size",
		});
	} else if (step === "lg") {
		g.label = proposed(
			ref("text.xl"),
			POINTER,
			"16, the lg label every step takes on touch; the sizes doc fixes only the lg height",
			{ type: "dimension" },
		);
	} else {
		g.label = proposed(
			ref(`text.${s.label}`),
			GLYPHS,
			`${step === "xs" ? 11 : 12}px. The docs fix the label only at md (14) and lg (16); xs and sm take the text the glyph doc pairs with their glyph size`,
			{ type: "dimension" },
		);
	}
	return g;
}

// Coarse mode: every step takes the lg values (44 height, lg padding, 20 glyph, 16 label). Proposed while the
// pointer doc is.
function coarseStep(): TokenGroup {
	const why = "every step takes the lg values on touch";
	return {
		height: proposed(rem(44), POINTER, `44px, ${why}`, { type: "dimension" }),
		"pad-x": proposed(rem(12), POINTER, `12px, ${why}`, { type: "dimension" }),
		glyph: proposed(ref("icon.lg"), POINTER, `20px, ${why}`, { type: "dimension" }),
		label: proposed(ref("text.xl"), POINTER, `16px, ${why}`, { type: "dimension" }),
		gap: locked(rem(8), GLYPHS, {
			type: "dimension",
			description: "8px, the lg gap; the glyph doc gives 8 at sm and up",
		}),
		radius: locked(ref("radius.md"), RADIUS, {
			type: "dimension",
			description: "radius follows the rendered height: 44 takes 8",
		}),
	};
}

const ROWS = {
	compact: [24, "compact tables, dense lists"],
	default: [28, "trees, tables, menus; a row height, never a control height"],
	roomy: [32, "rows that host controls or wrapping content"],
} as const;

const fineRows: TokenGroup = { $type: "dimension" };
const coarseRows: TokenGroup = { $type: "dimension" };
for (const [name, [h, use]] of Object.entries(ROWS)) {
	fineRows[name] = locked(rem(h), SIZES, { description: `${h}px, ${use}` });
	coarseRows[name] = proposed(
		rem(44),
		POINTER,
		"44px. Interactive rows go to 44 on touch; dense table and log rows are an open item, so every row step follows the interactive rule until it is decided",
	);
}

const fine: TokenGroup = { size: {}, row: fineRows };
const coarse: TokenGroup = { size: {}, row: coarseRows };
for (const step of STEPS) {
	(fine.size as TokenGroup)[step] = fineStep(step);
	(coarse.size as TokenGroup)[step] = coarseStep();
}

const WIDTHS = {
	form: [480, "single-column forms, settings"],
	stack: [560, "the width placed layouts stack below, not a page width"],
	prose: [640, "reading pages, docs body"],
	panel: [960, "side panels, detail views"],
	main: [1200, "a site's main column, a centered page"],
	dashboard: [1400, "wide tools, dashboards, brand scenes"],
	measure: [592, "running text at the reading size, about 75 characters"],
} as const;

// The layout doc's last row, full (100%), is not a token: a DTCG dimension holds px or rem only, and every
// output already has it (width: 100%, Tailwind's w-full and max-w-full).
const width: TokenGroup = {
	$type: "dimension",
	$description:
		"content width caps; full (100%, edge to edge canvases and split views) is width: 100%, not a token",
};
for (const [name, [w, use]] of Object.entries(WIDTHS)) {
	width[name] = locked(rem(w), LAYOUT, { description: `${w}px cap, ${use}` });
}

const base: TokenGroup = {
	space: spaceSteps,
	row: {
		$type: "dimension",
		touch: locked(rem(44), SIZES, { description: "44px, rows of a touch surface" }),
		gap: locked(px(1), SIZES, {
			description: "at least 1px between stacked rows, so two filled rows never merge",
		}),
	},
	width,
	layout: {
		$type: "dimension",
		keyline: locked(ref("space.16"), LAYOUT, {
			description: "small-screen keyline, 16 from each side",
		}),
		edge: locked(ref("space.8"), LAYOUT, {
			description: "clearance floating content keeps from the window edges",
		}),
		gutter: {
			sm: locked(ref("space.16"), LAYOUT, { description: "page gutter below a 768 container" }),
			md: locked(ref("space.32"), LAYOUT, { description: "page gutter from a 768 container" }),
			lg: locked(ref("space.48"), LAYOUT, { description: "page gutter from a 1024 container" }),
		},
	},
};

export const space: FoundationTokens = {
	name: "space",
	base,
	scoped: { pointer: { fine, coarse } },
};
