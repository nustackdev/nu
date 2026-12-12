// The parts DropdownMenu and ContextMenu share, built once for each.
// Internal to the kit.
//
// The two menus differ in their root, trigger and panel (a dropdown opens from
// a button and slides from it, a context menu opens at the pointer and scales
// in). Their rows are the same rows: one item recipe, one indicator lane, one
// label, separator, shortcut and details, and on touch the same rows in the
// BottomSheet (./touch-menu.tsx). Radix gives each menu its own namespace of
// identical row primitives, so `createMenuRows` takes the namespace and the
// family's slot prefix and returns the row parts. Each part asks its root
// whether it is a sheet (`useSheet`, see `createTouchMode`), so the parts
// follow the root, never the device on their own.

import { ChevronRight } from "lucide-react";
import type { DropdownMenu as DropdownMenuPrimitive } from "radix-ui";
import type * as React from "react";

import { floatPlacement } from "../../../lib/floating";
import { usePortalContainer } from "../../../lib/portal";
import { cn } from "../../../lib/utils";
import { withoutPlacement } from "./behavior";
import {
	CheckMark,
	Detail,
	type DetailProps,
	Details,
	Lane,
	menuItemVariants,
	menuLabelVariants,
	menuSeparatorVariants,
	menuSurfaceClasses,
	pressedHere,
	RadioDot,
	Shortcut,
} from "./menu";
import * as TouchMenu from "./touch-menu";

/**
 * The row primitives a Radix menu namespace has. DropdownMenu's and
 * ContextMenu's are the same components under two names (both wrap Radix's
 * Menu), so either fits.
 */
export type MenuRowPrimitives = Pick<
	typeof DropdownMenuPrimitive,
	| "Group"
	| "RadioGroup"
	| "Sub"
	| "Item"
	| "CheckboxItem"
	| "RadioItem"
	| "ItemIndicator"
	| "Label"
	| "Separator"
	| "SubTrigger"
	| "SubContent"
	| "Portal"
>;

type P = typeof DropdownMenuPrimitive;

export interface MenuItemProps extends React.ComponentProps<P["Item"]> {
	variant?: "default" | "danger";
	inset?: boolean;
}

export interface MenuLabelProps extends React.ComponentProps<P["Label"]> {
	inset?: boolean;
}

export interface MenuSubTriggerProps extends React.ComponentProps<P["SubTrigger"]> {
	inset?: boolean;
}

export type MenuSubContentProps = React.ComponentProps<P["SubContent"]> & {
	/** Portal into this element rather than the body (or a full screen surface). */
	container?: HTMLElement | null;
};

export type MenuShortcutProps = React.HTMLAttributes<HTMLSpanElement> & {
	/** Key names, drawn as muted text (see `Shortcut`). Text children otherwise. */
	keys?: readonly string[];
};

export function createMenuRows(
	Primitive: MenuRowPrimitives,
	slot: string,
	useSheet: () => boolean,
	/** The panel's motion, for the submenu's panel: slide or zoom. */
	motionClasses: string,
) {
	function Group(props: React.ComponentProps<P["Group"]>) {
		if (useSheet()) return <TouchMenu.Group {...props} />;
		return <Primitive.Group data-slot={`${slot}-group`} {...props} />;
	}

	function RadioGroup(props: React.ComponentProps<P["RadioGroup"]>) {
		if (useSheet()) return <TouchMenu.RadioGroup {...props} />;
		return <Primitive.RadioGroup data-slot={`${slot}-radio-group`} {...props} />;
	}

	function Sub(props: React.ComponentProps<P["Sub"]>) {
		if (useSheet()) return <TouchMenu.Sub {...props} />;
		return <Primitive.Sub data-slot={`${slot}-sub`} {...props} />;
	}

	function Item({ className, variant = "default", inset, ...props }: MenuItemProps) {
		if (useSheet()) {
			return (
				<TouchMenu.Item
					variant={variant}
					inset={inset}
					className={className}
					{...(props as TouchMenu.ItemProps)}
				/>
			);
		}
		return (
			<Primitive.Item
				data-slot={`${slot}-item`}
				data-variant={variant}
				className={cn(menuItemVariants({ size: "menu", variant }), inset && "pl-8", className)}
				{...props}
				onPointerUp={pressedHere(props.onPointerUp)}
			/>
		);
	}

	function CheckboxItem({
		className,
		children,
		checked,
		...props
	}: React.ComponentProps<P["CheckboxItem"]>) {
		if (useSheet()) {
			return (
				<TouchMenu.CheckItem
					checked={checked}
					className={className}
					{...(props as TouchMenu.CheckItemProps)}
				>
					{children}
				</TouchMenu.CheckItem>
			);
		}
		return (
			<Primitive.CheckboxItem
				data-slot={`${slot}-checkbox-item`}
				checked={checked}
				className={cn(menuItemVariants({ size: "menu" }), "pl-8", className)}
				{...props}
				onPointerUp={pressedHere(props.onPointerUp)}
			>
				<Lane>
					<Primitive.ItemIndicator>
						<CheckMark />
					</Primitive.ItemIndicator>
				</Lane>
				{children}
			</Primitive.CheckboxItem>
		);
	}

	function RadioItem({ className, children, ...props }: React.ComponentProps<P["RadioItem"]>) {
		if (useSheet()) {
			return (
				<TouchMenu.RadioItem className={className} {...(props as TouchMenu.RadioItemProps)}>
					{children}
				</TouchMenu.RadioItem>
			);
		}
		return (
			<Primitive.RadioItem
				data-slot={`${slot}-radio-item`}
				className={cn(menuItemVariants({ size: "menu" }), "pl-8", className)}
				{...props}
				onPointerUp={pressedHere(props.onPointerUp)}
			>
				<Lane>
					<Primitive.ItemIndicator>
						<RadioDot />
					</Primitive.ItemIndicator>
				</Lane>
				{children}
			</Primitive.RadioItem>
		);
	}

	function Label({ className, inset, ...props }: MenuLabelProps) {
		if (useSheet()) return <TouchMenu.Label inset={inset} className={className} {...props} />;
		return (
			<Primitive.Label
				data-slot={`${slot}-label`}
				className={cn(menuLabelVariants(), inset && "pl-8", className)}
				{...props}
			/>
		);
	}

	function Separator({ className, ...props }: React.ComponentProps<P["Separator"]>) {
		if (useSheet()) return <TouchMenu.Separator className={className} {...props} />;
		return (
			<Primitive.Separator
				data-slot={`${slot}-separator`}
				className={cn(menuSeparatorVariants(), className)}
				{...props}
			/>
		);
	}

	function SubTrigger({ className, inset, children, ...props }: MenuSubTriggerProps) {
		if (useSheet()) {
			return (
				<TouchMenu.SubTrigger
					inset={inset}
					className={className}
					{...(props as TouchMenu.ItemProps)}
				>
					{children}
				</TouchMenu.SubTrigger>
			);
		}
		return (
			<Primitive.SubTrigger
				data-slot={`${slot}-sub-trigger`}
				className={cn(
					menuItemVariants({ size: "menu" }),
					"data-[state=open]:bg-bg-hover",
					inset && "pl-8",
					className,
				)}
				{...props}
			>
				{children}
				<ChevronRight className="ml-auto size-4 text-text-secondary" />
			</Primitive.SubTrigger>
		);
	}

	function SubContent({ className, container, ...props }: MenuSubContentProps) {
		const sheet = useSheet();
		const portal = usePortalContainer(container);
		if (sheet) return <TouchMenu.SubContent className={className} {...withoutPlacement(props)} />;
		// Portalled like the menu, so the parent's scroller never clips it, and
		// kept inside the window the same way.
		return (
			<Primitive.Portal container={portal}>
				<Primitive.SubContent
					data-slot={`${slot}-sub-content`}
					{...floatPlacement}
					className={cn(menuSurfaceClasses, motionClasses, className)}
					{...props}
				/>
			</Primitive.Portal>
		);
	}

	function MenuShortcut(props: MenuShortcutProps) {
		return <Shortcut slot={`${slot}-shortcut`} {...props} />;
	}

	function MenuDetails(props: React.ComponentProps<"dl">) {
		return <Details slot={`${slot}-details`} sheet={useSheet()} {...props} />;
	}

	function MenuDetail(props: DetailProps) {
		return <Detail slot={`${slot}-detail`} {...props} />;
	}

	return {
		Group,
		RadioGroup,
		Sub,
		Item,
		CheckboxItem,
		RadioItem,
		Label,
		Separator,
		SubTrigger,
		SubContent,
		Shortcut: MenuShortcut,
		Details: MenuDetails,
		Detail: MenuDetail,
	};
}
