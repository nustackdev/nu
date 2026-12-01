import { cva, type VariantProps } from "class-variance-authority";
import { Toggle as TogglePrimitive } from "radix-ui";
import type * as React from "react";
import { controlSize } from "../../lib/recipes";
import { cn, ringVariants } from "../../lib/utils";

// Two-state on/off button. Radix's Toggle exposes `data-state="on|off"` so
// the styling attaches through variant selectors (design/primitives.md
// §Toggle + motion.md §3 Toggle). Sizes track IconButton so a toolbar can
// mix them without row wobble.
const toggleVariants = cva(
	[
		"inline-flex items-center justify-center gap-2 whitespace-nowrap rounded-md font-medium",
		"cursor-default",
		// Touch: a 44px tap area around it, unseen (index.css, `nu-tap`).
		"nu-tap",
		"transition-colors duration-fast ease-out",
		"disabled:pointer-events-none disabled:opacity-50",
		"focus-visible:outline-hidden focus-visible:ring-2 focus-visible:ring-ring",
		"[&_svg]:pointer-events-none [&_svg]:shrink-0",
		"text-text-secondary hover:bg-bg-hover hover:text-text-primary active:bg-bg-press",
		"data-[state=on]:bg-bg-press data-[state=on]:text-text-primary",
	].join(" "),
	{
		variants: {
			variant: {
				default: "bg-transparent border border-transparent",
				outline:
					"bg-transparent border border-border-default hover:border-border-strong",
			},
			size: {
				sm: `${controlSize.height.sm} min-w-6 px-1.5 text-sm [&_svg]:size-3.5`,
				md: `${controlSize.height.md} min-w-8 px-2 text-lg [&_svg]:size-4`,
				lg: `${controlSize.height.lg} min-w-11 px-3 text-xl [&_svg]:size-5`,
			},
			ring: ringVariants,
		},
		defaultVariants: {
			variant: "default",
			size: "md",
			ring: "offset",
		},
	},
);

export interface ToggleProps
	extends React.ComponentPropsWithoutRef<typeof TogglePrimitive.Root>,
		VariantProps<typeof toggleVariants> {}

export function Toggle({
	className,
	variant,
	size,
	ring,
	...props
}: ToggleProps) {
	return (
		<TogglePrimitive.Root
			data-slot="toggle"
			className={cn(toggleVariants({ variant, size, ring, className }))}
			{...props}
		/>
	);
}

export { toggleVariants };
