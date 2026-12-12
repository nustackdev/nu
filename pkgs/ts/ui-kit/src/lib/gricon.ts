// Gricon: a generated icon. An abstract geometric mark drawn from a seed, the
// same seed always the same mark, for a thing that has no icon of its own.
// Drawn by the kit Icon for a "gricon:<seed>" value (../components/media/icon.tsx).
// Design refs:
//   palette.md       text tiers (a gricon keeps its own colors, like an emoji)
//
// The drawing is jdenticon's (MIT): its shapes and its colors, hashed from
// the seed. It is drawn at the pixel size it shows at, so the shapes land on
// whole pixels and stay crisp at 16.
//
// The config is tuned for both themes: mid lightness, so neither the light
// nor the dark ground swallows a shape (yellow stays readable on light, gray
// on dark), and almost no pad, so a small mark still reads as shapes.

import { type JdenticonConfig, toSvg } from "jdenticon";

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

/** The shapes inside the svg, for an svg element of the caller's own. */
export function griconShapes(seed: string, size = 16): string {
	const svg = griconSvg(seed, size);
	return svg.slice(svg.indexOf(">") + 1, svg.lastIndexOf("</svg>"));
}
