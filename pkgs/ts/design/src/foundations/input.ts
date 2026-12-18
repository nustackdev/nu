// Input: hit targets per pointer mode and the touch gesture thresholds.
// The size steps coarse mode remaps live with space (the sizes doc owns them); text with typography.

import type { FoundationTokens, TokenGroup } from "../types.ts";
import { locked, ms, proposed, px } from "./make.ts";

const POINTER = "02-foundations/08-input/01-pointer-mode.md";
const TOUCH = "02-foundations/08-input/02-touch.md";
// The pointer doc is proposed; the 24 and 44 targets are also fixed by the accessibility baseline, which is not.
const BASELINE = "04-accessibility/01-baseline.md";

// px on purpose: WCAG states targets in CSS px, and the hit area is never drawn.
const fine: TokenGroup = {
	target: {
		$type: "dimension",
		size: locked(px(24), BASELINE, { description: "24 x 24 minimum hit target, WCAG 2.5.8 AA" }),
		gap: proposed(
			px(0),
			POINTER,
			"the doc asks that 24px circles never intersect; targets that meet 24 by size need no gap, so 0",
		),
	},
};

const coarse: TokenGroup = {
	target: {
		$type: "dimension",
		size: locked(px(44), BASELINE, { description: "44 x 44 minimum hit target, WCAG 2.5.5" }),
		gap: proposed(
			px(8),
			POINTER,
			"adjacent independent targets keep at least 8 apart, so 44 areas never overlap",
		),
	},
};

const base: TokenGroup = {
	press: {
		long: locked(ms(500), TOUCH, {
			type: "duration",
			description: "long-press opens the row's menu",
		}),
		slop: locked(px(10), TOUCH, {
			type: "dimension",
			description: "drift before a press becomes a scroll; also cancels the pressed fill",
		}),
	},
};

export const input: FoundationTokens = {
	name: "input",
	base,
	scoped: { pointer: { fine, coarse } },
};
