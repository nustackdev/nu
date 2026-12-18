// Motion: the duration and easing scales, the pattern values and the holds that sit outside the scale.

import type { FoundationTokens, TokenGroup } from "../types.ts";
import { locked, ms, proposed, rem } from "./make.ts";

const RULES = "02-foundations/07-motion/01-rules.md";
const PATTERNS = "02-foundations/07-motion/02-patterns.md";

const base: TokenGroup = {
	duration: {
		$type: "duration",
		instant: locked(ms(0), RULES, { description: "state flips, press, selection" }),
		fast: locked(ms(120), RULES, {
			description: "hover, focus ring, toggles, small moves, exit of a dismissed transient",
		}),
		base: locked(ms(180), RULES, {
			description: "anchored surfaces, accordion, tab indicator, toast enter",
		}),
		slow: locked(ms(280), RULES, {
			description: "large surfaces, backdrops, chart mount, flash fades, progress fill",
		}),
	},
	ease: {
		$type: "cubicBezier",
		out: locked([0.2, 0, 0, 1], RULES, { description: "enter; moves that chase the pointer" }),
		in: locked([0.4, 0, 1, 1], RULES, { description: "exit; never on enter" }),
		"in-out": locked([0.4, 0, 0.2, 1], RULES, {
			description: "on-screen move from A to B, a sheet settling after release",
		}),
		linear: locked([0, 0, 1, 1], RULES, {
			description: "progress fill, loops. The linear curve written as a cubic bezier",
		}),
	},
	// Outside the four steps: what every transition becomes under reduced motion.
	reduced: {
		$type: "duration",
		duration: proposed(
			ms(0.01),
			RULES,
			"the doc asks for a near-zero duration, not none, so exits still complete; 0.01ms as the kit uses: under a frame, yet transition end events still fire",
		),
	},
	// Holds and delays, not transitions: they sit outside the duration scale.
	timing: {
		$type: "duration",
		"tooltip-delay": locked(ms(800), PATTERNS, { description: "tooltip open delay" }),
		"tooltip-skip": locked(ms(300), PATTERNS, {
			description: "tooltip open delay when moving between triggers",
		}),
		"skeleton-wait": locked(ms(300), PATTERNS, {
			description: "quick loads never flash a placeholder",
		}),
		"skeleton-handoff": locked(ms(150), PATTERNS, {
			description: "one skeleton hands to the next without a blank blink",
		}),
		"skeleton-pulse": locked(ms(2000), PATTERNS),
		"flash-hold": locked(ms(600), PATTERNS, { description: "the flash holds between its fades" }),
		"copy-confirm": locked(ms(1200), PATTERNS, { description: "copy confirmation" }),
		toast: locked(ms(5000), PATTERNS),
		"toast-danger": locked(ms(8000), PATTERNS, { description: "an error is read, not glanced at" }),
		"spinner-turn": locked(ms(1000), PATTERNS),
	},
	enter: {
		shift: locked(rem(4), PATTERNS, {
			type: "dimension",
			description: "4px toward the anchor, for fade and shift",
		}),
		scale: {
			$type: "number",
			anchored: locked(0.96, PATTERNS, {
				description: "fade and scale from anchor: tooltip, context menu, command palette",
			}),
			centered: locked(0.98, PATTERNS, { description: "fade and scale centered: dialog" }),
		},
	},
	drag: {
		"source-opacity": locked(0.5, PATTERNS, {
			type: "number",
			description: "the drag source stays in place, dimmed to 50%",
		}),
	},
};

export const motion: FoundationTokens = { name: "motion", base };
