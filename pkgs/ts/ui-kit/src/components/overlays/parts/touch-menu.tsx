// Touch menu: a menu's rows inside the BottomSheet. Internal to the kit.
// Design refs:
//   language/mobile.md  overlays become bottom sheets, rows at 44px
//   primitives.md       §DropdownMenu (the parts this mirrors one to one)
//
// Not a surface of its own: DropdownMenu and ContextMenu render these parts
// in touch mode, inside the one BottomSheet (../../touch/bottom-sheet.tsx),
// so callers keep one API. A table's handle menu (../../data/table-handles.tsx)
// puts the same rows in the same sheet. The parts mirror Radix's menu
// semantics where callers rely on them: `onSelect` fires on a tap and closes
// the menu unless the handler calls `preventDefault()`, checkbox and radio
// items report through `onCheckedChange` / `onValueChange`, and a submenu
// holds its own open state.
//
// The sheet is a dialog of buttons, not a `role=menu`: there is no roving
// focus on a phone, and a checkbox or radio row says what it is with its own
// role. A submenu expands in place under its row rather than stacking a
// second sheet: one surface under the thumb, the way back is the same row.
//
// Every row carries its family's slot (`dropdown-menu-item` on a dropdown,
// `context-menu-item` on a context menu), the same on both devices.

import { ChevronRight } from "lucide-react";
import { Slot as SlotPrimitive } from "radix-ui";
import * as React from "react";

import { cn } from "../../../lib/utils";
import {
	BottomSheet,
	BottomSheetContent,
	type BottomSheetContentProps,
} from "../../touch/bottom-sheet";
import { touchLabel, useOpenState } from "./behavior";
import {
	CheckMark,
	Lane,
	menuItemVariants,
	menuLabelVariants,
	RadioDot,
	TouchSeparator,
} from "./menu";

interface MenuState {
	open: boolean;
	setOpen: (open: boolean) => void;
	/** The family's slot prefix: `dropdown-menu`, `context-menu`. */
	slot: string;
}

const MenuContext = React.createContext<MenuState | null>(null);

/** The open state of the enclosing touch menu. Throws outside one. */
export function useTouchMenu(): MenuState {
	const ctx = React.useContext(MenuContext);
	if (!ctx) throw new Error("Touch menu parts must sit inside a DropdownMenu or ContextMenu");
	return ctx;
}

/** The enclosing touch menu's state, or null outside one (a desktop menu). */
export function useTouchMenuMaybe(): MenuState | null {
	return React.useContext(MenuContext);
}

export interface RootProps {
	open?: boolean;
	defaultOpen?: boolean;
	onOpenChange?: (open: boolean) => void;
	slot: string;
	children?: React.ReactNode;
}

export function Root({ open, defaultOpen, onOpenChange, slot, children }: RootProps) {
	const [current, setOpen] = useOpenState({ open, defaultOpen, onOpenChange });
	const state = React.useMemo(() => ({ open: current, setOpen, slot }), [current, setOpen, slot]);
	return (
		<MenuContext.Provider value={state}>
			<BottomSheet open={current} onOpenChange={setOpen}>
				{children}
			</BottomSheet>
		</MenuContext.Provider>
	);
}

export type ContentProps = Omit<BottomSheetContentProps, "label" | "bodyClassName">;

// The caller's classes style the body, as on Popover: a width or a min width
// set for the anchored menu yields to the sheet's.
export function Content({ className, children, ...props }: ContentProps) {
	return (
		<BottomSheetContent
			label={touchLabel("menu", props["aria-label"])}
			bodyClassName={cn(className, "w-full min-w-0 max-w-none")}
			{...props}
		>
			{children}
		</BottomSheetContent>
	);
}

// Radix's select event: cancelable, so a handler that calls preventDefault()
// keeps the menu open (a toggle the user flips twice, a rename in place).
function runSelect(onSelect: ((event: Event) => void) | undefined, close: () => void) {
	const event = new Event("menu.itemselect", { cancelable: true });
	onSelect?.(event);
	if (!event.defaultPrevented) close();
}

export interface ItemProps extends Omit<React.HTMLAttributes<HTMLElement>, "onSelect"> {
	onSelect?: (event: Event) => void;
	disabled?: boolean;
	variant?: "default" | "danger";
	inset?: boolean;
	asChild?: boolean;
	/** Radix's typeahead text. Nothing to type ahead on a sheet. */
	textValue?: string;
	/** A leading lane, for rows that line up under checkbox and radio rows. */
	lane?: React.ReactNode;
	role?: string;
	/** The row's slot name after the family prefix. `item` unless set. */
	part?: string;
}

export function Item({
	className,
	onSelect,
	onClick,
	disabled,
	variant = "default",
	inset,
	asChild,
	textValue: _textValue,
	lane,
	part = "item",
	children,
	...props
}: ItemProps) {
	const { setOpen, slot } = useTouchMenu();
	const Comp = asChild ? SlotPrimitive.Slot : "button";
	return (
		<Comp
			type={asChild ? undefined : "button"}
			data-slot={`${slot}-${part}`}
			data-variant={variant}
			data-disabled={disabled || undefined}
			aria-disabled={asChild && disabled ? true : undefined}
			disabled={asChild ? undefined : disabled}
			className={cn(
				menuItemVariants({ size: "sheet", variant }),
				"data-[disabled]:pointer-events-none data-[disabled]:opacity-50",
				inset && "pl-8",
				className,
			)}
			onClick={(e: React.MouseEvent<HTMLElement>) => {
				onClick?.(e);
				if (e.defaultPrevented || disabled) return;
				runSelect(onSelect, () => setOpen(false));
			}}
			{...props}
		>
			{asChild ? (
				children
			) : (
				<>
					{lane}
					{children}
				</>
			)}
		</Comp>
	);
}

export interface CheckItemProps extends ItemProps {
	checked?: boolean | "indeterminate";
	onCheckedChange?: (checked: boolean) => void;
}

export function CheckItem({
	checked = false,
	onCheckedChange,
	onSelect,
	inset: _inset,
	...props
}: CheckItemProps) {
	return (
		<Item
			part="checkbox-item"
			role="checkbox"
			aria-checked={checked === "indeterminate" ? "mixed" : checked}
			data-state={
				checked === true ? "checked" : checked === "indeterminate" ? "indeterminate" : "unchecked"
			}
			lane={<Lane sheet>{checked === true && <CheckMark />}</Lane>}
			onSelect={(e) => {
				onCheckedChange?.(checked === "indeterminate" ? true : !checked);
				onSelect?.(e);
			}}
			{...props}
		/>
	);
}

interface RadioState {
	value?: string;
	onValueChange?: (value: string) => void;
}

const RadioContext = React.createContext<RadioState>({});

export interface RadioGroupProps extends React.HTMLAttributes<HTMLDivElement> {
	value?: string;
	onValueChange?: (value: string) => void;
	asChild?: boolean;
}

export function RadioGroup({ value, onValueChange, asChild: _asChild, ...props }: RadioGroupProps) {
	const { slot } = useTouchMenu();
	const state = React.useMemo(() => ({ value, onValueChange }), [value, onValueChange]);
	return (
		<RadioContext.Provider value={state}>
			<div role="radiogroup" data-slot={`${slot}-radio-group`} {...props} />
		</RadioContext.Provider>
	);
}

export interface RadioItemProps extends ItemProps {
	value: string;
}

export function RadioItem({ value, onSelect, inset: _inset, ...props }: RadioItemProps) {
	const group = React.useContext(RadioContext);
	const checked = group.value === value;
	return (
		<Item
			part="radio-item"
			role="radio"
			aria-checked={checked}
			data-state={checked ? "checked" : "unchecked"}
			lane={<Lane sheet>{checked && <RadioDot />}</Lane>}
			onSelect={(e) => {
				group.onValueChange?.(value);
				onSelect?.(e);
			}}
			{...props}
		/>
	);
}

export interface LabelProps extends React.HTMLAttributes<HTMLDivElement> {
	inset?: boolean;
	asChild?: boolean;
}

export function Label({ className, inset, asChild, ...props }: LabelProps) {
	const { slot } = useTouchMenu();
	const Comp = asChild ? SlotPrimitive.Slot : "div";
	return (
		<Comp
			data-slot={`${slot}-label`}
			className={cn(menuLabelVariants({ sheet: true }), inset && "pl-8", className)}
			{...props}
		/>
	);
}

export function Separator({
	asChild: _asChild,
	...props
}: React.HTMLAttributes<HTMLHRElement> & { asChild?: boolean }) {
	const { slot } = useTouchMenu();
	return <TouchSeparator slot={`${slot}-separator`} {...props} />;
}

export function Group({
	asChild: _asChild,
	...props
}: React.HTMLAttributes<HTMLDivElement> & { asChild?: boolean }) {
	const { slot } = useTouchMenu();
	// A fieldset would bring its own border and padding; a group role is all we need.
	// biome-ignore lint/a11y/useSemanticElements: see above.
	return <div role="group" data-slot={`${slot}-group`} {...props} />;
}

interface SubState {
	open: boolean;
	setOpen: (open: boolean) => void;
	id: string;
}

const SubContext = React.createContext<SubState | null>(null);

export function Sub({
	open,
	defaultOpen,
	onOpenChange,
	children,
}: Omit<RootProps, "slot"> & { slot?: string }) {
	const [current, setOpen] = useOpenState({ open, defaultOpen, onOpenChange });
	const id = React.useId();
	const state = React.useMemo(() => ({ open: current, setOpen, id }), [current, setOpen, id]);
	return <SubContext.Provider value={state}>{children}</SubContext.Provider>;
}

export function SubTrigger({ children, onSelect: _onSelect, ...props }: ItemProps) {
	const sub = React.useContext(SubContext);
	const open = sub?.open ?? false;
	return (
		<Item
			part="sub-trigger"
			aria-expanded={open}
			aria-controls={sub?.id}
			data-state={open ? "open" : "closed"}
			onSelect={(e) => {
				// A submenu row opens its rows, it never closes the sheet.
				e.preventDefault();
				sub?.setOpen(!open);
			}}
			{...props}
		>
			{children}
			<ChevronRight
				className={cn("ml-auto transition-transform duration-fast ease-out", open && "rotate-90")}
			/>
		</Item>
	);
}

// The submenu's rows, in place under its row and stepped in one lane. A
// submenu's dismiss handlers mean nothing inline; placement is stripped by the
// caller with `withoutPlacement`.
export function SubContent({
	className,
	onEscapeKeyDown: _onEscapeKeyDown,
	onFocusOutside: _onFocusOutside,
	onInteractOutside: _onInteractOutside,
	onPointerDownOutside: _onPointerDownOutside,
	container: _container,
	...props
}: React.HTMLAttributes<HTMLDivElement> & {
	onEscapeKeyDown?: unknown;
	onFocusOutside?: unknown;
	onInteractOutside?: unknown;
	onPointerDownOutside?: unknown;
	container?: unknown;
}) {
	const { slot } = useTouchMenu();
	const sub = React.useContext(SubContext);
	if (!sub?.open) return null;
	return (
		// biome-ignore lint/a11y/useSemanticElements: a fieldset brings its own border and padding.
		<div
			role="group"
			id={sub.id}
			data-slot={`${slot}-sub-content`}
			className={cn("border-b border-border-subtle pl-7", className, "w-full min-w-0 max-w-none")}
			{...props}
		/>
	);
}
