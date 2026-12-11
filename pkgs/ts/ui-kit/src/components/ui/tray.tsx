// Tray: windows that float over an app's main surface, gathered by one bar.
//
//   const [state, setState, trays] = useTrayStack({ max: 3 });
//
//   <TrayStack state={state} onStateChange={setState} onSideInsetChange={setPad}>
//     <Tray id="notes" title="Notes" icon={<NotebookPen />}>
//       <TrayHeader>
//         <TrayActions>
//           <TrayMenu>                 {/* the window's more menu: the app's items */}
//             <DropdownMenuItem>Open to the side</DropdownMenuItem>
//           </TrayMenu>
//           <TrayMinimize />           {/* the phone's mini player; nothing on a desktop */}
//           <TrayClose />
//         </TrayActions>
//       </TrayHeader>
//       <TrayContent>...</TrayContent>
//     </Tray>
//   </TrayStack>
//
// Controlled. The state (the mode, the trays in the stack, which windows are
// open, the panel's tray, sizes, places, the panel's width, and the phone's
// front and mini player) is the app's; the decisions on it are pure
// functions in ./tray-stack-model.ts. The stack hears a gesture, works out
// the next state there and hands it to `onStateChange` with what happened,
// and stores nothing. `useTrayStack` holds it in local state for a story or
// a simple app, with the usual moves on top.
//
// The cap lives in one place: wherever trays are opened (`openTray`'s
// `max`, `useTrayStack({ max })`). Opening past it evicts and says who went.
// The stack shows every tray it is given and never trims the state itself.
//
// The container: the stack lays itself over its nearest positioned ancestor
// (`absolute inset-0`), so it goes in a positioned box over the app: above
// it, below popovers, dialogs and toasts (z-40 under the overlays' 50).
// Menus inside a tray portal as they always do. On a phone put it in the
// `AppFrame`'s overlay slot (see Touch below).
//
// Bounds (`bounds`): free windows keep to one box, the docked modes (bottom
// and side) and the bar to another. Each is the window, the stack's own box
// (its parent), an element, or a rect getter; free defaults to the window,
// docked to the parent. So an app can mount the stack over its whole frame,
// keep the docked windows to its main surface and let free ones roam. Free
// moves snap to their box's edges and to the edges of any elements or lines
// the app names (`snapTo`). Sizes follow the mode's rules (`limits`) and the
// handles the mode's list (`edges`), both with defaults (see
// ./tray-stack-model.ts). The stack reports what its docked windows cover
// (`onSideInsetChange`, `onBottomInsetChange`); what the app does with that
// is its own.
//
// A `Tray` sits anywhere under the stack (inside a wrapper of the app's is
// fine) and tells the stack its id, title, icon and whether the app locks
// it. A tray the state does not list stays mounted and hidden; an id the
// state lists with no tray drawn is not shown.
//
// On a desktop there is one bar, always the same object: it floats a margin
// off the docked box's bottom right corner in every mode, over every window, and
// holds an item per tray, a divider, a menu (the three modes, checked,
// unless the app turns them off with `modes`, then the app's own items; no
// chip when it would be empty) and a close all. Every window wears the same
// card. The limits per mode are the model's (./tray-stack-model.ts):
//   - bottom: the bar runs sideways, each item its icon and title. An open
//     item widens to its window's width and carries that window's actions;
//     the window sits right on top of it, as wide, with no header of its own
//     (the item is its header). The open windows are one strip: side by
//     side in the bar's order, one height for all, never overlapping; when
//     they do not fit, the bar's row scrolls and the strip follows it. The
//     bar and the strip draw in a box over the docked one that clips them. A
//     window's left and right edges set its own width (the row grows or
//     shrinks, its neighbours shift along), its top edge the strip's height
//     (`bottomHeight`), a top corner both. `onBottomInsetChange` says how
//     far the strip reaches up
//   - side: one panel docked at the box's right, with a slim header (icon,
//     title, actions), its full height less the
//     margins, its width pulled from its left edge, up to half the box.
//     `onSideInsetChange` says how far it reaches in
//   - free: windows anywhere in their box, each dragged by its slim header and
//     resized from every edge and corner. Its header never leaves the box.
//     Pinned to its nearest corner of the box, so a resize of the box keeps
//     it where it was parked. A press anywhere on one brings it to the top
//   - in side and free the bar stands upright, icons alone, the titles in a
//     tooltip
//   - an item's click opens or shuts its window (in side it switches the
//     panel, or shuts it when it is the open one). A locked item is dimmed,
//     opens nothing, and its tooltip gives the app's reason
//
// A drag or a resize listens on the window, not on what was pressed, and
// stops (as a cancel) when the windows shown or the mode change under it, so
// a window shut mid-gesture never leaves one hanging.
//
// Keep alive: every tray stays mounted, in the DOM where the app put it,
// whatever the mode. A shut window is hidden and inert, never unmounted, so
// a scroll, an editor or a live view survives a shut, a switch of the panel
// or a change of mode.
//
// Focus and a11y: a tray is a non-modal dialog (`aria-modal="false"`),
// named by its title. No focus trap and no Esc: it shuts from its item and
// closes from its button, and the kit binds no global keys. The bar is a
// toolbar with one tab stop: the arrows along it, Home and End move, Enter
// or Space works the item, Delete on an item closes its tray. Each item
// says whether its window is expanded and which one it controls. A window
// that opens takes focus; one that shuts under focus hands it to its item;
// a tray closed out of the stack hands it to the window in front, or back
// where it came from. A move that waits on a tray drawn late is dropped
// once focus goes elsewhere. Restoring a saved stack on load moves nothing.
// Each resize handle is a labelled separator that names its keys: the
// arrows step 16, Shift 64, a double click goes back to the default. A free
// window's header takes the same keys to move it, with the same snap.
//
// Drag and drop (desktop only, native HTML5): the app may make the stack a
// drop target (`drop`) and its trays drag sources (`Tray` `drag`); the kit
// draws the states and the app says what a drag carries and means. The bar
// takes a drag whose types the app `accepts`, and the open windows too with
// `windows`. While one hovers the bar or a window, that box wears the drop
// mark: an Afterglow ring over a light wash (`markClassName` to restyle it),
// and the app's word for the drop on a badge, floating over the bar
// (`label`) or centered on the window (`windowLabel`). The mark is drawn over
// the box, so nothing in it moves. While a drag it takes is on anywhere on
// the page, an empty bar shows, laid over the page like the bar always is, so
// there is a bar to drop on. A tray with `drag` drags out by its bar item,
// and in side by its window's header (in free the header moves the window).
//
// A right-click anywhere on a window's header opens the app's `TrayHeader` `menu` as a
// context menu at the pointer, the same items its more menu holds. Not on
// touch: the sheet's header has its more menu.
//
// Motion: none on desktop. Windows, the bar, the side panel and drags appear
// and move as they are; only hover colors fade, on the fast token. The phone
// sheet keeps its own motion.
//
// Touch (../../lib/touch.ts): no modes, no bar. The same API as a bottom
// sheet, 90% of the container's height: the handle, then a header sized for
// the thumb with a tab per tray (the front one its icon and title, the ones
// behind their icon alone, named for a reader) and the front tray's actions
// at the kit's large step. Minimized it is the mini player: slid down until
// only the handle and the header show (`TRAY_TOUCH_BAR`), the body faded,
// inert and still mounted. A swipe down on the handle or the header
// minimizes; a swipe up (one bar's height is enough), a tap on the handle or
// the header's empty space, the restore button or any tab restores, that tab
// in front. The swipe is heard on the handle and the header only, so the
// body scrolls as ever. The header always has a minimize button: the front
// tray's `TrayMinimize`, or the stack's own when its header has none. The
// more menu shows only when the app gives it items. While open it rides up
// with the on-screen keyboard. It wears the bottom sheet's surface and motion
// but is not the vaul sheet: that one is modal and unmounts what it holds
// once closed, and a tray is neither. The sheet's bottom is the frame's
// `--frame-bottom` (outside a frame, the safe area), so it stands on the
// `BottomBar` while one shows. While minimized an app pads its main
// surface's bottom by exactly `TRAY_TOUCH_BAR`.
//
// Design refs:
//   language/elevation.md  level 2 floating: overlay ground, line, floating shadow
//                          (radius 8, not 6: a long lived window next to cards)
//   language/mobile.md     overlays become bottom sheets, no drag on touch
//   motion.md              base to enter and leave, fast for a switch, slow for the panel
//   cursor.md              grab on a free header, resize on the handles
//   a11y.md                non-modal dialog, no trap, a toolbar, labelled controls

import { ChevronDown, ChevronUp, Ellipsis, Plus, X } from "lucide-react";
import type * as React from "react";
import {
	createContext,
	memo,
	type ReactNode,
	useCallback,
	useContext,
	useEffect,
	useId,
	useLayoutEffect,
	useMemo,
	useRef,
	useState,
} from "react";
import { createPortal } from "react-dom";

import { useSwipeDismiss } from "../../lib/gestures";
import { useOnScreenKeyboard } from "../../lib/on-screen-keyboard";
import { useOverflowX } from "../../lib/overflow-x";
import { control } from "../../lib/recipes";
import { CLICK_SLOP, resizeLine } from "../../lib/resize";
import { ROVING_KEY, useRovingFocus } from "../../lib/roving";
import { useTouch } from "../../lib/touch";
import { cn } from "../../lib/utils";
import { Badge } from "./badge";
import { ContextMenu, ContextMenuContent, ContextMenuTrigger } from "./context-menu";
import {
	DropdownMenu,
	DropdownMenuContent,
	DropdownMenuRadioGroup,
	DropdownMenuRadioItem,
	DropdownMenuSeparator,
	DropdownMenuTrigger,
} from "./dropdown-menu";
import { IconButton } from "./icon-button";
import { Separator } from "./separator";
import { Tooltip, TooltipContent, TooltipTrigger } from "./tooltip";
import {
	closeAllTrays,
	closeTray,
	defaultTraySize,
	focusTray,
	isTrayOpen,
	moveTray,
	moveTrayRect,
	openTray,
	raiseTray,
	resizeTray,
	resizeTrayRect,
	setTrayBottomHeight,
	setTrayMode,
	setTraySideWidth,
	setTraysMinimized,
	shownFront,
	shownTrays,
	shownWindows,
	TRAY_BAR,
	TRAY_GAP,
	TRAY_MARGIN,
	TRAY_MAX,
	TRAY_TOUCH_BAR,
	type TrayArea,
	type TrayEdge,
	type TrayFocusMove,
	type TrayLimitRules,
	type TrayLimits,
	type TrayMode,
	type TrayPlace,
	type TrayPoint,
	type TrayRect,
	type TraySize,
	type TrayStackState,
	toggleTray,
	trayArea,
	trayBottomInset,
	trayEdgeSigns,
	trayFocusAfter,
	trayFreeRect,
	trayKeyDelta,
	trayLimits,
	trayPlaceOf,
	traySideRect,
	traySizeIn,
	trayStackState,
	trayTouchFocusAfter,
} from "./tray-stack-model";

/** What a change to the stack was, beside its new state. */
export type TrayChange =
	/** A window opened from its item (in side: the panel switched to it). */
	| { kind: "open"; id: string }
	/** A window shut to its item, the tray still in the stack. */
	| { kind: "hide"; id: string }
	/** A free window raised to the top, or the phone's sheet switched to a tab. */
	| { kind: "focus"; id: string }
	/** The phone's mini player opened again, `id` in front. */
	| { kind: "restore"; id: string }
	/** The phone's sheet parked as the mini player. */
	| { kind: "minimize" }
	/** A tray taken out of the stack. */
	| { kind: "close"; id: string }
	/** Every tray taken out of the stack. */
	| { kind: "closeAll"; ids: string[] }
	| { kind: "mode"; mode: TrayMode }
	/**
	 * A window resized (null: back to the default). A free one pulled by a
	 * left or top edge moved too (`place`). In bottom, a pull with a side in
	 * it: `size` is the window as drawn, its height the strip's.
	 */
	| { kind: "resize"; id: string; size: TraySize | null; place?: TrayPlace }
	/** The bottom strip's height, from a window's top edge (null: back to the default). */
	| { kind: "bottomHeight"; height: number | null }
	/** A free window moved: its new place, pinned to its nearest corner. */
	| { kind: "move"; id: string; point: TrayPlace | null }
	| { kind: "sideWidth"; width: number | null };

/**
 * The stack as a drop target (`TrayStack` `drop`): the bar, and the open
 * windows when `windows`. The kit reads nothing of a drag but its types,
 * all a browser shows while it moves; what the drop means is the app's.
 */
export type TrayDrop = {
	/** Whether the stack takes a drag carrying `types` (its `DataTransfer.types`). */
	accepts: (types: readonly string[]) => boolean;
	/** The drop: its transfer, and the window it landed on (null: the bar). */
	onDrop: (data: DataTransfer, on: { tray: string | null }) => void;
	/** Whether an open window takes the drop too. False by default. */
	windows?: boolean;
	/** What a drop on the bar does, said over the bar while a drag hovers it. */
	label?: string;
	/** What a drop on a window does, said on the window while a drag hovers it. */
	windowLabel?: string;
	/** Classes for the drop mark (ring and wash) over the hovered bar or window. */
	markClassName?: string;
	/** The drop effect the pointer shows. "move" by default. */
	effect?: DataTransfer["dropEffect"];
};

/**
 * A tray as a drag source (`Tray` `drag`): its bar item, and in side its
 * window's header. Not in free, where the header moves the window, and not on
 * touch. The app puts what the drag carries on the transfer.
 */
export type TrayDrag = {
	onDragStart: (e: React.DragEvent<HTMLElement>) => void;
	onDragEnd?: (e: React.DragEvent<HTMLElement>) => void;
};

/** The three modes, in the layout menu's order, with their names. */
export const TRAY_MODES: readonly { mode: TrayMode; label: string }[] = [
	{ mode: "bottom", label: "To bottom" },
	{ mode: "side", label: "To side" },
	{ mode: "free", label: "Free" },
];

/** The edges a window resizes from, per mode: never the side a docked one rests on. */
const EDGES: Record<TrayMode, readonly TrayEdge[]> = {
	bottom: ["top", "left", "right", "top-left", "top-right"],
	free: ["top", "right", "bottom", "left", "top-left", "top-right", "bottom-left", "bottom-right"],
	side: ["left"],
};

const EDGE_LABEL: Record<TrayEdge, string> = {
	top: "Resize height",
	bottom: "Resize height",
	left: "Resize width",
	right: "Resize width",
	"top-left": "Resize",
	"top-right": "Resize",
	"bottom-left": "Resize",
	"bottom-right": "Resize",
};

/**
 * The press on a header that starts no drag: on a control, on a tab, or on
 * anything marked.
 */
const NO_DRAG =
	"button, a, input, textarea, select, [role=button], [role=tab], [role=separator], [contenteditable], [data-slot=tray-tab], [data-no-drag]";

/** Slack past a transition's own length before the wait gives up on its end, ms. */
const TRANSITION_SLACK_MS = 60;

/**
 * How long a move of focus into the stack holds against a focus moved back
 * out by script (a menu or dialog that closed giving its trigger focus back),
 * ms. Any press or key of the user's ends it sooner.
 */
const FOCUS_CLAIM_MS = 1000;

/** The z order inside the layer: the windows, then the bar. */
const Z_WINDOW = 10;
const Z_BAR = 100;

/**
 * Where the stack lays out before it is measured (no ResizeObserver, as
 * under jsdom): one box too big to clamp anything.
 */
const UNMEASURED: Measured = {
	layer: { width: 10000, height: 10000 },
	at: { x: 0, y: 0 },
	area: trayArea(10000, 10000),
};

/**
 * A box a mode keeps to: the window (the viewport), the stack's own box
 * (`parent`), an element (or a ref to one), or a getter of a rect in the
 * viewport's px. One that is not there yet (null) reads as the parent.
 */
export type TrayBounds =
	| "window"
	| "parent"
	| HTMLElement
	| null
	| React.RefObject<HTMLElement | null>
	| (() => { left: number; top: number; width: number; height: number } | null);

/** A line a free move snaps to: an element's (or a ref's) four edges, or one line in the stack's px. */
export type TraySnap =
	| HTMLElement
	| React.RefObject<HTMLElement | null>
	| { x: number }
	| { y: number };

/** The stack's box and its layout area, measured. */
/** The stack's box (its size, and its top left in the viewport) and its layout area, measured. */
type Measured = { layer: TraySize; at: TrayPoint; area: TrayArea };

function elementOf(x: TrayBounds | TraySnap | undefined): HTMLElement | null {
	if (!x || typeof x === "string" || typeof x === "function") return null;
	if (typeof HTMLElement !== "undefined" && x instanceof HTMLElement) return x;
	return "current" in x ? (x.current ?? null) : null;
}

/** `bounds` as a box in the viewport's px; null for the parent. */
function viewportBox(
	bounds: TrayBounds | undefined,
): { left: number; top: number; width: number; height: number } | null {
	if (bounds === "window") {
		const doc = document.documentElement;
		return {
			left: 0,
			top: 0,
			width: doc.clientWidth || window.innerWidth,
			height: doc.clientHeight || window.innerHeight,
		};
	}
	if (typeof bounds === "function") return bounds();
	const el = elementOf(bounds);
	return el ? el.getBoundingClientRect() : null;
}

/** The element in `root` whose `attr` is `value`, read without building a selector from it. */
function byData(
	root: HTMLElement,
	selector: string,
	attr: string,
	value: string,
): HTMLElement | null {
	for (const el of root.querySelectorAll<HTMLElement>(selector)) {
		if (el.getAttribute(attr) === value) return el;
	}
	return null;
}

/** How long `el`'s transition runs, ms: the longest duration and delay its style gives. */
function transitionMs(el: Element): number {
	const style = getComputedStyle(el);
	const read = (list: string) =>
		list
			.split(",")
			.map((v) => {
				const n = Number.parseFloat(v);
				if (!Number.isFinite(n)) return 0;
				return v.trim().endsWith("ms") ? n : n * 1000;
			})
			.reduce((a, b) => Math.max(a, b), 0);
	return read(style.transitionDuration || "0s") + read(style.transitionDelay || "0s");
}

type BodyHold = { cursor: string; select: string } | null;

/** Hold a cursor on the body, and no text selection, while a drag lasts. */
function holdBody(saved: React.RefObject<BodyHold>, cursor: string): void {
	const s = document.body.style;
	saved.current ??= { cursor: s.cursor, select: s.userSelect };
	s.cursor = cursor;
	s.userSelect = "none";
}

/** Give the body back what it had before the drag. */
function freeBody(saved: React.RefObject<BodyHold>): void {
	if (!saved.current) return;
	document.body.style.cursor = saved.current.cursor;
	document.body.style.userSelect = saved.current.select;
	saved.current = null;
}

function reducedMotion(): boolean {
	return (
		typeof window !== "undefined" &&
		typeof window.matchMedia === "function" &&
		window.matchMedia("(prefers-reduced-motion: reduce)").matches
	);
}

/**
 * Follow one pointer from `e` on the window until it lifts: `onMove` with the
 * distance from the press, at most once a frame, `onEnd` with whether it was
 * cancelled. Returns the stop, which ends it as a cancel.
 */
function trackPointer(
	e: React.PointerEvent,
	onMove: (dx: number, dy: number) => void,
	onEnd: (cancelled: boolean) => void,
): () => void {
	const id = e.pointerId;
	const x = e.clientX;
	const y = e.clientY;
	let frame = 0;
	let last: { dx: number; dy: number } | null = null;
	const flush = () => {
		frame = 0;
		if (last) onMove(last.dx, last.dy);
	};
	const move = (ev: PointerEvent) => {
		if (ev.pointerId !== id) return;
		last = { dx: ev.clientX - x, dy: ev.clientY - y };
		if (!frame) frame = requestAnimationFrame(flush);
	};
	const finish = (cancelled: boolean) => {
		window.removeEventListener("pointermove", move);
		window.removeEventListener("pointerup", up);
		window.removeEventListener("pointercancel", cancel);
		if (frame) cancelAnimationFrame(frame);
		frame = 0;
		// The last move lands before the end, so the release sees where it was.
		if (!cancelled) flush();
		onEnd(cancelled);
	};
	const up = (ev: PointerEvent) => {
		if (ev.pointerId === id) finish(false);
	};
	const cancel = (ev: PointerEvent) => {
		if (ev.pointerId === id) finish(true);
	};
	window.addEventListener("pointermove", move);
	window.addEventListener("pointerup", up);
	window.addEventListener("pointercancel", cancel);
	let stopped = false;
	return () => {
		if (stopped) return;
		stopped = true;
		finish(true);
	};
}

/** The cursor a resize from `edge` holds. */
function edgeCursor(edge: TrayEdge): string {
	const s = trayEdgeSigns(edge);
	if (!s.y) return "ew-resize";
	if (!s.x) return "ns-resize";
	return s.x === s.y ? "nwse-resize" : "nesw-resize";
}

/**
 * Where a handle sits and how it draws: an edge is an 8 band on the border
 * line, inset from the ends so a corner wins there, drawing the kit's resize
 * line just inside; a corner is a 16 square on the window's corner, drawing
 * the line's two arms along the edges.
 */
function edgeClasses(edge: TrayEdge): string {
	switch (edge) {
		case "left":
			return cn(
				"absolute inset-y-3 -left-1 w-2 cursor-ew-resize",
				resizeLine,
				"after:inset-y-0 after:left-1 after:w-0.5",
			);
		case "right":
			return cn(
				"absolute inset-y-3 -right-1 w-2 cursor-ew-resize",
				resizeLine,
				"after:inset-y-0 after:right-1 after:w-0.5",
			);
		case "top":
			return cn(
				"absolute inset-x-3 -top-1 h-2 cursor-ns-resize",
				resizeLine,
				"after:inset-x-0 after:top-1 after:h-0.5",
			);
		case "bottom":
			return cn(
				"absolute inset-x-3 -bottom-1 h-2 cursor-ns-resize",
				resizeLine,
				"after:inset-x-0 after:bottom-1 after:h-0.5",
			);
		case "top-left":
			return cn(
				"absolute -top-2 -left-2 size-4 cursor-nwse-resize rounded-sm",
				"after:absolute after:top-2 after:left-2 after:size-3 after:rounded-tl-lg after:border-t-2 after:border-l-2",
			);
		case "bottom-right":
			return cn(
				"absolute -right-2 -bottom-2 size-4 cursor-nwse-resize rounded-sm",
				"after:absolute after:right-2 after:bottom-2 after:size-3 after:rounded-br-lg after:border-r-2 after:border-b-2",
			);
		case "top-right":
			return cn(
				"absolute -top-2 -right-2 size-4 cursor-nesw-resize rounded-sm",
				"after:absolute after:top-2 after:right-2 after:size-3 after:rounded-tr-lg after:border-t-2 after:border-r-2",
			);
		case "bottom-left":
			return cn(
				"absolute -bottom-2 -left-2 size-4 cursor-nesw-resize rounded-sm",
				"after:absolute after:bottom-2 after:left-2 after:size-3 after:rounded-bl-lg after:border-b-2 after:border-l-2",
			);
	}
}

/** A corner's arms: the kit's resize line, drawn as two borders. */
const CORNER_LINE = [
	"after:border-accent after:opacity-0 after:transition-opacity after:duration-(--duration-fast)",
	"hover:after:opacity-60 data-[dragging]:after:opacity-100 focus-visible:after:opacity-100",
].join(" ");

// -- Contexts -----------------------------------------------------------------

/** What the stack knows of a tray drawn under it: enough for its item or tab. */
type TrayEntry = {
	title: string;
	icon?: ReactNode;
	domId: string;
	locked?: boolean | string;
	/** Read at the drag, so the latest handlers run. */
	drag?: TrayDrag;
};

/** Where a drag the stack takes hovers: the bar (`tray` null) or a window, and the tray it stands for. */
type DropOver = { tray: string | null };

/** A drop site's handlers. */
type DropHandlers = Pick<
	React.HTMLAttributes<HTMLElement>,
	"onDragOver" | "onDragLeave" | "onDrop"
>;

/** Where and how big a desktop window draws, and what its handles may pull it to. */
type Placement = {
	style: React.CSSProperties;
	size: TraySize;
	z: number;
	limits: TrayLimits;
	edges: readonly TrayEdge[];
};

type StackContextValue = {
	touch: boolean;
	mode: TrayMode;
	// Touch: the sheet.
	/** The tray drawn in the sheet: the front one, or one leaving with the sheet. */
	visible: string | null;
	/** The sheet is open: a front tray, not parked. */
	open: boolean;
	minimized: boolean;
	/** Where the front tray's `TrayHeader` puts its children on touch: the header's end. */
	actions: HTMLElement | null;
	toggle: () => void;
	// Desktop: the windows.
	/** The windows drawn open, in raise order. */
	windows: readonly string[];
	/** The open bottom items' action slots, by id. */
	itemSlots: Readonly<Record<string, HTMLElement | null>>;
	place: (id: string) => Placement;
	/** The handle a live resize came from, by id. */
	resizing: { id: string; edge: TrayEdge } | null;
	moving: string | null;
	raise: (id: string) => void;
	startMove: (e: React.PointerEvent, id: string) => void;
	/** A free window's header's arrow keys: move it. */
	keyMove: (e: React.KeyboardEvent, id: string) => void;
	resizer: (id: string, edge: TrayEdge) => React.HTMLAttributes<HTMLDivElement>;
	close: (id: string) => void;
	register: (id: string, entry: TrayEntry) => void;
	unregister: (id: string) => void;
	/** A window's drop handlers (`TrayDrop` `windows`), none when it takes no drop. */
	dropOn: (id: string) => DropHandlers;
	/** The window a drag the stack takes hovers, null for none. */
	dropOver: string | null;
	/** What a hovered window's drop mark says, and its classes (`TrayDrop`). */
	dropMark: { windowLabel?: string; className?: string };
};

const StackContext = createContext<StackContextValue | null>(null);

function useStack(part: string): StackContextValue {
	const ctx = useContext(StackContext);
	if (!ctx) throw new Error(`${part} must be inside a TrayStack`);
	return ctx;
}

type TrayContextValue = {
	id: string;
	title: string;
	icon?: ReactNode;
	/** The window's own header slot, side and free. */
	slot: HTMLElement | null;
};

const TrayContext = createContext<TrayContextValue | null>(null);

function useTray(part: string): TrayContextValue {
	const ctx = useContext(TrayContext);
	if (!ctx) throw new Error(`${part} must be inside a Tray`);
	return ctx;
}

// -- useTrayStack ------------------------------------------------------------

export type TrayStackActions = {
	/** Open `id`'s window in front, adding it to the stack. Returns the ids evicted past the cap. */
	open: (id: string) => string[];
	/** Open or shut `id`'s window, as its item does. */
	toggle: (id: string) => void;
	/** Take `id` out of the stack. */
	close: (id: string) => void;
	/** Empty the stack. */
	closeAll: () => void;
	/** Bring `id` forward on the phone. */
	focus: (id: string) => void;
	/** Lay the windows out another way. */
	setMode: (mode: TrayMode) => void;
};

export type UseTrayStackOptions = {
	/** How many trays the stack holds: the one cap. 3 by default. */
	max?: number;
	/** Where the stack starts. */
	initial?: Partial<TrayStackState>;
};

/**
 * A tray stack's state held in local state: the state, the setter to hand
 * `TrayStack` as `onStateChange`, and the usual moves.
 */
export function useTrayStack({
	max = TRAY_MAX,
	initial,
}: UseTrayStackOptions = {}): [TrayStackState, (next: TrayStackState) => void, TrayStackActions] {
	const [state, setOwn] = useState(() => trayStackState(initial));
	const latest = useRef({ state, max });
	latest.current = { state, max };
	const setState = useCallback((next: TrayStackState) => {
		latest.current.state = next;
		setOwn(next);
	}, []);
	const actions = useMemo<TrayStackActions>(
		() => ({
			open: (id) => {
				const { state: next, evicted } = openTray(latest.current.state, id, latest.current.max);
				setState(next);
				return evicted;
			},
			toggle: (id) => setState(toggleTray(latest.current.state, id)),
			close: (id) => setState(closeTray(latest.current.state, id)),
			closeAll: () => setState(closeAllTrays(latest.current.state)),
			focus: (id) => setState(focusTray(latest.current.state, id)),
			setMode: (mode) => setState(setTrayMode(latest.current.state, mode)),
		}),
		[setState],
	);
	return [state, setState, actions];
}

// -- TrayStack ---------------------------------------------------------------

export interface TrayStackProps
	extends Omit<React.HTMLAttributes<HTMLDivElement>, "children" | "onChange"> {
	state: TrayStackState;
	/** Every gesture's next state, and what it was. */
	onStateChange: (next: TrayStackState, change: TrayChange) => void;
	/** The bar's (on touch the tab bar's) accessible name. "Floating windows" by default. */
	label?: string;
	/** The app's items in the bar's menu, after the modes: kit `DropdownMenuItem`s. */
	menu?: ReactNode;
	/**
	 * Whether the bar's menu offers the three modes (bottom, side, free). True
	 * by default. Off, the menu holds only `menu`, and with no `menu` the bar
	 * draws no menu chip at all.
	 */
	modes?: boolean;
	/**
	 * How far the bar sits off the docked box's right and bottom edges, px:
	 * one number for both, or each axis. 20 by default; keep to the spacing
	 * scale (16, 20, 24). The windows' margins and the insets follow it.
	 */
	offset?: number | { x?: number; y?: number };
	/**
	 * The boxes the windows keep to: `free` for free windows ("window" by
	 * default), `docked` for bottom, side and the bar ("parent" by default).
	 */
	bounds?: { free?: TrayBounds; docked?: TrayBounds };
	/** More lines a free move snaps to, beside its box's edges. */
	snapTo?: readonly TraySnap[];
	/** Size rules per mode, over the defaults (`TRAY_LIMIT_RULES`). */
	limits?: TrayLimitRules;
	/** The handles per mode, over the defaults (bottom: top, left, right and the top corners; free: all; side: left). */
	edges?: Partial<Record<TrayMode, readonly TrayEdge[]>>;
	/**
	 * How far the side panel reaches in from the docked box's right edge: its
	 * width and gutter while it is open in side, live while it is pulled, else
	 * 0. Called on each change.
	 */
	onSideInsetChange?: (inset: number) => void;
	/**
	 * How far the tallest bottom window reaches up from the docked box's
	 * bottom edge while any is open in bottom, live while one is pulled, else
	 * 0. Called on each change.
	 */
	onBottomInsetChange?: (inset: number) => void;
	/**
	 * The stack as a drop target: the bar, and the open windows when asked.
	 * While a drag it takes is on, the bar shows even with no tray in it.
	 * Desktop only.
	 */
	drop?: TrayDrop;
	/** The trays: `Tray` elements, anywhere under the stack. */
	children?: ReactNode;
}

/**
 * Where focus goes once the stack has drawn what a change asked for. A
 * gesture's own target holds over what the change would pick: through the
 * change that closed `after`, or through the next change when `once`. Focus
 * landing outside drops it.
 */
type FocusIntent = NonNullable<TrayFocusMove> & { after?: string; once?: boolean };

/** What the sheet keeps drawing while it leaves, the last tray gone. */
type Held = {
	id: string;
	children: ReactNode;
	tabs: readonly string[];
	entries: ReadonlyMap<string, TrayEntry>;
	minimized: boolean;
};

/** A live bar item's button or tab in `root`. */
function stopOf(root: HTMLElement | null, id: string): HTMLElement | null {
	if (!root) return null;
	const tab = byData(root, '[data-slot="tray-tab"]:not([data-leaving])', "data-tray-tab", id);
	if (tab) return tab.querySelector<HTMLElement>('[data-slot="tray-tab-button"]');
	return (
		byData(root, '[data-slot="tray-item"]', "data-tray-item", id)?.querySelector<HTMLElement>(
			'[data-slot="tray-item-button"]',
		) ?? null
	);
}

/** The tray `el` belongs to: its window, or its bar item (in bottom, the window's header). */
function trayOf(el: Element): string | null {
	return (
		el.closest<HTMLElement>('[data-slot="tray"]')?.dataset.trayId ??
		el.closest<HTMLElement>('[data-slot="tray-item"]')?.dataset.trayItem ??
		null
	);
}

/** Whether a tray's element is live: drawn in front or open, and not inert. */
function liveTray(el: HTMLElement): boolean {
	const s = el.dataset.state;
	return (s === "front" || s === "open") && !el.closest("[inert]");
}

/** The fields a gesture changes, held as a draft while it lasts. */
type Geometry = Pick<TrayStackState, "sizes" | "positions" | "sideWidth" | "bottomHeight">;

function geometryOf(state: TrayStackState): Geometry {
	const { sizes, positions, sideWidth, bottomHeight } = state;
	return { sizes, positions, sideWidth, bottomHeight };
}

/** A live gesture: the geometry it has reached, on which window, from which handle (null: a move). */
type Draft = { geo: Geometry; id: string; edge: TrayEdge | null };

function sameMeasure(a: Measured | null, b: Measured): boolean {
	return !!a && JSON.stringify(a) === JSON.stringify(b);
}

function TrayStack({
	state,
	onStateChange,
	label = "Floating windows",
	menu,
	modes = true,
	offset,
	bounds,
	snapTo,
	limits: rules,
	edges,
	onSideInsetChange,
	onBottomInsetChange,
	drop,
	className,
	children,
	...props
}: TrayStackProps) {
	const touch = useTouch();
	const { mode } = state;
	// The bar's offset, and what follows it: the windows' margins and the
	// side gutter (the bar and a margin either side of it).
	const ox = typeof offset === "number" ? offset : (offset?.x ?? TRAY_MARGIN);
	const oy = typeof offset === "number" ? offset : (offset?.y ?? TRAY_MARGIN);
	const margin = useMemo(() => ({ x: ox, y: oy }), [ox, oy]);
	const sideGutter = TRAY_BAR + 2 * ox;

	// The trays drawn under the stack, by id: each one says so as it mounts.
	// Only a new title or lock draws again; an icon (inline JSX, new every
	// render) is kept as it comes, for the next draw.
	const [entries, setEntries] = useState<ReadonlyMap<string, TrayEntry>>(() => new Map());
	const register = useCallback((id: string, entry: TrayEntry) => {
		setEntries((m) => {
			const was = m.get(id);
			if (
				was &&
				was.title === entry.title &&
				was.domId === entry.domId &&
				was.locked === entry.locked &&
				!was.drag === !entry.drag
			) {
				was.icon = entry.icon;
				was.drag = entry.drag;
				return m;
			}
			return new Map(m).set(id, { ...entry });
		});
	}, []);
	const unregister = useCallback((id: string) => {
		setEntries((m) => {
			if (!m.has(id)) return m;
			const next = new Map(m);
			next.delete(id);
			return next;
		});
	}, []);

	const drawnIds = useMemo(() => new Set(entries.keys()), [entries]);
	// Drawn and not locked: what may show a window or a sheet.
	const liveIds = useMemo(
		() => new Set([...entries].filter(([, e]) => !e.locked).map(([id]) => id)),
		[entries],
	);
	const shown = useMemo(() => shownTrays(state, drawnIds), [state, drawnIds]);
	const windows = useMemo(() => shownWindows(state, liveIds), [state, liveIds]);
	// The set, not the raise order: a press that raises a window must not stop its own drag.
	const windowsKey = [...windows].sort().join("\n");
	// The windows the state opens, drawn yet or not (only a known lock holds
	// one shut): what focus follows, so a move into a window waits for it.
	const asked = useMemo(
		() => shownWindows(state, new Set(state.order.filter((id) => !entries.get(id)?.locked))),
		[state, entries],
	);
	// The phone's sheet.
	const front = shownFront(state, liveIds);
	const up = front !== null;
	const open = up && !state.minimized;

	const latest = useRef({ state, onStateChange });
	latest.current = { state, onStateChange };
	const change = useCallback((next: TrayStackState, what: TrayChange) => {
		if (next === latest.current.state) return;
		latest.current.onStateChange(next, what);
	}, []);

	const layerRef = useRef<HTMLDivElement | null>(null);
	const barRef = useRef<HTMLDivElement | null>(null);
	// What leaves when the sheet closes.
	const leaveRef = useRef<HTMLDivElement | null>(null);
	// The sheet header's end, where the front tray's `TrayHeader` draws on touch.
	const [actions, setActions] = useState<HTMLElement | null>(null);
	// The open bottom items' action slots, where their trays' headers draw.
	const [itemSlots, setItemSlots] = useState<Readonly<Record<string, HTMLElement | null>>>({});
	const slotRef = useCallback((id: string, el: HTMLElement | null) => {
		setItemSlots((s) => (s[id] === el ? s : { ...s, [id]: el }));
	}, []);

	// The boxes the modes keep to and the snap lines, in the stack's own px,
	// for the layout and the clamps. Measured after every render (the app's
	// boxes are read off the page, cheap) and again on any resize of the
	// stack, the elements named or the window. Unmeasured (no ResizeObserver,
	// as under jsdom) the stack lays out in one box too big to clamp anything.
	const [measured, setMeasured] = useState<Measured | null>(null);
	const given = useRef({ bounds, snapTo });
	given.current = { bounds, snapTo };
	const measure = useCallback(() => {
		const el = layerRef.current;
		if (!el || typeof ResizeObserver === "undefined") return;
		const box = el.getBoundingClientRect();
		const width = Math.round(box.width);
		const height = Math.round(box.height);
		// A box not laid out yet (inside a hidden tab) reads 0: no answer.
		if (width <= 0 || height <= 0) return;
		const own: TrayRect = { x: 0, y: 0, width, height };
		const rectOfBox = (b: TrayBounds | undefined): TrayRect => {
			const r = viewportBox(b);
			if (!r || r.width <= 0 || r.height <= 0) return own;
			return {
				x: Math.round(r.left - box.left),
				y: Math.round(r.top - box.top),
				width: Math.round(r.width),
				height: Math.round(r.height),
			};
		};
		const { bounds: b, snapTo: snaps } = given.current;
		const lines = { x: [] as number[], y: [] as number[] };
		for (const snap of snaps ?? []) {
			const target = elementOf(snap as TraySnap);
			if (target) {
				const r = target.getBoundingClientRect();
				lines.x.push(Math.round(r.left - box.left), Math.round(r.right - box.left));
				lines.y.push(Math.round(r.top - box.top), Math.round(r.bottom - box.top));
			} else if ("x" in snap && typeof snap.x === "number") lines.x.push(snap.x);
			else if ("y" in snap && typeof snap.y === "number") lines.y.push(snap.y);
		}
		const next: Measured = {
			layer: { width, height },
			at: { x: Math.round(box.left), y: Math.round(box.top) },
			area: {
				free: rectOfBox(b?.free ?? "window"),
				docked: rectOfBox(b?.docked ?? "parent"),
				lines,
			},
		};
		setMeasured((was) => (sameMeasure(was, next) ? was : next));
	}, []);
	useLayoutEffect(() => {
		if (!touch) measure();
	});
	// What to watch: the stack's box and every element named.
	const watched = [bounds?.free, bounds?.docked, ...(snapTo ?? [])]
		.map((x) => elementOf(x as TrayBounds))
		.filter((x): x is HTMLElement => x !== null);
	const watchKey = useRef<{ els: HTMLElement[]; n: number }>({ els: [], n: 0 });
	if (
		watched.length !== watchKey.current.els.length ||
		watched.some((x, i) => x !== watchKey.current.els[i])
	) {
		watchKey.current = { els: watched, n: watchKey.current.n + 1 };
	}
	const watchN = watchKey.current.n;
	// biome-ignore lint/correctness/useExhaustiveDependencies: `watchN` stands for the elements watched
	useEffect(() => {
		const el = layerRef.current;
		if (!el || touch || typeof ResizeObserver === "undefined") return;
		const observer = new ResizeObserver(measure);
		observer.observe(el);
		for (const x of watchKey.current.els) observer.observe(x);
		window.addEventListener("resize", measure);
		// A scroll anywhere may carry the stack across the viewport, where
		// free windows are held (see the frame below).
		window.addEventListener("scroll", measure, { capture: true, passive: true });
		return () => {
			observer.disconnect();
			window.removeEventListener("resize", measure);
			window.removeEventListener("scroll", measure, { capture: true });
		};
	}, [touch, measure, watchN]);
	const { layer, at, area } = measured ?? UNMEASURED;
	// The box the windows and the bar draw in, in the layer's px: the docked
	// box in bottom, the free one in free, the layer in side (see the frame).
	const box: TrayRect = !measured
		? { x: 0, y: 0, ...layer }
		: mode === "bottom"
			? area.docked
			: mode === "free"
				? area.free
				: { x: 0, y: 0, ...layer };
	const st = area.docked;

	// A live gesture's geometry: a resize, a move, the panel pulled. The
	// layout reads it over the state's until the gesture ends.
	const [draft, setDraft] = useState<Draft | null>(null);
	const geo: TrayStackState = draft ? { ...state, ...draft.geo } : state;

	// Bottom: each open window stands on its item, as wide. The items are
	// measured from the right, the edge the bar is held by, so a width pulled
	// on one moves nothing to its right; and the bar's top, which they rest
	// over. The bar's row scrolls when they do not fit, and they follow it.
	// All of it in the dock's own px: in bottom the bar and the windows draw
	// in a box over the docked one that clips them (`frameRef`).
	const frameRef = useRef<HTMLDivElement | null>(null);
	const [anchors, setAnchors] = useState<{
		right: Readonly<Record<string, number>>;
		lift: number;
	}>({ right: {}, lift: oy + TRAY_BAR });
	const [, remeasure] = useState(0);
	useLayoutEffect(() => {
		const frame = frameRef.current;
		const bar = barRef.current;
		if (touch || mode !== "bottom" || !frame || !bar) return;
		const box = frame.getBoundingClientRect();
		const right: Record<string, number> = {};
		for (const el of bar.querySelectorAll<HTMLElement>('[data-slot="tray-item"]')) {
			const id = el.dataset.trayItem;
			if (id !== undefined) right[id] = Math.round(box.right - el.getBoundingClientRect().right);
		}
		const lift = Math.round(box.bottom - bar.getBoundingClientRect().top);
		setAnchors((was) => {
			const same =
				was.lift === lift &&
				Object.keys(right).length === Object.keys(was.right).length &&
				Object.entries(right).every(([k, v]) => was.right[k] === v);
			return same ? was : { right, lift };
		});
	});
	useEffect(() => {
		const bar = barRef.current;
		if (touch || !bar || typeof ResizeObserver === "undefined") return;
		const observer = new ResizeObserver(() => remeasure((n) => n + 1));
		observer.observe(bar);
		return () => observer.disconnect();
	}, [touch]);
	// The layout: bottom on the items, side the panel, free each on its own.
	const row = mode === "bottom" ? windows : [];
	const rectOf = (id: string): TrayRect => {
		if (mode === "side") return traySideRect(geo, area, margin, rules);
		if (mode === "free") return trayFreeRect(geo, id, area, margin, rules);
		// In the layer's px, for the handles' limits and the inset; drawn off
		// the dock's own corner (`place`).
		const size = traySizeIn(geo, id, area, margin, rules);
		return {
			x: st.x + st.width - (anchors.right[id] ?? ox) - size.width,
			y: st.y + st.height - anchors.lift - TRAY_GAP - size.height,
			...size,
		};
	};
	const limitsOf = (_id: string, rect: TrayRect): TrayLimits => {
		const limits = trayLimits(mode, area, margin, rect, rules);
		// Bottom: a wider window makes the bar's row longer, never stopped
		// by the box's sides, only by the max.
		return mode === "bottom"
			? { ...limits, left: Number.NEGATIVE_INFINITY, right: Number.POSITIVE_INFINITY }
			: limits;
	};

	const place = (id: string): Placement => {
		const r = rectOf(id);
		const z = mode === "free" ? Z_WINDOW + Math.max(0, windows.indexOf(id)) : Z_WINDOW;
		const size = { width: r.width, height: r.height };
		const right = layer.width - r.x - r.width;
		const bottom = layer.height - r.y - r.height;
		const style: React.CSSProperties =
			mode === "free"
				? { left: r.x - box.x, top: r.y - box.y, width: r.width, height: r.height, zIndex: z }
				: mode === "side"
					? { top: r.y, bottom, right, width: r.width, zIndex: z }
					: {
							right: anchors.right[id] ?? ox,
							bottom: anchors.lift + TRAY_GAP,
							width: r.width,
							height: r.height,
							zIndex: z,
						};
		return { style, size, z, limits: limitsOf(id, r), edges: edges?.[mode] ?? EDGES[mode] };
	};

	// The insets the app moves its body by, live while a window is pulled.
	const sideInset =
		!touch && mode === "side" && windows.length ? rectOf(windows[0]).width + sideGutter : 0;
	const bottomInset =
		!touch && mode === "bottom" && row.length ? trayBottomInset(row.map(rectOf), area) : 0;
	useInsetReport(sideInset, onSideInsetChange);
	useInsetReport(bottomInset, onBottomInsetChange);

	// The phone's front tray stays drawn while the sheet leaves. Parked, it is
	// still there. Closed, the app may have let it go already, so the children
	// (and the tabs) as they last were with it up stand in until the sheet is
	// gone: its transition's end, or its length (read off its style, the
	// motion token) and a little more when no end comes.
	const held = useRef<Held | null>(null);
	const [, release] = useState(0);
	if (touch && up && front) {
		held.current = { id: front, children, tabs: shown, entries, minimized: state.minimized };
	}
	const leaving = touch && !up ? held.current : null;
	const drawn = leaving ? leaving.children : children;
	useEffect(() => {
		if (!leaving) return;
		const el = leaveRef.current;
		let done = false;
		const letGo = () => {
			if (done) return;
			done = true;
			held.current = null;
			release((n) => n + 1);
		};
		const ms = el && !reducedMotion() ? transitionMs(el) : 0;
		const end = (e: TransitionEvent) => {
			if (e.target === el) letGo();
		};
		el?.addEventListener("transitionend", end);
		const timer = window.setTimeout(letGo, ms > 0 ? ms + TRANSITION_SLACK_MS : 0);
		return () => {
			done = true;
			el?.removeEventListener("transitionend", end);
			window.clearTimeout(timer);
		};
	}, [leaving]);
	const visible = up ? front : (leaving?.id ?? null);
	const shaded = up ? state.minimized : (leaving?.minimized ?? false);
	const tabs = up ? shown : (leaving?.tabs ?? []);
	const tabEntries = up ? entries : (leaving?.entries ?? entries);

	// -- Focus ----------------------------------------------------------------

	// Where focus was before it came into the stack, to go back to once the
	// stack empties: the element it came from, or nothing when it came from
	// nowhere. Focus landing outside drops a move still waiting to be made.
	const before = useRef<HTMLElement | null>(null);
	const intent = useRef<FocusIntent | null>(null);
	// The tray focus was last in, for when what held it goes and focus drops
	// to the page.
	const heldIn = useRef<string | null>(null);
	// The element the stack just moved focus to, for a little while: a menu
	// item or a dialog that opened a tray gives focus back to its trigger
	// once it has closed, a macrotask or an exit animation later, and that
	// move out takes it straight back in. The user's own press or key ends it.
	const claim = useRef<{ el: HTMLElement; until: number } | null>(null);
	useEffect(() => {
		const layer = layerRef.current;
		if (!layer) return;
		const onFocusIn = (e: FocusEvent) => {
			const into = e.target instanceof Node && layer.contains(e.target);
			if (!into) {
				const held = claim.current;
				claim.current = null;
				if (
					held &&
					performance.now() < held.until &&
					layer.contains(held.el) &&
					!held.el.closest("[inert]")
				) {
					held.el.focus({ preventScroll: true });
					return;
				}
				intent.current = null;
				heldIn.current = null;
				return;
			}
			heldIn.current = trayOf(e.target as Element);
			const from = e.relatedTarget;
			if (from instanceof Node && layer.contains(from)) return;
			before.current = from instanceof HTMLElement ? from : null;
		};
		const onInput = () => {
			claim.current = null;
		};
		document.addEventListener("focusin", onFocusIn);
		document.addEventListener("pointerdown", onInput, true);
		document.addEventListener("keydown", onInput, true);
		return () => {
			document.removeEventListener("focusin", onFocusIn);
			document.removeEventListener("pointerdown", onInput, true);
			document.removeEventListener("keydown", onInput, true);
		};
	}, []);

	// A change of state says where focus should go; it goes there once the
	// stack draws it live (a tray just opened registers a render later). The
	// state the stack mounted with is a restore, not a change: focus stays.
	const seen = useRef({ state, windows: asked });
	useEffect(() => {
		const layer = layerRef.current;
		if (!layer) return;
		const was = seen.current;
		seen.current = { state, windows: asked };
		if (was.state !== state) {
			const active = document.activeElement;
			const dropped = !active || active === document.body;
			// Focus in the stack, or dropped to the page as what held it went.
			const lost = dropped || layer.contains(active);
			let next: TrayFocusMove;
			if (touch) next = trayTouchFocusAfter(was.state, state, lost);
			else {
				const inTray = active instanceof Element && layer.contains(active) ? trayOf(active) : null;
				next = trayFocusAfter(
					was.windows,
					asked,
					state.order,
					inTray ?? (dropped ? heldIn.current : null),
				);
			}
			const own = intent.current;
			const ownHolds =
				own !== null &&
				(own.once === true ||
					(own.after !== undefined &&
						was.state.order.includes(own.after) &&
						!state.order.includes(own.after)));
			if (!ownHolds) intent.current = next;
			else if (own.once) intent.current = { ...own, once: false };
		}
		const want = intent.current;
		if (!want) return;
		if (want.to === "back") {
			intent.current = null;
			claim.current = null;
			const back = before.current;
			before.current = null;
			const active = document.activeElement;
			if (back?.isConnected && !layer.contains(back)) back.focus({ preventScroll: true });
			else if (active instanceof HTMLElement && layer.contains(active)) active.blur();
			return;
		}
		const el =
			want.to === "tray"
				? byData(layer, '[data-slot="tray"]', "data-tray-id", want.id)
				: stopOf(layer, want.id);
		// Not drawn, or not live yet: wait for the render that makes it so.
		if (!el) return;
		if (want.to === "tray" && !liveTray(el)) return;
		intent.current = null;
		if (!el.contains(document.activeElement)) el.focus({ preventScroll: true });
		claim.current = { el, until: performance.now() + FOCUS_CLAIM_MS };
	});

	// A gesture's own focus target, kept only if the app takes the change: one
	// it turns down leaves the state as it was, and the target goes with it,
	// so it never holds over a later change it was not made for.
	const ownIntent = useCallback((want: FocusIntent | null) => {
		const at = latest.current.state;
		intent.current = want;
		if (!want) return;
		window.setTimeout(() => {
			if (intent.current === want && latest.current.state === at) intent.current = null;
		}, 0);
	}, []);

	// -- Gestures -------------------------------------------------------------

	const close = useCallback(
		(id: string) => change(closeTray(latest.current.state, id), { kind: "close", id }),
		[change],
	);
	const shade = useCallback(
		() => change(setTraysMinimized(latest.current.state, true), { kind: "minimize" }),
		[change],
	);
	const unshade = useCallback(() => {
		const now = latest.current.state;
		if (now.minimized && now.front !== null) {
			change(setTraysMinimized(now, false), { kind: "restore", id: now.front });
		}
	}, [change]);
	const toggle = useCallback(() => {
		const now = latest.current.state;
		if (!now.minimized) {
			change(setTraysMinimized(now, true), { kind: "minimize" });
		} else if (now.front !== null) {
			change(setTraysMinimized(now, false), { kind: "restore", id: now.front });
		}
	}, [change]);
	const raise = useCallback(
		(id: string) => change(raiseTray(latest.current.state, id), { kind: "focus", id }),
		[change],
	);
	const toggleItem = useCallback(
		(id: string) => {
			const now = latest.current.state;
			change(
				toggleTray(now, id),
				isTrayOpen(now, id) ? { kind: "hide", id } : { kind: "open", id },
			);
		},
		[change],
	);
	const closeAll = useCallback(() => {
		const now = latest.current.state;
		// The bar goes with the last tray: focus in the stack goes back where it came from.
		const active = document.activeElement;
		if (active && layerRef.current?.contains(active)) ownIntent({ to: "back", once: true });
		change(closeAllTrays(now), { kind: "closeAll", ids: [...now.order] });
	}, [change, ownIntent]);
	const setMode = useCallback(
		(to: TrayMode) => change(setTrayMode(latest.current.state, to), { kind: "mode", mode: to }),
		[change],
	);

	// Touch tabs. A tab from the keyboard keeps focus on the tab bar: Enter on
	// the tab, Delete on the one that takes its place. A tap moves into the tray.
	const pickTab = useCallback(
		(id: string, key: boolean) => {
			const now = latest.current.state;
			if (key && focusTray(now, id) !== now) ownIntent({ to: "item", id, once: true });
			change(focusTray(now, id), now.minimized ? { kind: "restore", id } : { kind: "focus", id });
		},
		[change, ownIntent],
	);
	const tabsRef = useRef<readonly string[]>([]);
	tabsRef.current = touch ? tabs : shown;
	// A close from the keyboard, on a tab or a bar item: focus to the one that
	// takes its place.
	const closeStop = useCallback(
		(id: string) => {
			const ids = tabsRef.current;
			const at = ids.indexOf(id);
			const next = ids[at + 1] ?? ids[at - 1];
			if (next !== undefined) ownIntent({ to: "item", id: next, after: id });
			// The last one: on a desktop the bar goes with it, so focus goes back.
			else ownIntent(touch ? null : { to: "back", once: true });
			close(id);
		},
		[close, ownIntent, touch],
	);

	// One gesture at a time, a move or a resize. Its stop ends it as a cancel.
	const gesture = useRef<(() => void) | null>(null);
	const body = useRef<BodyHold>(null);
	useEffect(
		() => () => {
			gesture.current?.();
			freeBody(body);
		},
		[],
	);
	// The windows shown or the mode changed under the pointer.
	// biome-ignore lint/correctness/useExhaustiveDependencies: runs on what is shown, by design
	useEffect(() => {
		gesture.current?.();
	}, [windowsKey, mode]);

	// What a window drawn at `r` stores, per mode: free its size and its
	// place pinned to the nearest corner, side its width, bottom its width
	// (a side pulled) and the strip's height (the top pulled); its own
	// stored height, free's, is left as it was. `edge` null is a move.
	const stored = (base: TrayStackState, id: string, r: TrayRect, edge: TrayEdge | null) => {
		if (mode === "side") return setTraySideWidth(base, r.width);
		if (mode === "bottom") {
			const s = edge ? trayEdgeSigns(edge) : { x: 0, y: 0 };
			const own = base.sizes[id] ?? defaultTraySize(area, "free");
			const wide = s.x ? resizeTray(base, id, { width: r.width, height: own.height }) : base;
			return s.y ? setTrayBottomHeight(wide, r.height) : wide;
		}
		const sized = edge === null ? base : resizeTray(base, id, { width: r.width, height: r.height });
		return mode === "free" ? moveTray(sized, id, trayPlaceOf(r, area)) : sized;
	};
	const commit = (id: string, r: TrayRect, edge: TrayEdge | null) => {
		const now = latest.current.state;
		const next = stored(now, id, r, edge);
		if (mode === "side") {
			change(next, { kind: "sideWidth", width: r.width });
		} else if (mode === "bottom" && edge !== null && !trayEdgeSigns(edge).x) {
			change(next, { kind: "bottomHeight", height: r.height });
		} else if (edge === null) {
			change(next, { kind: "move", id, point: next.positions[id] ?? null });
		} else {
			const what: TrayChange = {
				kind: "resize",
				id,
				size: { width: r.width, height: r.height },
			};
			if (next.positions !== now.positions && next.positions[id]) what.place = next.positions[id];
			change(next, what);
		}
	};
	// A double click on a handle: back to the default size (the panel's
	// width; in bottom the window's width, the strip's height, or both).
	const reset = (id: string, edge: TrayEdge) => {
		const now = latest.current.state;
		if (mode === "side") {
			change(setTraySideWidth(now, null), { kind: "sideWidth", width: null });
			return;
		}
		const s = trayEdgeSigns(edge);
		if (mode === "bottom" && !s.x) {
			change(setTrayBottomHeight(now, null), { kind: "bottomHeight", height: null });
			return;
		}
		const sized = resizeTray(now, id, null);
		const next = mode === "bottom" && s.y ? setTrayBottomHeight(sized, null) : sized;
		change(next, { kind: "resize", id, size: null });
	};
	// Follow a gesture from `e`: each move's rect drafted,
	// the last one committed on release, nothing on a cancel.
	const follow = (
		e: React.PointerEvent,
		id: string,
		edge: TrayEdge | null,
		cursor: string,
		to: (dx: number, dy: number) => TrayRect,
	) => {
		const base = latest.current.state;
		let last: TrayRect | null = null;
		gesture.current = trackPointer(
			e,
			(dx, dy) => {
				if (!last && Math.hypot(dx, dy) < CLICK_SLOP) return;
				holdBody(body, cursor);
				const next = to(dx, dy);
				last = next;
				setDraft({ geo: geometryOf(stored(base, id, next, edge)), id, edge });
			},
			(cancelled) => {
				gesture.current = null;
				freeBody(body);
				setDraft(null);
				if (last && !cancelled) commit(id, last, edge);
			},
		);
	};

	const resizer = (id: string, edge: TrayEdge): React.HTMLAttributes<HTMLDivElement> => ({
		onPointerDown: (e) => {
			if (e.button !== 0 || gesture.current) return;
			e.preventDefault();
			e.stopPropagation();
			const start = rectOf(id);
			const limits = limitsOf(id, start);
			follow(e, id, edge, edgeCursor(edge), (dx, dy) =>
				resizeTrayRect(start, edge, dx, dy, limits),
			);
		},
		onDoubleClick: () => reset(id, edge),
		onKeyDown: (e) => {
			if (e.altKey || e.ctrlKey || e.metaKey) return;
			const step = trayKeyDelta(e.key, e.shiftKey);
			const s = trayEdgeSigns(edge);
			if (!step || (step.x && !s.x) || (step.y && !s.y)) return;
			e.preventDefault();
			const start = rectOf(id);
			commit(id, resizeTrayRect(start, edge, step.x, step.y, limitsOf(id, start)), edge);
		},
	});

	// The free header's drag: the window follows the pointer, its header
	// kept in the box, snapping to the lines, and stays where it is let go.
	// Controls never start one (NO_DRAG).
	const startMove = (e: React.PointerEvent, id: string) => {
		if (e.button !== 0 || gesture.current || (e.target as Element).closest(NO_DRAG)) return;
		e.preventDefault();
		const start = rectOf(id);
		follow(e, id, null, "grabbing", (dx, dy) => moveTrayRect(start, dx, dy, area));
	};
	// The free header focused: the arrows move the window, a big step with Shift.
	const keyMove = (e: React.KeyboardEvent, id: string) => {
		if (mode !== "free" || e.target !== e.currentTarget) return;
		if (e.altKey || e.ctrlKey || e.metaKey) return;
		const step = trayKeyDelta(e.key, e.shiftKey);
		if (!step) return;
		e.preventDefault();
		commit(id, moveTrayRect(rectOf(id), step.x, step.y, area), null);
	};

	// The stack as a drop target. `incoming`: a drag it takes is on, somewhere
	// on the page, so an empty bar shows to take it. `over`: where it hovers.
	const takes = !touch && !!drop;
	const dropRef = useRef(drop);
	dropRef.current = drop;
	const [incoming, setIncoming] = useState(false);
	const [over, setOver] = useState<DropOver | null>(null);
	useEffect(() => {
		if (!takes) return;
		const enter = (e: DragEvent) => {
			if (e.dataTransfer && dropRef.current?.accepts([...e.dataTransfer.types])) setIncoming(true);
		};
		const done = () => {
			setIncoming(false);
			setOver(null);
		};
		// Off the page: the drag may come back, and says so on its next enter.
		const leave = (e: DragEvent) => {
			const out =
				e.clientX <= 0 ||
				e.clientY <= 0 ||
				e.clientX >= window.innerWidth ||
				e.clientY >= window.innerHeight;
			if (e.relatedTarget === null && out) done();
		};
		// A drop ends the drag once it has reached its site, not as it starts:
		// the browser renders between one listener and the next, and an empty
		// bar put down here would lose its mark, the drop's very target, before
		// the bar's own handler ran. Capture: a drop site that stops the drop's
		// propagation still ends it here.
		let after = 0;
		const dropped = () => {
			clearTimeout(after);
			after = window.setTimeout(done);
		};
		document.addEventListener("dragenter", enter, true);
		document.addEventListener("dragleave", leave, true);
		document.addEventListener("drop", dropped, true);
		document.addEventListener("dragend", done, true);
		return () => {
			clearTimeout(after);
			document.removeEventListener("dragenter", enter, true);
			document.removeEventListener("dragleave", leave, true);
			document.removeEventListener("drop", dropped, true);
			document.removeEventListener("dragend", done, true);
		};
	}, [takes]);
	/** The drop handlers of the bar (`tray` null) or of window `tray`. */
	const dropSite = (tray: string | null): DropHandlers => ({
		onDragOver: (e) => {
			const d = dropRef.current;
			if (!d || e.defaultPrevented) return;
			const types = [...e.dataTransfer.types];
			if (!d.accepts(types)) return;
			e.preventDefault();
			e.dataTransfer.dropEffect = d.effect ?? "move";
			setOver((o) => (o && o.tray === tray ? o : { tray }));
		},
		onDragLeave: (e) => {
			if (e.currentTarget.contains(e.relatedTarget as Node | null)) return;
			setOver((o) => (o?.tray === tray ? null : o));
		},
		onDrop: (e) => {
			const d = dropRef.current;
			if (!d || e.defaultPrevented || !d.accepts([...e.dataTransfer.types])) return;
			e.preventDefault();
			setOver(null);
			setIncoming(false);
			d.onDrop(e.dataTransfer, { tray });
		},
	});
	const windowDrop = (id: string): DropHandlers => (takes && drop?.windows ? dropSite(id) : {});
	const barOver = over && over.tray === null ? over : null;

	const stack: StackContextValue = {
		touch,
		mode,
		visible,
		open,
		minimized: shaded,
		actions,
		toggle,
		windows,
		itemSlots,
		place,
		resizing: draft?.edge ? { id: draft.id, edge: draft.edge } : null,
		moving: draft && draft.edge === null ? draft.id : null,
		raise,
		startMove,
		keyMove,
		resizer,
		close,
		register,
		unregister,
		dropOn: windowDrop,
		dropOver: over?.tray ?? null,
		dropMark: { windowLabel: drop?.windowLabel, className: drop?.markClassName },
	};

	// On touch the handle is a swipe and a tap only, so the header always
	// holds a minimize: the front tray's own, or the stack's when it has none.
	const [ownMinimize, setOwnMinimize] = useState(true);
	// biome-ignore lint/correctness/useExhaustiveDependencies: `visible` swaps the actions shown there
	useLayoutEffect(() => {
		if (!touch || !actions) return;
		const check = () =>
			setOwnMinimize(
				actions.querySelector(
					'[data-slot="tray-header-part"][data-state="front"] [data-slot="tray-minimize"]',
				) !== null,
			);
		check();
		const watch = new MutationObserver(check);
		watch.observe(actions, {
			childList: true,
			subtree: true,
			attributes: true,
			attributeFilter: ["data-state"],
		});
		return () => watch.disconnect();
	}, [touch, actions, visible]);

	// -- Render -----------------------------------------------------------------

	if (touch) {
		const head = (
			<div
				data-slot="tray-header"
				className={cn(
					// The thumb's size, 44 tabs and buttons in a 52 row.
					"flex h-13 shrink-0 items-center gap-1 border-b px-1",
					"transition-colors duration-(--duration-fast) ease-out",
					shaded ? "border-transparent" : "border-border-subtle",
				)}
			>
				<TrayTabs
					ids={tabs}
					entries={tabEntries}
					selected={visible}
					up={up}
					label={label}
					onPick={pickTab}
					onClose={closeStop}
				/>
				<div
					ref={setActions}
					data-slot="tray-header-actions"
					className="flex shrink-0 items-center"
				/>
				{!ownMinimize && visible !== null && <TrayMinimize data-default="" />}
			</div>
		);
		return (
			<StackContext.Provider value={stack}>
				<div
					ref={layerRef}
					data-slot="tray-stack"
					data-minimized={state.minimized ? "" : undefined}
					className={cn("pointer-events-none absolute inset-0 z-40", className)}
					{...props}
				>
					<TraySheet
						sheetRef={leaveRef}
						up={up}
						open={open}
						onFold={shade}
						onUnfold={unshade}
						header={head}
					>
						{drawn}
					</TraySheet>
				</div>
			</StackContext.Provider>
		);
	}

	// The bar, a margin off the stage's bottom right corner, never wider or
	// taller than the stage leaves.
	const bottom = mode === "bottom";
	// Bottom draws as it always has: the bar and the windows in a box over
	// the docked one that clips them, the bar a margin off its corner. Free
	// draws in a box held fixed over its own (the viewport by default) that
	// clips them too, so a window dragged half off the bottom never makes
	// the page, or anything around the stack, scroll. Side draws in the whole
	// layer. One box in every mode, so nothing remounts on a switch.
	const frameStyle: React.CSSProperties | undefined =
		bottom && measured
			? { left: st.x, top: st.y, width: st.width, height: st.height, overflow: "hidden" }
			: mode === "free" && measured
				? {
						position: "fixed",
						left: at.x + box.x,
						top: at.y + box.y,
						width: box.width,
						height: box.height,
						overflow: "clip",
					}
				: mode === "free"
					? { overflow: "clip" }
					: undefined;
	const barStyle: React.CSSProperties = bottom
		? {
				right: ox,
				bottom: oy,
				zIndex: Z_BAR,
				maxWidth: `calc(100% - ${2 * ox}px)`,
				maxHeight: `calc(100% - ${2 * oy}px)`,
			}
		: {
				right: box.x + box.width - (st.x + st.width) + ox,
				bottom: box.y + box.height - (st.y + st.height) + oy,
				zIndex: Z_BAR,
				maxWidth: measured ? Math.max(0, st.width - 2 * ox) : `calc(100% - ${2 * ox}px)`,
				maxHeight: measured ? Math.max(0, st.height - 2 * oy) : `calc(100% - ${2 * oy}px)`,
			};
	return (
		<StackContext.Provider value={stack}>
			<div
				ref={layerRef}
				data-slot="tray-stack"
				data-mode={mode}
				data-dragging={draft ? "" : undefined}
				className={cn("pointer-events-none absolute inset-0 z-40", className)}
				{...props}
			>
				<div
					ref={frameRef}
					data-slot="tray-frame"
					className={cn("absolute", !(measured && mode !== "side") && "inset-0")}
					style={frameStyle}
				>
					{children}
					<TrayBar
						barRef={barRef}
						ids={shown}
						entries={entries}
						mode={mode}
						state={state}
						live={liveIds}
						label={label}
						menu={menu}
						modes={modes}
						style={barStyle}
						slotRef={slotRef}
						widthOf={(id) => rectOf(id).width}
						onToggle={toggleItem}
						onClose={closeStop}
						onCloseAll={closeAll}
						onMode={setMode}
						onScroll={() => remeasure((n) => n + 1)}
						drop={
							takes
								? {
										incoming,
										over: barOver,
										label: drop?.label,
										markClassName: drop?.markClassName,
										handlers: dropSite(null),
									}
								: null
						}
					/>
				</div>
			</div>
		</StackContext.Provider>
	);
}

/** Tell the app an inset whenever it changes, before the paint. */
function useInsetReport(inset: number, report?: (inset: number) => void): void {
	const said = useRef(0);
	const latest = useRef(report);
	latest.current = report;
	useLayoutEffect(() => {
		if (said.current === inset) return;
		said.current = inset;
		latest.current?.(inset);
	}, [inset]);
}

// -- Desktop: the bar -------------------------------------------------------------

/**
 * The one bar: an item per tray, a divider, the layout menu and the close
 * all, a margin off the container's bottom right corner. Sideways in bottom,
 * upright in side and free. A toolbar with one tab stop.
 */
function TrayBar({
	barRef,
	ids,
	entries,
	mode,
	state,
	live,
	label,
	menu,
	modes,
	style,
	slotRef,
	widthOf,
	onToggle,
	onClose,
	onCloseAll,
	onMode,
	onScroll,
	drop,
}: {
	barRef: React.RefObject<HTMLDivElement | null>;
	ids: readonly string[];
	entries: ReadonlyMap<string, TrayEntry>;
	mode: TrayMode;
	state: TrayStackState;
	live: ReadonlySet<string>;
	label: string;
	menu?: ReactNode;
	modes: boolean;
	style: React.CSSProperties;
	slotRef: (id: string, el: HTMLElement | null) => void;
	widthOf: (id: string) => number;
	onToggle: (id: string) => void;
	onClose: (id: string) => void;
	onCloseAll: () => void;
	onMode: (mode: TrayMode) => void;
	onScroll: () => void;
	/** The bar as a drop target, null when the stack takes no drop. */
	drop: {
		incoming: boolean;
		over: DropOver | null;
		label?: string;
		markClassName?: string;
		handlers: DropHandlers;
	} | null;
}) {
	const upright = mode !== "bottom";
	// Shut trays first, open ones last, next to the menu and close all: in
	// bottom the open ones gather at the right, under their windows. Each
	// group keeps the stack's order.
	const openIds = ids.filter((id) => live.has(id) && isTrayOpen(state, id));
	const shut = ids.filter((id) => !openIds.includes(id));
	const ordered = [...shut, ...openIds];
	// The items scroll once the bar reaches the container's edge, with no
	// visible scrollbar; the menu and close all stay pinned at its end. A tray that comes to the front is
	// scrolled into view, at once (no motion on desktop).
	const viewport = useRef<HTMLDivElement | null>(null);
	useEffect(() => {
		const el = viewport.current;
		if (!el) return;
		el.addEventListener("scroll", onScroll, { passive: true });
		// Sideways, a plain wheel scrolls the row too (a mouse has no sideways wheel).
		const wheel = (e: WheelEvent) => {
			if (upright || Math.abs(e.deltaY) <= Math.abs(e.deltaX)) return;
			if (el.scrollWidth <= el.clientWidth) return;
			el.scrollLeft += e.deltaY;
			e.preventDefault();
		};
		el.addEventListener("wheel", wheel, { passive: false });
		return () => {
			el.removeEventListener("scroll", onScroll);
			el.removeEventListener("wheel", wheel);
		};
	}, [onScroll, upright]);
	// The scroll rests at the end, where the open trays are: right in
	// bottom, the foot in side and free. Held there as the order, the mode,
	// the open set or the bar's room changes; the shut trays are what scroll
	// off. A wheel or a key can still move it away until the next change.
	const sizes = ordered.map((id) => (openIds.includes(id) ? widthOf(id) : 0)).join(",");
	const toEnd = useCallback(() => {
		const el = viewport.current;
		if (!el) return;
		if (upright) el.scrollTop = el.scrollHeight;
		else el.scrollLeft = el.scrollWidth;
	}, [upright]);
	// biome-ignore lint/correctness/useExhaustiveDependencies: rerun when the order or an open width changes, read through keys
	useLayoutEffect(toEnd, [toEnd, ordered.join("\u0000"), sizes]);
	useEffect(() => {
		const el = viewport.current;
		if (!el || typeof ResizeObserver === "undefined") return;
		// The viewport for the bar's room, its content for the items' (fonts
		// landing, a title changing).
		const observer = new ResizeObserver(toEnd);
		observer.observe(el);
		if (el.firstElementChild) observer.observe(el.firstElementChild);
		return () => observer.disconnect();
	}, [toEnd]);
	// An empty bar is up for a drag it takes alone: a place to drop on,
	// nothing to lay out or close.
	const bare = ids.length === 0;
	const up = !bare || !!drop?.incoming;
	const orderKey = ordered.join("\u0000");
	const hasMenu = modes || Boolean(menu);
	// biome-ignore lint/correctness/useExhaustiveDependencies: keyed on the order's contents, not the array's identity
	const keys = useMemo(
		() => [...ordered, ...(hasMenu ? ["tray-bar-menu"] : []), "tray-bar-close-all"],
		[orderKey, hasMenu],
	);
	const roving = useRovingFocus(keys, null, { orientation: upright ? "vertical" : "horizontal" });
	const stop = (key: string, index: number) => ({
		[ROVING_KEY]: key,
		tabIndex: roving.tabKey === key ? 0 : -1,
		onFocus: () => roving.setActiveKey(key),
		onKeyDown: (e: React.KeyboardEvent) => {
			if (e.altKey || e.ctrlKey || e.metaKey) return;
			roving.handleArrows(e, index);
		},
	});
	const tipSide = upright ? "left" : "top";
	const setRef = useCallback(
		(el: HTMLDivElement | null) => {
			roving.containerRef.current = el;
			barRef.current = el;
		},
		[roving.containerRef, barRef],
	);

	return (
		<div
			ref={setRef}
			role="toolbar"
			aria-label={label}
			aria-orientation={upright ? "vertical" : "horizontal"}
			data-slot="tray-bar"
			data-state={up ? "open" : "closed"}
			data-mode={mode}
			data-drop-over={drop?.over ? "" : undefined}
			inert={!up}
			className={cn(
				"absolute flex items-center gap-0.5 rounded-lg border border-border-default bg-bg-elevated p-1 shadow-floating",
				upright ? "flex-col" : "flex-row",
				up ? "pointer-events-auto visible" : "invisible",
			)}
			style={style}
			{...drop?.handlers}
		>
			{/* A native scroller with no scrollbar (as the tabs' row): it scrolls by
			    wheel, trackpad and keys, and rests at its open end. */}
			<div
				ref={viewport}
				data-slot="tray-bar-items"
				className={cn(
					"scrollbar-none overscroll-contain",
					upright ? "min-h-0 shrink overflow-y-auto" : "min-w-0 shrink overflow-x-auto",
				)}
			>
				<div
					className={cn("flex items-center gap-0.5", upright ? "h-max flex-col" : "w-max flex-row")}
				>
					{ordered.map((id, i) => {
						const entry = entries.get(id);
						if (!entry) return null;
						const isOpen = live.has(id) && isTrayOpen(state, id);
						return (
							<TrayItem
								key={id}
								id={id}
								entry={entry}
								open={isOpen}
								upright={upright}
								width={!upright && isOpen ? widthOf(id) : undefined}
								tipSide={tipSide}
								slotRef={slotRef}
								stop={stop(id, i)}
								onToggle={onToggle}
								onClose={onClose}
							/>
						);
					})}
					{bare && up ? (
						<span
							aria-hidden="true"
							data-slot="tray-bar-empty"
							className="flex size-7 shrink-0 items-center justify-center text-text-muted"
						>
							<Plus className="size-3.5" />
						</span>
					) : null}
				</div>
			</div>
			{!bare && (
				<Separator
					orientation={upright ? "horizontal" : "vertical"}
					className={cn("shrink-0", upright ? "my-0.5 w-4.5" : "mx-0.5 h-4.5")}
				/>
			)}
			{hasMenu && !bare && (
				<DropdownMenu>
					<DropdownMenuTrigger asChild>
						<IconButton
							variant="ghost"
							size="sm"
							ring="inset"
							aria-label={modes ? "Layout" : "More"}
							tip={modes ? "Layout" : "More"}
							tipSide={tipSide}
							data-slot="tray-bar-menu"
							className="size-7 shrink-0 text-text-muted"
							{...stop("tray-bar-menu", ids.length)}
						>
							<Ellipsis />
						</IconButton>
					</DropdownMenuTrigger>
					<DropdownMenuContent
						side={upright ? "left" : "top"}
						align="end"
						className="w-48"
						data-slot="tray-bar-menu-content"
					>
						{modes && (
							<DropdownMenuRadioGroup value={mode} onValueChange={(v) => onMode(v as TrayMode)}>
								{TRAY_MODES.map((m) => (
									<DropdownMenuRadioItem key={m.mode} value={m.mode} data-tray-mode={m.mode}>
										{m.label}
									</DropdownMenuRadioItem>
								))}
							</DropdownMenuRadioGroup>
						)}
						{modes && menu ? <DropdownMenuSeparator /> : null}
						{menu}
					</DropdownMenuContent>
				</DropdownMenu>
			)}
			{!bare && (
				<IconButton
					variant="ghost"
					size="sm"
					ring="inset"
					aria-label="Close all"
					tip="Close all"
					tipSide={tipSide}
					data-slot="tray-bar-close-all"
					className="size-7 shrink-0 text-text-muted"
					onClick={onCloseAll}
					{...stop("tray-bar-close-all", ids.length + (hasMenu ? 1 : 0))}
				>
					<X />
				</IconButton>
			)}
			{drop?.over ? (
				<DropMark label={drop.label} className={drop.markClassName} labelAt="above" />
			) : null}
		</div>
	);
}

/**
 * The drop mark over a box a drag hovers (the bar, a window): an Afterglow
 * ring over a light wash, laid over the box so nothing in it moves, and what
 * the drop does on a badge, floating above the box or centered on it.
 */
function DropMark({
	label,
	className,
	labelAt,
}: {
	label?: string;
	className?: string;
	labelAt: "above" | "center";
}) {
	return (
		<div
			aria-hidden="true"
			data-slot="tray-drop-mark"
			className={cn(
				"pointer-events-none absolute inset-0 z-20 flex items-center justify-center rounded-[inherit]",
				"bg-accent/10 ring-[1.5px] ring-accent ring-inset",
				className,
			)}
		>
			{label ? (
				<Badge
					data-slot="tray-drop-label"
					className={cn(
						"whitespace-nowrap",
						labelAt === "above" && "absolute right-0 bottom-full mb-1.5",
					)}
				>
					{label}
				</Badge>
			) : null}
		</div>
	);
}

/**
 * A tray's item in the bar. Its button opens or shuts the window. The
 * states are the tabs' (the kit's washes): a shut item rests in the
 * secondary ink and steps up to the primary on `bg-hover`, presses to
 * `bg-press`; an open one is `bg-press` in the primary ink and presses to
 * `bg-press-strong`. Sideways and open it is as wide as its window and
 * carries the window's actions at its end.
 */
function TrayItem({
	id,
	entry,
	open,
	upright,
	width,
	tipSide,
	slotRef,
	stop,
	onToggle,
	onClose,
}: {
	id: string;
	entry: TrayEntry;
	open: boolean;
	upright: boolean;
	width?: number;
	tipSide: "left" | "top";
	slotRef: (id: string, el: HTMLElement | null) => void;
	stop: {
		tabIndex: number;
		onFocus: () => void;
		onKeyDown: (e: React.KeyboardEvent) => void;
	};
	onToggle: (id: string) => void;
	onClose: (id: string) => void;
}) {
	const locked = !!entry.locked;
	const reason = typeof entry.locked === "string" ? entry.locked : null;
	const labelRef = useRef<HTMLSpanElement | null>(null);
	const header = !upright && open;
	const slot = useCallback((el: HTMLDivElement | null) => slotRef(id, el), [slotRef, id]);
	const { onKeyDown: roam, ...stopRest } = stop;

	const button = (
		<button
			type="button"
			data-slot="tray-item-button"
			aria-expanded={open}
			aria-controls={entry.domId}
			aria-disabled={locked || undefined}
			aria-label={
				upright || reason ? (reason ? `${entry.title}, ${reason}` : entry.title) : undefined
			}
			{...stopRest}
			{...(entry.drag && {
				draggable: true,
				onDragStart: (e: React.DragEvent<HTMLElement>) => entry.drag?.onDragStart(e),
				onDragEnd: (e: React.DragEvent<HTMLElement>) => entry.drag?.onDragEnd?.(e),
			})}
			onClick={() => {
				if (!locked) onToggle(id);
			}}
			onKeyDown={(e) => {
				if (
					(e.key === "Delete" || e.key === "Backspace") &&
					!e.altKey &&
					!e.ctrlKey &&
					!e.metaKey
				) {
					e.preventDefault();
					onClose(id);
					return;
				}
				roam(e);
			}}
			className={cn(
				control.base,
				"flex h-7 min-w-0 items-center rounded-md text-base",
				"outline-hidden focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-inset",
				upright ? "w-7 justify-center px-0" : "gap-1.5 px-2",
				header && "flex-1",
				open ? "text-text-primary" : "text-text-secondary group-hover/item:text-text-primary",
				locked && "cursor-default group-hover/item:text-text-secondary",
			)}
		>
			{entry.icon ? (
				<span
					aria-hidden="true"
					data-slot="tray-icon"
					className={cn(
						"flex shrink-0 [&_svg]:size-3.5",
						// Sideways the icon stays muted beside its title; upright it is the item's ink.
						!upright && "text-text-muted",
					)}
				>
					{entry.icon}
				</span>
			) : upright ? (
				// No icon to stand for it: its first letter does.
				<span aria-hidden="true" className="w-4 text-center font-medium">
					{entry.title.trim().charAt(0).toUpperCase()}
				</span>
			) : null}
			<span ref={labelRef} data-slot="tray-title" className={upright ? "sr-only" : "truncate"}>
				{entry.title}
			</span>
		</button>
	);

	return (
		<div
			role="presentation"
			data-slot="tray-item"
			data-tray-item={id}
			data-state={open ? "open" : "closed"}
			data-locked={locked ? "" : undefined}
			className={cn(
				"group/item relative flex shrink-0 items-center rounded-md",
				"transition-colors duration-(--duration-fast) ease-out",
				!upright && !header && "max-w-45",
				locked && "opacity-50",
				open
					? "bg-bg-press has-[[data-slot=tray-item-button]:active]:bg-bg-press-strong"
					: !locked && "hover:bg-bg-hover has-[[data-slot=tray-item-button]:active]:bg-bg-press",
			)}
			style={width !== undefined ? { width } : undefined}
		>
			<Tooltip
				canOpen={() => {
					if (upright || reason) return true;
					const l = labelRef.current;
					return !!l && l.scrollWidth > l.clientWidth;
				}}
			>
				<TooltipTrigger asChild>{button}</TooltipTrigger>
				<TooltipContent side={tipSide}>
					{reason ? `${entry.title} · ${reason}` : entry.title}
				</TooltipContent>
			</Tooltip>
			{header && (
				<div
					ref={slot}
					data-slot="tray-item-actions"
					className="flex shrink-0 items-center gap-0.5 pr-0.5"
				/>
			)}
		</div>
	);
}

// -- Touch: the sheet -----------------------------------------------------------

function TraySheet({
	sheetRef,
	up,
	open,
	onFold,
	onUnfold,
	header,
	children,
}: {
	sheetRef: React.RefObject<HTMLDivElement | null>;
	up: boolean;
	open: boolean;
	onFold: () => void;
	onUnfold: () => void;
	header: ReactNode;
	children: ReactNode;
}) {
	const shaded = up && !open;
	// The handle and the header are what a swipe takes: down to the mini
	// player, up out of it. The sheet follows; its body keeps its own scroll.
	// Up from the mini player a pull of one bar's height restores: the sheet
	// travels its height less the bar, so a share of its size would ask for
	// most of the screen.
	const gripRef = useRef<HTMLDivElement | null>(null);
	useSwipeDismiss(gripRef, { edge: "bottom", enabled: open, onDismiss: onFold, surface: sheetRef });
	useSwipeDismiss(gripRef, {
		edge: "top",
		enabled: shaded,
		onDismiss: onUnfold,
		surface: sheetRef,
		distance: () => TRAY_TOUCH_BAR,
	});
	// Up with the keyboard while open, like the bottom sheet: lifted by what
	// it covers of the stack's box (the inset is read from the screen's
	// bottom, the box may end above it) and never taller than the box.
	const keyboard = useOnScreenKeyboard(open);
	const lifted = open && keyboard.inset > 0;
	const [box, setBox] = useState<{ gap: number; height: number } | null>(null);
	// biome-ignore lint/correctness/useExhaustiveDependencies: a keyboard change can move the box
	useLayoutEffect(() => {
		const el = sheetRef.current?.parentElement;
		if (!lifted || !el) return;
		const r = el.getBoundingClientRect();
		const gap = Math.max(0, Math.round(window.innerHeight - r.bottom));
		const height = Math.round(r.height);
		setBox((was) => (was && was.gap === gap && was.height === height ? was : { gap, height }));
	}, [lifted, keyboard.inset, keyboard.visible, sheetRef]);
	const lift = lifted && box ? keyboard.inset - box.gap : 0;
	// Open from the mini player eases in and out, the way it went down; from
	// closed it eases out.
	const wasShut = useRef<"minimized" | "closed">("closed");
	const fromMini = open && wasShut.current === "minimized";
	if (!open) wasShut.current = up ? "minimized" : "closed";
	return (
		<div
			ref={sheetRef}
			data-slot="tray-sheet"
			data-state={open ? "open" : up ? "minimized" : "closed"}
			inert={!up}
			className={cn(
				// On the frame's bottom edge (over its BottomBar), outside a frame on
				// the safe area: what is under that edge is never the sheet's.
				"[--tray-floor:var(--frame-bottom,env(safe-area-inset-bottom))]",
				"absolute inset-x-0 bottom-(--tray-floor) flex h-[calc((100%-var(--tray-floor))*0.9)] flex-col outline-hidden",
				"rounded-t-xl border-t border-border-default bg-bg-elevated text-text-primary",
				"transition-[translate,transform,visibility,box-shadow] duration-(--duration-slow)",
				open
					? cn(
							"pointer-events-auto visible translate-y-0 shadow-modal",
							fromMini ? "ease-in-out" : "ease-out",
						)
					: up
						? // The mini player: only the handle and the header show, on the bottom edge.
							"pointer-events-auto visible translate-y-[calc(100%-var(--tray-bar))] shadow-floating ease-in-out"
						: "invisible translate-y-full shadow-modal ease-in",
			)}
			style={{
				["--tray-bar" as string]: `${TRAY_TOUCH_BAR}px`,
				...(lift > 0 && box
					? {
							bottom: lift,
							height: Math.min(Math.round(keyboard.visible * 0.9), box.height - lift),
						}
					: null),
			}}
		>
			{/* A tap on the handle or the header's empty space restores the mini
			    player; a tab restores with it in front, the restore button is the
			    keyboard's way. */}
			{/* biome-ignore lint/a11y/noStaticElementInteractions: a pointer shortcut; the restore button is the way for keys and readers */}
			{/* biome-ignore lint/a11y/useKeyWithClickEvents: as above */}
			<div
				ref={gripRef}
				data-slot="tray-sheet-grip"
				className="flex shrink-0 flex-col"
				onClick={
					shaded
						? (e) => {
								if (!(e.target as Element).closest(NO_DRAG)) onUnfold();
							}
						: undefined
				}
			>
				<div
					aria-hidden="true"
					data-slot="tray-sheet-handle"
					className="flex h-3 shrink-0 items-center justify-center"
				>
					<div className="h-1 w-9 rounded-full bg-border-strong" />
				</div>
				{header}
			</div>
			<div
				data-slot="tray-body"
				inert={!open}
				className={cn(
					"relative min-h-0 flex-1 transition-opacity duration-(--duration-fast)",
					open ? "opacity-100 ease-out" : "opacity-0 ease-in",
				)}
			>
				{children}
			</div>
		</div>
	);
}

// -- Touch: the tabs ----------------------------------------------------------------

type TabPhase = "enter" | "leave";

type TabItem = { id: string; entry: TrayEntry; phase?: TabPhase };

type GoneTab = { id: string; entry: TrayEntry; before: string | null };

/** How long `el`'s animation runs, ms, read off its style. */
function animationMs(el: Element): number {
	const style = getComputedStyle(el);
	const n = Number.parseFloat(style.animationDuration || "0");
	if (!Number.isFinite(n)) return 0;
	return style.animationDuration.trim().endsWith("ms") ? n : n * 1000;
}

/**
 * The tabs to draw: the live ones in order, a new one growing in, a closed
 * one collapsing out where it was. Only while the sheet stays up: its own
 * entrance and exit carry the first and the last tab.
 */
function useTabMotion(
	ids: readonly string[],
	entries: ReadonlyMap<string, TrayEntry>,
	up: boolean,
): { items: TabItem[]; done: (id: string, phase: TabPhase) => void } {
	const [entering, setEntering] = useState<ReadonlySet<string>>(() => new Set());
	const [gone, setGone] = useState<readonly GoneTab[]>([]);
	// Every entry seen, so a tab whose tray the app let go still has a name.
	const known = useRef(new Map<string, TrayEntry>());
	for (const [id, entry] of entries) known.current.set(id, entry);
	const was = useRef({ ids, up });
	const key = ids.join("\n");
	// biome-ignore lint/correctness/useExhaustiveDependencies: `key` stands for `ids`
	useLayoutEffect(() => {
		const prev = was.current;
		was.current = { ids, up };
		if (!prev.up || !up) {
			setEntering((s) => (s.size ? new Set() : s));
			setGone((g) => (g.length ? [] : g));
			return;
		}
		const added = ids.filter((id) => !prev.ids.includes(id));
		const removed = prev.ids.filter((id) => !ids.includes(id));
		if (added.length) setEntering((s) => new Set([...s, ...added]));
		if (!added.length && !removed.length) return;
		setGone((g) => {
			const kept = g.filter((x) => !added.includes(x.id) && !removed.includes(x.id));
			const out = removed.flatMap((id) => {
				const entry = known.current.get(id);
				if (!entry) return [];
				const at = prev.ids.indexOf(id);
				const before = prev.ids.slice(at + 1).find((x) => ids.includes(x)) ?? null;
				return [{ id, entry, before }];
			});
			return kept.length === g.length && !out.length ? g : [...kept, ...out];
		});
	}, [key, up]);
	const done = useCallback((id: string, phase: TabPhase) => {
		if (phase === "enter") {
			setEntering((s) => {
				if (!s.has(id)) return s;
				const next = new Set(s);
				next.delete(id);
				return next;
			});
		} else {
			setGone((g) => (g.some((x) => x.id === id) ? g.filter((x) => x.id !== id) : g));
		}
	}, []);
	const items: TabItem[] = ids.flatMap((id) => {
		const entry = entries.get(id);
		return entry ? [{ id, entry, phase: entering.has(id) ? ("enter" as const) : undefined }] : [];
	});
	for (const g of gone) {
		const at = g.before ? items.findIndex((i) => i.id === g.before) : -1;
		items.splice(at < 0 ? items.length : at, 0, { id: g.id, entry: g.entry, phase: "leave" });
	}
	return { items, done };
}

/**
 * The sheet's tab bar: a tablist, one tab per tray in bar order, the front
 * one filled by an indicator that slides. A tab behind rests as its icon in
 * the muted ink; the front one is `bg-press` (the indicator) in the primary
 * ink and presses to `bg-press-strong`. Manual activation: the arrows, Home
 * and End move focus, Enter or Space brings that tray forward, Delete or
 * Backspace closes it. A locked tab is dimmed and brings nothing forward.
 */
const TrayTabs = memo(function TrayTabs({
	ids,
	entries,
	selected,
	up,
	label,
	onPick,
	onClose,
}: {
	ids: readonly string[];
	entries: ReadonlyMap<string, TrayEntry>;
	selected: string | null;
	up: boolean;
	label: string;
	onPick: (id: string, key: boolean) => void;
	onClose: (id: string) => void;
}) {
	const { items, done } = useTabMotion(ids, entries, up);
	const solo = ids.length === 1;
	const listRef = useRef<HTMLDivElement | null>(null);
	const { ref, over } = useOverflowX(listRef, selected);
	const indRef = useRef<HTMLDivElement | null>(null);

	// The fill under the front tab: it slides from tab to tab, and follows a
	// tab growing in or out. Placed bare the first time it shows.
	const layout = items.map((i) => `${i.id}:${i.phase ?? ""}`).join(" ");
	// biome-ignore lint/correctness/useExhaustiveDependencies: `layout` stands for the drawn tabs
	useLayoutEffect(() => {
		const list = listRef.current;
		const ind = indRef.current;
		if (!list || !ind) return;
		const place = () => {
			const tab =
				selected && !solo
					? byData(list, '[data-slot="tray-tab"]:not([data-leaving])', "data-tray-tab", selected)
					: null;
			if (!tab) {
				delete ind.dataset.on;
				return;
			}
			const bare = !("on" in ind.dataset);
			if (bare) ind.style.transition = "none";
			ind.style.width = `${tab.offsetWidth}px`;
			ind.style.transform = `translateX(${tab.offsetLeft}px)`;
			if (bare) {
				ind.getBoundingClientRect();
				ind.style.transition = "";
				ind.dataset.on = "";
			}
		};
		place();
		if (typeof ResizeObserver === "undefined") return;
		const sizes = new ResizeObserver(place);
		for (const child of list.children) sizes.observe(child);
		return () => sizes.disconnect();
	}, [selected, solo, layout]);

	const focusTab = (id: string | undefined) => {
		if (id !== undefined) stopOf(listRef.current, id)?.focus();
	};
	const onKeyDown = (e: React.KeyboardEvent, id: string) => {
		if (e.altKey || e.ctrlKey || e.metaKey) return;
		const at = ids.indexOf(id);
		const n = ids.length;
		switch (e.key) {
			case "ArrowRight":
				e.preventDefault();
				focusTab(ids[(at + 1) % n]);
				return;
			case "ArrowLeft":
				e.preventDefault();
				focusTab(ids[(at - 1 + n) % n]);
				return;
			case "Home":
				e.preventDefault();
				focusTab(ids[0]);
				return;
			case "End":
				e.preventDefault();
				focusTab(ids[n - 1]);
				return;
			case "Enter":
			case " ":
				e.preventDefault();
				if (!entries.get(id)?.locked) onPick(id, true);
				return;
			case "Delete":
			case "Backspace":
				e.preventDefault();
				onClose(id);
				return;
		}
	};

	return (
		<div
			ref={ref}
			role="tablist"
			aria-label={label}
			aria-orientation="horizontal"
			data-slot="tray-tabs"
			data-overflow={over ? "" : undefined}
			className={cn(
				"group/tabs relative flex h-full min-w-0 flex-1 items-center gap-0.5 overflow-hidden",
				"data-[overflow]:overflow-x-auto data-[overflow]:overscroll-x-contain data-[overflow]:scrollbar-none",
			)}
		>
			<div
				ref={indRef}
				aria-hidden="true"
				data-slot="tray-tab-indicator"
				className={cn(
					"pointer-events-none absolute top-1/2 left-0 h-11 -translate-y-1/2 rounded-md bg-bg-press opacity-0",
					// The front tab pressed: the fill steps to the strong press.
					"group-has-[[data-slot=tray-tab][data-state=active]_[data-slot=tray-tab-button]:active]/tabs:bg-bg-press-strong",
					"transition-[transform,width,opacity,background-color] duration-(--duration-base) ease-in-out data-[on]:opacity-100",
				)}
			/>
			{items.map((item) => (
				<TrayTab
					key={item.id}
					item={item}
					selected={item.id === selected && item.phase !== "leave"}
					solo={solo}
					onKeyDown={onKeyDown}
					onPick={onPick}
					onDone={done}
				/>
			))}
		</div>
	);
});

function TrayTab({
	item,
	selected,
	solo,
	onKeyDown,
	onPick,
	onDone,
}: {
	item: TabItem;
	selected: boolean;
	solo: boolean;
	onKeyDown: (e: React.KeyboardEvent, id: string) => void;
	onPick: (id: string, key: boolean) => void;
	onDone: (id: string, phase: TabPhase) => void;
}) {
	const { id, entry, phase } = item;
	const leaving = phase === "leave";
	const locked = !!entry.locked;
	const iconOnly = !selected && !solo;
	const ref = useRef<HTMLDivElement | null>(null);
	const doneRef = useRef(onDone);
	doneRef.current = onDone;
	// A tab growing in or collapsing out lets go once its animation has run.
	useEffect(() => {
		if (!phase) return;
		const el = ref.current;
		const ms = el && !reducedMotion() ? animationMs(el) : 0;
		const timer = window.setTimeout(() => doneRef.current(id, phase), ms + TRANSITION_SLACK_MS);
		return () => window.clearTimeout(timer);
	}, [id, phase]);

	return (
		<div
			ref={ref}
			role="presentation"
			data-slot="tray-tab"
			data-tray-tab={id}
			data-state={selected ? "active" : "inactive"}
			data-leaving={leaving ? "" : undefined}
			data-locked={locked ? "" : undefined}
			inert={leaving}
			className={cn(
				"group/tab relative flex min-w-0 items-center rounded-md",
				"transition-colors duration-(--duration-fast) ease-out",
				// A tab behind is a 44 square; the front one, or one alone, takes the
				// rest of the row, never so little its name is lost.
				iconOnly
					? "max-w-11 flex-[0_0_2.75rem]"
					: cn("max-w-full flex-[1_1_auto]", !solo && "min-w-28"),
				locked && "opacity-50",
				// A tab behind: hover, then press. The front one's fill and press are the indicator's.
				!selected &&
					!leaving &&
					!locked &&
					"hover:bg-bg-hover has-[[data-slot=tray-tab-button]:active]:bg-bg-press",
				phase === "enter" && "animate-[nu-tray-tab-in_var(--duration-base)_var(--ease-out)]",
				leaving &&
					"pointer-events-none animate-[nu-tray-tab-out_var(--duration-base)_var(--ease-in)_forwards]",
			)}
		>
			<button
				type="button"
				role="tab"
				aria-selected={selected}
				aria-controls={entry.domId}
				aria-disabled={locked || undefined}
				tabIndex={selected ? 0 : -1}
				data-slot="tray-tab-button"
				onClick={() => {
					if (!locked) onPick(id, false);
				}}
				onKeyDown={(e) => onKeyDown(e, id)}
				className={cn(
					control.base,
					"flex h-11 w-full min-w-0 items-center gap-2 rounded-md px-3 text-lg",
					// A tab behind is its icon alone, its name kept for the reader.
					iconOnly && "justify-center px-0",
					"outline-hidden focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-inset",
					// The sidebar rail's ink: a tab behind steps from muted to primary.
					selected
						? "text-text-primary"
						: iconOnly
							? "text-text-muted group-hover/tab:text-text-primary"
							: "text-text-secondary group-hover/tab:text-text-primary",
				)}
			>
				{entry.icon ? (
					<span
						aria-hidden="true"
						className={cn("flex shrink-0 [&_svg]:size-5", !iconOnly && "text-text-muted")}
					>
						{entry.icon}
					</span>
				) : iconOnly ? (
					// No icon to stand for it: its first letter does.
					<span aria-hidden="true" className="w-5 text-center font-medium">
						{entry.title.trim().charAt(0).toUpperCase()}
					</span>
				) : null}
				<span className={iconOnly ? "sr-only" : "truncate"}>{entry.title}</span>
			</button>
		</div>
	);
}

// -- Tray and its parts ----------------------------------------------------------

export interface TrayProps
	extends Omit<
		React.HTMLAttributes<HTMLDivElement>,
		"title" | "id" | "role" | "tabIndex" | "inert" | "aria-modal" | "aria-label" | "aria-labelledby"
	> {
	/** The tray's id in the stack's state. */
	id: string;
	/** Its name: its item, its header, its accessible name. */
	title: string;
	/** A glyph for its item and header. */
	icon?: ReactNode;
	/**
	 * Held shut by the app (say, the same thing is open in the main surface):
	 * its item dims and opens nothing, its window stays shut. A string is the
	 * reason, shown in the item's tooltip.
	 */
	locked?: boolean | string;
	/**
	 * Drags the tray out: its bar item, and in side its window's header. The
	 * app writes what it carries. Not in free, nor on touch.
	 */
	drag?: TrayDrag;
}

function Tray({ id, title, icon, locked, drag, className, children, ...props }: TrayProps) {
	const stack = useStack("Tray");
	const { register, unregister } = stack;
	// The element's own id, for its item's `aria-controls`; not the state id.
	const domId = useId();
	useLayoutEffect(
		() => register(id, { title, icon, domId, locked, drag }),
		[register, id, title, icon, domId, locked, drag],
	);
	useLayoutEffect(() => () => unregister(id), [unregister, id]);
	// The window's own header's end, where its `TrayHeader` draws in side and free.
	const [slot, setSlot] = useState<HTMLElement | null>(null);
	const ctx = useMemo(() => ({ id, title, icon, slot }), [id, title, icon, slot]);

	if (stack.touch) {
		const shown = stack.visible === id;
		const live = shown && stack.open;
		return (
			<TrayContext.Provider value={ctx}>
				<div
					{...props}
					id={domId}
					role="dialog"
					aria-modal="false"
					aria-label={title}
					data-slot="tray"
					data-tray-id={id}
					data-state={shown ? "front" : "back"}
					tabIndex={-1}
					inert={!live}
					className={cn(
						"absolute inset-0 flex flex-col outline-hidden",
						shown
							? "visible opacity-100 transition-opacity duration-(--duration-fast) ease-out"
							: "invisible opacity-0",
						className,
					)}
				>
					{children}
				</div>
			</TrayContext.Provider>
		);
	}

	const { mode } = stack;
	const shown = stack.windows.includes(id);
	const { style, size, limits, edges } = stack.place(id);
	const side = mode === "side";
	const free = mode === "free";
	const carried = stack.moving === id;
	const resizing = stack.resizing?.id === id ? stack.resizing.edge : null;
	const dropOver = shown && stack.dropOver === id;
	// The side header drags the tray out; free's moves the window.
	const headerDrag = side && drag ? drag : null;
	return (
		<TrayContext.Provider value={ctx}>
			<div
				{...props}
				id={domId}
				role="dialog"
				aria-modal="false"
				aria-label={title}
				data-slot="tray"
				data-tray-id={id}
				data-state={shown ? "open" : "closed"}
				data-mode={mode}
				data-dragging={carried ? "" : undefined}
				data-drop-over={dropOver ? "" : undefined}
				tabIndex={-1}
				inert={!shown}
				onPointerDownCapture={free && shown ? () => stack.raise(id) : undefined}
				{...(shown ? stack.dropOn(id) : null)}
				className={cn(
					"absolute flex flex-col text-text-primary outline-hidden",
					"rounded-lg border border-border-default bg-bg-elevated shadow-floating",
					shown ? "pointer-events-auto visible" : "invisible",
					className,
				)}
				style={style}
			>
				{dropOver ? (
					<DropMark
						label={stack.dropMark.windowLabel}
						className={stack.dropMark.className}
						labelAt="center"
					/>
				) : null}
				{/* The body clips to the window's radius; the handles sit outside it. */}
				<div
					className={cn(
						"flex min-h-0 flex-1 flex-col",
						"overflow-hidden rounded-[calc(var(--radius-lg)-1px)]",
					)}
				>
					{/* The slim header, side and free: icon, title, the window's actions.
					    In free, what it is dragged by, and focused, what the arrows move.
					    In bottom the open bar item is the header. */}
					{mode !== "bottom" ? (
						// biome-ignore lint/a11y/useSemanticElements: a header strip, not a form group
						<div
							data-slot="tray-header"
							role="group"
							tabIndex={free ? 0 : undefined}
							aria-label={free ? `Move ${title}` : title}
							aria-keyshortcuts={free ? "ArrowLeft ArrowRight ArrowUp ArrowDown" : undefined}
							className={cn(
								"flex h-10 shrink-0 items-center gap-2 border-b border-border-subtle pr-1.5 pl-3",
								free &&
									"cursor-grab touch-none select-none outline-hidden focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-inset",
							)}
							onPointerDown={free ? (e) => stack.startMove(e, id) : undefined}
							onKeyDown={free ? (e) => stack.keyMove(e, id) : undefined}
							{...(headerDrag && {
								draggable: true,
								onDragStart: headerDrag.onDragStart,
								onDragEnd: headerDrag.onDragEnd,
							})}
						>
							{icon ? (
								<span
									aria-hidden="true"
									data-slot="tray-icon"
									className="flex shrink-0 text-text-muted [&_svg]:size-3.5"
								>
									{icon}
								</span>
							) : null}
							<span
								data-slot="tray-title"
								className="min-w-0 flex-1 truncate text-base font-medium"
							>
								{title}
							</span>
							<div
								ref={setSlot}
								data-slot="tray-header-actions"
								className="flex shrink-0 items-center"
							/>
						</div>
					) : null}
					<div data-slot="tray-body" className="relative flex min-h-0 flex-1 flex-col">
						{children}
					</div>
				</div>
				{shown &&
					edges.map((edge) => {
						const corner = edge.includes("-");
						const s = trayEdgeSigns(edge);
						return (
							// biome-ignore lint/a11y/useSemanticElements: a focusable resize handle, not an <hr>
							<div
								key={edge}
								role="separator"
								tabIndex={0}
								aria-label={side ? "Resize panel" : EDGE_LABEL[edge]}
								aria-orientation={s.x ? "vertical" : "horizontal"}
								aria-valuenow={s.x ? size.width : size.height}
								aria-valuemin={
									s.x
										? Math.min(limits.minWidth, limits.maxWidth)
										: Math.min(limits.minHeight, limits.maxHeight)
								}
								aria-valuemax={s.x ? limits.maxWidth : limits.maxHeight}
								aria-valuetext={corner ? `${size.width} by ${size.height}` : undefined}
								aria-keyshortcuts={
									corner
										? "ArrowLeft ArrowRight ArrowUp ArrowDown"
										: s.x
											? "ArrowLeft ArrowRight"
											: "ArrowUp ArrowDown"
								}
								data-slot={
									side
										? "tray-side-resize"
										: corner
											? "tray-resize"
											: s.x
												? "tray-resize-x"
												: "tray-resize-y"
								}
								data-edge={edge}
								data-dragging={resizing === edge ? "" : undefined}
								className={cn(
									"focus-ring pointer-events-auto touch-none",
									edgeClasses(edge),
									corner ? CORNER_LINE : "focus-visible:after:opacity-100",
								)}
								{...stack.resizer(id, edge)}
							/>
						);
					})}
			</div>
		</TrayContext.Provider>
	);
}

export interface TrayHeaderProps {
	/** What the tray puts in its header: `TrayActions`. */
	children?: ReactNode;
	/**
	 * Items (kit `ContextMenuItem`s and the like) a right-click anywhere on
	 * the header opens, at the pointer. Desktop only.
	 */
	menu?: ReactNode;
	/** Classes for that menu, e.g. the width of the app's other menus. */
	menuClassName?: string;
	/** Hears the right-click menu open and close. */
	onMenuOpenChange?: (open: boolean) => void;
}

/**
 * The tray's part of its header. The header itself is drawn for it: in
 * bottom its open bar item, in side and free the window's slim header, on
 * touch the sheet's header while the tray is in front. This hands that
 * header the children, at its end, and draws nothing in place. With a
 * `menu`, a right-click on that header opens it.
 */
function TrayHeader({ children, menu, menuClassName, onMenuOpenChange }: TrayHeaderProps) {
	const stack = useStack("TrayHeader");
	const { id, slot } = useTray("TrayHeader");
	const target = stack.touch ? null : stack.mode === "bottom" ? stack.itemSlots[id] : slot;
	const anchor = useRef<HTMLSpanElement | null>(null);
	const menuOn = menu !== undefined && menu !== null && menu !== false;
	// The header is the kit's, drawn outside the app's tree: its right-click
	// is heard here and handed to the context menu's trigger, at the same point.
	useEffect(() => {
		const header = target?.closest<HTMLElement>(
			'[data-slot="tray-header"], [data-slot="tray-item"]',
		);
		if (!menuOn || !header) return;
		const onContextMenu = (e: MouseEvent) => {
			const to = anchor.current;
			if (!to || e.defaultPrevented || e.target === to) return;
			e.preventDefault();
			to.dispatchEvent(
				new MouseEvent("contextmenu", {
					bubbles: true,
					cancelable: true,
					clientX: e.clientX,
					clientY: e.clientY,
				}),
			);
		};
		header.addEventListener("contextmenu", onContextMenu);
		return () => header.removeEventListener("contextmenu", onContextMenu);
	}, [target, menuOn]);
	if (stack.touch) {
		if (!stack.actions) return null;
		const shown = stack.visible === id;
		// Every tray's part stays mounted, hidden and inert behind, as the
		// bodies are, so an action's own state survives a switch.
		return createPortal(
			<div
				data-slot="tray-header-part"
				data-tray-id={id}
				data-state={shown ? "front" : "back"}
				inert={!shown}
				className={shown ? "contents" : "hidden"}
			>
				{children}
			</div>,
			stack.actions,
		);
	}
	if (!target) return null;
	return createPortal(
		<div data-slot="tray-header-part" data-tray-id={id} className="contents">
			{children}
			{menuOn ? (
				<ContextMenu onOpenChange={onMenuOpenChange}>
					<ContextMenuTrigger asChild>
						<span ref={anchor} data-slot="tray-header-menu-anchor" hidden />
					</ContextMenuTrigger>
					<ContextMenuContent className={cn("w-52", menuClassName)}>{menu}</ContextMenuContent>
				</ContextMenu>
			) : null}
		</div>,
		target,
	);
}

/** The header's buttons, at its end: the app's own, the more menu, then the close. */
function TrayActions({ className, ...props }: React.HTMLAttributes<HTMLDivElement>) {
	return (
		<div
			data-slot="tray-actions"
			className={cn("flex shrink-0 items-center gap-0.5", className)}
			{...props}
		/>
	);
}

type TrayButtonProps = Omit<React.ComponentProps<typeof IconButton>, "aria-label"> & {
	"aria-label"?: string;
};

export type TrayMenuProps = Omit<TrayButtonProps, "children"> & {
	/** The app's menu items (kit `DropdownMenuItem`s and the like). */
	children?: ReactNode;
	/** The trigger's glyph. An ellipsis by default. */
	icon?: ReactNode;
	/** The menu's alignment to the trigger. "end" by default. */
	align?: React.ComponentProps<typeof DropdownMenuContent>["align"];
	/** Classes for the open menu, e.g. a width matching the app's other menus. */
	contentClassName?: string;
	/** Controlled open state; the menu keeps its own when left out. */
	open?: boolean;
	/** Hears the menu open and close, controlled or not. */
	onOpenChange?: (open: boolean) => void;
};

/**
 * The window's more menu: the app's items, the same in every mode. Goes in
 * `TrayActions`; with no items it draws nothing.
 */
function TrayMenu({
	children,
	icon,
	align = "end",
	contentClassName,
	open,
	onOpenChange,
	"aria-label": label = "More",
	...props
}: TrayMenuProps) {
	const stack = useStack("TrayMenu");
	if (children === undefined || children === null || children === false) return null;
	return (
		<DropdownMenu open={open} onOpenChange={onOpenChange}>
			<DropdownMenuTrigger asChild>
				<IconButton
					data-slot="tray-menu"
					variant="ghost"
					size={stack.touch ? "lg" : "sm"}
					ring="inset"
					aria-label={label}
					tip={label}
					{...props}
				>
					{icon ?? <Ellipsis />}
				</IconButton>
			</DropdownMenuTrigger>
			<DropdownMenuContent
				align={align}
				className={cn("w-52", contentClassName)}
				data-slot="tray-menu-content"
			>
				{children}
			</DropdownMenuContent>
		</DropdownMenu>
	);
}

/**
 * Parks the phone's sheet as the mini player, or opens it again: "Restore"
 * then. A desktop has nothing to minimize (an item shuts its window), so it
 * draws nothing there.
 */
function TrayMinimize({ onClick, children, ...props }: TrayButtonProps) {
	const stack = useStack("TrayMinimize");
	if (!stack.touch) return null;
	const label = stack.minimized ? "Restore" : "Minimize";
	return (
		<IconButton
			data-slot="tray-minimize"
			variant="ghost"
			size="lg"
			ring="inset"
			aria-label={label}
			tip={label}
			onClick={(e) => {
				onClick?.(e);
				if (!e.defaultPrevented) stack.toggle();
			}}
			{...props}
		>
			{children ?? (stack.minimized ? <ChevronUp /> : <ChevronDown />)}
		</IconButton>
	);
}

/** Closes this tray: takes it out of the stack. */
function TrayClose({ onClick, children, ...props }: TrayButtonProps) {
	const stack = useStack("TrayClose");
	const { id } = useTray("TrayClose");
	return (
		<IconButton
			data-slot="tray-close"
			variant="ghost"
			size={stack.touch ? "lg" : "sm"}
			ring="inset"
			aria-label="Close"
			tip="Close"
			onClick={(e) => {
				onClick?.(e);
				if (!e.defaultPrevented) stack.close(id);
			}}
			{...props}
		>
			{children ?? <X />}
		</IconButton>
	);
}

/** The tray's body: takes the rest of the window and scrolls. */
function TrayContent({ className, ...props }: React.HTMLAttributes<HTMLDivElement>) {
	return (
		<div
			data-slot="tray-content"
			className={cn("min-h-0 flex-1 overflow-auto overscroll-contain", className)}
			{...props}
		/>
	);
}

export { Tray, TrayActions, TrayClose, TrayContent, TrayHeader, TrayMenu, TrayMinimize, TrayStack };
