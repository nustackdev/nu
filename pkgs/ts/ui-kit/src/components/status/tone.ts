// The status tone set, shared by StatusDot, StatusPill and StatusSquares.
//
// Listed in severity order, danger first: StatusSquares fills in this order
// so a problem never hides past its cap. Each component maps the tones to
// its own look; the fill colors here are the solid marks (dot, square).

export const STATUS_TONES = ["danger", "warn", "info", "ok", "neutral"] as const;

export type StatusTone = (typeof STATUS_TONES)[number];

/** A wire value as a tone; anything unknown reads as `neutral`. */
export function readStatusTone(value: unknown): StatusTone {
	return (STATUS_TONES as readonly unknown[]).includes(value) ? (value as StatusTone) : "neutral";
}

/** Solid fill per tone, for marks that carry the tone as color only. */
export const STATUS_FILL_CLASSES: Record<StatusTone, string> = {
	danger: "bg-status-danger",
	warn: "bg-status-warn",
	info: "bg-status-info",
	ok: "bg-status-ok",
	neutral: "bg-text-muted",
};
