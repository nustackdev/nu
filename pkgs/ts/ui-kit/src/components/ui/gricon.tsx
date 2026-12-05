// Gricon: a generated icon. An abstract geometric mark drawn from a seed, the
// same seed always the same mark, for a thing that has no icon of its own.
// Design refs:
//   palette.md       text tiers (a gricon keeps its own colors, like an emoji)
//
// The drawing is jdenticon's (MIT): its shapes and its colors, hashed from
// the seed. It is drawn as inline svg at the pixel size it shows at, so the
// shapes land on whole pixels and stay crisp at 16. `size` is that pixel
// size; 16, 20 and 24 sit with the kit's other icons. A size class in
// `className` sets a different box and scales the drawing into it.
//
// The config is tuned for both themes: mid lightness, so neither the light
// nor the dark ground swallows a shape (yellow stays readable on light, gray
// on dark), and almost no pad, so a small mark still reads as shapes.
//
// Decorative unless `label` is set: the text beside it usually names the thing.

import { type JdenticonConfig, toSvg } from "jdenticon";
import type * as React from "react";

import { cn } from "../../lib/utils";

/** The jdenticon config every gricon draws with. */
export const GRICON_CONFIG: JdenticonConfig = {
	lightness: { color: [0.4, 0.62], grayscale: [0.45, 0.6] },
	saturation: { color: 0.65, grayscale: 0.08 },
	// No pad at 16 (the whole box: a 12 mark reads as noise), 1px at 20 and 24.
	padding: 0.03,
	backColor: "#0000",
};

// Seeds repeat (a sidebar draws the same plane in several places), so keep
// each drawing. Bounded: a long session never grows it past this.
const MAX_CACHED = 1000;
const drawn = new Map<string, string>();

/** The svg markup for `seed` at `size` px. Pure: same seed and size, same markup. */
export function griconSvg(seed: string, size = 16): string {
	const key = `${size}|${seed}`;
	let svg = drawn.get(key);
	if (svg === undefined) {
		svg = toSvg(seed, size, GRICON_CONFIG);
		if (drawn.size >= MAX_CACHED) drawn.clear();
		drawn.set(key, svg);
	}
	return svg;
}

export interface GriconProps
	extends Omit<React.HTMLAttributes<HTMLSpanElement>, "children" | "dangerouslySetInnerHTML"> {
	/** What the mark is drawn from. Any string; "" draws too. */
	seed: string;
	/** The pixel size it is drawn at. */
	size?: number;
	/** What a screen reader calls it. Unset, the mark is decorative. */
	label?: string;
	className?: string;
	ref?: React.Ref<HTMLElement & SVGSVGElement>;
}

function Gricon({ seed, size = 16, label, className, style, ref, ...props }: GriconProps) {
	const a11y = label ? { role: "img", "aria-label": label } : { "aria-hidden": true };
	return (
		<span
			ref={ref}
			data-slot="gricon"
			{...a11y}
			{...props}
			// The box through a variable, so a size class in `className` still wins.
			style={{ "--gricon-size": `${size}px`, ...style } as React.CSSProperties}
			className={cn("inline-flex size-(--gricon-size) shrink-0 [&>svg]:size-full", className)}
			// Markup jdenticon draws from a hash of the seed: shapes and colors only,
			// never the seed's own text.
			// biome-ignore lint/security/noDangerouslySetInnerHtml: generated svg, no user text in it
			dangerouslySetInnerHTML={{ __html: griconSvg(seed, size) }}
		/>
	);
}

export { Gricon };
