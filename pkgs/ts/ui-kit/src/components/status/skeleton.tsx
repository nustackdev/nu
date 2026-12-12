// Skeleton primitive.
//
// Static placeholder shape; the pulse is Tailwind's animate-pulse, killed
// automatically by prefers-reduced-motion via the global override in index.css.
//
// `delay` holds it back until a load has taken long enough to need it
// (../../lib/delay.ts): until then it keeps its room, unseen, so a quick load
// never flashes it. A skeleton built from many pieces gates them once with
// `useSkeletonDelay` instead of a delay on each.

import type * as React from "react";

import { SKELETON_DELAY_MS, useSkeletonDelay } from "../../lib/delay";
import { cn } from "../../lib/utils";

export interface SkeletonProps extends React.HTMLAttributes<HTMLDivElement> {
	shape?: "rect" | "text" | "circle";
	/**
	 * Show only once the load has run this long, in ms; true for the kit's
	 * SKELETON_DELAY_MS. Off by default.
	 */
	delay?: boolean | number;
}

function Skeleton({ className, shape = "rect", delay = false, ...props }: SkeletonProps) {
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
