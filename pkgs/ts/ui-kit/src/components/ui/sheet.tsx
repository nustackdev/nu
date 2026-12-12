// Sheet primitive: edge-anchored slide-in drawer built on Radix Dialog.
// Design refs:
//   primitives.md    §Sheet (parts, sides, width / height)
//   palette.md       backgrounds, borders
//   space-radius.md  §Density Sheet (pad 20, radius `xl`)
//   motion.md        §3 Sheet (`duration-slow` slide, no content fade)
//   a11y.md          §3 Sheet (same focus trap as Dialog)
//
// Reuses Radix Dialog: same portal, backdrop, focus trap, Esc semantics.
// The variance is chrome: side prop drives slide direction and edge-fit.
//
// In touch mode (../../lib/touch.ts) a left or right sheet takes the whole
// width: a 440px drawer on a phone is a sliver of page beside a panel, so it
// becomes a screen that slides in, square and borderless, `width` set
// aside. Every side keeps clear of the notch and the home indicator, and the
// footer stacks its actions full width, the main one first. A sheet stays a
// sheet: it is already an edge surface, so it does not turn into the bottom
// sheet the other overlays become.
//
// `variant="screen"` (on Sheet, the root) is a screen that slides in over the
// one under it, the phone's full-screen drawer (a sidebar on compact width):
//   - full width, no scrim, not modal: no focus trap, nothing outside made
//     inert, so the bottom bar stays live under the thumb and its item can
//     close the sheet again. Esc closes it
//   - laid between the AppFrame edges (./app-frame.tsx): from the top, padded
//     clear of the status area (`--frame-top`), down to the bottom bar's edge
//     (`--frame-bottom`). Not portalled, so it reads them: it belongs in the
//     frame's overlay slot. Outside a frame it keeps clear of the safe areas
//   - always mounted: closed, it waits off screen, hidden and inert, so it
//     opens with its scroll and folds as it left them
//   - swiped toward its own edge it closes (`useSwipeDismiss`,
//     ../../lib/gestures.ts), following the finger, then sliding the rest of
//     the way from where the finger let go
//   - the sheet's slow step, ease out to enter, ease in to leave, no bounce
// What it holds is a screen: its own AppBar, then its scroller (AppFrameBody).
// No close button and no pad of its own. Direct children leave the sideways
// drag to the swipe (`pan-y`): a scroller starts its own touch-action, so
// without it the body would keep the drag.
//
// `variant="drawer"` is a side panel over the page, the phone's drawer for a
// part of a screen (a plane's side rail): modal, its scrim taps it closed, as
// any sheet. Unlike the default it keeps its width in touch mode (20rem unless
// `width` says), never wider than leaves a strip of the page to tap, and it
// swipes closed toward its own edge (`useSwipeDismiss`), following the finger.
// Its square side is the screen's edge; no pad of its own, so what it holds
// runs to its edges.
//
// `mark` binds the open state to a history mark (`History.pushMark`, see
// ../../tree/history.ts) instead of a flag: open is "the entry carries the
// mark", so opening pushes the entry again with it, and closing (a swipe,
// Esc, a SheetClose, the trigger) leaves it with `History.dropMark`. The
// system back, Android's back and the iOS edge swipe close it for free, and
// nothing keeps a flag in step with the url. Any variant takes a mark; it is
// how the screen variant is meant to be used. A link that leaves a marked
// sheet goes `History.backThen` so the stack never keeps the sheet's entry.

import { cva, type VariantProps } from "class-variance-authority";
import { X } from "lucide-react";
import { Dialog as SheetPrimitive } from "radix-ui";
import type * as React from "react";
import {
	createContext,
	useCallback,
	useContext,
	useEffect,
	useMemo,
	useRef,
	useState,
} from "react";

import { type SwipeEdge, useSwipeDismiss } from "../../lib/gestures";
import { useTouch } from "../../lib/touch";
import { cn } from "../../lib/utils";
import { History, TRAVERSE_WINDOW_MS, useMark } from "../../tree/history";
import { lengthCss } from "./dialog";
import { IconButton } from "./icon-button";

// Fixed edge-anchored positioning per side + slide-in/out per side.
const sheetContentVariants = cva(
	[
		"fixed z-50 flex flex-col gap-4 bg-bg-elevated border-border-default text-text-primary shadow-modal",
		"p-5",
		"data-[state=open]:animate-in data-[state=closed]:animate-out",
		"data-[state=open]:duration-slow data-[state=closed]:duration-slow",
		"data-[state=open]:ease-out data-[state=closed]:ease-in",
	].join(" "),
	{
		variants: {
			side: {
				top: [
					"inset-x-0 top-0 border-b rounded-b-xl",
					"data-[state=open]:slide-in-from-top data-[state=closed]:slide-out-to-top",
				].join(" "),
				bottom: [
					"inset-x-0 bottom-0 border-t rounded-t-xl",
					"data-[state=open]:slide-in-from-bottom data-[state=closed]:slide-out-to-bottom",
				].join(" "),
				left: [
					"inset-y-0 left-0 border-r rounded-r-xl",
					"data-[state=open]:slide-in-from-left data-[state=closed]:slide-out-to-left",
				].join(" "),
				right: [
					"inset-y-0 right-0 border-l rounded-l-xl",
					"data-[state=open]:slide-in-from-right data-[state=closed]:slide-out-to-right",
				].join(" "),
			},
		},
		compoundVariants: [
			// left / right sheets: 440px wide unless `width` says, full height.
			{ side: ["left", "right"], class: "h-full w-[27.5rem]" },
			// top / bottom sheets: 320px tall unless `height` says, full width.
			{ side: ["top", "bottom"], class: "w-full h-80" },
		],
		defaultVariants: {
			side: "right",
		},
	},
);

export type SheetVariant = "default" | "screen" | "drawer";

type SheetState = { variant: SheetVariant; open: boolean; setOpen: (open: boolean) => void };

const SheetContext = createContext<SheetState>({
	variant: "default",
	open: false,
	setOpen: () => {},
});

export interface SheetProps extends React.ComponentProps<typeof SheetPrimitive.Root> {
	/** `screen`: a full-width, non-modal screen sliding in between the AppFrame edges.
	 *  `drawer`: a side panel that keeps its width on a phone and swipes closed. */
	variant?: SheetVariant;
	/** Open while the history entry carries this mark: back closes it. */
	mark?: string;
}

// Hooks run whatever the props: with no `mark` the mark read is a key no
// entry carries.
const NO_MARK = "";

function Sheet({
	variant = "default",
	mark,
	open: openProp,
	defaultOpen,
	onOpenChange,
	modal,
	...props
}: SheetProps) {
	const marked = useMark(mark ?? NO_MARK) !== undefined;
	const [own, setOwn] = useState(defaultOpen ?? false);
	const open = mark ? marked : (openProp ?? own);
	const setOpen = (next: boolean) => {
		if (mark) {
			if (next) History.pushMark(mark);
			else History.dropMark(mark);
		} else if (openProp === undefined) {
			setOwn(next);
		}
		onOpenChange?.(next);
	};
	return (
		<SheetContext.Provider value={{ variant, open, setOpen }}>
			<SheetPrimitive.Root
				data-slot="sheet"
				open={open}
				onOpenChange={setOpen}
				modal={variant === "screen" ? false : modal}
				{...props}
			/>
		</SheetContext.Provider>
	);
}

function SheetTrigger({ ...props }: React.ComponentProps<typeof SheetPrimitive.Trigger>) {
	return <SheetPrimitive.Trigger data-slot="sheet-trigger" {...props} />;
}

function SheetClose({ ...props }: React.ComponentProps<typeof SheetPrimitive.Close>) {
	return <SheetPrimitive.Close data-slot="sheet-close" {...props} />;
}

function SheetPortal({ ...props }: React.ComponentProps<typeof SheetPrimitive.Portal>) {
	return <SheetPrimitive.Portal data-slot="sheet-portal" {...props} />;
}

function SheetOverlay({
	className,
	...props
}: React.ComponentProps<typeof SheetPrimitive.Overlay>) {
	return (
		<SheetPrimitive.Overlay
			data-slot="sheet-overlay"
			className={cn(
				"fixed inset-0 z-50 bg-bg-overlay",
				"data-[state=open]:animate-in data-[state=closed]:animate-out",
				"data-[state=open]:fade-in-0 data-[state=closed]:fade-out-0",
				"data-[state=open]:duration-slow data-[state=closed]:duration-slow",
				"data-[state=open]:ease-out data-[state=closed]:ease-in",
				className,
			)}
			{...props}
		/>
	);
}

export interface SheetContentProps
	extends React.ComponentProps<typeof SheetPrimitive.Content>,
		VariantProps<typeof sheetContentVariants> {
	/** A left or right sheet's width (440px unless set): px, or a CSS length. */
	width?: number | string;
	/** A top or bottom sheet's height (320px unless set): px, or a CSS length. */
	height?: number | string;
	showClose?: boolean;
}

function SheetContent({
	className,
	side,
	width,
	height,
	style,
	children,
	showClose = true,
	ref: callerRef,
	...props
}: SheetContentProps) {
	const { variant, open, setOpen } = useContext(SheetContext);
	const touch = useTouch();
	const drawer = variant === "drawer";
	const edge = side ?? "right";
	const across = edge === "left" || edge === "right";
	// A drawer swipes closed toward its edge. The content mounts late (in a
	// portal, only while open), so the swipe binds to the node once it is there.
	const [node, setNode] = useState<HTMLDivElement | null>(null);
	const swiped = useMemo(() => ({ current: node }), [node]);
	const setRef = useCallback(
		(el: HTMLDivElement | null) => {
			setNode(el);
			if (typeof callerRef === "function") callerRef(el);
			else if (callerRef) callerRef.current = el;
		},
		[callerRef],
	);
	useSwipeDismiss(swiped, { edge, enabled: drawer && open, onDismiss: () => setOpen(false) });
	if (variant === "screen") {
		return (
			<ScreenSheetContent
				side={edge}
				className={className}
				style={style}
				ref={callerRef}
				{...props}
			>
				{children}
			</ScreenSheetContent>
		);
	}
	const size: React.CSSProperties = {};
	if (width !== undefined && (drawer || !(touch && across))) size.width = lengthCss(width);
	if (height !== undefined) size.height = lengthCss(height);
	return (
		<SheetPortal>
			<SheetOverlay />
			<SheetPrimitive.Content
				ref={setRef}
				data-slot="sheet-content"
				data-variant={drawer ? "drawer" : undefined}
				className={cn(
					sheetContentVariants({ side }),
					drawer
						? cn("max-w-[calc(100vw-3rem)] gap-0 p-0", across && width === undefined && "w-80")
						: touch && across && "w-full rounded-none border-0",
					// The safe areas, on the edges the sheet touches. Each is 0 off a
					// phone, where the pad stays the 20 it is.
					touch && !drawer && edge !== "bottom" && "pt-[max(1.25rem,env(safe-area-inset-top))]",
					touch && !drawer && edge !== "top" && "pb-[max(1.25rem,env(safe-area-inset-bottom))]",
					touch && !drawer && edge !== "right" && "pl-[max(1.25rem,env(safe-area-inset-left))]",
					touch && !drawer && edge !== "left" && "pr-[max(1.25rem,env(safe-area-inset-right))]",
					// A drawer keeps clear of the notch and the home indicator only.
					drawer && "pt-[env(safe-area-inset-top)] pb-[env(safe-area-inset-bottom)]",
					className,
				)}
				style={{ ...size, ...style }}
				{...props}
			>
				{children}
				{showClose && (
					// A kit IconButton, like every other icon-only control.
					<SheetPrimitive.Close asChild>
						<IconButton
							data-slot="sheet-close-icon"
							variant="ghost"
							size={touch ? "md" : "sm"}
							ring="inset"
							aria-label="Close"
							className={cn(
								"absolute right-4 top-4",
								touch && edge !== "bottom" && "top-[max(1rem,env(safe-area-inset-top))]",
								touch && edge !== "left" && "right-[max(1rem,env(safe-area-inset-right))]",
							)}
						>
							<X />
						</IconButton>
					</SheetPrimitive.Close>
				)}
			</SheetPrimitive.Content>
		</SheetPortal>
	);
}

// -- The screen variant ---------------------------------------------------------

// Where each side's screen waits while closed, and the same as an inline
// transform, for the slide out from where a swipe let go.
const SCREEN_CLOSED: Record<SwipeEdge, string> = {
	left: "-translate-x-full",
	right: "translate-x-full",
	top: "-translate-y-full",
	bottom: "translate-y-full",
};
const SCREEN_CLOSED_INLINE: Record<SwipeEdge, string> = {
	left: "translateX(-100%)",
	right: "translateX(100%)",
	top: "translateY(-100%)",
	bottom: "translateY(100%)",
};

type ScreenSheetContentProps = Omit<
	SheetContentProps,
	"side" | "width" | "height" | "showClose" | "forceMount"
> & { side: SwipeEdge };

function ScreenSheetContent({
	side,
	className,
	children,
	onKeyDown,
	// Radix Content's own handlers have nothing to attach to here.
	onOpenAutoFocus: _openFocus,
	onCloseAutoFocus: _closeFocus,
	onEscapeKeyDown: _escape,
	onPointerDownOutside: _pointer,
	onInteractOutside: _interact,
	onFocusOutside: _focus,
	asChild: _asChild,
	ref: callerRef,
	...props
}: ScreenSheetContentProps) {
	const { open, setOpen } = useContext(SheetContext);
	const ref = useRef<HTMLDivElement | null>(null);
	// The sheet keeps its own ref (swipe, focus) and hands the node on to a
	// caller's, so a caller's ref never takes the place of the sheet's.
	const setRef = useCallback(
		(el: HTMLDivElement | null) => {
			ref.current = el;
			if (typeof callerRef === "function") callerRef(el);
			else if (callerRef) callerRef.current = el;
		},
		[callerRef],
	);
	const across = side === "left" || side === "right";

	useSwipeDismiss(ref, {
		edge: side,
		enabled: open,
		onDismiss: () => {
			// Slide on from where the finger let go, not from rest: the close
			// lands later (a back is a popstate), and the class then agrees.
			if (ref.current) ref.current.style.transform = SCREEN_CLOSED_INLINE[side];
			setOpen(false);
		},
	});

	// The inline slide out is done with once the close lands, or once a back
	// that never pops has had its time.
	useEffect(() => {
		const el = ref.current;
		if (!el?.style.transform) return;
		if (!open) {
			el.style.transform = "";
			return;
		}
		const timer = setTimeout(() => {
			el.style.transform = "";
		}, TRAVERSE_WINDOW_MS);
		return () => clearTimeout(timer);
	}, [open]);

	// Focus moves in as it opens, and back to where it was as it closes, when
	// it was inside.
	const before = useRef<HTMLElement | null>(null);
	useEffect(() => {
		const el = ref.current;
		if (!el) return;
		if (open) {
			if (el.contains(document.activeElement)) return;
			before.current =
				document.activeElement instanceof HTMLElement ? document.activeElement : null;
			el.focus({ preventScroll: true });
			return;
		}
		if (!el.contains(document.activeElement)) return;
		const back = before.current;
		before.current = null;
		if (back?.isConnected) back.focus({ preventScroll: true });
		else (document.activeElement as HTMLElement | null)?.blur();
	}, [open]);

	return (
		<div
			ref={setRef}
			role="dialog"
			aria-modal="false"
			data-slot="sheet-content"
			data-variant="screen"
			data-side={side}
			data-state={open ? "open" : "closed"}
			tabIndex={-1}
			inert={!open}
			onKeyDown={(e) => {
				onKeyDown?.(e);
				if (e.key === "Escape" && !e.defaultPrevented && open) {
					e.preventDefault();
					setOpen(false);
				}
			}}
			className={cn(
				"fixed z-30 flex flex-col bg-bg-sunken text-text-primary outline-hidden",
				// Between the frame's edges; outside a frame, the safe areas.
				"inset-x-0 top-0 bottom-[var(--frame-bottom,env(safe-area-inset-bottom))]",
				"pt-[var(--frame-top,env(safe-area-inset-top))] pr-[env(safe-area-inset-right)] pl-[env(safe-area-inset-left)]",
				across ? "*:touch-pan-y" : "*:touch-pan-x",
				"transition-[transform,visibility] duration-slow",
				open
					? cn("visible ease-out", across ? "translate-x-0" : "translate-y-0")
					: cn("invisible ease-in", SCREEN_CLOSED[side]),
				className,
			)}
			{...props}
		>
			{children}
		</div>
	);
}

function SheetHeader({ className, ...props }: React.HTMLAttributes<HTMLDivElement>) {
	return (
		<div
			data-slot="sheet-header"
			className={cn("flex flex-col gap-1.5 text-left", className)}
			{...props}
		/>
	);
}

// In touch mode the actions stack full width, the main one (last in the
// source, as in the row) first, the way a bottom sheet's do.
function SheetFooter({ className, ...props }: React.HTMLAttributes<HTMLDivElement>) {
	const touch = useTouch();
	return (
		<div
			data-slot="sheet-footer"
			className={cn(
				touch
					? "mt-auto flex flex-col-reverse gap-2 [&>*]:w-full"
					: "mt-auto flex flex-col gap-2 sm:flex-row sm:justify-end",
				className,
			)}
			{...props}
		/>
	);
}

function SheetTitle({ className, ...props }: React.ComponentProps<typeof SheetPrimitive.Title>) {
	return (
		<SheetPrimitive.Title
			data-slot="sheet-title"
			className={cn("text-2xl font-semibold leading-tight text-text-primary", className)}
			{...props}
		/>
	);
}

// The sheet's title as a plain box the caller fills, the same as
// DialogTitleBox: named by its text, no type of its own, full width with its
// content free to shrink.
function SheetTitleBox({ className, ...props }: React.HTMLAttributes<HTMLDivElement>) {
	return (
		<SheetPrimitive.Title asChild>
			<div data-slot="sheet-title-box" className={cn("min-w-0", className)} {...props} />
		</SheetPrimitive.Title>
	);
}

function SheetDescription({
	className,
	...props
}: React.ComponentProps<typeof SheetPrimitive.Description>) {
	return (
		<SheetPrimitive.Description
			data-slot="sheet-description"
			className={cn("text-sm text-text-secondary", className)}
			{...props}
		/>
	);
}

export {
	Sheet,
	SheetClose,
	SheetContent,
	SheetDescription,
	SheetFooter,
	SheetHeader,
	SheetOverlay,
	SheetPortal,
	SheetTitle,
	SheetTitleBox,
	SheetTrigger,
	sheetContentVariants,
};
