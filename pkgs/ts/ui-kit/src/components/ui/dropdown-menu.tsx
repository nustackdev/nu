// DropdownMenu primitive: vertical command menu anchored to a trigger.
// Design refs:
//   primitives.md    §DropdownMenu (parts, item variants, motion)
//   palette.md       backgrounds, bg-hover for hover
//   space-radius.md  item row 28
//   motion.md        §3 DropdownMenu (`duration-base` fade + y-shift)
//   a11y.md          §3 DropdownMenu (arrows, submenu, typeahead)
//
// `DropdownMenuDetails` holds facts, not actions: label and value rows a
// menu shows about what it acts on (a cell's id, version, last run).
//
// In touch mode (../../lib/touch.ts) the same parts render a bottom sheet
// (./menu-sheet.tsx): rows at 44px, a submenu expanding in place under its
// row. Shortcut hints stay: showing them is the app's call. Placement props
// are dropped, the content's classes style the sheet body. Callers change
// nothing.

import { DropdownMenu as DropdownMenuPrimitive } from "radix-ui";
import { Check, ChevronRight, Circle } from "lucide-react";
import type * as React from "react";

import { floatFit, floatPlacement, floatScrollRows } from "../../lib/floating";
import { usePortalContainer } from "../../lib/portal";
import { useTouch } from "../../lib/touch";
import { cn } from "../../lib/utils";
import { BottomSheetTrigger } from "./bottom-sheet";
import {
	MenuSheet,
	MenuSheetCheckboxItem,
	type MenuSheetCheckboxItemProps,
	MenuSheetContent,
	MenuSheetGroup,
	MenuSheetItem,
	type MenuSheetItemProps,
	MenuSheetLabel,
	MenuSheetRadioGroup,
	MenuSheetRadioItem,
	type MenuSheetRadioItemProps,
	MenuSheetSeparator,
	MenuSheetSub,
	MenuSheetSubContent,
	MenuSheetSubTrigger,
	sheetContentProps,
} from "./menu-sheet";
import { Shortcut } from "./shortcut";

// Shared recipes. ContextMenu borrows them verbatim, and a hand-built menu that
// keeps focus somewhere else (an inline slash menu over an editor) puts them on
// its own elements to match. Rows light up on `data-highlighted`, so such a
// menu sets that attribute on its active row.
const menuItemClasses = [
	"relative flex cursor-default select-none items-center gap-2 rounded-sm px-2 py-1.5",
	"text-sm text-text-primary outline-hidden",
	"transition-colors duration-fast ease-out",
	"data-[highlighted]:bg-bg-hover",
	"data-[disabled]:pointer-events-none data-[disabled]:opacity-50",
	"[&_svg]:pointer-events-none [&_svg]:shrink-0 [&_svg]:size-4 [&_svg]:text-text-secondary",
	"data-[highlighted]:[&_svg]:text-text-primary",
].join(" ");

const menuItemDangerClasses = [
	"text-status-danger",
	"data-[highlighted]:bg-status-danger-wash data-[highlighted]:text-status-danger",
	"[&_svg]:text-status-danger",
	"data-[highlighted]:[&_svg]:text-status-danger",
].join(" ");

// Divider between item groups, flush to the content's edges through its p-1.
const menuSeparatorClasses = "-mx-1 my-1 h-px bg-border-default";

// The trailing shortcut: muted, in the text face, a step down from the label.
const menuShortcutClasses = "ml-auto pl-4 text-xs tracking-wide text-text-muted";

// A row acts on a click that starts and ends on it, or on a key, and never
// on a release alone. Radix also picks the row a pointer is let go over when
// the press began elsewhere (down on the trigger, up on a row). That release
// is the gesture that opened the menu, and the row under it is whatever the
// menu put there, not a choice: a menu flipped above its trigger or shifted
// off the window's edge sits its last rows by the pointer, and one that
// grows as it fills in (facts landing as it opens) slides them under a
// pointer that never moved. A right-click's release lands the same way. So
// every item takes this as its `onPointerUp`: the caller's handler, then the
// event prevented, which skips Radix's own (it checks `defaultPrevented`).
// A press on the row itself still clicks it, as the browser does.
function pressedHere(
	own?: React.PointerEventHandler<HTMLDivElement>,
): React.PointerEventHandler<HTMLDivElement> {
	return (e) => {
		own?.(e);
		e.preventDefault();
	};
}

// Inside the window: capped to the room on its side, the rows scrolling
// past the cap (../../lib/floating.ts). A hand-built menu has no popper, so
// the cap's variable is unset there and it simply has none.
const menuContentClasses = [
	"z-50 min-w-[10rem] p-1",
	floatFit,
	floatScrollRows,
	"bg-bg-elevated text-text-primary border border-border-default rounded-md shadow-floating",
	"data-[state=open]:animate-in data-[state=closed]:animate-out",
	"data-[state=open]:fade-in-0 data-[state=closed]:fade-out-0",
	"data-[state=open]:duration-base data-[state=closed]:duration-base",
	"data-[state=open]:ease-out data-[state=closed]:ease-in",
	"data-[side=top]:data-[state=open]:slide-in-from-bottom-1",
	"data-[side=bottom]:data-[state=open]:slide-in-from-top-1",
	"data-[side=left]:data-[state=open]:slide-in-from-right-1",
	"data-[side=right]:data-[state=open]:slide-in-from-left-1",
].join(" ");

function DropdownMenu({
	...props
}: React.ComponentProps<typeof DropdownMenuPrimitive.Root>) {
	const touch = useTouch();
	if (touch) {
		const { open, defaultOpen, onOpenChange, children } = props;
		return (
			<MenuSheet open={open} defaultOpen={defaultOpen} onOpenChange={onOpenChange}>
				{children}
			</MenuSheet>
		);
	}
	return <DropdownMenuPrimitive.Root data-slot="dropdown-menu" {...props} />;
}

function DropdownMenuTrigger({
	...props
}: React.ComponentProps<typeof DropdownMenuPrimitive.Trigger>) {
	const touch = useTouch();
	if (touch) return <BottomSheetTrigger data-slot="dropdown-menu-trigger" {...props} />;
	return (
		<DropdownMenuPrimitive.Trigger
			data-slot="dropdown-menu-trigger"
			{...props}
		/>
	);
}

function DropdownMenuGroup({
	...props
}: React.ComponentProps<typeof DropdownMenuPrimitive.Group>) {
	const touch = useTouch();
	if (touch) return <MenuSheetGroup {...props} />;
	return (
		<DropdownMenuPrimitive.Group data-slot="dropdown-menu-group" {...props} />
	);
}

function DropdownMenuRadioGroup({
	...props
}: React.ComponentProps<typeof DropdownMenuPrimitive.RadioGroup>) {
	const touch = useTouch();
	if (touch) return <MenuSheetRadioGroup {...props} />;
	return (
		<DropdownMenuPrimitive.RadioGroup
			data-slot="dropdown-menu-radio-group"
			{...props}
		/>
	);
}

function DropdownMenuSub({
	...props
}: React.ComponentProps<typeof DropdownMenuPrimitive.Sub>) {
	const touch = useTouch();
	if (touch) return <MenuSheetSub {...props} />;
	return <DropdownMenuPrimitive.Sub data-slot="dropdown-menu-sub" {...props} />;
}

function DropdownMenuContent({
	className,
	sideOffset = 4,
	...props
}: React.ComponentProps<typeof DropdownMenuPrimitive.Content>) {
	const touch = useTouch();
	const portal = usePortalContainer();
	if (touch) {
		return <MenuSheetContent container={portal} className={className} {...sheetContentProps(props)} />;
	}
	return (
		<DropdownMenuPrimitive.Portal container={portal}>
			<DropdownMenuPrimitive.Content
				data-slot="dropdown-menu-content"
				{...floatPlacement}
				sideOffset={sideOffset}
				className={cn(menuContentClasses, className)}
				{...props}
			/>
		</DropdownMenuPrimitive.Portal>
	);
}

interface DropdownMenuItemProps
	extends React.ComponentProps<typeof DropdownMenuPrimitive.Item> {
	variant?: "default" | "danger";
	inset?: boolean;
}

function DropdownMenuItem({
	className,
	variant = "default",
	inset,
	...props
}: DropdownMenuItemProps) {
	const touch = useTouch();
	if (touch) {
		return (
			<MenuSheetItem
				variant={variant}
				inset={inset}
				className={className}
				{...(props as MenuSheetItemProps)}
			/>
		);
	}
	return (
		<DropdownMenuPrimitive.Item
			data-slot="dropdown-menu-item"
			data-variant={variant}
			className={cn(
				menuItemClasses,
				variant === "danger" && menuItemDangerClasses,
				inset && "pl-8",
				className,
			)}
			{...props}
			onPointerUp={pressedHere(props.onPointerUp)}
		/>
	);
}

// The check and the radio dot carry `!`: the item's own `[&_svg]` size and
// tint would otherwise win, drawing the dot as a full-size disc.
function DropdownMenuCheckboxItem({
	className,
	children,
	checked,
	...props
}: React.ComponentProps<typeof DropdownMenuPrimitive.CheckboxItem>) {
	const touch = useTouch();
	if (touch) {
		return (
			<MenuSheetCheckboxItem
				checked={checked}
				className={className}
				{...(props as MenuSheetCheckboxItemProps)}
			>
				{children}
			</MenuSheetCheckboxItem>
		);
	}
	return (
		<DropdownMenuPrimitive.CheckboxItem
			data-slot="dropdown-menu-checkbox-item"
			checked={checked}
			className={cn(menuItemClasses, "pl-8", className)}
			{...props}
			onPointerUp={pressedHere(props.onPointerUp)}
		>
			<span className="absolute left-2 flex size-4 items-center justify-center">
				<DropdownMenuPrimitive.ItemIndicator>
					<Check className="size-3.5! text-accent-text!" />
				</DropdownMenuPrimitive.ItemIndicator>
			</span>
			{children}
		</DropdownMenuPrimitive.CheckboxItem>
	);
}

function DropdownMenuRadioItem({
	className,
	children,
	...props
}: React.ComponentProps<typeof DropdownMenuPrimitive.RadioItem>) {
	const touch = useTouch();
	if (touch) {
		return (
			<MenuSheetRadioItem className={className} {...(props as MenuSheetRadioItemProps)}>
				{children}
			</MenuSheetRadioItem>
		);
	}
	return (
		<DropdownMenuPrimitive.RadioItem
			data-slot="dropdown-menu-radio-item"
			className={cn(menuItemClasses, "pl-8", className)}
			{...props}
			onPointerUp={pressedHere(props.onPointerUp)}
		>
			<span className="absolute left-2 flex size-4 items-center justify-center">
				<DropdownMenuPrimitive.ItemIndicator>
					<Circle className="size-2! fill-accent-text text-accent-text!" />
				</DropdownMenuPrimitive.ItemIndicator>
			</span>
			{children}
		</DropdownMenuPrimitive.RadioItem>
	);
}

interface DropdownMenuLabelProps
	extends React.ComponentProps<typeof DropdownMenuPrimitive.Label> {
	inset?: boolean;
}

function DropdownMenuLabel({
	className,
	inset,
	...props
}: DropdownMenuLabelProps) {
	const touch = useTouch();
	if (touch) return <MenuSheetLabel inset={inset} className={className} {...props} />;
	return (
		<DropdownMenuPrimitive.Label
			data-slot="dropdown-menu-label"
			className={cn(
				"px-2 py-1.5 text-xs font-medium text-text-secondary",
				inset && "pl-8",
				className,
			)}
			{...props}
		/>
	);
}

// Facts about what the menu acts on, read-only, between its label and its
// items: a label column and a value column. Not items, so arrows and
// typeahead pass over them; the label and value say it to a screen reader.
const menuDetailsClasses =
	"grid grid-cols-[auto_minmax(0,1fr)] gap-x-3 gap-y-1 px-2 py-1.5 text-xs";

const menuDetailToneClasses = {
	default: "text-text-secondary",
	warn: "text-status-warn",
	danger: "text-status-danger",
} as const;

function DropdownMenuDetails({ className, ...props }: React.ComponentProps<"dl">) {
	const touch = useTouch();
	return (
		<dl
			data-slot="dropdown-menu-details"
			// On a sheet the rows' text starts a step further in: line up with it.
			className={cn(menuDetailsClasses, touch && "px-1", className)}
			{...props}
		/>
	);
}

interface DropdownMenuDetailProps {
	label: React.ReactNode;
	/** Its value. Truncates on one line unless `wrap`. */
	children: React.ReactNode;
	/** The value's ink: a value worth a second look reads `warn`, one gone wrong `danger`. */
	tone?: keyof typeof menuDetailToneClasses;
	/** Long values (an error) wrap instead of truncating. */
	wrap?: boolean;
	/** The value in the code face: ids, versions, figures. */
	mono?: boolean;
	className?: string;
}

function DropdownMenuDetail({
	label,
	children,
	tone = "default",
	wrap,
	mono,
	className,
}: DropdownMenuDetailProps) {
	return (
		<>
			<dt data-slot="dropdown-menu-detail-label" className="text-text-muted">
				{label}
			</dt>
			<dd
				data-slot="dropdown-menu-detail-value"
				className={cn(
					menuDetailToneClasses[tone],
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

function DropdownMenuSeparator({
	className,
	...props
}: React.ComponentProps<typeof DropdownMenuPrimitive.Separator>) {
	const touch = useTouch();
	if (touch) return <MenuSheetSeparator className={className} {...props} />;
	return (
		<DropdownMenuPrimitive.Separator
			data-slot="dropdown-menu-separator"
			className={cn(menuSeparatorClasses, className)}
			{...props}
		/>
	);
}

interface DropdownMenuSubTriggerProps
	extends React.ComponentProps<typeof DropdownMenuPrimitive.SubTrigger> {
	inset?: boolean;
}

function DropdownMenuSubTrigger({
	className,
	inset,
	children,
	...props
}: DropdownMenuSubTriggerProps) {
	const touch = useTouch();
	if (touch) {
		return (
			<MenuSheetSubTrigger inset={inset} className={className} {...(props as MenuSheetItemProps)}>
				{children}
			</MenuSheetSubTrigger>
		);
	}
	return (
		<DropdownMenuPrimitive.SubTrigger
			data-slot="dropdown-menu-sub-trigger"
			className={cn(
				menuItemClasses,
				"data-[state=open]:bg-bg-hover",
				inset && "pl-8",
				className,
			)}
			{...props}
		>
			{children}
			<ChevronRight className="ml-auto size-4 text-text-secondary" />
		</DropdownMenuPrimitive.SubTrigger>
	);
}

function DropdownMenuSubContent({
	className,
	...props
}: React.ComponentProps<typeof DropdownMenuPrimitive.SubContent>) {
	const touch = useTouch();
	const portal = usePortalContainer();
	if (touch) return <MenuSheetSubContent className={className} {...sheetContentProps(props)} />;
	// Portalled like the menu, so the parent's scroller never clips it, and
	// kept inside the window the same way.
	return (
		<DropdownMenuPrimitive.Portal container={portal}>
			<DropdownMenuPrimitive.SubContent
				data-slot="dropdown-menu-sub-content"
				{...floatPlacement}
				className={cn(menuContentClasses, className)}
				{...props}
			/>
		</DropdownMenuPrimitive.Portal>
	);
}

function DropdownMenuShortcut({
	className,
	keys,
	children,
	...props
}: React.HTMLAttributes<HTMLSpanElement> & {
	/** Key names, drawn as muted text (see `Shortcut`). Text children otherwise. */
	keys?: readonly string[];
}) {
	return (
		<span data-slot="dropdown-menu-shortcut" className={cn(menuShortcutClasses, className)} {...props}>
			{keys ? <Shortcut keys={keys} variant="ghost" /> : children}
		</span>
	);
}

export {
	DropdownMenu,
	DropdownMenuTrigger,
	DropdownMenuContent,
	DropdownMenuItem,
	DropdownMenuCheckboxItem,
	DropdownMenuRadioGroup,
	DropdownMenuRadioItem,
	DropdownMenuLabel,
	DropdownMenuDetails,
	DropdownMenuDetail,
	DropdownMenuSeparator,
	DropdownMenuGroup,
	DropdownMenuSub,
	DropdownMenuSubTrigger,
	DropdownMenuSubContent,
	DropdownMenuShortcut,
	menuItemClasses,
	menuItemDangerClasses,
	menuContentClasses,
	menuDetailsClasses,
	menuSeparatorClasses,
	menuShortcutClasses,
	pressedHere,
};
