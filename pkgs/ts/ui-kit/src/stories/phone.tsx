// A phone-sized frame for the app chrome stories: 375 wide, a phone's height,
// on a desktop page. It is a containing block for `fixed` (the transform), so
// a screen sheet or a toast inside stays inside it, the way it would on a
// phone. On a phone-sized viewport (the touch shots) it is the whole screen.
//
// `Deeper` pushes an entry of this page, so the History back trail has
// somewhere to go back to and AppBarBack shows.

import type * as React from "react";
import { cn } from "../lib/utils";
import { History } from "../tree/history";

export function Phone({ children, className }: { children: React.ReactNode; className?: string }) {
	return (
		<div
			data-story-phone=""
			className={cn(
				"relative mx-auto my-6 h-[760px] w-[375px] overflow-hidden rounded-xl border border-border-default",
				"[transform:translateZ(0)]",
				"max-sm:my-0 max-sm:h-dvh max-sm:w-full max-sm:rounded-none max-sm:border-0",
				className,
			)}
		>
			{children}
		</div>
	);
}

/** Push this page again with `step` in the hash: one more entry on the back trail. */
export function pushStep(step: string): void {
	const { pathname, search } = window.location;
	History.push(`${pathname}${search}#${step}`);
}
