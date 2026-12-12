// Dialog primitive: modal surface with backdrop scrim, focus-trap, Esc-to-close.
// Design refs:
//   primitives.md    §Dialog (parts, sizes, states)
//   palette.md       backgrounds (`bg-bg-elevated`, `bg-bg-overlay`)
//   space-radius.md  §Density Dialog (pad 24, radius `lg`)
//   motion.md        §3 Dialog (overlay + content: `duration-slow` fade+scale)
//   a11y.md          §3 Dialog (focus trap, Esc, focus restore)
//
// In touch mode (../../lib/touch.ts) a dialog is a bottom sheet
// (../touch/bottom-sheet.tsx), the popover pattern (./popover.tsx): the root,
// trigger, close, title and description map one to one, the content fills
// the sheet and drops its width, the corner close icon is gone (the sheet
// drags down, and a tap outside or back closes it), and the footer stacks
// its actions full width, the main one first. A dialog that already covers
// the window, like the image viewer's full view, opts out with
// `sheet={false}` and stays a dialog. The root decides and its parts follow
// it (`createTouchMode`, ./parts/behavior.tsx). Header, title, description,
// footer, close and scrim are the shared surface parts (./parts/surface.tsx).

import { Dialog as DialogPrimitive } from "radix-ui";
import type * as React from "react";

import { usePortalContainer } from "../../lib/portal";
import { useTouch } from "../../lib/touch";
import { cn } from "../../lib/utils";
import {
	BottomSheet,
	BottomSheetClose,
	BottomSheetContent,
	BottomSheetTrigger,
} from "../touch/bottom-sheet";
import { createTouchMode, lengthCss, withoutWidth } from "./parts/behavior";
import * as Surface from "./parts/surface";

// `width` caps the content (512px unless set: a number is px, text any CSS
// length) and stays fluid under it, so the dialog fits a narrow window; the
// content decides height and scroll. The wire's word, as on the Dialog node.
const dialogContentClasses = [
	// One column that may shrink below its content, so a long one-line
	// title cuts instead of widening the dialog past its max width.
	"fixed left-1/2 top-1/2 z-50 grid w-full max-w-lg grid-cols-[minmax(0,1fr)] -translate-x-1/2 -translate-y-1/2 gap-4",
	"bg-bg-elevated text-text-primary border border-border-default rounded-lg shadow-modal",
	"p-6",
	// Motion tokens per motion.md §3 Dialog.
	"data-[state=open]:animate-in data-[state=closed]:animate-out",
	"data-[state=open]:fade-in-0 data-[state=closed]:fade-out-0",
	"data-[state=open]:zoom-in-95 data-[state=closed]:zoom-out-95",
	"data-[state=open]:duration-slow data-[state=closed]:duration-slow",
	"data-[state=open]:ease-out data-[state=closed]:ease-in",
].join(" ");

const Mode = createTouchMode();

export interface DialogProps extends React.ComponentProps<typeof DialogPrimitive.Root> {
	/**
	 * In touch mode, show as a bottom sheet (the default). False keeps the
	 * dialog as it is, for one that already covers the window.
	 */
	sheet?: boolean;
	/**
	 * False: the user cannot close the sheet (drag, tap outside, Esc), only
	 * `open` can. On desktop it does nothing, a controlled dialog refuses a
	 * close in `onOpenChange`; a sheet would still drag away, so a dialog
	 * that refuses passes this too.
	 */
	dismissible?: boolean;
}

function Dialog({ sheet = true, dismissible = true, ...props }: DialogProps) {
	// The root asks the device; its parts ask the root.
	const asSheet = useTouch() && sheet;
	if (asSheet) {
		const { open, defaultOpen, onOpenChange, children } = props;
		return (
			<Mode.Provider value={true}>
				<BottomSheet
					open={open}
					defaultOpen={defaultOpen}
					onOpenChange={onOpenChange}
					dismissible={dismissible}
				>
					{children}
				</BottomSheet>
			</Mode.Provider>
		);
	}
	return (
		<Mode.Provider value={false}>
			<DialogPrimitive.Root data-slot="dialog" {...props} />
		</Mode.Provider>
	);
}

function DialogTrigger({ ...props }: React.ComponentProps<typeof DialogPrimitive.Trigger>) {
	if (Mode.useSheet()) return <BottomSheetTrigger data-slot="dialog-trigger" {...props} />;
	return <DialogPrimitive.Trigger data-slot="dialog-trigger" {...props} />;
}

function DialogClose({ className, ...props }: React.ComponentProps<typeof DialogPrimitive.Close>) {
	const Close = Mode.useSheet() ? BottomSheetClose : DialogPrimitive.Close;
	return <Close data-slot="dialog-close" className={cn("cursor-default", className)} {...props} />;
}

// Portal and overlay are the desktop dialog's own parts. The sheet brings
// its own, so in touch mode the portal passes its children through and the
// overlay draws nothing.
function DialogPortal({ ...props }: React.ComponentProps<typeof DialogPrimitive.Portal>) {
	const near = usePortalContainer();
	if (Mode.useSheet()) return <>{props.children}</>;
	return (
		<DialogPrimitive.Portal
			data-slot="dialog-portal"
			{...props}
			container={props.container ?? near}
		/>
	);
}

function DialogOverlay(props: React.ComponentProps<typeof DialogPrimitive.Overlay>) {
	if (Mode.useSheet()) return null;
	return <Surface.Scrim slot="dialog-overlay" {...props} />;
}

export interface DialogContentProps extends React.ComponentProps<typeof DialogPrimitive.Content> {
	/** The dialog's width, a cap it stays fluid under: px, or a CSS length. 512px unless set. */
	width?: number | string;
	// Show the built-in top-right close icon. Off when the caller renders
	// their own DialogClose inside the content.
	showClose?: boolean;
	/** Portal into this element rather than the body (or a full screen surface). */
	container?: HTMLElement | null;
}

function DialogContent({
	className,
	width,
	style,
	children,
	showClose = true,
	container,
	...props
}: DialogContentProps) {
	const sheet = Mode.useSheet();
	const portal = usePortalContainer(container);
	const cap = lengthCss(width);
	if (sheet) {
		// The sheet is the window's width, so the width props go. The caller's
		// classes style the body, laid out the way the dialog lays out its
		// children: one column, 16 apart. The rest of the style (a height, for
		// a big form that wants the sheet tall) sits on the sheet.
		return (
			<BottomSheetContent
				container={portal}
				style={withoutWidth(style)}
				bodyClassName={cn("grid grid-cols-[minmax(0,1fr)] content-start gap-4", className)}
				{...props}
			>
				{children}
			</BottomSheetContent>
		);
	}
	return (
		<DialogPrimitive.Portal data-slot="dialog-portal" container={portal}>
			<Surface.Scrim slot="dialog-overlay" />
			<DialogPrimitive.Content
				data-slot="dialog-content"
				className={cn(dialogContentClasses, className)}
				style={cap === undefined ? style : { maxWidth: cap, ...style }}
				{...props}
			>
				{children}
				{showClose && <Surface.Close slot="dialog-close-icon" />}
			</DialogPrimitive.Content>
		</DialogPrimitive.Portal>
	);
}

function DialogHeader(props: React.HTMLAttributes<HTMLDivElement>) {
	return <Surface.Header slot="dialog-header" {...props} />;
}

// Actions in source order, the main one last: a row at the right on desktop,
// stacked full width on a sheet with the main one on top.
function DialogFooter(props: React.HTMLAttributes<HTMLDivElement>) {
	return <Surface.Footer slot="dialog-footer" stacked={Mode.useSheet()} {...props} />;
}

// On a sheet the title keeps the dialog's look, it only names the sheet. The
// sheet's root is a Radix Dialog root too, so the same Radix title names it.
function DialogTitle(props: React.ComponentProps<typeof DialogPrimitive.Title>) {
	return <Surface.Title slot="dialog-title" {...props} />;
}

// The dialog's title as a plain box the caller fills (./parts/surface.tsx).
function DialogTitleBox(props: React.HTMLAttributes<HTMLDivElement>) {
	return <Surface.TitleBox slot="dialog-title-box" {...props} />;
}

function DialogDescription(props: React.ComponentProps<typeof DialogPrimitive.Description>) {
	return <Surface.Description slot="dialog-description" {...props} />;
}

export {
	Dialog,
	DialogClose,
	DialogContent,
	DialogDescription,
	DialogFooter,
	DialogHeader,
	DialogOverlay,
	DialogPortal,
	DialogTitle,
	DialogTitleBox,
	DialogTrigger,
	dialogContentClasses,
};
