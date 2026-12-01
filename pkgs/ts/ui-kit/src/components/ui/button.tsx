import { cva, type VariantProps } from "class-variance-authority";
import { Slot as SlotPrimitive } from "radix-ui";
import type * as React from "react";
import { controlSize } from "../../lib/recipes";
import { cn, ringVariants } from "../../lib/utils";
import { Spinner } from "./spinner";

// Base + variants per design/primitives.md §Button.
// Motion tokens: transition-colors duration-fast ease-out (motion.md §3).
// Focus ring: 2px ring-ring, 2px offset from bg-canvas or inset (`ring`, a11y.md §1).
// Sizes: 24 / 32 / 44 row heights off the kit's one control scale
// (lib/recipes.ts, space-radius.md §4 Button), plus a 20px `xs` for controls
// tucked inside a dense row (a tree's fold chevron). lg is the touch size:
// 44 tall, 16px text, 20px glyph.
const buttonVariants = cva(
	[
		"inline-flex items-center justify-center gap-2 whitespace-nowrap rounded-md font-medium",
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
				ghost:
					"bg-transparent text-text-secondary border border-transparent hover:bg-bg-hover hover:text-text-primary active:bg-bg-press",
				outline:
					"bg-transparent text-text-primary border border-border-default hover:bg-bg-hover hover:border-border-strong active:bg-bg-press",
				// Ghost's hover step held at rest, no border.
				soft: "bg-bg-hover text-text-secondary border border-transparent hover:bg-bg-press hover:text-text-primary active:bg-bg-press-strong",
				destructive:
					"bg-status-danger-solid text-text-inverse border border-transparent hover:bg-status-danger-solid-hover active:bg-status-danger-solid-pressed",
				// `link` ignores size (per primitives.md); pad + height zeroed so
				// it inlines with the surrounding text.
				link: "bg-transparent text-accent-text border border-transparent underline-offset-4 hover:underline p-0 h-auto",
			},
			size: {
				xs: `${controlSize.height.xs} px-1.5 text-xs gap-1 [&_svg]:size-3.5`,
				sm: `${controlSize.height.sm} px-2 py-1 text-sm [&_svg]:size-3.5`,
				md: `${controlSize.height.md} px-3 py-1.5 text-lg [&_svg]:size-4`,
				lg: `${controlSize.height.lg} px-5 py-2 text-xl [&_svg]:size-5`,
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

export interface ButtonProps
	extends React.ComponentProps<"button">,
		VariantProps<typeof buttonVariants> {
	asChild?: boolean;
	/** A spinner in place of the icon, `aria-busy`, and no clicks until it clears. */
	loading?: boolean;
}

// No forwardRef: React 19 passes `ref` as a normal prop through Slot / <button>.
//
// `type` defaults to "button", not the HTML "submit": a button inside a form
// submits only when it says so (`type="submit"`), so a Cancel never does.
export function Button({
	className,
	variant,
	size,
	ring,
	asChild = false,
	loading = false,
	type = "button",
	disabled,
	children,
	...props
}: ButtonProps) {
	const Comp = asChild ? SlotPrimitive.Root : "button";
	return (
		<Comp
			data-slot="button"
			className={cn(buttonVariants({ variant, size, ring, className }))}
			type={asChild ? undefined : type}
			disabled={disabled || loading || undefined}
			aria-busy={loading || undefined}
			{...props}
		>
			{loading && !asChild ? (
				<>
					<Spinner size="sm" label="Working" className="text-current" />
					<Slottable>{children}</Slottable>
				</>
			) : (
				children
			)}
		</Comp>
	);
}

// While loading the spinner takes the place of a leading icon: an svg child
// would sit beside it, so the button hides its own svgs and keeps the label.
function Slottable({ children }: { children: React.ReactNode }) {
	return <span className="contents [&>svg]:hidden">{children}</span>;
}

export { buttonVariants };
