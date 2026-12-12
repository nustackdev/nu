// The kit's two touch gestures: long-press (the touch right-click) and swipe
// to dismiss (drag a surface toward its edge to close it).
//
// Both on pointer events, so a mouse in devtools behaves like a finger. The
// decisions are pure (`pressMoved`, `dragAxis`, `swipeOffset`,
// `swipeDismisses`) and tested; the hooks only feed them.
//
// Long-press holds LONG_PRESS_MS with the finger within LONG_PRESS_SLOP of
// where it landed (./touch.ts); drifting further is a scroll and cancels. The
// click the lifting finger fires after a long-press is swallowed, so a link
// or button under it does not also go. The phone's own callout and text
// selection are held back on the element, since a long-press there means
// this. Android's own long-press `contextmenu` event fires it too, once.
//
// Swipe to dismiss locks its axis once the drag passes the slop: a drag that
// starts along the other axis belongs to the scroller and is never this
// one's. Along its axis the element follows the finger toward its edge (never
// away from it), and on release either dismisses, past SWIPE_SHARE of its
// size (or a distance of the caller's, for a surface that only slides part
// way) or on a flick faster than SWIPE_FLICK, or springs back. Bottom sheets
// keep vaul's own drag; this is for surfaces vaul does not draw.

import type * as React from "react";
import { type RefObject, useEffect, useRef } from "react";
import { LONG_PRESS_MS, LONG_PRESS_SLOP } from "./touch";

type Point = { x: number; y: number };

// -- Decisions ----------------------------------------------------------------

/** Whether a press that landed at `from` and is now at `to` has moved off. */
export function pressMoved(from: Point, to: Point, slop = LONG_PRESS_SLOP): boolean {
	return Math.hypot(to.x - from.x, to.y - from.y) > slop;
}

/** Which axis a drag of `dx`, `dy` so far runs along, null until it passes the slop. */
export function dragAxis(dx: number, dy: number, slop = LONG_PRESS_SLOP): "x" | "y" | null {
	if (Math.abs(dx) < slop && Math.abs(dy) < slop) return null;
	return Math.abs(dx) > Math.abs(dy) ? "x" : "y";
}

/** The edge a surface is swiped toward to dismiss it. */
export type SwipeEdge = "left" | "right" | "top" | "bottom";

/** How far toward its edge (a share of its size) a released drag must have gone. */
export const SWIPE_SHARE = 0.3;

/** How fast toward its edge, in px per ms, a flick dismisses whatever the distance. */
export const SWIPE_FLICK = 0.5;

function axisOf(edge: SwipeEdge): "x" | "y" {
	return edge === "left" || edge === "right" ? "x" : "y";
}

function towardEdge(edge: SwipeEdge, value: number): number {
	return edge === "left" || edge === "top" ? -value : value;
}

/** How far the surface follows a drag of `dx`, `dy`: along its axis, toward `edge` only. */
export function swipeOffset(edge: SwipeEdge, dx: number, dy: number): number {
	const along = axisOf(edge) === "x" ? dx : dy;
	return towardEdge(edge, along) > 0 ? along : 0;
}

/**
 * Whether a drag released at `dx`, `dy`, moving at `velocity` px per ms along
 * the edge's axis, dismisses a surface `size` px long on that axis: toward
 * the edge, and far enough (past `distance`, SWIPE_SHARE of the size unless
 * given) or fast enough.
 */
export function swipeDismisses(
	edge: SwipeEdge,
	dx: number,
	dy: number,
	velocity: number,
	size: number,
	distance = size * SWIPE_SHARE,
): boolean {
	const along = towardEdge(edge, axisOf(edge) === "x" ? dx : dy);
	if (along <= 0) return false;
	return along > distance || towardEdge(edge, velocity) > SWIPE_FLICK;
}

// -- Long-press ---------------------------------------------------------------

/** What `useLongPress` puts on the element: its pointer handlers and the no-callout style. */
export type LongPressProps = Pick<
	React.HTMLAttributes<HTMLElement>,
	| "onPointerDown"
	| "onPointerMove"
	| "onPointerUp"
	| "onPointerCancel"
	| "onPointerLeave"
	| "onContextMenu"
	| "onClickCapture"
	| "style"
>;

export type LongPressOptions = {
	/** Nothing fires, and the phone's callout comes back. */
	disabled?: boolean;
};

const NO_CALLOUT: React.CSSProperties = {
	WebkitTouchCallout: "none",
	WebkitUserSelect: "none",
	userSelect: "none",
};

/**
 * Long-press on an element: `onLongPress` once the press has held still for
 * LONG_PRESS_MS. Spread the result on the element; a `style` of your own goes
 * after it, merged with `press.style`. A pointer event the caller already
 * prevented starts nothing.
 */
export function useLongPress(
	onLongPress: () => void,
	{ disabled = false }: LongPressOptions = {},
): LongPressProps {
	const timer = useRef<ReturnType<typeof setTimeout> | undefined>(undefined);
	const start = useRef<Point | null>(null);
	const fired = useRef(false);
	const latest = useRef(onLongPress);
	latest.current = onLongPress;

	const stop = () => {
		clearTimeout(timer.current);
		timer.current = undefined;
		start.current = null;
	};
	const fire = () => {
		stop();
		if (fired.current) return;
		fired.current = true;
		navigator.vibrate?.(8);
		latest.current();
	};

	useEffect(() => () => clearTimeout(timer.current), []);
	useEffect(() => {
		if (!disabled) return;
		clearTimeout(timer.current);
		start.current = null;
	}, [disabled]);

	if (disabled) return {};
	return {
		style: NO_CALLOUT,
		onPointerDown: (e) => {
			fired.current = false;
			if (e.defaultPrevented || e.button !== 0) return;
			stop();
			start.current = { x: e.clientX, y: e.clientY };
			timer.current = setTimeout(fire, LONG_PRESS_MS);
		},
		onPointerMove: (e) => {
			if (start.current && pressMoved(start.current, { x: e.clientX, y: e.clientY })) stop();
		},
		onPointerUp: stop,
		onPointerCancel: stop,
		onPointerLeave: stop,
		onContextMenu: (e) => {
			if (e.defaultPrevented) return;
			e.preventDefault();
			fire();
		},
		onClickCapture: (e) => {
			if (!fired.current) return;
			fired.current = false;
			e.preventDefault();
			e.stopPropagation();
		},
	};
}

// -- Swipe to dismiss ---------------------------------------------------------

export type SwipeDismissOptions = {
	/** The edge the surface leaves by: a drag toward it dismisses. */
	edge: SwipeEdge;
	/** Listen at all. Default true. */
	enabled?: boolean;
	/**
	 * The drag was released far or fast enough. `offset` is where the surface
	 * was let go, px along the axis, so a surface can slide on from there.
	 */
	onDismiss: (offset: number) => void;
	/**
	 * What follows the finger and whose size the distance is measured on,
	 * when that is not the element listened on: a sheet swiped by its handle.
	 */
	surface?: RefObject<HTMLElement | null>;
	/**
	 * How far, px, a released drag must have gone to dismiss, read on
	 * release. Default SWIPE_SHARE of the surface's size; give it for a
	 * surface that only slides part of its size.
	 */
	distance?: () => number;
};

/**
 * Swipe `ref`'s element toward `edge` to dismiss it: it follows the finger
 * that way, and on release either calls `onDismiss` or springs back. While
 * enabled the element's `touch-action` leaves only the other axis to the
 * browser, so its scroll still works and this axis comes here. A click that
 * ends a drag along the axis is swallowed. With `surface`, the drag is heard
 * on `ref` and moves `surface`.
 */
export function useSwipeDismiss(
	ref: RefObject<HTMLElement | null>,
	{ edge, enabled = true, onDismiss, surface, distance }: SwipeDismissOptions,
): void {
	const latest = useRef(onDismiss);
	latest.current = onDismiss;
	const far = useRef(distance);
	far.current = distance;

	useEffect(() => {
		const el = ref.current;
		const moved = surface?.current ?? el;
		if (!el || !moved || !enabled) return;
		const axis = axisOf(edge);
		const touchAction = el.style.touchAction;
		el.style.touchAction = axis === "x" ? "pan-y" : "pan-x";

		let from: { x: number; y: number; id: number } | null = null;
		let locked: "x" | "y" | null = null;
		let last = { at: 0, t: 0, v: 0 };
		let swallow = false;
		let offset = 0;

		const reset = () => {
			moved.style.transform = "";
			moved.style.transition = "";
			from = null;
			locked = null;
			offset = 0;
		};
		const down = (e: PointerEvent) => {
			if (e.button !== 0 || from) return;
			swallow = false;
			from = { x: e.clientX, y: e.clientY, id: e.pointerId };
			last = { at: axis === "x" ? e.clientX : e.clientY, t: e.timeStamp, v: 0 };
			locked = null;
		};
		const move = (e: PointerEvent) => {
			if (!from || e.pointerId !== from.id) return;
			const dx = e.clientX - from.x;
			const dy = e.clientY - from.y;
			locked ??= dragAxis(dx, dy);
			if (locked !== axis) return;
			const at = axis === "x" ? e.clientX : e.clientY;
			const dt = e.timeStamp - last.t;
			if (dt > 0) last = { at, t: e.timeStamp, v: (at - last.at) / dt };
			offset = swipeOffset(edge, dx, dy);
			moved.style.transition = "none";
			moved.style.transform = axis === "x" ? `translateX(${offset}px)` : `translateY(${offset}px)`;
		};
		const up = (e: PointerEvent) => {
			if (!from || e.pointerId !== from.id) return;
			const size = axis === "x" ? moved.offsetWidth : moved.offsetHeight;
			const dismiss =
				locked === axis &&
				swipeDismisses(edge, e.clientX - from.x, e.clientY - from.y, last.v, size, far.current?.());
			const at = offset;
			reset();
			if (dismiss) latest.current(at);
		};
		const cancel = (e: PointerEvent) => {
			if (from && e.pointerId === from.id) reset();
		};
		// Captured before `up` resets the lock: a drag along the axis that
		// started on a link is no tap.
		const upCapture = () => {
			swallow = locked === axis;
		};
		const click = (e: MouseEvent) => {
			if (!swallow) return;
			swallow = false;
			e.preventDefault();
			e.stopPropagation();
		};
		el.addEventListener("pointerdown", down);
		el.addEventListener("pointermove", move);
		el.addEventListener("pointerup", upCapture, true);
		el.addEventListener("pointerup", up);
		el.addEventListener("pointercancel", cancel);
		el.addEventListener("click", click, true);
		return () => {
			reset();
			el.style.touchAction = touchAction;
			el.removeEventListener("pointerdown", down);
			el.removeEventListener("pointermove", move);
			el.removeEventListener("pointerup", upCapture, true);
			el.removeEventListener("pointerup", up);
			el.removeEventListener("pointercancel", cancel);
			el.removeEventListener("click", click, true);
		};
	}, [ref, surface, edge, enabled]);
}
