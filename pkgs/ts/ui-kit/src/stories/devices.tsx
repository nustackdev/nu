// Desktop and phone side by side, for the overlay stories: the same story
// rendered twice, once in desktop mode and once in touch mode inside a phone
// sized frame. The frame is a containing block for `fixed` (the transform)
// and the portal container of what opens inside it, so a bottom sheet rises
// from the frame's bottom edge, not the page's.
//
// `devicePair` is the decorator. It steps aside (the story renders once, as
// the toolbar asks) when the Touch toolbar forces a mode, when the Frame
// toolbar asks for the narrow column, and on a touch device (the touch shots),
// so those keep showing one form.

import type { Decorator } from "@storybook/react-vite";
import * as React from "react";
import { PortalContainerContext } from "../lib/portal";
import { TouchProvider, touchDevice } from "../lib/touch";

function Pane({ label, children }: { label: string; children: React.ReactNode }) {
	return (
		<section className="flex min-w-0 flex-col gap-2">
			<div className="font-mono text-xs uppercase tracking-widest text-text-muted">{label}</div>
			{children}
		</section>
	);
}

function PhoneFrame({ children }: { children: React.ReactNode }) {
	const [frame, setFrame] = React.useState<HTMLDivElement | null>(null);
	return (
		<div
			ref={setFrame}
			data-story-phone=""
			className="relative h-[760px] w-[375px] shrink-0 overflow-hidden rounded-xl border border-border-default bg-bg-canvas [transform:translateZ(0)]"
		>
			{frame ? (
				<PortalContainerContext.Provider value={frame}>{children}</PortalContainerContext.Provider>
			) : null}
		</div>
	);
}

/** The story's desktop and phone forms side by side. */
export function DevicePair({ children }: { children: React.ReactNode }) {
	return (
		<div className="flex flex-wrap items-start gap-8 p-6">
			<Pane label="Desktop">
				<TouchProvider value={false} markDocument={false}>
					<div className="min-h-[760px] min-w-[420px] rounded-xl border border-dashed border-border-default">
						{children}
					</div>
				</TouchProvider>
			</Pane>
			<Pane label="Phone">
				<TouchProvider value={true} markDocument={false}>
					<PhoneFrame>{children}</PhoneFrame>
				</TouchProvider>
			</Pane>
		</div>
	);
}

/** Decorator: show the story's desktop and phone forms side by side. */
export const devicePair: Decorator = (Story, { globals }) => {
	const single = touchDevice || globals.frame === "narrow" || (globals.touch ?? "auto") !== "auto";
	if (single) return <Story />;
	return (
		<DevicePair>
			<Story />
		</DevicePair>
	);
};
