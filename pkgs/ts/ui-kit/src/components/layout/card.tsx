// Card primitive. Bounded surface with optional header/footer/action.
// Design refs:
//   primitives.md    §Card (compound parts, variants, sizes, states)
//   palette.md       backgrounds, borders
//   space-radius.md  §Density Card (pad 12 / 16 / 24, gap 8 / 12 / 16)
//   motion.md        §3 Button hover row (interactive borrows the same fast+ease-out)
//   a11y.md          §1 focus-ring for interactive variant
//
// One surface for content and for controls. `density` picks the ladder:
// `comfortable` (default) hosts content, an article; `compact` hosts controls
// (an inspector, sidebar filters, a toolbar): pad and gap one step tighter
// (pad 8 / 12 / 16) and a smaller title. `CardHeader sticky` pins the header
// to the top of a scroll container while the body scrolls.

import { cva, type VariantProps } from "class-variance-authority";
import { Slot as SlotPrimitive } from "radix-ui";
import type * as React from "react";

import { cn } from "../../lib/utils";

const cardVariants = cva(
	["flex flex-col rounded-lg", "transition-colors duration-fast ease-out"].join(" "),
	{
		variants: {
			variant: {
				default: "bg-bg-surface border border-border-default",
				elevated: "bg-bg-elevated border border-border-default shadow-raised",
				sunken: "bg-bg-sunken border border-transparent",
				outline: "bg-transparent border border-border-default",
				// No border and no fill: a group with the card's pad and parts.
				plain: "bg-transparent border border-transparent",
				// Soft washes, each with its own line: a callout, a highlight.
				accent: "bg-accent-2-wash border border-accent-2-line",
				brand: "bg-accent-soft border border-accent-line",
			},
			// The gap between children comes from the size and density pair below.
			size: { sm: "", md: "", lg: "" },
			density: {
				comfortable: "[--card-title:var(--text-lg)]",
				compact: "[--card-title:var(--text-base)]",
			},
			interactive: {
				true: ["cursor-default", "hover:border-border-strong", "focus-ring"].join(" "),
				false: "",
			},
		},
		compoundVariants: [
			// space-radius §Density Card: 8 / 12 / 16, one step tighter when compact.
			{ density: "comfortable", size: "sm", className: "gap-2" },
			{ density: "comfortable", size: "md", className: "gap-3" },
			{ density: "comfortable", size: "lg", className: "gap-4" },
			{ density: "compact", size: "sm", className: "gap-1.5" },
			{ density: "compact", size: "md", className: "gap-2" },
			{ density: "compact", size: "lg", className: "gap-3" },
		],
		defaultVariants: {
			variant: "default",
			size: "md",
			density: "comfortable",
			interactive: false,
		},
	},
);

// Header / Content / Footer inherit the outer pad through a CSS var so we can
// swap px in Header + Footer without redeclaring size logic.
const cardPadClasses = {
	comfortable: {
		sm: "[--card-pad:0.75rem]", // 12
		md: "[--card-pad:1rem]", // 16
		lg: "[--card-pad:1.5rem]", // 24
	},
	compact: {
		sm: "[--card-pad:0.5rem]", // 8
		md: "[--card-pad:0.75rem]", // 12
		lg: "[--card-pad:1rem]", // 16
	},
} as const;

export interface CardProps
	extends React.HTMLAttributes<HTMLDivElement>,
		VariantProps<typeof cardVariants> {
	asChild?: boolean;
}

export function Card({
	className,
	variant,
	size,
	density,
	interactive,
	asChild = false,
	...props
}: CardProps) {
	const Comp = asChild ? SlotPrimitive.Root : "div";
	const padClasses = cardPadClasses[density ?? "comfortable"][size ?? "md"];
	return (
		<Comp
			data-slot="card"
			data-size={size ?? "md"}
			data-density={density ?? "comfortable"}
			className={cn(cardVariants({ variant, size, density, interactive }), padClasses, className)}
			{...props}
		/>
	);
}

export interface CardHeaderProps extends React.HTMLAttributes<HTMLDivElement> {
	/** Pins the header to the top of a scroll container while the body scrolls. */
	sticky?: boolean;
}

// Header uses a two-column grid when a `CardAction` sits inside it, so the
// action rides top-right without extra flex plumbing at the call site.
export function CardHeader({ className, sticky = false, ...props }: CardHeaderProps) {
	return (
		<div
			data-slot="card-header"
			className={cn(
				"grid auto-rows-min items-start gap-1",
				"has-[[data-slot=card-action]]:grid-cols-[1fr_auto]",
				"px-[var(--card-pad)] pt-[var(--card-pad)]",
				sticky && "sticky top-0 z-10 bg-inherit border-b border-border-subtle pb-[var(--card-pad)]",
				className,
			)}
			{...props}
		/>
	);
}

export function CardTitle({ className, ...props }: React.HTMLAttributes<HTMLHeadingElement>) {
	return (
		<h3
			data-slot="card-title"
			className={cn(
				"text-[length:var(--card-title)] font-semibold leading-none text-text-primary",
				className,
			)}
			{...props}
		/>
	);
}

export function CardDescription({
	className,
	...props
}: React.HTMLAttributes<HTMLParagraphElement>) {
	return (
		<p
			data-slot="card-description"
			className={cn("text-sm text-text-secondary", className)}
			{...props}
		/>
	);
}

// Right-rail slot inside CardHeader. Kept as its own component so the
// `has-[[data-slot=card-action]]` selector on CardHeader picks it up.
export function CardAction({ className, ...props }: React.HTMLAttributes<HTMLDivElement>) {
	return (
		<div
			data-slot="card-action"
			className={cn("col-start-2 row-span-2 row-start-1 self-start justify-self-end", className)}
			{...props}
		/>
	);
}

export function CardContent({ className, ...props }: React.HTMLAttributes<HTMLDivElement>) {
	return (
		<div data-slot="card-content" className={cn("px-[var(--card-pad)]", className)} {...props} />
	);
}

export function CardFooter({ className, ...props }: React.HTMLAttributes<HTMLDivElement>) {
	return (
		<div
			data-slot="card-footer"
			className={cn(
				"flex items-center gap-2",
				"px-[var(--card-pad)] pb-[var(--card-pad)]",
				className,
			)}
			{...props}
		/>
	);
}

export { cardVariants };
