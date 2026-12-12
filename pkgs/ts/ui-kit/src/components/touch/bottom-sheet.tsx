// Bottom sheet (touch/, `@nustackdev/ui-kit/touch`): the touch-mode surface
// every kit overlay becomes, and the kit's only bottom sheet.
// Design refs:
//   language/mobile.md  the mobile design language (overlays, sheets, sizing)
//   palette.md          backgrounds, borders
//   motion.md           `duration-slow`, ease out in, ease in out (index.css)
//
// Built on vaul, itself on Radix Dialog: same portal, focus trap, Esc and
// open / onOpenChange as Dialog and Drawer, plus drag down to dismiss. vaul is
// wrapped here and nowhere else, so swapping it is this one file.
//
// The sheet rides up with the on-screen keyboard on its own
// (../../lib/on-screen-keyboard.ts), not with vaul's `repositionInputs`: that
// one also sets the sheet's height from where its top sits as the keyboard
// opens, and on iOS, where the page pans as it opens, a short form stretched
// to most of the screen. Here the sheet is lifted by exactly what the
// keyboard covers and capped to the room left above it; its height stays its
// content's.
//
// One shape: anchored to the bottom, as tall as its content, capped at 90% of
// the viewport, the body scrolling inside past that. A grab handle on top, the
// home indicator's safe area under the last row.
//
// While it slides closed the sheet keeps what it last showed open: its body,
// title and label. A caller that closes it by clearing what it shows (a
// pressed item gone null) would otherwise watch it empty on the way out. The
// root knows whether it is open (`SheetOpen`), controlled or not; the content
// holds its last open render while it is not.
//
// Popover, select, menus, pickers, dialogs and the command palette render
// this in touch mode (../../lib/touch.ts): the same component API, a different
// presentation. See ../overlays/popover.tsx for the pattern. The frame, the
// grab handle and the keyboard lift are the shared overlay parts
// (../overlays/parts/); a menu's rows inside it are the touch menu's
// (../overlays/parts/touch-menu.tsx). `mark` binds the open state to a
// history mark, so back closes the sheet.

import { VisuallyHidden } from "radix-ui";
import * as React from "react";
import { Drawer as Vaul } from "vaul";

import { usePortalContainer } from "../../lib/portal";
import { cn } from "../../lib/utils";
import {
	GrabHandle,
	type OpenStateProps,
	useKeyboardLift,
	useOpenState,
} from "../overlays/parts/behavior";
import * as Surface from "../overlays/parts/surface";

// Whether the sheet around is open. True outside one, so a content never
// holds anything it was not asked to.
const SheetOpen = React.createContext(true);

export type BottomSheetProps = React.ComponentProps<typeof Vaul.Root> &
	Pick<OpenStateProps, "mark">;

function BottomSheet({ open, defaultOpen, onOpenChange, mark, ...props }: BottomSheetProps) {
	const [current, setOpen] = useOpenState({ open, defaultOpen, onOpenChange, mark });
	return (
		<SheetOpen.Provider value={current}>
			{/* The keyboard is the content's to follow (`BottomSheetContent`). */}
			<Vaul.Root repositionInputs={false} open={current} onOpenChange={setOpen} {...props} />
		</SheetOpen.Provider>
	);
}

/**
 * `value` while the sheet is open; once it is closing, the last value it had
 * open, so the content does not change on its way out.
 */
function useHeldWhileClosing<T>(value: T): T {
	const open = React.useContext(SheetOpen);
	const held = React.useRef(value);
	if (open) held.current = value;
	return open ? value : held.current;
}

function BottomSheetTrigger({ ...props }: React.ComponentProps<typeof Vaul.Trigger>) {
	return <Vaul.Trigger data-slot="bottom-sheet-trigger" {...props} />;
}

function BottomSheetClose({ ...props }: React.ComponentProps<typeof Vaul.Close>) {
	return <Vaul.Close data-slot="bottom-sheet-close" {...props} />;
}

export interface BottomSheetContentProps
	extends Omit<React.ComponentProps<typeof Vaul.Content>, "title"> {
	/** A visible title over the body. */
	title?: React.ReactNode;
	/**
	 * The sheet's accessible name when it shows no title (a menu, a list of
	 * options). Ignored when `title` is set, or when the body has its own
	 * `BottomSheetTitle`.
	 */
	label?: string;
	/** Classes for the scrolling body, where the children go. */
	bodyClassName?: string;
	/** Portal into this element rather than the body (or a full screen surface). */
	container?: HTMLElement | null;
}

function BottomSheetContent({
	className,
	bodyClassName,
	title: titleNow,
	label: labelNow,
	container,
	children: childrenNow,
	style,
	...props
}: BottomSheetContentProps) {
	const { title, label, children } = useHeldWhileClosing({
		title: titleNow,
		label: labelNow,
		children: childrenNow,
	});
	const keyboard = useKeyboardLift();
	return (
		<Vaul.Portal container={usePortalContainer(container)}>
			<Vaul.Overlay data-slot="bottom-sheet-overlay" className={Surface.scrimBaseClasses} />
			<Vaul.Content
				aria-describedby={undefined}
				className={cn(
					"fixed inset-x-0 bottom-0 z-50 flex max-h-[90dvh] flex-col outline-hidden",
					"bg-bg-elevated text-text-primary border-t border-border-default rounded-t-xl shadow-modal",
					"pb-[env(safe-area-inset-bottom)]",
					className,
				)}
				{...props}
				style={keyboard.style ? { ...style, ...keyboard.style } : style}
				data-keyboard={keyboard.lifted ? "" : undefined}
				// After the props: the motion CSS keys on this slot, so a caller cannot replace it.
				data-slot="bottom-sheet-content"
			>
				<GrabHandle slot="bottom-sheet-handle" />
				{title != null ? (
					<BottomSheetHeader>
						<BottomSheetTitle>{title}</BottomSheetTitle>
					</BottomSheetHeader>
				) : label ? (
					<VisuallyHidden.Root asChild>
						<Vaul.Title>{label}</Vaul.Title>
					</VisuallyHidden.Root>
				) : null}
				<div
					data-slot="bottom-sheet-body"
					className={cn(
						"min-h-0 flex-1 overflow-y-auto overscroll-contain px-4 pb-4",
						bodyClassName,
					)}
				>
					{children}
				</div>
			</Vaul.Content>
		</Vaul.Portal>
	);
}

function BottomSheetHeader({ className, ...props }: React.HTMLAttributes<HTMLDivElement>) {
	return (
		<Surface.Header
			slot="bottom-sheet-header"
			className={cn("shrink-0 gap-1 px-4 pb-3", className)}
			{...props}
		/>
	);
}

// Actions under the body: full width, stacked, in source order with the main
// one last, so it sits on top (the footer order every overlay shares).
function BottomSheetFooter({ className, ...props }: React.HTMLAttributes<HTMLDivElement>) {
	return (
		<Surface.Footer
			stacked
			slot="bottom-sheet-footer"
			className={cn("pt-3", className)}
			{...props}
		/>
	);
}

function BottomSheetTitle(props: React.ComponentProps<typeof Vaul.Title>) {
	return <Surface.Title slot="bottom-sheet-title" size="md" {...props} />;
}

// The title as a plain box the caller fills (../overlays/parts/surface.tsx).
// The sheet's root is a Radix Dialog root, so the box still names it.
function BottomSheetTitleBox(props: React.HTMLAttributes<HTMLDivElement>) {
	return <Surface.TitleBox slot="bottom-sheet-title-box" {...props} />;
}

function BottomSheetDescription(props: React.ComponentProps<typeof Vaul.Description>) {
	return <Surface.Description slot="bottom-sheet-description" {...props} />;
}

export {
	BottomSheet,
	BottomSheetClose,
	BottomSheetContent,
	BottomSheetDescription,
	BottomSheetFooter,
	BottomSheetHeader,
	BottomSheetTitle,
	BottomSheetTitleBox,
	BottomSheetTrigger,
	useHeldWhileClosing,
};
