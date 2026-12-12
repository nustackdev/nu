// AppFrame: the page skeleton every phone app repeats (Material scaffold,
// iOS safe area layout). The full visible height, the safe areas, one
// screen, the bottom bar under it, and the overlays laid against those
// edges.
//
//   ┌ top safe area ─────────────┐
//   │ AppBar          (screen's) │
//   │ AppFrameBody    (scrolls)  │   ← children: the screen
//   │                            │
//   │ tray bar        (overlay)  │   ← while a TrayStack holds a tray
//   │ BottomBar       (bottomBar)│
//   └ bottom safe area ──────────┘
//     overlay: a Screen, a TrayStack, the toaster
//
// Screens render their own AppBar; the frame has no header slot. A screen is
// the frame's children, a column: its AppBar first, then its scroller,
// AppFrameBody, as a sibling under it. So the bar sits outside the scroller,
// what scrolls goes under its edge, and the bar never moves between screens:
//
//   <AppFrame bottomBar={<BottomBar …/>} overlay={<><Screen …/><Toaster/></>}>
//     <AppBar title="Home" />
//     <AppFrameBody>…</AppFrameBody>
//   </AppFrame>
//
// A screen that is its own scroller (a Pager, whose pages scroll) takes
// AppFrameBody's place.
//
// Height is `dvh`, the visible height, not the screen behind the browser
// bars. The frame pads the safe areas, so its children start under the notch
// and end above the home indicator; the bottom bar sits in its flow, under
// the screen. It also says where its edges are, as css variables its
// overlays read (../../index.css, app chrome): `--frame-top`, the top safe
// area, and `--frame-bottom`, the bottom one plus the bottom bar while a
// visible one sits in the frame. So a Screen stops on the bar's edge
// and the toasts keep clear of it, and the bar's 56 is written once. A
// hidden bar (BottomBar `hidden`) gives its room to the screen and its edge
// to the overlays.
//
// The tray bar (a TrayStack in the overlay slot, ../windows/tray.tsx)
// docks right above the bottom bar. The frame reserves its room: while it
// shows, `--frame-tray` is its height and the screen's bottom pads by it,
// so what scrolls ends above the bar and the app pads nothing.
//
// What the kit's touch root already does (no tap flash, no double-tap zoom,
// ../../index.css) is not repeated here. Scroll restoration per screen is
// the app's.
//
// Design refs:
//   language/mobile.md  §app chrome, §the page (safe areas, dvh)
//   palette.md          ground

import type * as React from "react";

import { cn } from "../../lib/utils";

export interface AppFrameProps extends React.ComponentProps<"div"> {
	/** The places under the thumb: a BottomBar. */
	bottomBar?: React.ReactNode;
	/** What lays itself over the screen against the frame's edges: a Screen, a TrayStack, the toaster. */
	overlay?: React.ReactNode;
}

function AppFrame({ bottomBar, overlay, className, children, ...props }: AppFrameProps) {
	return (
		<div
			data-slot="app-frame"
			className={cn(
				"relative flex h-dvh w-full flex-col overflow-hidden bg-bg-canvas text-text-primary",
				"pt-(--frame-top) pr-[env(safe-area-inset-right)] pb-[env(safe-area-inset-bottom)] pl-[env(safe-area-inset-left)]",
				className,
			)}
			{...props}
		>
			<main
				data-slot="app-frame-main"
				className="relative flex min-h-0 min-w-0 flex-1 flex-col pb-(--frame-tray)"
			>
				{children}
			</main>
			{overlay}
			{bottomBar}
		</div>
	);
}

type AppFrameBodyProps = React.HTMLAttributes<HTMLDivElement> & {
	/**
	 * Pad the sides to the keyline (`--frame-gutter`), so content lines up
	 * with the AppBar's outer glyphs. On by default; off for a screen whose
	 * rows run edge to edge and pad themselves (a list, a pager).
	 */
	gutter?: boolean;
};

/**
 * A screen's scroller: the rest of the height under its AppBar, scrolling up
 * and down, the scroll held inside it, its sides on the keyline.
 */
function AppFrameBody({ gutter = true, className, ...props }: AppFrameBodyProps) {
	return (
		<div
			data-slot="app-frame-body"
			className={cn(
				"min-h-0 min-w-0 flex-1 overflow-x-hidden overflow-y-auto overscroll-y-contain",
				gutter && "px-(--frame-gutter)",
				className,
			)}
			{...props}
		/>
	);
}

export { AppFrame, AppFrameBody };
