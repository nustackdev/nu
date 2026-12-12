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
// In touch mode (../../lib/touch.ts) the same parts render the menu's rows in
// the bottom sheet (./parts/touch-menu.tsx): rows at 44px, a submenu
// expanding in place under its row. Shortcut hints stay: showing them is the
// app's call. Placement props are dropped, the content's classes style the
// sheet body. The root decides and its parts follow it; the rows are the
// shared menu rows (./parts/menu-family.tsx). Callers change nothing.

import { DropdownMenu as DropdownMenuPrimitive } from "radix-ui";
import type * as React from "react";

import { floatPlacement } from "../../lib/floating";
import { usePortalContainer } from "../../lib/portal";
import { useTouch } from "../../lib/touch";
import { cn } from "../../lib/utils";
import { BottomSheetTrigger } from "../touch/bottom-sheet";
import { createTouchMode, withoutPlacement } from "./parts/behavior";
import { menuSlideClasses, menuSurfaceClasses } from "./parts/menu";
import { createMenuRows } from "./parts/menu-family";
import * as TouchMenu from "./parts/touch-menu";

const SLOT = "dropdown-menu";
const Mode = createTouchMode();
const Rows = createMenuRows(DropdownMenuPrimitive, SLOT, Mode.useSheet, menuSlideClasses);

type DropdownMenuProps = React.ComponentProps<typeof DropdownMenuPrimitive.Root>;

function DropdownMenu({ ...props }: DropdownMenuProps) {
	const touch = useTouch();
	if (touch) {
		const { open, defaultOpen, onOpenChange, children } = props;
		return (
			<Mode.Provider value={true}>
				<TouchMenu.Root
					slot={SLOT}
					open={open}
					defaultOpen={defaultOpen}
					onOpenChange={onOpenChange}
				>
					{children}
				</TouchMenu.Root>
			</Mode.Provider>
		);
	}
	return (
		<Mode.Provider value={false}>
			<DropdownMenuPrimitive.Root data-slot={SLOT} {...props} />
		</Mode.Provider>
	);
}

function DropdownMenuTrigger({
	...props
}: React.ComponentProps<typeof DropdownMenuPrimitive.Trigger>) {
	if (Mode.useSheet()) return <BottomSheetTrigger data-slot={`${SLOT}-trigger`} {...props} />;
	return <DropdownMenuPrimitive.Trigger data-slot={`${SLOT}-trigger`} {...props} />;
}

type DropdownMenuContentProps = React.ComponentProps<typeof DropdownMenuPrimitive.Content> & {
	/** Portal into this element rather than the body (or a full screen surface). */
	container?: HTMLElement | null;
};

function DropdownMenuContent({
	className,
	sideOffset = 4,
	container,
	...props
}: DropdownMenuContentProps) {
	const sheet = Mode.useSheet();
	const portal = usePortalContainer(container);
	if (sheet) {
		return (
			<TouchMenu.Content container={portal} className={className} {...withoutPlacement(props)} />
		);
	}
	return (
		<DropdownMenuPrimitive.Portal container={portal}>
			<DropdownMenuPrimitive.Content
				data-slot={`${SLOT}-content`}
				{...floatPlacement}
				sideOffset={sideOffset}
				className={cn(menuSurfaceClasses, menuSlideClasses, className)}
				{...props}
			/>
		</DropdownMenuPrimitive.Portal>
	);
}

const DropdownMenuGroup = Rows.Group;
const DropdownMenuRadioGroup = Rows.RadioGroup;
const DropdownMenuSub = Rows.Sub;
const DropdownMenuItem = Rows.Item;
const DropdownMenuCheckboxItem = Rows.CheckboxItem;
const DropdownMenuRadioItem = Rows.RadioItem;
const DropdownMenuLabel = Rows.Label;
const DropdownMenuSeparator = Rows.Separator;
const DropdownMenuSubTrigger = Rows.SubTrigger;
const DropdownMenuSubContent = Rows.SubContent;
const DropdownMenuShortcut = Rows.Shortcut;
const DropdownMenuDetails = Rows.Details;
const DropdownMenuDetail = Rows.Detail;

export {
	DropdownMenu,
	DropdownMenuCheckboxItem,
	DropdownMenuContent,
	type DropdownMenuContentProps,
	DropdownMenuDetail,
	DropdownMenuDetails,
	DropdownMenuGroup,
	DropdownMenuItem,
	DropdownMenuLabel,
	type DropdownMenuProps,
	DropdownMenuRadioGroup,
	DropdownMenuRadioItem,
	DropdownMenuSeparator,
	DropdownMenuShortcut,
	DropdownMenuSub,
	DropdownMenuSubContent,
	DropdownMenuSubTrigger,
	DropdownMenuTrigger,
};
