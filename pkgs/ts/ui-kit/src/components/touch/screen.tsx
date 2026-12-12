// Screen: a full navigation level pushed on top of the one under it, the
// phone's way to show a sidebar, a source view or a tray. Not an overlay:
// no scrim, not modal, nothing outside made inert, so the bottom bar stays
// live under the thumb and its item can close the screen again.
//
//   - full width, from the top, padded clear of the status area, down to the
//     bottom bar's edge. Inside an AppFrame (./app-frame.tsx) it reads the
//     frame's edges (`--frame-top`, `--frame-bottom`); anywhere else it keeps
//     clear of the safe areas. Not portalled, so it reads them: it belongs in
//     the frame's overlay slot when there is a frame
//   - always mounted: closed, it waits off screen, hidden and inert, so it
//     opens with its scroll and folds as it left them
//   - back leaves it: give it a `mark` (`useOpenState`,
//     ../overlays/parts/behavior.tsx, on `History.pushMark`, see
//     ../../tree/history.ts) and open is "the entry carries the mark", so
//     the system back, Android's back and the iOS edge swipe close it, and
//     nothing keeps a flag in step with the url. A link that leaves a marked
//     screen goes `History.backThen` so the stack never keeps its entry
//   - swiped toward its own edge it closes (`useSwipeDismiss`,
//     ../../lib/gestures.ts), following the finger, then sliding the rest of
//     the way from where the finger let go. Escape closes it too
//   - the slow step, ease out to enter, ease in to leave, no bounce
//
// What it holds is a screen: its own AppBar, then its scroller (AppFrameBody).
// No close button and no pad of its own. Direct children leave the sideways
// drag to the swipe (`pan-y`): a scroller starts its own touch-action, so
// without it the body would keep the drag.
//
//   <Screen mark="sidebar">
//     <ScreenTrigger>Planes</ScreenTrigger>
//     <ScreenContent side="left" aria-label="Planes">…</ScreenContent>
//   </Screen>

import { Slot as SlotPrimitive } from "radix-ui";
import type * as React from "react";
import { createContext, useCallback, useContext, useEffect, useId, useRef } from "react";

import { useSwipeDismiss } from "../../lib/gestures";
import { cn } from "../../lib/utils";
import { TRAVERSE_WINDOW_MS } from "../../tree/history";
import { type OpenStateProps, useOpenState } from "../overlays/parts/behavior";

export type ScreenSide = "left" | "right";

type ScreenState = { id: string; open: boolean; setOpen: (open: boolean) => void };

const ScreenContext = createContext<ScreenState>({ id: "", open: false, setOpen: () => {} });

export interface ScreenProps extends OpenStateProps {
	children?: React.ReactNode;
}

function Screen({ children, ...state }: ScreenProps) {
	const [open, setOpen] = useOpenState(state);
	const id = useId();
	return <ScreenContext.Provider value={{ id, open, setOpen }}>{children}</ScreenContext.Provider>;
}

type ButtonProps = React.ComponentProps<"button"> & { asChild?: boolean };

/** Opens the screen, or closes it when open. */
function ScreenTrigger({ asChild, onClick, ...props }: ButtonProps) {
	const { id, open, setOpen } = useContext(ScreenContext);
	const Comp = asChild ? SlotPrimitive.Root : "button";
	return (
		<Comp
			type={asChild ? undefined : "button"}
			data-slot="screen-trigger"
			aria-expanded={open}
			aria-controls={id}
			onClick={(e: React.MouseEvent<HTMLButtonElement>) => {
				onClick?.(e);
				if (!e.defaultPrevented) setOpen(!open);
			}}
			{...props}
		/>
	);
}

/** Closes the screen: a row that navigates, a done button. */
function ScreenClose({ asChild, onClick, ...props }: ButtonProps) {
	const { setOpen } = useContext(ScreenContext);
	const Comp = asChild ? SlotPrimitive.Root : "button";
	return (
		<Comp
			type={asChild ? undefined : "button"}
			data-slot="screen-close"
			onClick={(e: React.MouseEvent<HTMLButtonElement>) => {
				onClick?.(e);
				if (!e.defaultPrevented) setOpen(false);
			}}
			{...props}
		/>
	);
}

// Where each side's screen waits while closed, and the same as an inline
// transform, for the slide out from where a swipe let go.
const CLOSED: Record<ScreenSide, string> = {
	left: "-translate-x-full",
	right: "translate-x-full",
};
const CLOSED_INLINE: Record<ScreenSide, string> = {
	left: "translateX(-100%)",
	right: "translateX(100%)",
};

export interface ScreenContentProps extends React.ComponentProps<"div"> {
	/** The edge it slides in from and is swiped back to. Default right. */
	side?: ScreenSide;
}

function ScreenContent({
	side = "right",
	className,
	children,
	onKeyDown,
	ref: callerRef,
	...props
}: ScreenContentProps) {
	const { id, open, setOpen } = useContext(ScreenContext);
	const ref = useRef<HTMLDivElement | null>(null);
	// The screen keeps its own ref (swipe, focus) and hands the node on to a
	// caller's, so a caller's ref never takes the place of the screen's.
	const setRef = useCallback(
		(el: HTMLDivElement | null) => {
			ref.current = el;
			if (typeof callerRef === "function") callerRef(el);
			else if (callerRef) callerRef.current = el;
		},
		[callerRef],
	);

	useSwipeDismiss(ref, {
		edge: side,
		enabled: open,
		onDismiss: () => {
			// Slide on from where the finger let go, not from rest: the close
			// lands later (a back is a popstate), and the class then agrees.
			if (ref.current) ref.current.style.transform = CLOSED_INLINE[side];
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
			id={id}
			role="dialog"
			aria-modal="false"
			data-slot="screen"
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
				"*:touch-pan-y",
				"transition-[transform,visibility] duration-slow",
				open ? "visible translate-x-0 ease-out" : cn("invisible ease-in", CLOSED[side]),
				className,
			)}
			{...props}
		>
			{children}
		</div>
	);
}

export { Screen, ScreenClose, ScreenContent, ScreenTrigger };
