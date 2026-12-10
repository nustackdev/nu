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
// (`absolute inset-0`), so it goes in a positioned box over the main surface:
// above it, below popovers, dialogs and toasts (z-40 under the overlays'
// 50). Menus inside a tray portal as they always do. On a phone put it in
// the `AppFrame`'s overlay slot (see Touch below).
//
// A `Tray` sits anywhere under the stack (inside a wrapper of the app's is
// fine) and tells the stack its id, title, icon and whether the app locks
// it. A tray the state does not list stays mounted and hidden; an id the
// state lists with no tray drawn is not shown.
//
// On a desktop there is one bar, always the same object: it floats a margin
// off the container's bottom right corner in every mode, and holds an item
// per tray, a divider, a menu (the three modes, checked, unless the app
// turns them off with `modes`, then the app's own items; no chip when it
// would be empty) and a close all. Only its direction changes with the mode:
//   - bottom: the bar runs sideways, each item its icon and title. An open
//     item widens to its window's width and carries that window's actions;
//     the window sits right on top of it, as wide, with no header of its own
//     (the item is its header). Several open side by side. The window's left
//     and top edges, and the corner between them, resize it
//   - side: one window on the right, the height of the container less the
//     margins, its width pulled from its left edge. It looks like any other
//     window (same card, same gaps, the bar beside it in its corner); only its
//     behavior differs: it overlays the body, which the app pads on the right
//     (`onSideInsetChange`) so it can scroll what is under it into view. A
//     slim header: icon, title, actions
//   - free: windows anywhere, each with the slim header to drag it by,
//     resized from its right and bottom edges and the corner between them, a
//     press anywhere on one brings it to the top. Kept inside the container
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
// Each resize handle is a labelled separator that names its keys.
//
// A right-click anywhere on a window's header (the open item in bottom, the
// slim header in side and free) opens the app's `TrayHeader` `menu` as a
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

import { ChevronDown, ChevronUp, Ellipsis, X } from "lucide-react";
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
	clampTrayPoint,
	clampTraySideWidth,
	closeAllTrays,
	closeTray,
	focusTray,
	isTrayOpen,
	moveTray,
	openTray,
	raiseTray,
	resizeTray,
	resizeTrayBy,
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
	TRAY_MIN_SIZE,
	TRAY_SIDE_KEEP,
	TRAY_SIDE_MIN,
	TRAY_TOUCH_BAR,
	type TrayEdge,
	type TrayFocusMove,
	type TrayMode,
	type TrayPoint,
	type TraySize,
	type TrayStackState,
	toggleTray,
	trayEdgeSigns,
	trayFocusAfter,
	trayKeyDelta,
	trayPointIn,
	trayRoom,
	traySideWidthIn,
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
	| { kind: "resize"; id: string; size: TraySize | null }
	| { kind: "move"; id: string; point: TrayPoint | null }
	| { kind: "sideWidth"; width: number | null };

/** The three modes, in the layout menu's order, with their names. */
export const TRAY_MODES: readonly { mode: TrayMode; label: string }[] = [
	{ mode: "bottom", label: "To bottom" },
	{ mode: "side", label: "To side" },
	{ mode: "free", label: "Free" },
];

/** The edges a window resizes from, per mode: the ones facing away from where it is held. */
const EDGES: Record<"bottom" | "free", readonly TrayEdge[]> = {
	bottom: ["left", "top", "top-left"],
	free: ["right", "bottom", "bottom-right"],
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

/** The z order inside the layer: the windows, the side panel's edge, the bar. */
const Z_WINDOW = 10;
const Z_EDGE = 90;
const Z_BAR = 100;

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
type TrayEntry = { title: string; icon?: ReactNode; domId: string; locked?: boolean | string };

/** Where and how big a desktop window draws. */
type Placement = { style: React.CSSProperties; size: TraySize; z: number };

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
	resizer: (id: string, edge: TrayEdge) => React.HTMLAttributes<HTMLDivElement>;
	close: (id: string) => void;
	register: (id: string, entry: TrayEntry) => void;
	unregister: (id: string) => void;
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
	 * How far the bar sits off the container's right and bottom edges, px: one
	 * number for both, or each axis. 20 by default; keep to the spacing scale
	 * (16, 20, 24). The side window and the body inset follow it.
	 */
	offset?: number | { x?: number; y?: number };
	/**
	 * How far the app pads its body on the right so it can scroll what is
	 * under the side panel into view: the panel's width and gutter while it is
	 * open in side, live while it is pulled, else 0. Called on each change.
	 */
	onSideInsetChange?: (inset: number) => void;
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

const UNBOUNDED: TraySize = {
	width: Number.POSITIVE_INFINITY,
	height: Number.POSITIVE_INFINITY,
};

function TrayStack({
	state,
	onStateChange,
	label = "Floating windows",
	menu,
	modes = true,
	offset,
	onSideInsetChange,
	className,
	children,
	...props
}: TrayStackProps) {
	const touch = useTouch();
	const { mode } = state;
	// The bar's offset, and what follows it: the side window's right edge
	// (the bar's width and the bottom gap past it) and the side gutter.
	const ox = typeof offset === "number" ? offset : (offset?.x ?? TRAY_MARGIN);
	const oy = typeof offset === "number" ? offset : (offset?.y ?? TRAY_MARGIN);
	const sideRight = ox + TRAY_BAR + TRAY_GAP;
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
				was.locked === entry.locked
			) {
				was.icon = entry.icon;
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

	// The container's size, for the clamps. Unmeasured (no ResizeObserver, as
	// under jsdom) the stored sizes or the defaults stand as they are.
	const [bounds, setBounds] = useState<TraySize | null>(null);
	useLayoutEffect(() => {
		const el = layerRef.current;
		if (!el || typeof ResizeObserver === "undefined") return;
		const measure = () => {
			const width = el.clientWidth;
			const height = el.clientHeight;
			// A box not laid out yet (inside a hidden tab) reads 0: no answer.
			if (width <= 0 || height <= 0) return;
			setBounds((was) =>
				was && was.width === width && was.height === height ? was : { width, height },
			);
		};
		measure();
		const observer = new ResizeObserver(measure);
		observer.observe(el);
		return () => observer.disconnect();
	}, []);

	// Live gestures: the size a resize has reached, where a free window is
	// being carried, the panel's width as it is pulled.
	const [draftSize, setDraftSize] = useState<{
		id: string;
		edge: TrayEdge;
		size: TraySize;
	} | null>(null);
	const [draftPoint, setDraftPoint] = useState<{ id: string; point: TrayPoint } | null>(null);
	const [draftSide, setDraftSide] = useState<number | null>(null);

	const sizeOf = (id: string): TraySize =>
		draftSize?.id === id ? draftSize.size : traySizeIn(state, id, bounds);
	const pointOf = (id: string, size: TraySize): TrayPoint =>
		draftPoint?.id === id ? draftPoint.point : trayPointIn(state, id, size, bounds);
	const sideWidth = draftSide ?? traySideWidthIn(state, bounds);

	// Bottom: each open window stands on its item. The items are measured
	// from the right, the edge the bar is held by, so a width pulled on one
	// moves nothing to its right; and the bar's top, which they rest over.
	const [anchors, setAnchors] = useState<{
		right: Readonly<Record<string, number>>;
		lift: number;
	}>({ right: {}, lift: oy + TRAY_BAR });
	const [, remeasure] = useState(0);
	useLayoutEffect(() => {
		const layer = layerRef.current;
		const bar = barRef.current;
		if (touch || mode !== "bottom" || !layer || !bar) return;
		const box = layer.getBoundingClientRect();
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

	const place = (id: string): Placement => {
		const size = sizeOf(id);
		const at = windows.indexOf(id);
		if (mode === "side") {
			return {
				size,
				z: Z_WINDOW,
				style: {
					top: oy,
					bottom: oy,
					right: sideRight,
					width: sideWidth,
					zIndex: Z_WINDOW,
				},
			};
		}
		if (mode === "free") {
			const p = pointOf(id, size);
			const z = Z_WINDOW + Math.max(0, at);
			return {
				size,
				z,
				style: { left: p.x, top: p.y, width: size.width, height: size.height, zIndex: z },
			};
		}
		return {
			size,
			z: Z_WINDOW,
			style: {
				right: anchors.right[id] ?? ox,
				bottom: anchors.lift + TRAY_GAP,
				width: size.width,
				height: size.height,
				zIndex: Z_WINDOW,
			},
		};
	};

	// The side inset the app pads its body by, live while the panel is pulled.
	const inset = !touch && mode === "side" && windows.length ? sideWidth + sideGutter : 0;
	const said = useRef(0);
	const onInset = useRef(onSideInsetChange);
	onInset.current = onSideInsetChange;
	useLayoutEffect(() => {
		if (said.current === inset) return;
		said.current = inset;
		onInset.current?.(inset);
	}, [inset]);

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

	// The room a window resizes in: in free, what its place leaves of the container too.
	const roomFor = (id: string): TraySize => {
		if (!bounds) return UNBOUNDED;
		if (mode !== "free") return trayRoom(bounds, mode);
		const p = pointOf(id, sizeOf(id));
		const most = trayRoom(bounds, "free");
		return {
			width: Math.min(most.width, bounds.width - p.x),
			height: Math.min(most.height, bounds.height - p.y),
		};
	};
	const sizeRef = useRef<TraySize | null>(null);
	const commitSize = (id: string, next: TraySize | null) =>
		change(resizeTray(latest.current.state, id, next), { kind: "resize", id, size: next });
	const resizer = (id: string, edge: TrayEdge): React.HTMLAttributes<HTMLDivElement> => ({
		onPointerDown: (e) => {
			if (e.button !== 0 || gesture.current) return;
			e.preventDefault();
			e.stopPropagation();
			const start = sizeOf(id);
			const within = roomFor(id);
			const cursor = edgeCursor(edge);
			gesture.current = trackPointer(
				e,
				(dx, dy) => {
					if (!sizeRef.current && Math.hypot(dx, dy) < CLICK_SLOP) return;
					holdBody(body, cursor);
					sizeRef.current = resizeTrayBy(start, edge, dx, dy, within);
					setDraftSize({ id, edge, size: sizeRef.current });
				},
				(cancelled) => {
					gesture.current = null;
					freeBody(body);
					const last = sizeRef.current;
					sizeRef.current = null;
					setDraftSize(null);
					if (last && !cancelled) commitSize(id, last);
				},
			);
		},
		onDoubleClick: () => commitSize(id, null),
		onKeyDown: (e) => {
			if (e.altKey || e.ctrlKey || e.metaKey) return;
			const step = trayKeyDelta(e.key);
			const s = trayEdgeSigns(edge);
			if (!step || (step.x && !s.x) || (step.y && !s.y)) return;
			e.preventDefault();
			commitSize(id, resizeTrayBy(sizeOf(id), edge, step.x, step.y, roomFor(id)));
		},
	});

	// The free header's drag: the window lifts and follows the pointer, kept
	// inside the container, and stays where it is let go. Controls never
	// start one (NO_DRAG).
	const pointRef = useRef<TrayPoint | null>(null);
	const startMove = (e: React.PointerEvent, id: string) => {
		if (e.button !== 0 || gesture.current || (e.target as Element).closest(NO_DRAG)) return;
		e.preventDefault();
		const size = sizeOf(id);
		const from = pointOf(id, size);
		const within = bounds;
		let moved = false;
		gesture.current = trackPointer(
			e,
			(dx, dy) => {
				if (!moved && Math.hypot(dx, dy) < CLICK_SLOP) return;
				if (!moved) {
					moved = true;
					holdBody(body, "grabbing");
				}
				const to = { x: from.x + dx, y: from.y + dy };
				pointRef.current = within ? clampTrayPoint(to, size, within) : to;
				setDraftPoint({ id, point: pointRef.current });
			},
			(cancelled) => {
				gesture.current = null;
				freeBody(body);
				const last = pointRef.current;
				pointRef.current = null;
				setDraftPoint(null);
				if (last && !cancelled) {
					change(moveTray(latest.current.state, id, last), { kind: "move", id, point: last });
				}
			},
		);
	};

	// The side panel's left edge: its width, live while pulled.
	const sideRef = useRef<number | null>(null);
	const commitSide = (width: number | null) =>
		change(setTraySideWidth(latest.current.state, width), { kind: "sideWidth", width });
	const sideResizer: React.HTMLAttributes<HTMLDivElement> = {
		onPointerDown: (e) => {
			if (e.button !== 0 || gesture.current) return;
			e.preventDefault();
			const start = sideWidth;
			const within = bounds;
			gesture.current = trackPointer(
				e,
				(dx, dy) => {
					if (sideRef.current === null && Math.hypot(dx, dy) < CLICK_SLOP) return;
					holdBody(body, "ew-resize");
					sideRef.current = within
						? clampTraySideWidth(start - dx, within)
						: Math.round(start - dx);
					setDraftSide(sideRef.current);
				},
				(cancelled) => {
					gesture.current = null;
					freeBody(body);
					const last = sideRef.current;
					sideRef.current = null;
					setDraftSide(null);
					if (last !== null && !cancelled) commitSide(last);
				},
			);
		},
		onDoubleClick: () => commitSide(null),
		onKeyDown: (e) => {
			if (e.altKey || e.ctrlKey || e.metaKey) return;
			const step = trayKeyDelta(e.key);
			if (!step?.x) return;
			e.preventDefault();
			const w = sideWidth - step.x;
			commitSide(bounds ? clampTraySideWidth(w, bounds) : w);
		},
	};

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
		resizing: draftSize ? { id: draftSize.id, edge: draftSize.edge } : null,
		moving: draftPoint?.id ?? null,
		raise,
		startMove,
		resizer,
		close,
		register,
		unregister,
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

	const sideOpen = mode === "side" && windows.length > 0;
	const sideMost = bounds ? Math.max(0, bounds.width - sideGutter - TRAY_SIDE_KEEP) : undefined;
	return (
		<StackContext.Provider value={stack}>
			<div
				ref={layerRef}
				data-slot="tray-stack"
				data-mode={mode}
				data-dragging={draftPoint || draftSize || draftSide !== null ? "" : undefined}
				className={cn("pointer-events-none absolute inset-0 z-40 overflow-hidden", className)}
				{...props}
			>
				{children}
				{/* The panel's left edge, over the tray on it: its width. */}
				{sideOpen && (
					<div
						className="pointer-events-none absolute"
						style={{
							top: oy,
							bottom: oy,
							right: sideRight,
							width: sideWidth,
							zIndex: Z_EDGE,
						}}
					>
						{/* biome-ignore lint/a11y/useSemanticElements: a focusable resize handle, not an <hr> */}
						<div
							role="separator"
							tabIndex={0}
							aria-label="Resize panel"
							aria-orientation="vertical"
							aria-valuenow={sideWidth}
							aria-valuemin={sideMost === undefined ? undefined : Math.min(sideMost, TRAY_SIDE_MIN)}
							aria-valuemax={sideMost}
							aria-keyshortcuts="ArrowLeft ArrowRight"
							data-slot="tray-side-resize"
							data-dragging={draftSide !== null ? "" : undefined}
							className={cn(
								"focus-ring pointer-events-auto touch-none",
								edgeClasses("left"),
								"focus-visible:after:opacity-100",
							)}
							{...sideResizer}
						/>
					</div>
				)}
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
					ox={ox}
					oy={oy}
					slotRef={slotRef}
					widthOf={(id) => sizeOf(id).width}
					onToggle={toggleItem}
					onClose={closeStop}
					onCloseAll={closeAll}
					onMode={setMode}
					onScroll={() => remeasure((n) => n + 1)}
				/>
			</div>
		</StackContext.Provider>
	);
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
	ox,
	oy,
	slotRef,
	widthOf,
	onToggle,
	onClose,
	onCloseAll,
	onMode,
	onScroll,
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
	ox: number;
	oy: number;
	slotRef: (id: string, el: HTMLElement | null) => void;
	widthOf: (id: string) => number;
	onToggle: (id: string) => void;
	onClose: (id: string) => void;
	onCloseAll: () => void;
	onMode: (mode: TrayMode) => void;
	onScroll: () => void;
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
	const up = ids.length > 0;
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
			inert={!up}
			className={cn(
				"absolute flex items-center gap-0.5 rounded-lg border border-border-default bg-bg-elevated p-1 shadow-floating",
				upright ? "flex-col" : "flex-row",
				up ? "pointer-events-auto visible" : "invisible",
			)}
			style={{
				right: ox,
				bottom: oy,
				zIndex: Z_BAR,
				maxWidth: `calc(100% - ${2 * ox}px)`,
				maxHeight: `calc(100% - ${2 * oy}px)`,
			}}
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
				</div>
			</div>
			{up && (
				<Separator
					orientation={upright ? "horizontal" : "vertical"}
					className={cn("shrink-0", upright ? "my-0.5 w-4.5" : "mx-0.5 h-4.5")}
				/>
			)}
			{hasMenu && (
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
			<span ref={labelRef} className={upright ? "sr-only" : "truncate"}>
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
}

function Tray({ id, title, icon, locked, className, children, ...props }: TrayProps) {
	const stack = useStack("Tray");
	const { register, unregister } = stack;
	// The element's own id, for its item's `aria-controls`; not the state id.
	const domId = useId();
	useLayoutEffect(
		() => register(id, { title, icon, domId, locked }),
		[register, id, title, icon, domId, locked],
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
	const { style, size } = stack.place(id);
	const side = mode === "side";
	const free = mode === "free";
	const carried = stack.moving === id;
	const resizing = stack.resizing?.id === id ? stack.resizing.edge : null;
	const edges = side ? [] : EDGES[mode];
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
				tabIndex={-1}
				inert={!shown}
				onPointerDownCapture={free && shown ? () => stack.raise(id) : undefined}
				className={cn(
					"absolute flex flex-col text-text-primary outline-hidden",
					"rounded-lg border border-border-default bg-bg-elevated shadow-floating",
					shown ? "pointer-events-auto visible" : "invisible",
					className,
				)}
				style={style}
			>
				{/* The body clips to the window's radius; the handles sit outside it. */}
				<div
					className={cn(
						"flex min-h-0 flex-1 flex-col",
						"overflow-hidden rounded-[calc(var(--radius-lg)-1px)]",
					)}
				>
					{side || free ? (
						// The slim header: icon, title, the window's actions. In free, what it is dragged by.
						<div
							data-slot="tray-header"
							className={cn(
								"flex h-10 shrink-0 items-center gap-2 border-b border-border-subtle pr-1.5 pl-3",
								free && "cursor-grab touch-none select-none",
							)}
							onPointerDown={free ? (e) => stack.startMove(e, id) : undefined}
						>
							{icon ? (
								<span aria-hidden="true" className="flex shrink-0 text-text-muted [&_svg]:size-3.5">
									{icon}
								</span>
							) : null}
							<span className="min-w-0 flex-1 truncate text-base font-medium">{title}</span>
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
								aria-label={EDGE_LABEL[edge]}
								aria-orientation={s.x ? "vertical" : "horizontal"}
								aria-valuenow={s.x ? size.width : size.height}
								aria-valuemin={s.x ? TRAY_MIN_SIZE.width : TRAY_MIN_SIZE.height}
								aria-valuetext={corner ? `${size.width} by ${size.height}` : undefined}
								aria-keyshortcuts={
									corner
										? "ArrowLeft ArrowRight ArrowUp ArrowDown"
										: s.x
											? "ArrowLeft ArrowRight"
											: "ArrowUp ArrowDown"
								}
								data-slot={corner ? "tray-resize" : s.x ? "tray-resize-x" : "tray-resize-y"}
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
