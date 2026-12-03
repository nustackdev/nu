// Float: windows that float over an app's main surface, stacked in a corner.
//
//   const [state, setState, floats] = useFloatStack({ max: 3 });
//
//   <FloatStack state={state} onStateChange={setState}>
//     <Float id="notes" title="Notes" icon={<NotebookPen />}>
//       <FloatHeader>
//         <FloatActions>
//           <IconButton ... />          {/* the app's own buttons, first */}
//           <FloatMenu>                 {/* the more menu: app items, then corners */}
//             <DropdownMenuItem>Open to the side</DropdownMenuItem>
//           </FloatMenu>
//           <FloatMinimize />
//           <FloatClose />
//         </FloatActions>
//       </FloatHeader>
//       <FloatContent>...</FloatContent>
//     </Float>
//   </FloatStack>
//
// Controlled. The state (which floats are open in what tab order, which one
// is in front, shaded or not, the corner, the size) is the app's; the
// decisions on it are pure functions in ./float-stack-model.ts. The stack
// hears a gesture, works out the next state there and hands it to
// `onStateChange` with what happened, and stores nothing. `useFloatStack`
// holds it in local state for a story or a simple app, with `open`, `close`
// and `focus` on top.
//
// The cap lives in one place: wherever floats are opened (`openFloat`'s
// `max`, `useFloatStack({ max })`). Opening past it evicts the leftmost tab
// that is not in front and says who went. The stack itself shows every open
// float it is given and never trims the state on its own.
//
// The container: the stack lays itself over its nearest positioned ancestor
// (`absolute inset-0`), so it goes in a positioned box over the main surface:
// above it, below popovers, dialogs and toasts (z-40 under the overlays'
// 50). Menus inside a float portal as they always do. On a phone put it in
// the `AppFrame`'s overlay slot (see Touch below): the box is then the whole
// frame and the sheet stands on the frame's bottom edge, `--frame-bottom`.
//
// A `Float` sits anywhere under the stack (inside a wrapper of the app's is
// fine) and tells the stack its id, title and icon, for its tab. A float the
// state does not list stays mounted and hidden; an id the state lists with
// no float drawn is not shown.
//
// The stack is one window and every open float is a tab in its header:
//   - the header is the stack's, not a float's: the tab bar, then the front
//     float's actions. `FloatHeader` hands its children to that header while
//     its float is in front, and draws nothing itself
//   - tabs keep their order (open order, new ones on the right); bringing a
//     float to the front moves nothing but the fill under the tabs. One float
//     reads as a plain title. A tab is a click, never a drag
//   - minimize shades the window to its header in place: the same width, the
//     same tabs, the body faded and inert but mounted at its full size. A tab
//     click restores it with that float in front
//
// On a desktop:
//   - the stack rests in a corner, a fixed margin off the edges. Dragged by
//     the grip at the header's start or by its empty space (never a tab or a
//     button), it lifts and follows the pointer 1:1, held inside the
//     container, while an outline shows the corner it would land in; on
//     release it eases into that corner on the base step. The grip is also a
//     button: a click or the keyboard opens the corner picker. The corner is
//     stored, never pixels, so it survives every resize
//   - the header always has a more menu (`FloatMenu`): the app's items, if
//     it gives any, then a separator and the corner picker. With no
//     `FloatMenu` in `FloatActions` the stack draws one with the corners
//     alone, before the minimize and the close
//   - one size for the whole stack, so swapping floats never moves the
//     frame. The two inner edges and the inner corner (the ones facing the
//     middle) resize it live, clamped to a minimum and to the container;
//     focused, the arrows step it, and a double click puts the default back
//
// A drag or a resize listens on the window, not on what was pressed, and
// stops (as a cancel) when the frame closes or shades under it or the float
// in front changes, so a float closed or evicted mid-gesture never leaves
// one hanging.
//
// Keep alive: every float stays mounted. The ones behind are hidden and
// inert, never unmounted, and drawn where the app put them, never moved in
// the DOM, so a scroll, an editor or a live view survives a switch or a
// shade. The float in front stays drawn until the frame (or the sheet) has
// finished leaving; closing the last one holds what the app last drew for
// that long, the way a bottom sheet holds what it showed.
//
// Focus and a11y: a float is a non-modal dialog (`aria-modal="false"`),
// named by its title. No focus trap and no Esc: it closes from its button,
// its tab's close or Delete on its tab, and the kit binds no global keys.
// The tab bar is a tablist with one tab stop: the arrows, Home and End move
// along it, Enter or Space brings that float forward and stays on the tab,
// Delete closes it. Opening a float or clicking its tab moves focus into it;
// a minimize moves it to the selected tab, a close to the next float, or
// back where it came from when none is left. A move that waits on a float
// drawn late is dropped once focus goes elsewhere. Restoring a saved stack
// on load moves nothing. The move grip is a labelled menu button; each
// resize handle is a labelled separator that names its keys.
//
// Motion: the frame rises 8px and fades in on the base step, ease out, and
// leaves the same way, ease in; a tab grows in and collapses out on the base
// step and the fill slides to the front tab on it; a switch fades the new
// float in on the fast step; a shade runs the frame's height on the slow
// step; a drag lifts the frame to the modal shadow on the fast step and the
// landing outline glides between corners on the base step; the move to a
// corner eases in out. All CSS on the motion tokens, so reduced motion turns
// them off.
//
// Touch (../../lib/touch.ts): the same API as a bottom sheet, 90% of the
// container's height. The handle, then the stack's header sized for the
// thumb: a tab behind is its icon alone (named for a reader), the front one
// its icon and title in the rest of the row, no tab closes; the actions are
// the kit's large step. No drag, no grip, no corners, no edges. Minimized it
// is the mini player: slid down until only the handle and the header show
// (`FLOAT_TOUCH_BAR`), the body faded, inert and still mounted. A swipe down
// on the handle or the header minimizes; a swipe up (one bar's height is
// enough), a tap on the handle or the header's empty space, the restore
// button or any tab restores, that tab in front. The swipe is heard on the
// handle and the header only, so the body scrolls as ever. The header always
// has a minimize button: the front float's `FloatMinimize`, or the stack's
// own when its header has none, since the handle is no control for a
// keyboard or a screen reader. The more menu shows only when the app gives
// it items: on touch there are no corners to add. While open it rides up with the on-screen
// keyboard. It wears the bottom sheet's surface and motion but is not the
// vaul sheet: that one is modal and unmounts what it holds once closed, and
// a float is neither.
//
// The container on a phone is the `AppFrame`'s overlay slot. The sheet's
// bottom is the frame's `--frame-bottom` (outside a frame, the safe area),
// as the screen sheet's is, so it stands on the `BottomBar` while one shows
// and the mini player is never under it. While minimized an app pads its
// main surface's bottom by exactly `FLOAT_TOUCH_BAR` so nothing hides behind
// the mini player; the frame already keeps it clear of the bar.
//
// Design refs:
//   language/elevation.md  level 2 floating: overlay ground, line, floating shadow
//                          (radius 8, not 6: a long lived window next to cards)
//   language/mobile.md     overlays become bottom sheets, no drag on touch
//   motion.md              base to enter and leave, fast for a switch, slow to shade
//   cursor.md              grab on the grip and the header's empty space, resize on the handles
//   a11y.md                non-modal dialog, no trap, a tablist, labelled controls

import { ChevronDown, ChevronUp, Ellipsis, GripVertical, Minus, X } from "lucide-react";
import type * as React from "react";
import {
	Children,
	createContext,
	isValidElement,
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
import { useTouch } from "../../lib/touch";
import { cn } from "../../lib/utils";
import {
	DropdownMenu,
	DropdownMenuContent,
	DropdownMenuLabel,
	DropdownMenuRadioGroup,
	DropdownMenuRadioItem,
	DropdownMenuSeparator,
	DropdownMenuTrigger,
} from "./dropdown-menu";
import {
	closeFloat,
	cornerBottom,
	cornerRight,
	FLOAT_DEFAULT_SIZE,
	FLOAT_HEADER,
	FLOAT_MARGIN,
	FLOAT_MAX,
	FLOAT_MIN_SIZE,
	FLOAT_TOUCH_BAR,
	type FloatCorner,
	type FloatSize,
	type FloatStackState,
	floatKeyDelta,
	floatRoom,
	floatSizeIn,
	floatStackState,
	focusFloat,
	moveFloats,
	openFloat,
	resizeFloatAxis,
	resizeFloatFrom,
	resizeFloats,
	setFloatsMinimized,
	shownFloats,
	shownFront,
	snapFloatCorner,
} from "./float-stack-model";
import { IconButton } from "./icon-button";
import { Tooltip, TooltipContent, TooltipTrigger } from "./tooltip";

/** What a change to the stack was, beside its new state. */
export type FloatChange =
	| { kind: "focus"; id: string }
	| { kind: "restore"; id: string }
	| { kind: "close"; id: string }
	| { kind: "minimize" }
	| { kind: "move"; corner: FloatCorner }
	| { kind: "resize"; size: FloatSize | null };

/** The four corners, in reading order, with their names. */
export const FLOAT_CORNERS: readonly { corner: FloatCorner; label: string }[] = [
	{ corner: "top-left", label: "Top left" },
	{ corner: "top-right", label: "Top right" },
	{ corner: "bottom-left", label: "Bottom left" },
	{ corner: "bottom-right", label: "Bottom right" },
];

/** Which resize handle: the inner vertical edge, the inner horizontal one, or the corner. */
type ResizeAxis = "x" | "y" | "xy";

/** The shaded frame's height: the header and the frame's two border pixels. */
const FLOAT_SHADED = FLOAT_HEADER + 2;

/**
 * The press on the header that starts no drag: on a control, on a tab (a tab
 * is a click, only ever), or on anything marked.
 */
const NO_DRAG =
	"button, a, input, textarea, select, [role=button], [role=tab], [role=separator], [contenteditable], [data-slot=float-tab], [data-no-drag]";

/** Slack past a transition's own length before the wait gives up on its end, ms. */
const TRANSITION_SLACK_MS = 60;

/**
 * How long a move of focus into the stack holds against a focus moved back
 * out by script (a menu or dialog that closed giving its trigger focus back),
 * ms. Any press or key of the user's ends it sooner.
 */
const FOCUS_CLAIM_MS = 1000;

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

// -- Contexts -----------------------------------------------------------------

type HeaderHandlers = Pick<React.HTMLAttributes<HTMLDivElement>, "onPointerDown" | "onDoubleClick">;

type StackContextValue = {
	touch: boolean;
	/** The float drawn in the frame: the front one, or one leaving with the frame. */
	visible: string | null;
	/** The frame is open: a front float, not shaded. */
	open: boolean;
	minimized: boolean;
	corner: FloatCorner;
	/** Where the front float's `FloatHeader` puts its children: the header's end. */
	actions: HTMLElement | null;
	close: (id: string) => void;
	toggle: () => void;
	move: (corner: FloatCorner) => void;
	register: (id: string, entry: FloatEntry) => void;
	unregister: (id: string) => void;
};

/** What the stack knows of a float drawn under it: enough for its tab. */
type FloatEntry = { title: string; icon?: ReactNode; domId: string };

const StackContext = createContext<StackContextValue | null>(null);

function useStack(part: string): StackContextValue {
	const ctx = useContext(StackContext);
	if (!ctx) throw new Error(`${part} must be inside a FloatStack`);
	return ctx;
}

type FloatContextValue = { id: string; title: string; icon?: ReactNode };

const FloatContext = createContext<FloatContextValue | null>(null);

function useFloat(part: string): FloatContextValue {
	const ctx = useContext(FloatContext);
	if (!ctx) throw new Error(`${part} must be inside a Float`);
	return ctx;
}

// -- useFloatStack ------------------------------------------------------------

export type FloatStackActions = {
	/** Open `id` in front, or bring it there. Returns the ids evicted past the cap. */
	open: (id: string) => string[];
	close: (id: string) => void;
	focus: (id: string) => void;
};

export type UseFloatStackOptions = {
	/** How many floats the stack holds: the one cap. 3 by default. */
	max?: number;
	/** Where the stack starts. */
	initial?: Partial<FloatStackState>;
};

/**
 * A float stack's state held in local state: the state, the setter to hand
 * `FloatStack` as `onStateChange`, and `open`, `close` and `focus`.
 */
export function useFloatStack({
	max = FLOAT_MAX,
	initial,
}: UseFloatStackOptions = {}): [
	FloatStackState,
	(next: FloatStackState) => void,
	FloatStackActions,
] {
	const [state, setOwn] = useState(() => floatStackState(initial));
	const latest = useRef({ state, max });
	latest.current = { state, max };
	const setState = useCallback((next: FloatStackState) => {
		latest.current.state = next;
		setOwn(next);
	}, []);
	const actions = useMemo<FloatStackActions>(
		() => ({
			open: (id) => {
				const { state: next, evicted } = openFloat(latest.current.state, id, latest.current.max);
				setState(next);
				return evicted;
			},
			close: (id) => setState(closeFloat(latest.current.state, id)),
			focus: (id) => setState(focusFloat(latest.current.state, id)),
		}),
		[setState],
	);
	return [state, setState, actions];
}

// -- FloatStack ---------------------------------------------------------------

export interface FloatStackProps
	extends Omit<React.HTMLAttributes<HTMLDivElement>, "children" | "onChange"> {
	state: FloatStackState;
	/** Every gesture's next state, and what it was. */
	onStateChange: (next: FloatStackState, change: FloatChange) => void;
	/** The tab bar's accessible name. "Floating windows" by default. */
	tabsLabel?: string;
	/** @deprecated The old name of `tabsLabel`; goes in the next release. */
	pillsLabel?: string;
	/** The floats: `Float` elements, anywhere under the stack. */
	children?: ReactNode;
}

/**
 * Where focus goes once the stack has drawn what a change asked for. A
 * gesture's own target holds over what the change would pick: through the
 * change that closed `after`, or through the next change when `once`. Focus
 * landing outside drops it.
 */
type FocusIntent = ({ to: "float" | "tab"; id: string } | { to: "back" }) & {
	after?: string;
	once?: boolean;
};

/** What the frame keeps drawing while it leaves, the last float gone. */
type Held = {
	id: string;
	children: ReactNode;
	tabs: readonly string[];
	entries: ReadonlyMap<string, FloatEntry>;
	minimized: boolean;
};

/** A live tab's button in `root`. */
function tabButton(root: HTMLElement | null, id: string): HTMLElement | null {
	if (!root) return null;
	return (
		byData(
			root,
			'[data-slot="float-tab"]:not([data-leaving])',
			"data-float-tab",
			id,
		)?.querySelector<HTMLElement>('[data-slot="float-tab-button"]') ?? null
	);
}

function FloatStack({
	state,
	onStateChange,
	tabsLabel,
	pillsLabel,
	className,
	children,
	...props
}: FloatStackProps) {
	const touch = useTouch();
	const label = tabsLabel ?? pillsLabel ?? "Floating windows";

	// The floats drawn under the stack, by id: each one says so as it mounts.
	// Only a new title draws again; an icon (inline JSX, new every render) is
	// kept as it comes, for the tabs' next draw.
	const [entries, setEntries] = useState<ReadonlyMap<string, FloatEntry>>(() => new Map());
	const register = useCallback((id: string, entry: FloatEntry) => {
		setEntries((m) => {
			const was = m.get(id);
			if (was && was.title === entry.title && was.domId === entry.domId) {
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
	const shown = useMemo(() => shownFloats(state, drawnIds), [state, drawnIds]);
	const front = shownFront(state, drawnIds);
	// Up: the frame is drawn, open or shaded. Open: its body is live too.
	const up = front !== null;
	const open = up && !state.minimized;
	const { corner } = state;
	const right = cornerRight(corner);
	const bottom = cornerBottom(corner);

	const latest = useRef({ state, onStateChange });
	latest.current = { state, onStateChange };
	const change = useCallback((next: FloatStackState, what: FloatChange) => {
		if (next === latest.current.state) return;
		latest.current.onStateChange(next, what);
	}, []);

	const layerRef = useRef<HTMLDivElement | null>(null);
	const frameRef = useRef<HTMLDivElement | null>(null);
	// What leaves when the stack closes: the frame's box, or the sheet.
	const leaveRef = useRef<HTMLDivElement | null>(null);
	// The header's end, where the front float's `FloatHeader` draws.
	const [actions, setActions] = useState<HTMLElement | null>(null);

	// The container's size, for the clamp. Unmeasured (no ResizeObserver, as
	// under jsdom) the stored size or the default stands as is.
	const [bounds, setBounds] = useState<FloatSize | null>(null);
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
	// The frame takes its first measured size bare, and runs its height only
	// on a change after that: a frame after the first measure is painted.
	const [sized, setSized] = useState(false);
	useEffect(() => {
		if (!bounds || sized) return;
		let next = 0;
		const first = requestAnimationFrame(() => {
			next = requestAnimationFrame(() => setSized(true));
		});
		return () => {
			cancelAnimationFrame(first);
			cancelAnimationFrame(next);
		};
	}, [bounds, sized]);
	// A resize in flight: the size it has reached and the handle it came from.
	const [draft, setDraft] = useState<{ size: FloatSize; axis: ResizeAxis } | null>(null);
	const size =
		draft?.size ?? (bounds ? floatSizeIn(state.size, bounds) : (state.size ?? FLOAT_DEFAULT_SIZE));

	// The front float stays drawn while the frame leaves. Shaded, it is still
	// there. Closed, the app may have let it go already, so the children (and
	// the tabs) as they last were with it up stand in until the frame is gone:
	// its transition's end, or its length (read off its style, the motion
	// token) and a little more when no end comes.
	const held = useRef<Held | null>(null);
	const [, release] = useState(0);
	if (up && front) {
		held.current = { id: front, children, tabs: shown, entries, minimized: state.minimized };
	}
	const leaving = !up ? held.current : null;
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
	// The element the stack just moved focus to, for a little while: a menu
	// item or a dialog that opened a float gives focus back to its trigger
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
				return;
			}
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
	// stack draws it live (a float just opened registers a render later). The
	// state the stack mounted with is a restore, not a change: focus stays.
	const seen = useRef(state);
	useEffect(() => {
		const layer = layerRef.current;
		if (!layer) return;
		const was = seen.current;
		seen.current = state;
		if (was !== state) {
			const active = document.activeElement;
			// Focus in the stack, or dropped to the body as what held it went.
			const lost = !active || active === document.body || layer.contains(active);
			const a = was.order.length ? was.front : null;
			const b = state.order.length ? state.front : null;
			let next: FocusIntent | null = null;
			if (b && !state.minimized) {
				// The one in front closed while focus was elsewhere: leave it there.
				const closed = a !== null && a !== b && !state.order.includes(a);
				if ((b !== a || was.minimized) && (!closed || lost)) next = { to: "float", id: b };
			} else if (b && state.minimized && !was.minimized) {
				if (lost) next = { to: "tab", id: b };
			} else if (!b && a && lost) {
				next = { to: "back" };
			}
			const own = intent.current;
			const ownHolds =
				own !== null &&
				(own.once === true ||
					(own.after !== undefined &&
						was.order.includes(own.after) &&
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
			want.to === "float"
				? byData(layer, '[data-slot="float"]', "data-float-id", want.id)
				: tabButton(layer, want.id);
		// Not drawn, or not live yet: wait for the render that makes it so.
		if (!el) return;
		if (want.to === "float" && (el.dataset.state !== "front" || el.closest("[inert]"))) return;
		intent.current = null;
		if (!el.contains(document.activeElement)) el.focus({ preventScroll: true });
		claim.current = { el, until: performance.now() + FOCUS_CLAIM_MS };
	});

	// -- Gestures -------------------------------------------------------------

	const close = useCallback(
		(id: string) => change(closeFloat(latest.current.state, id), { kind: "close", id }),
		[change],
	);
	const shade = useCallback(
		() => change(setFloatsMinimized(latest.current.state, true), { kind: "minimize" }),
		[change],
	);
	const unshade = useCallback(() => {
		const now = latest.current.state;
		if (now.minimized && now.front !== null) {
			change(setFloatsMinimized(now, false), { kind: "restore", id: now.front });
		}
	}, [change]);
	const toggle = useCallback(() => {
		const now = latest.current.state;
		if (!now.minimized) {
			change(setFloatsMinimized(now, true), { kind: "minimize" });
		} else if (now.front !== null) {
			change(setFloatsMinimized(now, false), { kind: "restore", id: now.front });
		}
	}, [change]);
	const pick = useCallback(
		(id: string) => {
			const now = latest.current.state;
			change(focusFloat(now, id), now.minimized ? { kind: "restore", id } : { kind: "focus", id });
		},
		[change],
	);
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
	// A tab from the keyboard keeps focus on the tab bar: Enter on the tab,
	// Delete on the one that takes its place. A click moves into the float;
	// a click on a close keeps focus in the tab bar when it was there.
	const tabsRef = useRef<readonly string[]>([]);
	const pickTab = useCallback(
		(id: string, key: boolean) => {
			const now = latest.current.state;
			if (key && focusFloat(now, id) !== now) ownIntent({ to: "tab", id, once: true });
			pick(id);
		},
		[pick, ownIntent],
	);
	const closeTab = useCallback(
		(id: string, key: boolean) => {
			const ids = tabsRef.current;
			const at = ids.indexOf(id);
			const next = ids[at + 1] ?? ids[at - 1];
			let to: string | undefined;
			if (key) to = next;
			else {
				const active = document.activeElement;
				const on =
					active instanceof Element && layerRef.current?.contains(active)
						? active.closest<HTMLElement>('[data-slot="float-tab"]')?.dataset.floatTab
						: undefined;
				if (on !== undefined) to = on === id ? next : on;
			}
			if (to !== undefined) ownIntent({ to: "tab", id: to, after: id });
			else if (key) ownIntent(null);
			close(id);
		},
		[close, ownIntent],
	);
	tabsRef.current = tabs;

	// The move to a corner: the frame eases from where it was (where a drag
	// let go, or its old corner) into the new one, a FLIP: the new corner laid
	// out, the frame shifted back to where it was, then let go to nothing.
	// One settle at a time: a new one, or a drag that catches the frame mid
	// way, stops the last one's wait for its end.
	const settleFrom = useRef<{ left: number; top: number } | null>(null);
	const settleStop = useRef<(() => void) | null>(null);
	const settle = useCallback(() => {
		const from = settleFrom.current;
		const frame = frameRef.current;
		settleFrom.current = null;
		if (!from || !frame) return;
		settleStop.current?.();
		frame.style.transform = "";
		delete frame.dataset.settling;
		delete frame.dataset.dragging;
		delete layerRef.current?.dataset.dragging;
		const to = frame.getBoundingClientRect();
		const dx = from.left - to.left;
		const dy = from.top - to.top;
		if (reducedMotion() || (Math.abs(dx) < 0.5 && Math.abs(dy) < 0.5)) return;
		frame.style.transform = `translate(${dx}px, ${dy}px)`;
		frame.getBoundingClientRect();
		frame.dataset.settling = "";
		frame.style.transform = "";
		const ms = transitionMs(frame);
		// The move's own end: not the height, not a shadow inside bubbling up.
		const end = (e: TransitionEvent) => {
			if (e.target === frame && e.propertyName === "transform") done();
		};
		const stop = () => {
			frame.removeEventListener("transitionend", end);
			window.clearTimeout(timer);
			if (settleStop.current === stop) settleStop.current = null;
		};
		const done = () => {
			stop();
			delete frame.dataset.settling;
		};
		frame.addEventListener("transitionend", end);
		const timer = window.setTimeout(done, ms + TRANSITION_SLACK_MS);
		settleStop.current = stop;
	}, []);
	// The new corner is laid out: settle before the paint. A corner the app
	// did not take never renders; the frame settles back on the next frame.
	useLayoutEffect(() => {
		settle();
	});
	const move = useCallback(
		(to: FloatCorner) => {
			const now = latest.current.state;
			if (to === now.corner) return;
			const frame = frameRef.current;
			if (frame) {
				const at = frame.getBoundingClientRect();
				settleFrom.current = { left: at.left, top: at.top };
			}
			change(moveFloats(now, to), { kind: "move", corner: to });
			requestAnimationFrame(settle);
		},
		[change, settle],
	);

	// One gesture at a time, drag or resize. Its stop ends it as a cancel.
	const gesture = useRef<(() => void) | null>(null);
	const body = useRef<BodyHold>(null);
	useEffect(
		() => () => {
			gesture.current?.();
			settleStop.current?.();
			freeBody(body);
		},
		[],
	);
	// The frame closed or shaded, or another float came to the front under the pointer.
	// biome-ignore lint/correctness/useExhaustiveDependencies: runs on what is in front, by design
	useEffect(() => {
		gesture.current?.();
	}, [open, front]);

	// The drag, from the grip or the header's empty space: the frame lifts and
	// follows the pointer, held inside the container, and an outline waits in
	// the corner it would land in. Tabs and buttons never start one (NO_DRAG);
	// a press on the grip that never travels is its click (`onClick`).
	const previewRef = useRef<HTMLDivElement | null>(null);
	const live = useRef({ toggle, change, settle });
	live.current = { toggle, change, settle };
	const drag = useCallback((e: React.PointerEvent, onClick?: () => void) => {
		const frame = frameRef.current;
		const layer = layerRef.current;
		if (e.button !== 0 || !frame || !layer || gesture.current) return;
		e.preventDefault();
		let start = frame.getBoundingClientRect();
		// Caught on its way into a corner: it stops where it is, and the drag
		// carries it on from there, measured from its laid out box.
		let off = { x: 0, y: 0 };
		const caught = "settling" in frame.dataset;
		if (caught) {
			settleStop.current?.();
			delete frame.dataset.settling;
			frame.style.transform = "";
			const laid = frame.getBoundingClientRect();
			off = { x: start.left - laid.left, y: start.top - laid.top };
			frame.style.transform = `translate(${off.x}px, ${off.y}px)`;
			start = laid;
		}
		const box = layer.getBoundingClientRect();
		const room = { width: box.width, height: box.height };
		const preview = previewRef.current;
		let moved = false;
		let landing: FloatCorner | null = null;
		// The outline at `to`: the frame's size, a margin off that corner.
		const aim = (to: FloatCorner) => {
			if (!preview || to === landing) return;
			const x = cornerRight(to) ? box.width - FLOAT_MARGIN - start.width : FLOAT_MARGIN;
			const y = cornerBottom(to) ? box.height - FLOAT_MARGIN - start.height : FLOAT_MARGIN;
			const first = landing === null;
			landing = to;
			preview.dataset.corner = to;
			preview.style.transform = `translate(${x}px, ${y}px)`;
			if (!first) return;
			// It shows where it first lands, then glides from there.
			preview.style.width = `${start.width}px`;
			preview.style.height = `${start.height}px`;
			preview.style.transition = "none";
			preview.getBoundingClientRect();
			preview.style.transition = "";
			preview.dataset.on = "";
		};
		gesture.current = trackPointer(
			e,
			(rawX, rawY) => {
				if (!moved && Math.hypot(rawX, rawY) < CLICK_SLOP) return;
				if (!moved) {
					moved = true;
					frame.dataset.dragging = "";
					layer.dataset.dragging = "";
					delete frame.dataset.settling;
					holdBody(body, "grabbing");
				}
				// Held inside the container, all of the frame.
				const dx = Math.min(Math.max(rawX + off.x, box.left - start.left), box.right - start.right);
				const dy = Math.min(Math.max(rawY + off.y, box.top - start.top), box.bottom - start.bottom);
				frame.style.transform = `translate(${dx}px, ${dy}px)`;
				aim(
					snapFloatCorner(
						{
							x: start.left + dx + start.width / 2 - box.left,
							y: start.top + dy + start.height / 2 - box.top,
						},
						room,
					),
				);
			},
			(cancelled) => {
				gesture.current = null;
				if (!moved) {
					// A press that caught a settle and never travelled lets it go on.
					if (caught) {
						settleFrom.current = { left: start.left + off.x, top: start.top + off.y };
						live.current.settle();
					}
					if (!cancelled) onClick?.();
					return;
				}
				freeBody(body);
				delete layer.dataset.dragging;
				if (preview) delete preview.dataset.on;
				const at = frame.getBoundingClientRect();
				settleFrom.current = { left: at.left, top: at.top };
				const { change: send, settle: home } = live.current;
				if (cancelled) {
					home();
					return;
				}
				const next = snapFloatCorner(
					{
						x: at.left + at.width / 2 - box.left,
						y: at.top + at.height / 2 - box.top,
					},
					room,
				);
				const now = latest.current.state;
				if (next === now.corner) home();
				else send(moveFloats(now, next), { kind: "move", corner: next });
				requestAnimationFrame(home);
			},
		);
	}, []);
	const header = useMemo<HeaderHandlers>(
		() =>
			touch
				? {}
				: {
						onPointerDown: (e) => {
							if ((e.target as Element).closest(NO_DRAG)) return;
							drag(e);
						},
						onDoubleClick: (e) => {
							if ((e.target as Element).closest(NO_DRAG)) return;
							live.current.toggle();
						},
					},
		[touch, drag],
	);
	// The grip's own menu: the corner picker, from a click or the keyboard.
	const [picker, setPicker] = useState(false);

	// The resize handles: the inner corner, the inner vertical edge (x) and
	// the inner horizontal one (y). Live while one moves, a frame at a time,
	// stored on release; focused, the arrows along its axis step it.
	const room = bounds ?? { width: Number.POSITIVE_INFINITY, height: Number.POSITIVE_INFINITY };
	const commitSize = (next: FloatSize | null) =>
		change(resizeFloats(latest.current.state, next), { kind: "resize", size: next });
	const draftRef = useRef<FloatSize | null>(null);
	const resizeTo = (
		start: FloatSize,
		at: FloatCorner,
		axis: ResizeAxis,
		dx: number,
		dy: number,
		within: FloatSize,
	) =>
		axis === "xy"
			? resizeFloatFrom(start, at, dx, dy, within)
			: resizeFloatAxis(start, at, axis, axis === "x" ? dx : dy, within);
	const cornerCursor = right === bottom ? "nwse-resize" : "nesw-resize";
	const resizer = (axis: ResizeAxis): React.HTMLAttributes<HTMLDivElement> => ({
		onPointerDown: (e) => {
			if (e.button !== 0 || gesture.current) return;
			e.preventDefault();
			const start = size;
			const at = corner;
			const within = room;
			const cursor = axis === "x" ? "ew-resize" : axis === "y" ? "ns-resize" : cornerCursor;
			gesture.current = trackPointer(
				e,
				(dx, dy) => {
					if (!draftRef.current && Math.hypot(dx, dy) < CLICK_SLOP) return;
					holdBody(body, cursor);
					draftRef.current = resizeTo(start, at, axis, dx, dy, within);
					setDraft({ size: draftRef.current, axis });
				},
				(cancelled) => {
					gesture.current = null;
					freeBody(body);
					const last = draftRef.current;
					draftRef.current = null;
					setDraft(null);
					if (last && !cancelled) commitSize(last);
				},
			);
		},
		onDoubleClick: () => commitSize(null),
		onKeyDown: (e) => {
			if (e.altKey || e.ctrlKey || e.metaKey) return;
			const step = floatKeyDelta(e.key);
			if (!step || (axis === "x" && !step.x) || (axis === "y" && !step.y)) return;
			e.preventDefault();
			commitSize(resizeTo(size, corner, axis, step.x, step.y, room));
		},
	});

	const stack = useMemo<StackContextValue>(
		() => ({
			touch,
			visible,
			open,
			minimized: shaded,
			corner,
			actions,
			close,
			toggle,
			move,
			register,
			unregister,
		}),
		[touch, visible, open, shaded, corner, actions, close, toggle, move, register, unregister],
	);

	// On touch the handle is a swipe and a tap only, so the header always
	// holds a minimize: the front float's own, or the stack's when it has none.
	const [ownMinimize, setOwnMinimize] = useState(true);
	// biome-ignore lint/correctness/useExhaustiveDependencies: `visible` swaps the actions shown there
	useLayoutEffect(() => {
		if (!touch || !actions) return;
		const check = () =>
			setOwnMinimize(
				actions.querySelector(
					'[data-slot="float-header-part"][data-state="front"] [data-slot="float-minimize"]',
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

	const head = (
		<div
			data-slot="float-header"
			className={cn(
				"flex shrink-0 items-center border-b",
				// Touch: the thumb's size, 44 tabs and buttons in a 52 row.
				touch ? "h-13 gap-1 px-1" : "h-10 gap-2 px-1.5",
				"transition-colors duration-(--duration-fast) ease-out",
				shaded ? "border-transparent" : "border-border-subtle",
				!touch && "cursor-grab select-none touch-none",
			)}
			{...header}
		>
			{!touch && <FloatGrip open={picker} onOpenChange={setPicker} drag={drag} />}
			<FloatTabs
				ids={tabs}
				entries={tabEntries}
				selected={visible}
				up={up}
				touch={touch}
				label={label}
				onPick={pickTab}
				onClose={closeTab}
			/>
			<div
				ref={setActions}
				data-slot="float-header-actions"
				className="flex shrink-0 items-center"
			/>
			{touch && !ownMinimize && visible !== null && <FloatMinimize data-default="" />}
		</div>
	);

	const most = bounds ? floatRoom(bounds) : null;
	// The floor, never above the room a tiny container has.
	const least = most
		? {
				width: Math.min(FLOAT_MIN_SIZE.width, most.width),
				height: Math.min(FLOAT_MIN_SIZE.height, most.height),
			}
		: FLOAT_MIN_SIZE;

	return (
		<StackContext.Provider value={stack}>
			<div
				ref={layerRef}
				data-slot="float-stack"
				data-corner={corner}
				data-minimized={state.minimized ? "" : undefined}
				className={cn("pointer-events-none absolute inset-0 z-40", className)}
				{...props}
			>
				{!touch && (
					// Where a drag would land: under the frame, only while one is live.
					<div
						ref={previewRef}
						aria-hidden="true"
						data-slot="float-snap-preview"
						className={cn(
							"pointer-events-none absolute top-0 left-0 rounded-lg border border-border-strong bg-bg-hover opacity-0",
							"[transition:transform_var(--duration-base)_var(--ease-in-out),opacity_var(--duration-fast)_var(--ease-in)]",
							"data-[on]:opacity-100 data-[on]:[transition:transform_var(--duration-base)_var(--ease-in-out),opacity_var(--duration-fast)_var(--ease-out)]",
						)}
					/>
				)}
				{touch ? (
					<FloatSheet
						sheetRef={leaveRef}
						up={up}
						open={open}
						onFold={shade}
						onUnfold={unshade}
						header={head}
					>
						{drawn}
					</FloatSheet>
				) : (
					<div
						ref={frameRef}
						data-slot="float-frame"
						className={cn(
							"group/frame absolute",
							// The shade runs the height; a live resize, and the first
							// measured size, land bare.
							draft || !sized
								? "transition-none"
								: "[transition:height_var(--duration-slow)_var(--ease-in-out)]",
							"data-[settling]:[transition:height_var(--duration-slow)_var(--ease-in-out),transform_var(--duration-base)_var(--ease-in-out)]",
							"data-[dragging]:transition-none",
						)}
						style={{
							width: size.width,
							height: shaded ? FLOAT_SHADED : size.height,
							[right ? "right" : "left"]: FLOAT_MARGIN,
							[bottom ? "bottom" : "top"]: FLOAT_MARGIN,
						}}
					>
						<div
							ref={leaveRef}
							data-slot="float-box"
							data-state={up ? "open" : "closed"}
							inert={!up}
							className={cn(
								"absolute inset-0 flex flex-col overflow-hidden rounded-lg",
								"border border-border-default bg-bg-elevated text-text-primary shadow-floating",
								// Lifted while carried.
								"group-data-[dragging]/frame:shadow-modal",
								up
									? "pointer-events-auto visible translate-y-0 opacity-100 [transition:opacity_var(--duration-base)_var(--ease-out),translate_var(--duration-base)_var(--ease-out),box-shadow_var(--duration-fast)_var(--ease-out)]"
									: cn(
											"invisible opacity-0 transition-[opacity,translate,visibility] duration-(--duration-base) ease-in",
											bottom ? "translate-y-2" : "-translate-y-2",
										),
							)}
						>
							{head}
							{/* Full height even shaded: the frame clips it, nothing inside reflows. */}
							<div
								data-slot="float-body"
								inert={!open}
								className={cn(
									"relative shrink-0 transition-opacity duration-(--duration-fast)",
									open ? "opacity-100 ease-out" : "opacity-0 ease-in",
								)}
								style={{ height: Math.max(0, size.height - FLOAT_SHADED) }}
							>
								{drawn}
							</div>
						</div>
						{open && (
							<>
								{/* The inner vertical edge: the width. */}
								{/* biome-ignore lint/a11y/useSemanticElements: a focusable resize handle, not an <hr> */}
								<div
									role="separator"
									tabIndex={0}
									aria-label="Resize width"
									aria-orientation="vertical"
									aria-valuenow={size.width}
									aria-valuemin={least.width}
									aria-valuemax={most ? most.width : undefined}
									aria-keyshortcuts="ArrowLeft ArrowRight"
									data-slot="float-resize-x"
									data-dragging={draft?.axis === "x" ? "" : undefined}
									className={cn(
										"focus-ring pointer-events-auto absolute inset-y-3 w-2 cursor-ew-resize touch-none",
										right ? "-left-1" : "-right-1",
										// The kit's resize line, just inside the frame's edge.
										resizeLine,
										"after:inset-y-0 after:w-0.5 focus-visible:after:opacity-100",
										right ? "after:left-1" : "after:right-1",
									)}
									{...resizer("x")}
								/>
								{/* The inner horizontal edge: the height. On a bottom corner it is
								    the header's top edge, and there resize wins over the drag. */}
								{/* biome-ignore lint/a11y/useSemanticElements: a focusable resize handle, not an <hr> */}
								<div
									role="separator"
									tabIndex={0}
									aria-label="Resize height"
									aria-orientation="horizontal"
									aria-valuenow={size.height}
									aria-valuemin={least.height}
									aria-valuemax={most ? most.height : undefined}
									aria-keyshortcuts="ArrowUp ArrowDown"
									data-slot="float-resize-y"
									data-dragging={draft?.axis === "y" ? "" : undefined}
									className={cn(
										"focus-ring pointer-events-auto absolute inset-x-3 h-2 cursor-ns-resize touch-none",
										bottom ? "-top-1" : "-bottom-1",
										resizeLine,
										"after:inset-x-0 after:h-0.5 focus-visible:after:opacity-100",
										bottom ? "after:top-1" : "after:bottom-1",
									)}
									{...resizer("y")}
								/>
								{/* The inner corner, both: after the edges, so it wins at their ends. */}
								{/* biome-ignore lint/a11y/useSemanticElements: a focusable two-way resize handle, not an <hr> */}
								<div
									role="separator"
									tabIndex={0}
									aria-label="Resize"
									aria-orientation="vertical"
									aria-valuenow={size.width}
									aria-valuemin={least.width}
									aria-valuemax={most ? most.width : undefined}
									aria-valuetext={`${size.width} by ${size.height}`}
									aria-keyshortcuts="ArrowLeft ArrowRight ArrowUp ArrowDown"
									data-slot="float-resize"
									data-dragging={draft?.axis === "xy" ? "" : undefined}
									className={cn(
										// 16 square, centered on the frame's corner: clear of the move grip.
										"focus-ring pointer-events-auto absolute size-4 touch-none rounded-sm",
										right === bottom ? "cursor-nwse-resize" : "cursor-nesw-resize",
										right ? "-left-2" : "-right-2",
										bottom ? "-top-2" : "-bottom-2",
										// The corner, drawn as the kit's resize line along the frame's edges.
										"after:absolute after:size-3 after:border-accent after:opacity-0",
										"after:transition-opacity after:duration-(--duration-fast)",
										right ? "after:left-2 after:border-l-2" : "after:right-2 after:border-r-2",
										bottom ? "after:top-2 after:border-t-2" : "after:bottom-2 after:border-b-2",
										right === bottom
											? bottom
												? "after:rounded-tl-lg"
												: "after:rounded-br-lg"
											: bottom
												? "after:rounded-tr-lg"
												: "after:rounded-bl-lg",
										"hover:after:opacity-60 data-[dragging]:after:opacity-100 focus-visible:after:opacity-100",
									)}
									{...resizer("xy")}
								/>
							</>
						)}
					</div>
				)}
			</div>
		</StackContext.Provider>
	);
}

/**
 * The move grip: a press is the drag, one that never travels opens the
 * corner picker. Its own part, so a live resize does not draw it again.
 */
const FloatGrip = memo(function FloatGrip({
	open,
	onOpenChange,
	drag,
}: {
	open: boolean;
	onOpenChange: (open: boolean) => void;
	drag: (e: React.PointerEvent, onClick?: () => void) => void;
}) {
	return (
		<DropdownMenu open={open} onOpenChange={onOpenChange}>
			<DropdownMenuTrigger
				asChild
				onPointerDown={(e) => {
					e.preventDefault();
					drag(e, () => onOpenChange(true));
				}}
			>
				<IconButton
					variant="ghost"
					size="sm"
					ring="inset"
					aria-label="Move"
					data-slot="float-grip"
					className="shrink-0 cursor-grab touch-none"
				>
					<GripVertical />
				</IconButton>
			</DropdownMenuTrigger>
			<DropdownMenuContent align="start">
				<FloatCornerItems />
			</DropdownMenuContent>
		</DropdownMenu>
	);
});

// -- Touch: the sheet -----------------------------------------------------------

function FloatSheet({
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
		distance: () => FLOAT_TOUCH_BAR,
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
			data-slot="float-sheet"
			data-state={open ? "open" : up ? "minimized" : "closed"}
			inert={!up}
			className={cn(
				// On the frame's bottom edge (over its BottomBar), outside a frame on
				// the safe area: what is under that edge is never the sheet's.
				"[--float-floor:var(--frame-bottom,env(safe-area-inset-bottom))]",
				"absolute inset-x-0 bottom-(--float-floor) flex h-[calc((100%-var(--float-floor))*0.9)] flex-col outline-hidden",
				"rounded-t-xl border-t border-border-default bg-bg-elevated text-text-primary",
				"transition-[translate,transform,visibility,box-shadow] duration-(--duration-slow)",
				open
					? cn(
							"pointer-events-auto visible translate-y-0 shadow-modal",
							fromMini ? "ease-in-out" : "ease-out",
						)
					: up
						? // The mini player: only the handle and the header show, on the bottom edge.
							"pointer-events-auto visible translate-y-[calc(100%-var(--float-bar))] shadow-floating ease-in-out"
						: "invisible translate-y-full shadow-modal ease-in",
			)}
			style={{
				["--float-bar" as string]: `${FLOAT_TOUCH_BAR}px`,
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
				data-slot="float-sheet-grip"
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
					data-slot="float-sheet-handle"
					className="flex h-3 shrink-0 items-center justify-center"
				>
					<div className="h-1 w-9 rounded-full bg-border-strong" />
				</div>
				{header}
			</div>
			<div
				data-slot="float-body"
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

// -- Tabs -------------------------------------------------------------------------

type TabPhase = "enter" | "leave";

type TabItem = { id: string; entry: FloatEntry; phase?: TabPhase };

type GoneTab = { id: string; entry: FloatEntry; before: string | null };

/** How long `el`'s animation runs, ms, read off its style. */
function animationMs(el: Element): number {
	const style = getComputedStyle(el);
	const n = Number.parseFloat(style.animationDuration || "0");
	if (!Number.isFinite(n)) return 0;
	return style.animationDuration.trim().endsWith("ms") ? n : n * 1000;
}

/**
 * The tabs to draw: the live ones in order, a new one growing in, a closed
 * one collapsing out where it was. Only while the frame stays up: its own
 * entrance and exit carry the first and the last tab.
 */
function useTabMotion(
	ids: readonly string[],
	entries: ReadonlyMap<string, FloatEntry>,
	up: boolean,
): { items: TabItem[]; done: (id: string, phase: TabPhase) => void } {
	const [entering, setEntering] = useState<ReadonlySet<string>>(() => new Set());
	const [gone, setGone] = useState<readonly GoneTab[]>([]);
	// Every entry seen, so a tab whose float the app let go still has a name.
	const known = useRef(new Map<string, FloatEntry>());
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
 * The stack's tab bar: a tablist, one tab per open float in tab order, the
 * front one filled by an indicator that slides. The states are the nuspace
 * sidebar's, the kit's washes: a tab rests in the secondary ink and steps up
 * to the primary under the pointer on `bg-hover`, presses to `bg-press`; the
 * front one is `bg-press` (the indicator) in the primary ink and presses to
 * `bg-press-strong`. No weight change, icons stay muted. Manual activation: the
 * arrows, Home and End move focus, Enter or Space brings that float forward,
 * Delete or Backspace closes it.
 */
const FloatTabs = memo(function FloatTabs({
	ids,
	entries,
	selected,
	up,
	touch,
	label,
	onPick,
	onClose,
}: {
	ids: readonly string[];
	entries: ReadonlyMap<string, FloatEntry>;
	selected: string | null;
	up: boolean;
	touch: boolean;
	label: string;
	onPick: (id: string, key: boolean) => void;
	onClose: (id: string, key: boolean) => void;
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
					? byData(list, '[data-slot="float-tab"]:not([data-leaving])', "data-float-tab", selected)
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
		if (id !== undefined) tabButton(listRef.current, id)?.focus();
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
				onPick(id, true);
				return;
			case "Delete":
			case "Backspace":
				e.preventDefault();
				onClose(id, true);
				return;
		}
	};

	return (
		<div
			ref={ref}
			role="tablist"
			aria-label={label}
			aria-orientation="horizontal"
			data-slot="float-tabs"
			data-overflow={over ? "" : undefined}
			className={cn(
				"group/tabs relative flex h-full min-w-0 flex-1 items-center gap-0.5 overflow-hidden",
				"data-[overflow]:overflow-x-auto data-[overflow]:overscroll-x-contain data-[overflow]:scrollbar-none",
			)}
		>
			<div
				ref={indRef}
				aria-hidden="true"
				data-slot="float-tab-indicator"
				className={cn(
					"pointer-events-none absolute top-1/2 left-0 -translate-y-1/2 rounded-md bg-bg-press opacity-0",
					// The front tab pressed: the fill steps to the strong press.
					"group-has-[[data-slot=float-tab][data-state=active]_[data-slot=float-tab-button]:active]/tabs:bg-bg-press-strong",
					touch ? "h-11" : "h-7",
					"transition-[transform,width,opacity,background-color] duration-(--duration-base) ease-in-out data-[on]:opacity-100",
				)}
			/>
			{items.map((item) => (
				<FloatTab
					key={item.id}
					item={item}
					selected={item.id === selected && item.phase !== "leave"}
					solo={solo}
					touch={touch}
					onKeyDown={onKeyDown}
					onPick={onPick}
					onClose={onClose}
					onDone={done}
				/>
			))}
		</div>
	);
});

function FloatTab({
	item,
	selected,
	solo,
	touch,
	onKeyDown,
	onPick,
	onClose,
	onDone,
}: {
	item: TabItem;
	selected: boolean;
	solo: boolean;
	touch: boolean;
	onKeyDown: (e: React.KeyboardEvent, id: string) => void;
	onPick: (id: string, key: boolean) => void;
	onClose: (id: string, key: boolean) => void;
	onDone: (id: string, phase: TabPhase) => void;
}) {
	const { id, entry, phase } = item;
	const leaving = phase === "leave";
	const iconOnly = touch && !selected && !solo;
	const ref = useRef<HTMLDivElement | null>(null);
	const labelRef = useRef<HTMLSpanElement | null>(null);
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

	const button = (
		<button
			type="button"
			role="tab"
			aria-selected={selected}
			aria-controls={entry.domId}
			tabIndex={selected ? 0 : -1}
			data-slot="float-tab-button"
			onClick={() => onPick(id, false)}
			onKeyDown={(e) => onKeyDown(e, id)}
			className={cn(
				control.base,
				"flex w-full min-w-0 items-center rounded-md",
				touch ? "h-11 gap-2 px-3 text-lg" : "h-7 gap-1.5 px-2 text-base",
				// Touch: a tab behind is its icon alone, its name kept for the reader.
				iconOnly && "justify-center px-0",
				"outline-hidden focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-inset",
				// The sidebar's ink: a row steps from secondary to primary, a rail
				// icon (a tab behind on touch) from muted to primary.
				selected
					? "text-text-primary"
					: iconOnly
						? "text-text-muted group-hover/tab:text-text-primary"
						: "text-text-secondary group-hover/tab:text-text-primary",
				// Room for the close, shown on the front tab and on hover.
				!solo && !touch && "pr-6.5",
			)}
		>
			{entry.icon ? (
				<span
					aria-hidden="true"
					className={cn(
						"flex shrink-0",
						touch ? "[&_svg]:size-5" : "[&_svg]:size-3.5",
						// A row's icon stays muted; a rail icon is the button's ink.
						!iconOnly && "text-text-muted",
					)}
				>
					{entry.icon}
				</span>
			) : iconOnly ? (
				// No icon to stand for it: its first letter does.
				<span aria-hidden="true" className="w-5 text-center font-medium">
					{entry.title.trim().charAt(0).toUpperCase()}
				</span>
			) : null}
			<span ref={labelRef} className={iconOnly ? "sr-only" : "truncate"}>
				{entry.title}
			</span>
		</button>
	);

	return (
		<div
			ref={ref}
			role="presentation"
			data-slot="float-tab"
			data-float-tab={id}
			data-state={selected ? "active" : "inactive"}
			data-leaving={leaving ? "" : undefined}
			inert={leaving}
			className={cn(
				"group/tab relative flex min-w-0 items-center rounded-md",
				"transition-colors duration-(--duration-fast) ease-out",
				// Alone it reads as a title, as wide as its text: the rest of the
				// header stays empty space to drag by.
				touch
					? // Touch: a tab behind is a 44 square; the front one, or one alone,
						// takes the rest of the row, never so little its name is lost.
						iconOnly
						? "max-w-11 flex-[0_0_2.75rem]"
						: cn("max-w-full flex-[1_1_auto]", !solo && "min-w-28")
					: solo
						? "shrink"
						: // At the floor a tab still holds its icon and its close side by side.
							"max-w-45 min-w-12.5 flex-[1_1_0]",
				// A tab behind: hover, then press (the button's, not its close's).
				// The front one's fill and press are the indicator's.
				!selected &&
					!leaving &&
					"hover:bg-bg-hover has-[[data-slot=float-tab-button]:active]:bg-bg-press",
				phase === "enter" && "animate-[nu-float-tab-in_var(--duration-base)_var(--ease-out)]",
				leaving &&
					"pointer-events-none animate-[nu-float-tab-out_var(--duration-base)_var(--ease-in)_forwards]",
			)}
		>
			{leaving || touch ? (
				button
			) : (
				<Tooltip
					canOpen={() => {
						const l = labelRef.current;
						return !!l && l.scrollWidth > l.clientWidth;
					}}
				>
					<TooltipTrigger asChild>{button}</TooltipTrigger>
					<TooltipContent side="bottom">{entry.title}</TooltipContent>
				</Tooltip>
			)}
			{solo || touch ? null : (
				<IconButton
					variant="ghost"
					size="xs"
					ring="inset"
					aria-label={`Close ${entry.title}`}
					// Out of the tablist's tree: a pointer's close; Delete on the tab is the keyboard's.
					aria-hidden="true"
					tabIndex={-1}
					data-slot="float-tab-close"
					// A pointer close leaves focus where it was.
					onMouseDown={(e) => e.preventDefault()}
					onClick={() => onClose(id, false)}
					// The kit's ghost washes, as the sidebar's row actions.
					className={cn(
						"absolute top-1/2 right-1 size-4.5 -translate-y-1/2",
						"transition-[opacity,background-color,color] duration-(--duration-fast) ease-out",
						selected
							? "opacity-100"
							: "opacity-0 group-hover/tab:opacity-100 focus-visible:opacity-100",
					)}
				>
					<X />
				</IconButton>
			)}
		</div>
	);
}

// -- Float and its parts ----------------------------------------------------------

export interface FloatProps
	extends Omit<
		React.HTMLAttributes<HTMLDivElement>,
		"title" | "id" | "role" | "tabIndex" | "inert" | "aria-modal" | "aria-label" | "aria-labelledby"
	> {
	/** The float's id in the stack's state. */
	id: string;
	/** Its name: its tab, its accessible name. */
	title: string;
	/** A glyph for its tab. */
	icon?: ReactNode;
}

function Float({ id, title, icon, className, children, ...props }: FloatProps) {
	const stack = useStack("Float");
	const { register, unregister } = stack;
	// The element's own id, for its tab's `aria-controls`; not the state id.
	const domId = useId();
	useLayoutEffect(() => register(id, { title, icon, domId }), [register, id, title, icon, domId]);
	useLayoutEffect(() => () => unregister(id), [unregister, id]);
	const shown = stack.visible === id;
	const live = shown && stack.open;
	const ctx = useMemo(() => ({ id, title, icon }), [id, title, icon]);
	return (
		<FloatContext.Provider value={ctx}>
			<div
				{...props}
				id={domId}
				role="dialog"
				aria-modal="false"
				aria-label={title}
				data-slot="float"
				data-float-id={id}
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
		</FloatContext.Provider>
	);
}

export interface FloatHeaderProps {
	/** What the float puts in the stack's header while it is in front: `FloatActions`. */
	children?: ReactNode;
}

/**
 * The float's part of the stack's header. The header itself (tabs, drag,
 * double click to shade) is the stack's; this hands it the children, at its
 * end, and draws nothing in place. Every float's part stays mounted there,
 * shown while its float is in front and hidden and inert behind, as the
 * bodies are, so an action's own state survives a switch.
 */
function FloatHeader({ children }: FloatHeaderProps) {
	const stack = useStack("FloatHeader");
	const { id } = useFloat("FloatHeader");
	if (!stack.actions) return null;
	const shown = stack.visible === id;
	return createPortal(
		<div
			data-slot="float-header-part"
			data-float-id={id}
			data-state={shown ? "front" : "back"}
			inert={!shown}
			className={shown ? "contents" : "hidden"}
		>
			{children}
		</div>,
		stack.actions,
	);
}

let warnedTitle = false;

/**
 * @deprecated The tab is the title now: this draws nothing. Goes in the
 * next release; drop it from the header.
 */
function FloatTitle(_props: React.HTMLAttributes<HTMLHeadingElement>) {
	useEffect(() => {
		if (warnedTitle) return;
		warnedTitle = true;
		console.warn("FloatTitle draws nothing now (the tab is the title); remove it.");
	}, []);
	return null;
}

/**
 * The header's buttons, at its end: the app's own, the more menu, the
 * minimize and the close, in that order. With no `FloatMenu` among its
 * children it draws one (the corners alone) before the first of the
 * minimize and the close, or last when it has neither.
 */
function FloatActions({ className, children, ...props }: React.HTMLAttributes<HTMLDivElement>) {
	const items = Children.toArray(children);
	if (!items.some((c) => isValidElement(c) && c.type === FloatMenu)) {
		const at = items.findIndex(
			(c) => isValidElement(c) && (c.type === FloatMinimize || c.type === FloatClose),
		);
		items.splice(at < 0 ? items.length : at, 0, <FloatMenu key="float-menu" data-default="" />);
	}
	return (
		<div
			data-slot="float-actions"
			className={cn("flex shrink-0 items-center gap-0.5", className)}
			{...props}
		>
			{items}
		</div>
	);
}

type FloatButtonProps = Omit<React.ComponentProps<typeof IconButton>, "aria-label"> & {
	"aria-label"?: string;
};

/**
 * The corner picker as menu content: a label and four corners laid out like
 * the corners they name, the current one checked. The grip's menu and the
 * more menu's last section. Nothing on touch, where there are no corners.
 */
function FloatCornerItems({ label = "Move to" }: { label?: ReactNode }) {
	const stack = useStack("FloatCornerItems");
	if (stack.touch) return null;
	return (
		<>
			<DropdownMenuLabel>{label}</DropdownMenuLabel>
			<DropdownMenuRadioGroup
				value={stack.corner}
				onValueChange={(value) => stack.move(value as FloatCorner)}
				data-slot="float-corners"
				className="grid grid-cols-2 gap-1 px-1 pt-0.5 pb-1"
			>
				{FLOAT_CORNERS.map((c) => (
					<DropdownMenuRadioItem
						key={c.corner}
						value={c.corner}
						data-corner={c.corner}
						className={cn(
							"group/corner h-10 rounded-sm border border-border-default bg-bg-sunken p-0",
							"data-[highlighted]:border-border-strong data-[highlighted]:bg-bg-sunken",
							"data-[state=checked]:border-accent-line",
							// The menu's own check dot: the block in the corner says it here.
							"[&>span:first-child]:hidden",
						)}
					>
						<span
							aria-hidden="true"
							className={cn(
								"absolute h-2.5 w-3.5 rounded-sm bg-border-strong",
								"group-data-[state=checked]/corner:bg-accent",
								c.corner.startsWith("top") ? "top-1" : "bottom-1",
								c.corner.endsWith("left") ? "left-1" : "right-1",
							)}
						/>
						<span className="sr-only">{c.label}</span>
					</DropdownMenuRadioItem>
				))}
			</DropdownMenuRadioGroup>
		</>
	);
}

export type FloatMenuProps = Omit<FloatButtonProps, "children"> & {
	/** The app's menu items (kit `DropdownMenuItem`s and the like), first. */
	children?: ReactNode;
	/** The trigger's glyph. An ellipsis by default. */
	icon?: ReactNode;
	/** The menu's alignment to the trigger. "end" by default. */
	align?: React.ComponentProps<typeof DropdownMenuContent>["align"];
};

/**
 * The header's more menu: the app's items, then a separator and the corner
 * picker. Goes in `FloatActions` after the app's own buttons; left out, the
 * actions draw one with the corners alone. On touch there are no corners,
 * so it shows only when the app gives it items.
 */
function FloatMenu({
	children,
	icon,
	align = "end",
	"aria-label": label = "More",
	...props
}: FloatMenuProps) {
	const stack = useStack("FloatMenu");
	const own = Children.toArray(children).length > 0;
	if (stack.touch && !own) return null;
	return (
		<DropdownMenu>
			<DropdownMenuTrigger asChild>
				<IconButton
					data-slot="float-menu"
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
				className={own ? "w-52" : undefined}
				data-slot="float-menu-content"
			>
				{children}
				{own && !stack.touch && <DropdownMenuSeparator />}
				<FloatCornerItems />
			</DropdownMenuContent>
		</DropdownMenu>
	);
}

/**
 * Shades the window to its tab bar, or opens it again: "Restore" then, its
 * arrow pointing where the window will grow.
 */
function FloatMinimize({ onClick, children, ...props }: FloatButtonProps) {
	const stack = useStack("FloatMinimize");
	const label = stack.minimized ? "Restore" : "Minimize";
	const icon = stack.minimized ? (
		stack.touch || cornerBottom(stack.corner) ? (
			<ChevronUp />
		) : (
			<ChevronDown />
		)
	) : stack.touch ? (
		<ChevronDown />
	) : (
		<Minus />
	);
	return (
		<IconButton
			data-slot="float-minimize"
			variant="ghost"
			size={stack.touch ? "lg" : "sm"}
			ring="inset"
			aria-label={label}
			tip={label}
			onClick={(e) => {
				onClick?.(e);
				if (!e.defaultPrevented) stack.toggle();
			}}
			{...props}
		>
			{children ?? icon}
		</IconButton>
	);
}

/** Closes this float. */
function FloatClose({ onClick, children, ...props }: FloatButtonProps) {
	const stack = useStack("FloatClose");
	const { id } = useFloat("FloatClose");
	return (
		<IconButton
			data-slot="float-close"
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

/** The float's body: takes the rest of the frame and scrolls. */
function FloatContent({ className, ...props }: React.HTMLAttributes<HTMLDivElement>) {
	return (
		<div
			data-slot="float-content"
			className={cn("min-h-0 flex-1 overflow-auto overscroll-contain", className)}
			{...props}
		/>
	);
}

export {
	Float,
	FloatActions,
	FloatClose,
	FloatContent,
	FloatHeader,
	FloatMenu,
	FloatMinimize,
	FloatStack,
	FloatTitle,
};
