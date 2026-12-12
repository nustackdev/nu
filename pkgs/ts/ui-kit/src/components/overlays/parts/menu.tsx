// Menu parts: the rows inside any menu or list. Internal to the kit, apart
// from the recipes the root entry exports for a hand-built list.
// Design refs:
//   primitives.md       §DropdownMenu (item variants), §CommandPalette, §Select
//   language/mobile.md  rows at 44px on a sheet
//   space-radius.md     item row 28
//
// One recipe per piece, read by DropdownMenu, ContextMenu, CommandPalette,
// Select, Combobox, Autocomplete, MultiSelect and the pickers:
//   menuItemVariants   a row. `size` says where it sits: an anchored menu, the
//                      palette, a value list beside form fields, or a sheet
//                      (the thumb's 44px row, ruled). `variant` danger reds it
//   menuLabelVariants  a group's label
//   menuSeparatorVariants  the break between groups
//   menuShortcutClasses, Shortcut  the trailing key hint
//   Details, Detail    facts about what a menu acts on (label and value rows)
//   CheckMark, RadioDot, Lane  the check and radio indicators, in their lane
//   Row                a plain sheet row (a button), for lists that are not menus
//
// A row lights up when it is the active one, whatever drives it: Radix menus
// and Select mark it `data-highlighted`, cmdk `data-selected=true`. A disabled
// row says so in `aria-disabled` (Radix, cmdk) or `disabled` (a button); cmdk
// writes `data-disabled="false"` on enabled rows, so the data attribute is not
// a test. On a sheet no row rests lit: there is no pointer, only the press.

import { cva, type VariantProps } from "class-variance-authority";
import { Check, Circle } from "lucide-react";
import type * as React from "react";

import { floatFit, floatScrollRows } from "../../../lib/floating";
import { controlSize, field } from "../../../lib/recipes";
import { cn } from "../../../lib/utils";
import { Shortcut as ShortcutKeys } from "../../content/shortcut";

const anchoredItem = [
	"gap-2 rounded-sm px-2 transition-colors duration-fast ease-out",
	"data-[highlighted]:bg-bg-hover data-[selected=true]:bg-bg-hover",
	"[&_svg]:size-4 [&_svg]:text-text-secondary",
	"data-[highlighted]:[&_svg]:text-text-primary data-[selected=true]:[&_svg]:text-text-primary",
].join(" ");

/** A row of a menu or a list. */
export const menuItemVariants = cva(
	[
		"relative flex cursor-default select-none items-center text-text-primary outline-hidden",
		"aria-disabled:pointer-events-none aria-disabled:opacity-50",
		"disabled:pointer-events-none disabled:opacity-50",
		"[&_svg]:pointer-events-none [&_svg]:shrink-0",
	].join(" "),
	{
		variants: {
			size: {
				/** An anchored menu's row (DropdownMenu, ContextMenu). */
				menu: `${anchoredItem} py-1.5 text-sm`,
				/** A palette row, a step taller. */
				command: `${anchoredItem} py-2 text-sm`,
				/** A value list's row, in the field's text size (Select, Combobox). */
				list: `${anchoredItem} py-1.5 text-base`,
				/** A sheet's row: the lg row (44), ruled, sized for the thumb for real. */
				sheet: [
					"w-full gap-3 px-1 text-left",
					field.text.lg,
					controlSize.minHeight.lg,
					"border-b border-border-subtle last:border-b-0",
					"active:bg-bg-press focus-visible:bg-bg-hover",
					"[&_svg]:size-5 [&_svg]:text-text-muted",
				].join(" "),
			},
			variant: {
				default: "",
				danger: "text-status-danger [&_svg]:text-status-danger",
			},
			selected: {
				true: "",
				false: "",
			},
		},
		compoundVariants: [
			{
				size: ["menu", "command", "list"],
				variant: "danger",
				class: [
					"data-[highlighted]:bg-status-danger-wash data-[selected=true]:bg-status-danger-wash",
					"data-[highlighted]:text-status-danger data-[selected=true]:text-status-danger",
					"data-[highlighted]:[&_svg]:text-status-danger data-[selected=true]:[&_svg]:text-status-danger",
				].join(" "),
			},
			// The picked row of a sheet list weighs more; the check says it too.
			{ size: "sheet", selected: true, class: "font-medium" },
		],
		defaultVariants: { size: "menu", variant: "default", selected: false },
	},
);

export type MenuItemVariantProps = VariantProps<typeof menuItemVariants>;

/** A group's label. */
export const menuLabelVariants = cva("text-xs font-medium text-text-secondary", {
	variants: {
		sheet: {
			false: "px-2 py-1.5",
			true: "px-1 pt-3 pb-1",
		},
	},
	defaultVariants: { sheet: false },
});

/**
 * A cmdk group's heading (`[cmdk-group-heading]`), drawn as a menu label. cmdk
 * renders the heading itself, so the label's look goes on the group.
 */
export const menuGroupHeadingClasses = [
	"[&_[cmdk-group-heading]]:px-2 [&_[cmdk-group-heading]]:py-1.5",
	"[&_[cmdk-group-heading]]:text-xs [&_[cmdk-group-heading]]:font-medium",
	"[&_[cmdk-group-heading]]:text-text-secondary",
].join(" ");

/**
 * The break between groups. Anchored: a hairline flush to the content's edges
 * through its p-1. On a sheet rows already rule between them, so the break is
 * a stronger line laid over the last row's hairline, then air.
 */
export const menuSeparatorVariants = cva("", {
	variants: {
		sheet: {
			false: "-mx-1 my-1 h-px bg-border-default",
			true: "relative -mt-px mb-2 border-t border-border-default",
		},
	},
	defaultVariants: { sheet: false },
});

/** The trailing shortcut: muted, in the text face, a step down from the label. */
export const menuShortcutClasses = "ml-auto pl-4 text-xs tracking-wide text-text-muted";

/** An anchored menu's panel, kept inside the window (../../../lib/floating.ts). */
export const menuSurfaceClasses = [
	"z-50 min-w-[10rem] p-1",
	floatFit,
	floatScrollRows,
	"bg-bg-elevated text-text-primary border border-border-default rounded-md shadow-floating",
	"data-[state=open]:animate-in data-[state=closed]:animate-out",
	"data-[state=open]:fade-in-0 data-[state=closed]:fade-out-0",
	"data-[state=open]:duration-base data-[state=closed]:duration-base",
	"data-[state=open]:ease-out data-[state=closed]:ease-in",
].join(" ");

/** The panel eases in from its trigger's side (a dropdown). */
export const menuSlideClasses = [
	"data-[side=top]:data-[state=open]:slide-in-from-bottom-1",
	"data-[side=bottom]:data-[state=open]:slide-in-from-top-1",
	"data-[side=left]:data-[state=open]:slide-in-from-right-1",
	"data-[side=right]:data-[state=open]:slide-in-from-left-1",
].join(" ");

/** The panel scales in at the pointer (a context menu: a slide would drift off it). */
export const menuZoomClasses = "data-[state=open]:zoom-in-95 data-[state=closed]:zoom-out-95";

export function Shortcut({
	className,
	keys,
	children,
	slot,
	...props
}: React.HTMLAttributes<HTMLSpanElement> & {
	/** Key names, drawn as muted text (see `Shortcut`). Text children otherwise. */
	keys?: readonly string[];
	slot?: string;
}) {
	return (
		<span data-slot={slot} className={cn(menuShortcutClasses, className)} {...props}>
			{keys ? <ShortcutKeys keys={keys} variant="ghost" /> : children}
		</span>
	);
}

// The check and the radio dot carry `!`: the row's own `[&_svg]` size and tint
// would otherwise win, drawing the dot as a full-size disc.
export function CheckMark({ className }: { className?: string }) {
	return <Check aria-hidden="true" className={cn("size-3.5! text-accent-text!", className)} />;
}

export function RadioDot({ className }: { className?: string }) {
	return (
		<Circle
			aria-hidden="true"
			className={cn("size-2! fill-accent-text text-accent-text!", className)}
		/>
	);
}

/**
 * The indicator's lane. Anchored rows hold it at their left edge (the row is
 * inset `pl-8` for it); a sheet row draws it inline before the label. It is
 * there checked or not, so labels line up.
 */
export function Lane({ sheet, children }: { sheet?: boolean; children?: React.ReactNode }) {
	return (
		<span
			className={cn(
				"flex size-4 shrink-0 items-center justify-center",
				!sheet && "absolute left-2",
			)}
		>
			{children}
		</span>
	);
}

// Facts about what the menu acts on, read-only, between its label and its
// items: a label column and a value column. Not items, so arrows and typeahead
// pass over them; the label and value say it to a screen reader.
const detailToneClasses = {
	default: "text-text-secondary",
	warn: "text-status-warn",
	danger: "text-status-danger",
} as const;

export function Details({
	className,
	slot,
	sheet,
	...props
}: React.ComponentProps<"dl"> & { slot?: string; sheet?: boolean }) {
	return (
		<dl
			data-slot={slot}
			className={cn(
				"grid grid-cols-[auto_minmax(0,1fr)] gap-x-3 gap-y-1 py-1.5 text-xs",
				// On a sheet the rows' text starts a step further in: line up with it.
				sheet ? "px-1" : "px-2",
				className,
			)}
			{...props}
		/>
	);
}

export interface DetailProps {
	label: React.ReactNode;
	/** Its value. Truncates on one line unless `wrap`. */
	children: React.ReactNode;
	/** The value's ink: a value worth a second look reads `warn`, one gone wrong `danger`. */
	tone?: keyof typeof detailToneClasses;
	/** Long values (an error) wrap instead of truncating. */
	wrap?: boolean;
	/** The value in the code face: ids, versions, figures. */
	mono?: boolean;
	className?: string;
}

export function Detail({
	label,
	children,
	tone = "default",
	wrap,
	mono,
	className,
	slot,
}: DetailProps & { slot?: string }) {
	return (
		<>
			<dt data-slot={slot && `${slot}-label`} className="text-text-muted">
				{label}
			</dt>
			<dd
				data-slot={slot && `${slot}-value`}
				className={cn(
					detailToneClasses[tone],
					wrap ? "break-words" : "truncate",
					mono && "font-mono",
					className,
				)}
			>
				{children}
			</dd>
		</>
	);
}

export interface RowProps
	extends React.ButtonHTMLAttributes<HTMLButtonElement>,
		Pick<MenuItemVariantProps, "variant" | "selected"> {
	slot?: string;
}

/**
 * A sheet row as a plain button: an option, an action. For a list on a sheet
 * that is not a menu (a select's options, a picker's presets); a menu's rows
 * are the touch menu's (./touch-menu.tsx), built on the same recipe.
 */
export function Row({ className, variant, selected, slot, type = "button", ...props }: RowProps) {
	return (
		<button
			type={type}
			data-slot={slot}
			data-selected={selected || undefined}
			className={cn(menuItemVariants({ size: "sheet", variant, selected }), className)}
			{...props}
		/>
	);
}

/** A sheet's group break, as an element (`menuSeparatorVariants` on a sheet). */
export function TouchSeparator({
	className,
	slot,
	...props
}: React.HTMLAttributes<HTMLHRElement> & { slot?: string }) {
	return (
		<hr
			data-slot={slot}
			className={cn(menuSeparatorVariants({ sheet: true }), className)}
			{...props}
		/>
	);
}

// A row acts on a click that starts and ends on it, or on a key, and never on
// a release alone. Radix also picks the row a pointer is let go over when the
// press began elsewhere (down on the trigger, up on a row). That release is
// the gesture that opened the menu, and the row under it is whatever the menu
// put there, not a choice: a menu flipped above its trigger or shifted off the
// window's edge sits its last rows by the pointer, and one that grows as it
// fills in (facts landing as it opens) slides them under a pointer that never
// moved. A right-click's release lands the same way. So every anchored item
// takes this as its `onPointerUp`: the caller's handler, then the event
// prevented, which skips Radix's own (it checks `defaultPrevented`). A press
// on the row itself still clicks it, as the browser does.
export function pressedHere(
	own?: React.PointerEventHandler<HTMLDivElement>,
): React.PointerEventHandler<HTMLDivElement> {
	return (e) => {
		own?.(e);
		e.preventDefault();
	};
}
