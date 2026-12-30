// Values off the wire, checked once for every node that takes them.

import {
	hasIcon,
	iconFor,
	STATUS_TONES,
	type StatusTone,
	type SubmitOn,
	type Tone,
} from "@softstone/ui";

/** The text tones, for a `tone` prop. */
export const TONES = [
	"primary",
	"secondary",
	"muted",
	"accent",
	"ok",
	"warn",
	"danger",
	"info",
] as const satisfies readonly Tone[];

/** The keys that can send a multi-line input, for a `submit_on` prop. */
export const SUBMIT_ON = ["shift+enter", "enter"] as const satisfies readonly SubmitOn[];

/** A status tone; anything unknown reads as `neutral`. */
export function readStatusTone(value: unknown): StatusTone {
	return (STATUS_TONES as readonly unknown[]).includes(value) ? (value as StatusTone) : "neutral";
}

/** A node's `icon`: the value when it reads, else undefined, warned once. */
export function wireIcon(value: string): string | undefined {
	if (hasIcon(value)) return value;
	// The warning is iconFor's, once per name, so a typo shows in the console.
	if (value !== "") iconFor(value);
	return undefined;
}
