// BottomBar: the row of top-level places under the thumb (iOS tab bar,
// Material navigation bar). The kit owns the bar and the item; the app owns
// which places there are and which one is current.
//
//   | ☰ | ⌂ | ⌕ | ⚙ |
//
// 56px (`--bar-height` in ../../index.css, shared with AppBar) on the
// ground, a hairline on top. In AppFrame (./app-frame.tsx) it sits in the
// frame's flow under the screen and above the bottom safe area, and the
// frame's `--frame-bottom` counts it while it shows.
//
// Three to five items sharing the width equally, each a 44px target with a
// 24px glyph. Icon only by default; `showLabels` puts an 11px label under
// each icon. The label is always the item's accessible name, shown or not.
//
// The current place is drawn in primary ink at a heavier stroke, the rest in
// quiet ink at a lighter one: no background, no dot. Weight is the shape
// signal besides color that a11y asks for, and `aria-current="page"`
// carries it to a screen reader. Which item is current follows the nav item
// rule (./bottom-bar-model.ts): `active` when given, else the href against
// the page's pathname.
//
// An item is a link (`href`: a real anchor, so the app's anchor catching and
// the browser's own link handling apply) or a button (`onClick`: a toggle,
// like a sidebar's). Places only, never actions. Plain navigation: every tap
// is one move on the one history, no stacks per item.
//
// `hidden` hides the bar while a mode owns the screen (editing), without the
// app unmounting it; the frame gives the screen its room.
//
// Design refs:
//   language/mobile.md  §app chrome
//   palette.md          ground, hairline, text tiers
//   a11y.md             aria-current="page" on the current place

import type * as React from "react";
import { createContext, useContext } from "react";

import { anchorProps } from "../../lib/anchor";
import { control } from "../../lib/recipes";
import { cn } from "../../lib/utils";
import { usePathname } from "../../tree/history";
import { itemActive } from "./bottom-bar-model";

const LabelsContext = createContext(false);

export interface BottomBarProps extends React.HTMLAttributes<HTMLElement> {
	/** The bar's accessible name, eg "Places". */
	label: string;
	/** An 11px label under each icon. */
	showLabels?: boolean;
	/** Hidden while a mode owns the screen. */
	hidden?: boolean;
}

function BottomBar({
	label,
	showLabels = false,
	hidden = false,
	className,
	children,
	...props
}: BottomBarProps) {
	return (
		<nav
			data-slot="bottom-bar"
			aria-label={label}
			hidden={hidden}
			className={cn(
				"relative z-40 flex h-(--bar-height) w-full shrink-0 items-center gap-1 px-2",
				"border-t border-border-subtle bg-bg-canvas",
				hidden && "hidden",
				className,
			)}
			{...props}
		>
			<LabelsContext.Provider value={showLabels}>{children}</LabelsContext.Provider>
		</nav>
	);
}

type ItemBase = {
	/** The place's name: the label under the icon, and always the accessible name. */
	label: string;
	/** The glyph, drawn at 24. */
	icon: React.ReactNode;
	/** Whether this is the place on screen. Unset: the href against the page's pathname. */
	active?: boolean;
	/** Match the href's pathname only, not the pages under it. */
	exact?: boolean;
	className?: string;
};

type LinkItem = ItemBase &
	Omit<React.AnchorHTMLAttributes<HTMLAnchorElement>, "children" | "aria-label"> & {
		href: string;
	};

type ButtonItem = ItemBase &
	Omit<React.ButtonHTMLAttributes<HTMLButtonElement>, "children" | "aria-label"> & {
		href?: undefined;
	};

export type BottomBarItemProps = LinkItem | ButtonItem;

const itemBase = cn(
	"flex h-11 min-w-0 flex-1 flex-col items-center justify-center gap-0.5 rounded-lg",
	control.base,
	"hover:bg-bg-hover active:bg-bg-press",
	"focus-visible:outline-hidden focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-inset",
	"[&_svg]:pointer-events-none [&_svg]:size-6 [&_svg]:shrink-0",
);

function BottomBarItem(props: BottomBarItemProps) {
	const showLabels = useContext(LabelsContext);
	const pathname = usePathname();
	const { label, icon, active, exact, className, ...rest } = props;
	const on = itemActive({ active, href: props.href, exact }, pathname);
	const look = cn(
		itemBase,
		on
			? "text-text-primary [&_svg]:[stroke-width:2.25]"
			: "text-text-muted [&_svg]:[stroke-width:1.75]",
		className,
	);
	const body = (
		<>
			{icon}
			{showLabels ? (
				<span data-slot="bottom-bar-label" className="max-w-full truncate text-xs leading-none">
					{label}
				</span>
			) : null}
		</>
	);
	const common = {
		"data-slot": "bottom-bar-item",
		"data-active": on ? "true" : undefined,
		"aria-current": on ? ("page" as const) : undefined,
		"aria-label": label,
		className: look,
	};
	if (rest.href !== undefined) {
		const { href, target, ...anchor } = rest as LinkItem;
		return (
			<a {...common} {...anchorProps(href, target)} {...anchor}>
				{body}
			</a>
		);
	}
	const { href: _none, type = "button", ...button } = rest as ButtonItem;
	return (
		<button {...common} type={type} {...button}>
			{body}
		</button>
	);
}

export { BottomBar, BottomBarItem };
