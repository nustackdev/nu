// Skeleton primitive.
//
// Static placeholder shape; the pulse is Tailwind's animate-pulse, killed
// automatically by prefers-reduced-motion via the global override in index.css.
//
// It holds back until a load has taken long enough to need it, the kit's
// SKELETON_DELAY_MS by default (../../lib/delay.ts): until then it keeps its
// room, unseen, so a quick load never flashes it, and it shows at once when
// it takes over from another skeleton. A wait already gated by
// `useSkeletonDelay` turns it off (`delay={false}`) so it does not wait twice.

import type * as React from "react";

import { SKELETON_DELAY_MS, useSkeletonDelay } from "../../lib/delay";
import { cn } from "../../lib/utils";

export interface SkeletonProps extends React.HTMLAttributes<HTMLDivElement> {
	shape?: "rect" | "text" | "circle";
	/**
	 * Show only once the load has run this long, in ms; true (the default)
	 * for the kit's SKELETON_DELAY_MS, false to show at once.
	 */
	delay?: boolean | number;
}

function Skeleton({ className, shape = "rect", delay = true, ...props }: SkeletonProps) {
	const shown = useSkeletonDelay(delay === true ? SKELETON_DELAY_MS : delay || 0);
	const shapeClasses =
		shape === "circle"
			? "rounded-full aspect-square"
			: shape === "text"
				? "rounded-sm h-4"
				: "rounded-md";
	return (
		<div
			data-slot="skeleton"
			aria-hidden="true"
			data-waiting={shown ? undefined : ""}
			className={cn("animate-pulse bg-bg-press", shapeClasses, !shown && "invisible", className)}
			{...props}
		/>
	);
}

export { Skeleton };
