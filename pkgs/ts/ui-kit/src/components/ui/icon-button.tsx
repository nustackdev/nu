import { cva, type VariantProps } from "class-variance-authority";
import { Slot as SlotPrimitive } from "radix-ui";
import type * as React from "react";
import { controlSize } from "../../lib/recipes";
import { useTouch } from "../../lib/touch";
import { cn, ringVariants } from "../../lib/utils";
import { Tooltip, TooltipContent, TooltipTrigger } from "./tooltip";

// Square icon-only button. Shares Button's variant map but drops text sizing
// and locks side = height: 20 / 24 / 32 / 44, glyph 12 / 14 / 16 / 20. See design/primitives.md §IconButton.
// aria-label is required by the type (§a11y.md §4) so screen readers get a
// name even when the icon is the only child.
//
// `tip` puts the kit Tooltip on it, the usual way to say what a glyph does
// (`tipSide` places it, bottom by default). It composes with a menu trigger
// on the outside: `<DropdownMenuTrigger asChild><IconButton tip=... />`.
// In touch mode there is no tooltip (./tooltip.tsx), so `tip` is dropped
// and the button renders bare; its `aria-label` still names it.
const iconButtonVariants = cva(
	[
		"inline-flex items-center justify-center rounded-md",
		"cursor-default",
		// Touch: a 44px tap area around it, unseen (index.css, `nu-tap`).
		"nu-tap",
		"transition-colors duration-fast ease-out",
		"disabled:pointer-events-none disabled:opacity-50",
		"focus-visible:outline-hidden focus-visible:ring-2 focus-visible:ring-ring",
		"[&_svg]:pointer-events-none [&_svg]:shrink-0",
	].join(" "),
	{
		variants: {
			variant: {
				default:
					"bg-accent text-accent-fg border border-transparent hover:bg-accent-hover active:bg-accent-pressed",
				secondary:
					"bg-bg-elevated text-text-primary border border-border-default hover:bg-bg-elevated-hover hover:border-border-strong active:bg-bg-elevated-press",
				// Hover is the one ground step every surface shares (bg-hover).
				// Rests muted: a lone glyph needs less weight than a text label.
				ghost:
					"bg-transparent text-text-muted border border-transparent hover:bg-bg-hover hover:text-text-primary active:bg-bg-press",
				outline:
					"bg-transparent text-text-primary border border-border-default hover:bg-bg-hover hover:border-border-strong active:bg-bg-press",
				// Ghost's hover step held at rest, no border: a tile on a surface that
				// groups by fill rather than by line.
				soft: "bg-bg-hover text-text-muted border border-transparent hover:bg-bg-press hover:text-text-primary active:bg-bg-press-strong",
				destructive:
					"bg-status-danger-solid text-text-inverse border border-transparent hover:bg-status-danger-solid-hover active:bg-status-danger-solid-pressed",
				// kept for parity with Button; primitives.md discourages link
				// styling on icon-only surfaces (no text to underline).
				link: "bg-transparent text-accent-text border border-transparent hover:opacity-80",
			},
			size: {
				xs: `${controlSize.square.xs} rounded-sm [&_svg]:size-3`,
				sm: `${controlSize.square.sm} [&_svg]:size-3.5`,
				md: `${controlSize.square.md} [&_svg]:size-4`,
				lg: `${controlSize.square.lg} [&_svg]:size-5`,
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

export interface IconButtonProps
	extends React.ComponentProps<"button">,
		VariantProps<typeof iconButtonVariants> {
	asChild?: boolean;
	"aria-label": string;
	/** A tooltip, the kit's, on hover and focus. */
	tip?: React.ReactNode;
	tipSide?: React.ComponentProps<typeof TooltipContent>["side"];
}

export function IconButton({
	className,
	variant,
	size,
	ring,
	asChild = false,
	tip,
	tipSide = "bottom",
	type = "button",
	...props
}: IconButtonProps) {
	const touch = useTouch();
	const Comp = asChild ? SlotPrimitive.Root : "button";
	// "button" unless told otherwise, like Button: inside a form it never submits by accident.
	const button = (
		<Comp
			data-slot="icon-button"
			className={cn(iconButtonVariants({ variant, size, ring, className }))}
			type={asChild ? undefined : type}
			{...props}
		/>
	);
	if (tip === undefined || tip === null || touch) return button;
	return (
		<Tooltip>
			<TooltipTrigger asChild>{button}</TooltipTrigger>
			<TooltipContent side={tipSide}>{tip}</TooltipContent>
		</Tooltip>
	);
}

export { iconButtonVariants };
