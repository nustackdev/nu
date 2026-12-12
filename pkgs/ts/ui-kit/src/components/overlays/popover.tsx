// Popover primitive: anchored floating content, not focus-trapping.
// Design refs:
//   primitives.md    §Popover (parts, motion)
//   palette.md       backgrounds, borders
//   space-radius.md  §Density Popover (pad 12, radius `md`)
//   motion.md        §3 Popover (`duration-base` fade+y-shift)
//   a11y.md          §3 Popover (Esc, focus restore, no trap)
//
// In touch mode (../../lib/touch.ts) the same parts render a bottom sheet
// (../touch/bottom-sheet.tsx): the root, trigger and close map one to one, the
// content drops its placement props and fills the sheet, the arrow is gone
// and the anchor is a plain box. Callers change nothing. This is the pattern
// for every overlay in the kit: the root reads `useTouch()` once and provides
// its choice (`createTouchMode`, ./parts/behavior.tsx), every part follows
// the root.

import { Popover as PopoverPrimitive, Slot as SlotPrimitive } from "radix-ui";
import type * as React from "react";

import { floatFit, floatPlacement, floatScroll } from "../../lib/floating";
import { usePortalContainer } from "../../lib/portal";
import { useTouch } from "../../lib/touch";
import { cn } from "../../lib/utils";
import {
	BottomSheet,
	BottomSheetClose,
	BottomSheetContent,
	BottomSheetTrigger,
} from "../touch/bottom-sheet";
import { createTouchMode, touchLabel, withoutPlacement, withoutWidth } from "./parts/behavior";

const Mode = createTouchMode();

type PopoverProps = React.ComponentProps<typeof PopoverPrimitive.Root>;

function Popover({ ...props }: PopoverProps) {
	const touch = useTouch();
	if (touch) {
		const { open, defaultOpen, onOpenChange, children } = props;
		return (
			<Mode.Provider value={true}>
				<BottomSheet open={open} defaultOpen={defaultOpen} onOpenChange={onOpenChange}>
					{children}
				</BottomSheet>
			</Mode.Provider>
		);
	}
	return (
		<Mode.Provider value={false}>
			<PopoverPrimitive.Root data-slot="popover" {...props} />
		</Mode.Provider>
	);
}

function PopoverTrigger({ ...props }: React.ComponentProps<typeof PopoverPrimitive.Trigger>) {
	if (Mode.useSheet()) return <BottomSheetTrigger data-slot="popover-trigger" {...props} />;
	return <PopoverPrimitive.Trigger data-slot="popover-trigger" {...props} />;
}

function PopoverAnchor({ ...props }: React.ComponentProps<typeof PopoverPrimitive.Anchor>) {
	if (Mode.useSheet()) {
		// Nothing to anchor to: a sheet sits at the bottom. The box stays.
		const { asChild, ...rest } = props;
		const Comp = asChild ? SlotPrimitive.Slot : "div";
		return <Comp data-slot="popover-anchor" {...rest} />;
	}
	return <PopoverPrimitive.Anchor data-slot="popover-anchor" {...props} />;
}

function PopoverClose({ ...props }: React.ComponentProps<typeof PopoverPrimitive.Close>) {
	if (Mode.useSheet()) return <BottomSheetClose data-slot="popover-close" {...props} />;
	return <PopoverPrimitive.Close data-slot="popover-close" {...props} />;
}

function PopoverArrow({
	className,
	...props
}: React.ComponentProps<typeof PopoverPrimitive.Arrow>) {
	if (Mode.useSheet()) return null;
	return (
		<PopoverPrimitive.Arrow
			data-slot="popover-arrow"
			className={cn("fill-bg-elevated", className)}
			{...props}
		/>
	);
}

type PopoverContentProps = React.ComponentProps<typeof PopoverPrimitive.Content> & {
	/** Portal into this element rather than the body (or a full screen surface). */
	container?: HTMLElement | null;
};

function PopoverContent({
	className,
	align = "center",
	sideOffset = 4,
	container,
	...props
}: PopoverContentProps) {
	const sheet = Mode.useSheet();
	const portal = usePortalContainer(container);
	if (sheet) {
		// Placement means nothing at the bottom of the screen. The caller's
		// classes style the body, its width yields to the sheet's, and so does
		// a width in the style (a node's `width`).
		const { style, children, ...rest } = withoutPlacement(props);
		return (
			<BottomSheetContent
				container={portal}
				label={touchLabel("panel", rest["aria-label"])}
				bodyClassName={cn(className, "w-full max-w-none")}
				style={withoutWidth(style)}
				{...rest}
			>
				{children}
			</BottomSheetContent>
		);
	}
	return (
		<PopoverPrimitive.Portal container={portal}>
			<PopoverPrimitive.Content
				data-slot="popover-content"
				{...floatPlacement}
				align={align}
				sideOffset={sideOffset}
				className={cn(
					"z-50 w-72 p-3 outline-hidden",
					// Inside the window, scrolling what does not fit (../../lib/floating.ts).
					floatFit,
					floatScroll,
					"bg-bg-elevated text-text-primary border border-border-default rounded-md shadow-floating",
					// Motion tokens per motion.md §3 Popover.
					"data-[state=open]:animate-in data-[state=closed]:animate-out",
					"data-[state=open]:fade-in-0 data-[state=closed]:fade-out-0",
					"data-[state=open]:duration-base data-[state=closed]:duration-base",
					"data-[state=open]:ease-out data-[state=closed]:ease-in",
					// Slight y-shift per side, direction flipped so it always eases into place.
					"data-[side=top]:data-[state=open]:slide-in-from-bottom-1",
					"data-[side=bottom]:data-[state=open]:slide-in-from-top-1",
					"data-[side=left]:data-[state=open]:slide-in-from-right-1",
					"data-[side=right]:data-[state=open]:slide-in-from-left-1",
					className,
				)}
				{...props}
			/>
		</PopoverPrimitive.Portal>
	);
}

export {
	Popover,
	PopoverAnchor,
	PopoverArrow,
	PopoverClose,
	PopoverContent,
	type PopoverContentProps,
	type PopoverProps,
	PopoverTrigger,
};
