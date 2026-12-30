// Button looks off the wire: how a node's `variant` and `size` props name a
// softstone Button.
//
// Button (with or without an href) and an EmptyState's way out both
// draw the Button primitive, so they read its look the same way: the
// wire's `primary` is softstone's `default`, `danger` its `destructive`, and an
// unknown variant or size falls back to the default rather than to no look.

import type { ButtonProps } from "@softstone/ui";

export type ButtonVariant = NonNullable<ButtonProps["variant"]>;
export type ButtonSize = NonNullable<ButtonProps["size"]>;

/** Wire variant -> softstone Button variant. */
export const VARIANT_TO_KIT: Record<string, ButtonVariant> = {
	primary: "default",
	secondary: "secondary",
	outline: "outline",
	ghost: "ghost",
	soft: "soft",
	danger: "destructive",
	link: "link",
};

export const BUTTON_SIZES: readonly ButtonSize[] = ["xs", "sm", "md", "lg"];

/** A wire variant as a softstone one; unknown reads as the primary look. */
export function kitVariant(v: string): ButtonVariant {
	return VARIANT_TO_KIT[v] ?? "default";
}
