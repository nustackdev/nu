// Anchor tip: one small floating tip, fixed above an element, for the data
// views that keep one shared tip instead of a tooltip per mark (calendar
// heatmap days, timeline bars, waterfall spans). Internal to data/: not
// exported, and not an overlay.
//
// Design refs:
//   space-radius.md  §Density Tooltip (pad 4x8, radius `sm`, text-xs)
//   palette.md       backgrounds (bg-bg-elevated), the tooltip's own look
//
// It is the kit tooltip's look without Radix: no trigger, no hover state, so
// it also shows in touch mode, where a tooltip never opens. That is its use
// there: a tap on a mark shows what the desktop hover says, in place, over
// the mark (language/mobile.md). `useTapAway` is the other half: the next
// tap outside the marks, or any scroll (the tip is fixed to where the mark
// was), hides it.
//
// The tip is placed once per anchor, centred above it, as wide as what it
// says (up to the tooltip's max), not the room left of it near an edge. Like
// every floating surface (../../lib/floating.ts) it then keeps inside the
// window, `FLOAT_EDGE` clear: shifted back from a side edge, and flipped
// under the anchor when there is no room above.

import type * as React from "react";
import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";

import { FLOAT_EDGE } from "../../lib/floating";
import { usePortalContainer } from "../../lib/portal";
import { cn } from "../../lib/utils";

export interface AnchorTipProps {
	/** The mark the tip sits over. Null hides it. */
	anchor: Element | null | undefined;
	/** The tip's data-slot, named for its view ("timeline-tip"). */
	slot: string;
	className?: string;
	children?: React.ReactNode;
}

/** Room between the tip and its anchor, in px. */
const GAP = 6;

/** The one floating tip, fixed above `anchor` (under it when there is no room above). */
export function AnchorTip({ anchor, slot, className, children }: AnchorTipProps) {
	const portal = usePortalContainer();
	const [pos, setPos] = useState<{ x: number; y: number; bottom: number } | null>(null);
	const [shift, setShift] = useState(0);
	const [below, setBelow] = useState(false);
	const tipRef = useRef<HTMLDivElement>(null);
	useLayoutEffect(() => {
		if (!anchor) {
			setPos(null);
			return;
		}
		const r = anchor.getBoundingClientRect();
		setPos({ x: r.left + r.width / 2, y: r.top, bottom: r.bottom });
		setShift(0);
		setBelow(false);
	}, [anchor]);
	// Measured once placed: how far it pokes past either side edge, and
	// whether it clears the top edge, `FLOAT_EDGE` clear.
	useLayoutEffect(() => {
		const el = tipRef.current;
		if (!el || !pos) return;
		const w = el.offsetWidth;
		const room = document.documentElement.clientWidth;
		const left = pos.x - w / 2;
		const next =
			left < FLOAT_EDGE
				? FLOAT_EDGE - left
				: left + w > room - FLOAT_EDGE
					? room - FLOAT_EDGE - (left + w)
					: 0;
		setShift((prev) => (prev === next ? prev : next));
		const flip = pos.y - GAP - el.offsetHeight < FLOAT_EDGE;
		setBelow((prev) => (prev === flip ? prev : flip));
	}, [pos]);
	if (!anchor || !pos || typeof document === "undefined") return null;
	return createPortal(
		<div
			data-slot={slot}
			data-side={below ? "bottom" : "top"}
			role="tooltip"
			className={cn(
				"pointer-events-none fixed z-50 -translate-x-1/2 w-max max-w-xs px-2 py-1 rounded-sm",
				!below && "-translate-y-full",
				"bg-bg-elevated text-text-primary border border-border-default shadow-floating",
				"text-xs leading-tight",
				className,
			)}
			ref={tipRef}
			style={{ left: pos.x + shift, top: below ? pos.bottom + GAP : pos.y - GAP }}
		>
			{children}
		</div>,
		portal ?? document.body,
	);
}

/**
 * While `on`, call `away` on a pointer down that `keep` does not claim (a
 * tap outside the marks), or on any scroll. A tap that `keep` claims is the
 * view's own: it moves the tip, or hides it, itself.
 */
export function useTapAway(on: boolean, keep: (target: Node) => boolean, away: () => void) {
	// The latest callbacks, so the listeners stay put while the view renders.
	const latest = useRef({ keep, away });
	latest.current = { keep, away };
	useEffect(() => {
		if (!on) return;
		const hide = (e: Event) => {
			if (e.type === "pointerdown" && latest.current.keep(e.target as Node)) return;
			latest.current.away();
		};
		document.addEventListener("pointerdown", hide, true);
		window.addEventListener("scroll", hide, true);
		return () => {
			document.removeEventListener("pointerdown", hide, true);
			window.removeEventListener("scroll", hide, true);
		};
	}, [on]);
}
