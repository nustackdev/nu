// Drawer: a panel that slides in from the left or right edge over the page,
// the page still visible beside it. One component on both devices: a side
// panel or inspector on desktop, a narrow sidebar or a rail on a phone.
// Design refs:
//   primitives.md    §Sheet (parts, sides, width)
//   palette.md       backgrounds, borders
//   space-radius.md  §Density Sheet (pad 20, radius `xl`)
//   motion.md        §3 Sheet (`duration-slow` slide, no content fade)
//   a11y.md          §3 Sheet (same focus trap as Dialog)
//
// Built on Radix Dialog: portal, scrim, focus trap, Escape and focus restore.
// It closes on the scrim, Escape, a DrawerClose, or in touch mode a swipe
// toward its own edge (`useSwipeDismiss`, ../../lib/gestures.ts), which
// follows the finger and slides on from where it let go. A mouse drag never
// moves it: on desktop a sideways drag selects text or moves a thumb. The surface parts (header, title,
// footer, close, scrim) are the shared ones in ./parts/surface.tsx.
//
// On a phone it stays a drawer: `width` (440px unless set) holds, and the
// panel never covers the whole window, a strip of page stays beside it to tap
// away on. It keeps clear of the notch and the home indicator, and the footer
// stacks its actions full width, the main one first. A full screen level on
// a phone is Screen (../touch/screen.tsx), not a drawer.
//
// `mark` binds the open state to a history mark (`useOpenState`,
// ./parts/behavior.tsx): opening pushes the entry again with it, closing
// leaves it, so the system back closes the drawer.

import { cva, type VariantProps } from "class-variance-authority";
import { Dialog as DrawerPrimitive } from "radix-ui";
import type * as React from "react";
import { createContext, useCallback, useContext, useMemo, useState } from "react";

import { useSwipeDismiss } from "../../lib/gestures";
import { usePortalContainer } from "../../lib/portal";
import { useTouch } from "../../lib/touch";
import { cn } from "../../lib/utils";
import { TRAVERSE_WINDOW_MS } from "../../tree/history";
import { lengthCss, useOpenState } from "./parts/behavior";
import * as Surface from "./parts/surface";

export type DrawerSide = "left" | "right";

// Fixed to its edge, full height, sliding in and out on its side. The cap
// keeps a strip of page beside it in a narrow window.
const drawerContentVariants = cva(
	[
		"fixed inset-y-0 z-50 flex h-full w-[27.5rem] max-w-[calc(100vw-3.5rem)] flex-col gap-4 p-5",
		"bg-bg-elevated border-border-default text-text-primary shadow-modal",
		"data-[state=open]:animate-in data-[state=closed]:animate-out",
		"data-[state=open]:duration-slow data-[state=closed]:duration-slow",
		"data-[state=open]:ease-out data-[state=closed]:ease-in",
	].join(" "),
	{
		variants: {
			side: {
				left: [
					"left-0 border-r rounded-r-xl",
					"data-[state=open]:slide-in-from-left data-[state=closed]:slide-out-to-left",
				].join(" "),
				right: [
					"right-0 border-l rounded-l-xl",
					"data-[state=open]:slide-in-from-right data-[state=closed]:slide-out-to-right",
				].join(" "),
			},
		},
		defaultVariants: {
			side: "right",
		},
	},
);

export interface DrawerProps extends React.ComponentProps<typeof DrawerPrimitive.Root> {
	/** Open while the history entry carries this mark: back closes it. */
	mark?: string;
}

// The root's setter, for the close a swipe makes.
const DrawerContext = createContext<(open: boolean) => void>(() => {});

function Drawer({ mark, open: openProp, defaultOpen, onOpenChange, ...props }: DrawerProps) {
	const [open, setOpen] = useOpenState({ open: openProp, defaultOpen, onOpenChange, mark });
	return (
		<DrawerContext.Provider value={setOpen}>
			<DrawerPrimitive.Root data-slot="drawer" open={open} onOpenChange={setOpen} {...props} />
		</DrawerContext.Provider>
	);
}

function DrawerTrigger(props: React.ComponentProps<typeof DrawerPrimitive.Trigger>) {
	return <DrawerPrimitive.Trigger data-slot="drawer-trigger" {...props} />;
}

function DrawerClose(props: React.ComponentProps<typeof DrawerPrimitive.Close>) {
	return <DrawerPrimitive.Close data-slot="drawer-close" {...props} />;
}

function DrawerPortal(props: React.ComponentProps<typeof DrawerPrimitive.Portal>) {
	const near = usePortalContainer();
	return (
		<DrawerPrimitive.Portal
			data-slot="drawer-portal"
			{...props}
			container={props.container ?? near}
		/>
	);
}

function DrawerOverlay(props: React.ComponentProps<typeof DrawerPrimitive.Overlay>) {
	return <Surface.Scrim slot="drawer-overlay" {...props} />;
}

export interface DrawerContentProps
	extends React.ComponentProps<typeof DrawerPrimitive.Content>,
		VariantProps<typeof drawerContentVariants> {
	/** The drawer's width (440px unless set): px, or a CSS length. */
	width?: number | string;
	showClose?: boolean;
	/** False turns the touch swipe off, for a drawer that refuses its close. */
	swipe?: boolean;
	/** Where the drawer portals to, the nearest provided container unless set. */
	container?: React.ComponentProps<typeof DrawerPrimitive.Portal>["container"];
}

function DrawerContent({
	className,
	side,
	width,
	style,
	children,
	showClose = true,
	swipe = true,
	container,
	ref: callerRef,
	...props
}: DrawerContentProps) {
	const touch = useTouch();
	const setOpen = useContext(DrawerContext);
	const edge: DrawerSide = side ?? "right";
	// The node in state, so the swipe listens once the portal has mounted it.
	const [node, setNode] = useState<HTMLDivElement | null>(null);
	const nodeRef = useMemo(() => ({ current: node }), [node]);
	const setRef = useCallback(
		(el: HTMLDivElement | null) => {
			setNode(el);
			if (typeof callerRef === "function") callerRef(el);
			else if (callerRef) callerRef.current = el;
		},
		[callerRef],
	);

	useSwipeDismiss(nodeRef, {
		edge,
		enabled: touch && swipe && node !== null,
		onDismiss: (offset) => {
			if (!node) return;
			// The exit slide only says where it ends, so it starts from here.
			node.style.transform = `translateX(${offset}px)`;
			setOpen(false);
			// A close by mark lands later (a back is a popstate); one that never
			// lands, or a drawer opened again, goes back to rest.
			setTimeout(() => {
				if (node.dataset.state === "open") node.style.transform = "";
			}, TRAVERSE_WINDOW_MS);
		},
	});

	return (
		<DrawerPortal container={container}>
			<DrawerOverlay />
			<DrawerPrimitive.Content
				ref={setRef}
				data-slot="drawer-content"
				data-side={edge}
				className={cn(
					drawerContentVariants({ side: edge }),
					// The safe areas, on the edges the drawer touches. Each is 0 off a
					// phone, where the pad stays the 20 it is.
					touch && "pt-[max(1.25rem,env(safe-area-inset-top))]",
					touch && "pb-[max(1.25rem,env(safe-area-inset-bottom))]",
					touch && edge === "left" && "pl-[max(1.25rem,env(safe-area-inset-left))]",
					touch && edge === "right" && "pr-[max(1.25rem,env(safe-area-inset-right))]",
					className,
				)}
				style={{ width: lengthCss(width), ...style }}
				{...props}
			>
				{children}
				{showClose && (
					<Surface.Close
						slot="drawer-close-icon"
						size={touch ? "md" : "sm"}
						className={cn(
							touch && "top-[max(1rem,env(safe-area-inset-top))]",
							touch && edge === "right" && "right-[max(1rem,env(safe-area-inset-right))]",
						)}
					/>
				)}
			</DrawerPrimitive.Content>
		</DrawerPortal>
	);
}

function DrawerHeader(props: React.HTMLAttributes<HTMLDivElement>) {
	return <Surface.Header slot="drawer-header" {...props} />;
}

// Actions in source order, the main one last, the footer order every overlay
// shares (./parts/surface.tsx): stacked full width in touch mode.
function DrawerFooter({ className, ...props }: React.HTMLAttributes<HTMLDivElement>) {
	return (
		<Surface.Footer
			slot="drawer-footer"
			stacked={useTouch()}
			className={cn("mt-auto", className)}
			{...props}
		/>
	);
}

function DrawerTitle(props: React.ComponentProps<typeof DrawerPrimitive.Title>) {
	return <Surface.Title slot="drawer-title" {...props} />;
}

// The drawer's title as a plain box the caller fills (./parts/surface.tsx).
function DrawerTitleBox(props: React.HTMLAttributes<HTMLDivElement>) {
	return <Surface.TitleBox slot="drawer-title-box" {...props} />;
}

function DrawerDescription(props: React.ComponentProps<typeof DrawerPrimitive.Description>) {
	return <Surface.Description slot="drawer-description" {...props} />;
}

export {
	Drawer,
	DrawerClose,
	DrawerContent,
	DrawerDescription,
	DrawerFooter,
	DrawerHeader,
	DrawerOverlay,
	DrawerPortal,
	DrawerTitle,
	DrawerTitleBox,
	DrawerTrigger,
	drawerContentVariants,
};
