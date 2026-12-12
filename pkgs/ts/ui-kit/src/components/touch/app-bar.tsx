// AppBar: the bar on top of a screen. Where you are, how you leave, what you
// can do here. The top row only: the places under the thumb are BottomBar
// (./bottom-bar.tsx), a separate component, and AppFrame (./app-frame.tsx)
// stacks the two.
//
//   | start | ........ title ........ | end |
//             ....... subtitle ......
//
//   start     navigation only: AppBarBack, or nothing
//   title     xl, 16 / 600, one line, truncating. Centred on the bar while
//             it fits between the side lanes; a long one takes the room the
//             lanes leave before it is cut
//   subtitle  optional, sm 12 in secondary ink, one line, truncating
//   end       what you can do here: two AppBarActions at most
//
// 56px tall (`--bar-height` in ../../index.css, shared with BottomBar). It
// belongs outside the screen's scroller, a sibling above it, so what scrolls
// goes under its edge and the bar never moves between screens: see AppFrame.
//
// The lanes are a grid: the side columns are at least what they hold and
// otherwise share what the title leaves equally, so a short title sits at
// the bar's centre and a long one pushes off centre rather than truncating
// early. The bar pads to the keyline (`--frame-gutter`) less the 12px a
// 44px button keeps around its 20px glyph, so the outer glyphs, and a text
// action's text, land on the keyline, in line with the screen's content.
//
// Actions are kit buttons, nothing drawn by hand: with an icon an IconButton
// lg ghost (44 in the 56 bar, glyph 20, the label as its accessible name),
// without one a text action (Done, Save), a ghost Button lg at weight 600 in
// primary ink, the iOS pattern, no pill.
//
// AppBarBack is a part, not a prop: it reads the History back trail
// (`useCanGoBack`) and draws nothing when a back would leave the app (a fresh
// load, a deep link). It goes `History.back()`, the same move the system
// back, Android's back and the iOS edge swipe make.
//
// Not touch only: it is a layout, so a narrow desktop pane can wear it too.
//
// Design refs:
//   language/mobile.md  §app chrome
//   typography.md       xl 16 / 600 title, sm 12 subtitle
//   palette.md          text tiers

import { ChevronLeft } from "lucide-react";
import type * as React from "react";

import { cn } from "../../lib/utils";
import { History, useCanGoBack } from "../../tree/history";
import { Button } from "../actions/button";
import { IconButton } from "../actions/icon-button";

export interface AppBarProps extends Omit<React.HTMLAttributes<HTMLElement>, "title"> {
	/** The navigation lane: AppBarBack, or nothing. */
	start?: React.ReactNode;
	/** Where you are. One line, truncating. */
	title: React.ReactNode;
	/** A small line under the title. */
	subtitle?: React.ReactNode;
	/** What you can do here: AppBarActions, two at most, left to right. */
	actions?: React.ReactNode;
}

function AppBar({ start, title, subtitle, actions, className, ...props }: AppBarProps) {
	return (
		<header
			data-slot="app-bar"
			className={cn(
				"grid h-(--bar-height) w-full min-w-0 shrink-0 items-center select-none",
				"px-[calc(var(--frame-gutter)-0.75rem)]",
				"grid-cols-[minmax(max-content,1fr)_minmax(0,auto)_minmax(max-content,1fr)]",
				className,
			)}
			{...props}
		>
			<div data-slot="app-bar-start" className="flex items-center justify-start">
				{start}
			</div>
			<div data-slot="app-bar-center" className="flex min-w-0 flex-col items-stretch text-center">
				<h1
					data-slot="app-bar-title"
					className="min-w-0 truncate text-xl leading-tight font-semibold text-text-primary"
				>
					{title}
				</h1>
				{subtitle !== undefined && subtitle !== null && subtitle !== "" ? (
					<p
						data-slot="app-bar-subtitle"
						className="min-w-0 truncate text-sm leading-tight text-text-secondary tabular-nums"
					>
						{subtitle}
					</p>
				) : null}
			</div>
			<div data-slot="app-bar-end" className="flex items-center justify-end">
				{actions}
			</div>
		</header>
	);
}

export interface AppBarActionProps
	extends Omit<React.ComponentProps<"button">, "children" | "aria-label"> {
	/** What it does: the text of a text action, the accessible name of an icon one. */
	label: string;
	/** A glyph: an icon action. Without one it is a text action. */
	icon?: React.ReactNode;
}

function AppBarAction({ label, icon, className, ...props }: AppBarActionProps) {
	if (icon !== undefined && icon !== null) {
		return (
			<IconButton
				data-slot="app-bar-action"
				variant="ghost"
				size="lg"
				ring="inset"
				aria-label={label}
				className={className}
				{...props}
			>
				{icon}
			</IconButton>
		);
	}
	return (
		<Button
			data-slot="app-bar-action"
			variant="ghost"
			size="lg"
			ring="inset"
			className={cn("px-3 font-semibold text-text-primary", className)}
			{...props}
		>
			{label}
		</Button>
	);
}

export interface AppBarBackProps
	extends Omit<React.ComponentProps<"button">, "children" | "aria-label"> {
	/** Its accessible name. */
	label?: string;
}

/** Back one entry in the app's own history; nothing when a back would leave the app. */
function AppBarBack({ label = "Back", onClick, ...props }: AppBarBackProps) {
	const canBack = useCanGoBack();
	if (!canBack) return null;
	return (
		<IconButton
			data-slot="app-bar-back"
			variant="ghost"
			size="lg"
			ring="inset"
			aria-label={label}
			onClick={(e) => {
				onClick?.(e);
				if (!e.defaultPrevented) History.back();
			}}
			{...props}
		>
			<ChevronLeft />
		</IconButton>
	);
}

export { AppBar, AppBarAction, AppBarBack };
