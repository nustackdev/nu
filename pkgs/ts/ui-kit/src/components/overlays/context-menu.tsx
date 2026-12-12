// ContextMenu primitive: right-click/long-press menu on a region.
// Design refs:
//   primitives.md    §ContextMenu (mirrors DropdownMenu shape)
//   motion.md        §3 ContextMenu (`duration-base` fade+scale, no y-shift)
//   a11y.md          §3 ContextMenu (Menu key / Shift+F10, then DropdownMenu keys)
//
// The rows are DropdownMenu's rows (./parts/menu-family.tsx), so the two
// menus look and act alike. The panel scales in instead of sliding: its
// anchor is the cursor, a y-shift would drift away from it.
//
// In touch mode (../../lib/touch.ts) a long-press opens it, its rows in the
// bottom sheet (./parts/touch-menu.tsx, the same parts DropdownMenu uses). The
// press is the kit's `useLongPress` (../../lib/gestures.ts): half a second
// held still, a scroll cancels, the phone's own callout held back, Android's
// own long-press `contextmenu` event opens it too. On touch the root also
// takes `open` / `defaultOpen`, so a caller can open the sheet itself (a ⋯
// button on a row); Radix has no controlled open for a context menu, so on
// desktop only the pointer opens it.

import { ContextMenu as ContextMenuPrimitive, Slot as SlotPrimitive } from "radix-ui";
import type * as React from "react";

import { floatPlacement } from "../../lib/floating";
import { useLongPress } from "../../lib/gestures";
import { usePortalContainer } from "../../lib/portal";
import { useTouch } from "../../lib/touch";
import { cn } from "../../lib/utils";
import { createTouchMode, withoutPlacement } from "./parts/behavior";
import { menuSurfaceClasses, menuZoomClasses } from "./parts/menu";
import { createMenuRows, type MenuRowPrimitives } from "./parts/menu-family";
import * as TouchMenu from "./parts/touch-menu";

const SLOT = "context-menu";
const Mode = createTouchMode();
const Rows = createMenuRows(
	ContextMenuPrimitive as MenuRowPrimitives,
	SLOT,
	Mode.useSheet,
	menuZoomClasses,
);

export interface ContextMenuProps extends React.ComponentProps<typeof ContextMenuPrimitive.Root> {
	/** Touch: the sheet's open state, for a caller that opens it itself. */
	open?: boolean;
	/** Touch: open at first render. */
	defaultOpen?: boolean;
}

function ContextMenu({ open, defaultOpen, ...props }: ContextMenuProps) {
	const touch = useTouch();
	if (touch) {
		const { onOpenChange, children } = props;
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
			<ContextMenuPrimitive.Root data-slot={SLOT} {...props} />
		</Mode.Provider>
	);
}

function ContextMenuTrigger({
	...props
}: React.ComponentProps<typeof ContextMenuPrimitive.Trigger>) {
	if (Mode.useSheet()) return <LongPressTrigger {...props} />;
	return <ContextMenuPrimitive.Trigger data-slot={`${SLOT}-trigger`} {...props} />;
}

// The region in touch mode: a held finger opens the sheet (../../lib/gestures.ts).
// The caller's own pointer handlers run first; one that prevents the event
// keeps the press from starting.
function LongPressTrigger({
	asChild,
	disabled,
	style,
	onPointerDown,
	onPointerMove,
	onPointerUp,
	onPointerCancel,
	onPointerLeave,
	onClickCapture,
	onContextMenu,
	...props
}: React.ComponentProps<typeof ContextMenuPrimitive.Trigger>) {
	const { setOpen } = TouchMenu.useTouchMenu();
	const press = useLongPress(() => setOpen(true), { disabled });
	const Comp = asChild ? SlotPrimitive.Slot : "span";
	return (
		<Comp
			data-slot="context-menu-trigger"
			data-disabled={disabled || undefined}
			style={{ ...press.style, ...style }}
			onPointerDown={chain(onPointerDown, press.onPointerDown)}
			onPointerMove={chain(onPointerMove, press.onPointerMove)}
			onPointerUp={chain(onPointerUp, press.onPointerUp)}
			onPointerCancel={chain(onPointerCancel, press.onPointerCancel)}
			onPointerLeave={chain(onPointerLeave, press.onPointerLeave)}
			onClickCapture={chain(onClickCapture, press.onClickCapture)}
			onContextMenu={chain(onContextMenu, press.onContextMenu)}
			{...props}
		/>
	);
}

// The caller's handler, then the press's.
function chain<E>(
	own: ((e: E) => void) | undefined,
	press: ((e: E) => void) | undefined,
): (e: E) => void {
	return (e) => {
		own?.(e);
		press?.(e);
	};
}

export type ContextMenuContentProps = React.ComponentProps<typeof ContextMenuPrimitive.Content> & {
	/** Portal into this element rather than the body (or a full screen surface). */
	container?: HTMLElement | null;
};

function ContextMenuContent({ className, container, ...props }: ContextMenuContentProps) {
	const sheet = Mode.useSheet();
	const portal = usePortalContainer(container);
	if (sheet) {
		return (
			<TouchMenu.Content container={portal} className={className} {...withoutPlacement(props)} />
		);
	}
	return (
		<ContextMenuPrimitive.Portal container={portal}>
			<ContextMenuPrimitive.Content
				data-slot={`${SLOT}-content`}
				{...floatPlacement}
				className={cn(menuSurfaceClasses, menuZoomClasses, className)}
				{...props}
			/>
		</ContextMenuPrimitive.Portal>
	);
}

/** Opens the enclosing context menu's sheet: touch only, where a caller may open it. */
function useContextMenuOpen(): ((open: boolean) => void) | null {
	return TouchMenu.useTouchMenuMaybe()?.setOpen ?? null;
}

const ContextMenuGroup = Rows.Group;
const ContextMenuRadioGroup = Rows.RadioGroup;
const ContextMenuSub = Rows.Sub;
const ContextMenuItem = Rows.Item;
const ContextMenuCheckboxItem = Rows.CheckboxItem;
const ContextMenuRadioItem = Rows.RadioItem;
const ContextMenuLabel = Rows.Label;
const ContextMenuSeparator = Rows.Separator;
const ContextMenuSubTrigger = Rows.SubTrigger;
const ContextMenuSubContent = Rows.SubContent;
const ContextMenuShortcut = Rows.Shortcut;
const ContextMenuDetails = Rows.Details;
const ContextMenuDetail = Rows.Detail;

export {
	ContextMenu,
	ContextMenuCheckboxItem,
	ContextMenuContent,
	ContextMenuDetail,
	ContextMenuDetails,
	ContextMenuGroup,
	ContextMenuItem,
	ContextMenuLabel,
	ContextMenuRadioGroup,
	ContextMenuRadioItem,
	ContextMenuSeparator,
	ContextMenuShortcut,
	ContextMenuSub,
	ContextMenuSubContent,
	ContextMenuSubTrigger,
	ContextMenuTrigger,
	useContextMenuOpen,
};
