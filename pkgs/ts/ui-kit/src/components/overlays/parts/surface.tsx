// Overlay surface parts: the frame of any overlay. Internal to the kit.
// Design refs:
//   primitives.md    §Dialog, §Sheet (header, footer, close)
//   motion.md        §3 (scrim fades with its surface)
//
// One copy each of what Dialog, Drawer, BottomSheet and CommandPalette used to
// draw on their own: header, title, title box, description, footer, corner
// close, scrim. Built on Radix Dialog's parts, which name and describe any
// Radix Dialog root: the dialog and the drawer, and the bottom sheet too
// (vaul is a Radix Dialog underneath, the same package). Each surface passes
// its own `data-slot`, so its parts stay findable by family.
//
// The footer has one order: actions in source order, the main one last. In a
// row the main one sits at the right; stacked (a phone, a narrow window) the
// column is reversed, so the main one sits on top, nearest the content.

import { X } from "lucide-react";
import { Dialog as DialogPrimitive } from "radix-ui";
import type * as React from "react";

import { cn } from "../../../lib/utils";
import { IconButton } from "../../actions/icon-button";

type Slot = { slot?: string };

export function Header({ className, slot, ...props }: React.HTMLAttributes<HTMLDivElement> & Slot) {
	return (
		<div
			data-slot={slot}
			className={cn("flex min-w-0 flex-col gap-1.5 text-left", className)}
			{...props}
		/>
	);
}

const titleSizes = {
	/** A dialog's or a drawer's title. */
	lg: "text-2xl",
	/** A bottom sheet's own title, over a list. */
	md: "text-lg",
} as const;

export function Title({
	className,
	slot,
	size = "lg",
	...props
}: React.ComponentProps<typeof DialogPrimitive.Title> & Slot & { size?: keyof typeof titleSizes }) {
	return (
		<DialogPrimitive.Title
			data-slot={slot}
			className={cn("font-semibold leading-tight text-text-primary", titleSizes[size], className)}
			{...props}
		/>
	);
}

/**
 * The title as a plain box the caller fills: a header line made of other parts
 * (an icon, a name, a badge) in place of a string. Still Radix's Title, so the
 * surface is named by its text, but it brings no type of its own, and it takes
 * the width while letting its content shrink.
 */
export function TitleBox({
	className,
	slot,
	...props
}: React.HTMLAttributes<HTMLDivElement> & Slot) {
	return (
		<DialogPrimitive.Title asChild>
			<div data-slot={slot} className={cn("min-w-0", className)} {...props} />
		</DialogPrimitive.Title>
	);
}

export function Description({
	className,
	slot,
	...props
}: React.ComponentProps<typeof DialogPrimitive.Description> & Slot) {
	return (
		<DialogPrimitive.Description
			data-slot={slot}
			className={cn("text-sm text-text-secondary", className)}
			{...props}
		/>
	);
}

/**
 * Actions in source order, the main one last. `stacked`: full width in a
 * column, the main one on top. Otherwise a row from the `sm` width up, the
 * main one at the right, and the same stacked column under it.
 */
export function Footer({
	className,
	slot,
	stacked,
	...props
}: React.HTMLAttributes<HTMLDivElement> & Slot & { stacked?: boolean }) {
	return (
		<div
			data-slot={slot}
			className={cn(
				"flex flex-col-reverse gap-2",
				stacked ? "[&>*]:w-full" : "sm:flex-row sm:justify-end",
				className,
			)}
			{...props}
		/>
	);
}

/**
 * The corner close: a kit IconButton like every other icon-only control (a
 * box, a hover wash, the inset ring), closing the Radix Dialog around it.
 */
export function Close({
	className,
	slot,
	size = "sm",
}: Slot & { className?: string; size?: "sm" | "md" }) {
	return (
		<DialogPrimitive.Close asChild>
			<IconButton
				data-slot={slot}
				variant="ghost"
				size={size}
				ring="inset"
				aria-label="Close"
				className={cn("absolute right-4 top-4", className)}
			>
				<X />
			</IconButton>
		</DialogPrimitive.Close>
	);
}

const scrimSpeeds = {
	base: "data-[state=open]:duration-base data-[state=closed]:duration-base",
	slow: "data-[state=open]:duration-slow data-[state=closed]:duration-slow",
} as const;

/** The scrim at rest: the dimmed page. A surface with motion of its own (vaul) takes this. */
export const scrimBaseClasses = "fixed inset-0 z-50 bg-bg-overlay";

/** The scrim's look, fading in and out with its surface's step. */
export function scrimClasses(speed: keyof typeof scrimSpeeds = "slow"): string {
	return cn(
		scrimBaseClasses,
		"data-[state=open]:animate-in data-[state=closed]:animate-out",
		"data-[state=open]:fade-in-0 data-[state=closed]:fade-out-0",
		"data-[state=open]:ease-out data-[state=closed]:ease-in",
		scrimSpeeds[speed],
	);
}

/** The dimmed page under a modal surface. */
export function Scrim({
	className,
	slot,
	speed = "slow",
	...props
}: React.ComponentProps<typeof DialogPrimitive.Overlay> &
	Slot & { speed?: keyof typeof scrimSpeeds }) {
	return (
		<DialogPrimitive.Overlay
			data-slot={slot}
			className={cn(scrimClasses(speed), className)}
			{...props}
		/>
	);
}
