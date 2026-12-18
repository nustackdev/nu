// Shape: the radius scale, the corner curve, line weights and the focus outline geometry.

import type { FoundationTokens, TokenGroup } from "../types.ts";
import { locked, proposed, px, ref, rem } from "./make.ts";

const RADIUS = "02-foundations/04-shape/01-radius.md";
const CORNERS = "02-foundations/04-shape/02-corners.md";
const LINES = "02-foundations/04-shape/03-lines.md";

// Named in the control size words where a step serves controls (sm, md), by tier above.
const SCALE: [string, number, string][] = [
	["none", 0, "anything that tiles or touches an edge"],
	["2xs", 2, "data marks under 12px: heatmap cells, legend swatches"],
	["xs", 5, "16px marks: checkbox, kbd"],
	["sm", 6, "xs and sm controls, badges, tags, tooltips"],
	["md", 8, "md and lg controls: buttons, inputs, selects, tabs, menu items"],
	["lg", 12, "boxes: cards, panels, menus, popovers, toasts, table frames, code blocks"],
	["xl", 16, "windows: dialogs, sheets, drawers, the command palette"],
	["2xl", 24, "brand panels: color fields, hero frames, large media"],
];

const radius: TokenGroup = { $type: "dimension" };
for (const [name, value, use] of SCALE) {
	radius[name] = locked(rem(value), RADIUS, { description: `${value}px, ${use}` });
}
radius.full = proposed(
	px(9999),
	RADIUS,
	"full rounding is half the short side; a radius larger than any element clamps to exactly that, so one value serves every size. Circles, round-thumb tracks and thin bars only",
);

const base: TokenGroup = {
	radius,
	corner: {
		exponent: locked(5, CORNERS, {
			type: "number",
			description:
				"superellipse exponent of every scale corner, the mark's curve. Full rounding stays circular",
		}),
	},
	// px on purpose: lines are 1 CSS px on every display and never scale.
	stroke: {
		$type: "dimension",
		hairline: locked(px(1), LINES, {
			description: "every structural line: borders, dividers, control edges, table rules",
		}),
		state: locked(px(2), LINES, {
			description: "state only: focus ring, selected outline, drop target, active tab underline",
		}),
	},
	focus: {
		$type: "dimension",
		width: locked(ref("stroke.state"), LINES, { description: "2px outline" }),
		offset: locked(px(2), LINES, { description: "2px offset, following the element's corner" }),
	},
};

export const shape: FoundationTokens = { name: "shape", base };
