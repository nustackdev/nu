import { Command as CommandPrimitive } from "cmdk";
import { Check, ChevronsUpDown, Search } from "lucide-react";
import { Popover as PopoverPrimitive } from "radix-ui";
import * as React from "react";

import { floatColumn, floatFit, floatList, floatPlacement } from "../../lib/floating";
import { usePortalContainer } from "../../lib/portal";
import { field } from "../../lib/recipes";
import { useTouch } from "../../lib/touch";
import { cn } from "../../lib/utils";
import { createTouchMode, touchLabel, useControllable } from "../overlays/parts/behavior";
import { menuGroupHeadingClasses, menuItemVariants } from "../overlays/parts/menu";
import { BottomSheet, BottomSheetContent, BottomSheetTrigger } from "../touch/bottom-sheet";
import { selectTriggerVariants } from "./select";

// Combobox is Popover + cmdk. No Radix primitive covers the free-text +
// filterable menu shape (design/primitives.md §Combobox). Trigger reuses
// the Select trigger's visual variants so form rows read as one family.
//
// In touch mode (../../lib/touch.ts) the list opens in a bottom sheet
// (../touch/bottom-sheet.tsx), the pattern in ../overlays/popover.tsx (the
// root decides, its parts follow): the search field pinned
// to the top of the sheet, the options under it as 44px rows. The field is
// not focused when the sheet opens, so the on-screen keyboard stays down
// until the person taps it: most picks are a scroll and a tap, not a search.

interface ComboboxContextValue {
	open: boolean;
	setOpen: (open: boolean) => void;
	value: string;
	onValueChange: (value: string) => void;
}

const Mode = createTouchMode();
const ComboboxContext = React.createContext<ComboboxContextValue | null>(null);

function useComboboxContext() {
	const ctx = React.useContext(ComboboxContext);
	if (!ctx) {
		throw new Error("Combobox parts must be used inside <Combobox>");
	}
	return ctx;
}

interface ComboboxProps {
	value?: string;
	defaultValue?: string;
	onValueChange?: (value: string) => void;
	open?: boolean;
	defaultOpen?: boolean;
	onOpenChange?: (open: boolean) => void;
	children?: React.ReactNode;
}

function Combobox({
	value: valueProp,
	defaultValue = "",
	onValueChange,
	open: openProp,
	defaultOpen = false,
	onOpenChange,
	children,
}: ComboboxProps) {
	const [open, setOpen] = useControllable(openProp, defaultOpen, onOpenChange);
	const [value, setValue] = useControllable(valueProp, defaultValue, onValueChange);

	const ctx = React.useMemo<ComboboxContextValue>(
		() => ({ open, setOpen, value, onValueChange: setValue }),
		[open, setOpen, value, setValue],
	);

	const touch = useTouch();
	return (
		<ComboboxContext.Provider value={ctx}>
			<Mode.Provider value={touch}>
				{touch ? (
					<BottomSheet open={open} onOpenChange={setOpen}>
						{children}
					</BottomSheet>
				) : (
					<PopoverPrimitive.Root open={open} onOpenChange={setOpen}>
						{children}
					</PopoverPrimitive.Root>
				)}
			</Mode.Provider>
		</ComboboxContext.Provider>
	);
}

interface ComboboxTriggerProps extends React.ComponentProps<typeof PopoverPrimitive.Trigger> {
	variant?: "default" | "ghost" | "filled";
	size?: "sm" | "md" | "lg";
	invalid?: boolean;
}

function ComboboxTrigger({
	className,
	variant,
	size,
	invalid,
	children,
	...props
}: ComboboxTriggerProps) {
	const ctx = useComboboxContext();
	const touch = Mode.useSheet();
	const Trigger = touch ? BottomSheetTrigger : PopoverPrimitive.Trigger;
	return (
		<Trigger
			data-slot="combobox-trigger"
			role="combobox"
			aria-expanded={ctx.open}
			aria-invalid={invalid || undefined}
			className={cn(selectTriggerVariants({ variant, size, invalid, className }))}
			{...props}
		>
			{children}
			<ChevronsUpDown className="opacity-60" />
		</Trigger>
	);
}

type ComboboxContentProps = React.ComponentProps<typeof PopoverPrimitive.Content> & {
	/** Portal into this element rather than the body (or a full screen surface). */
	container?: HTMLElement | null;
};

function ComboboxContent({
	className,
	children,
	align = "start",
	sideOffset = 4,
	container,
	...props
}: ComboboxContentProps) {
	const touch = Mode.useSheet();
	const portal = usePortalContainer(container);
	if (touch) {
		// Placement means nothing at the bottom of the screen. No overflow clip
		// on the list's box, so the search field can stick to the sheet's top.
		return (
			<BottomSheetContent
				container={portal}
				label={touchLabel("options", props["aria-label"])}
				bodyClassName={cn(className, "w-full max-w-none")}
				onOpenAutoFocus={(e) => {
					e.preventDefault();
					(e.currentTarget as HTMLElement | null)?.focus();
				}}
			>
				<CommandPrimitive data-slot="combobox-content" className="flex w-full flex-col">
					{children}
				</CommandPrimitive>
			</BottomSheetContent>
		);
	}
	return (
		<PopoverPrimitive.Portal container={portal}>
			<PopoverPrimitive.Content
				data-slot="combobox-content"
				{...floatPlacement}
				align={align}
				sideOffset={sideOffset}
				className={cn(
					"z-50 w-[var(--radix-popover-trigger-width)] min-w-[8rem] rounded-md",
					// Inside the window (../../lib/floating.ts): the search field
					// stays, the list gives up height and scrolls.
					floatFit,
					floatColumn,
					"bg-bg-elevated text-text-primary border border-border-default shadow-floating",
					"data-[state=open]:duration-base data-[state=open]:ease-out",
					"data-[state=closed]:duration-base data-[state=closed]:ease-in",
					"data-[state=open]:animate-in data-[state=open]:fade-in-0",
					"data-[state=closed]:animate-out data-[state=closed]:fade-out-0",
					"data-[side=bottom]:slide-in-from-top-1 data-[side=top]:slide-in-from-bottom-1",
					className,
				)}
				{...props}
			>
				<CommandPrimitive className="flex min-h-0 w-full flex-col overflow-hidden">
					{children}
				</CommandPrimitive>
			</PopoverPrimitive.Content>
		</PopoverPrimitive.Portal>
	);
}

function ComboboxInput({
	className,
	...props
}: React.ComponentProps<typeof CommandPrimitive.Input>) {
	const touch = Mode.useSheet();
	return (
		<div
			className={cn(
				"flex items-center gap-2 border-b border-border-subtle px-2.5",
				// Pinned to the sheet's top while the options scroll under it.
				touch && "sticky top-0 z-10 bg-bg-elevated",
			)}
			data-slot="combobox-input-wrap"
		>
			<Search className="size-4 shrink-0 text-text-muted" aria-hidden="true" />
			<CommandPrimitive.Input
				data-slot="combobox-input"
				className={cn(
					"flex w-full bg-transparent outline-hidden",
					// Touch: a step up, the sheet being the kit's own surface.
					touch ? [field.height.lg, field.text.lg] : [field.height.md, "text-base"],
					"text-text-primary placeholder:text-text-muted",
					"disabled:cursor-not-allowed disabled:opacity-50",
					className,
				)}
				{...props}
			/>
		</div>
	);
}

function ComboboxList({ className, ...props }: React.ComponentProps<typeof CommandPrimitive.List>) {
	const touch = Mode.useSheet();
	return (
		<CommandPrimitive.List
			data-slot="combobox-list"
			className={cn(
				"max-h-72 p-1",
				floatList,
				// The sheet's body scrolls, not the list.
				touch && "max-h-none overflow-visible p-0",
				className,
			)}
			{...props}
		/>
	);
}

function ComboboxEmpty({
	className,
	...props
}: React.ComponentProps<typeof CommandPrimitive.Empty>) {
	return (
		<CommandPrimitive.Empty
			data-slot="combobox-empty"
			className={cn("py-6 text-center text-sm text-text-muted", className)}
			{...props}
		/>
	);
}

function ComboboxGroup({
	className,
	...props
}: React.ComponentProps<typeof CommandPrimitive.Group>) {
	return (
		<CommandPrimitive.Group
			data-slot="combobox-group"
			// cmdk emits `[cmdk-group-heading]` on the group's rendered label.
			className={cn("overflow-hidden text-text-primary", menuGroupHeadingClasses, className)}
			{...props}
		/>
	);
}

interface ComboboxItemProps
	extends Omit<React.ComponentProps<typeof CommandPrimitive.Item>, "onSelect"> {
	onSelect?: (value: string) => void;
}

function ComboboxItem({ className, children, value, onSelect, ...props }: ComboboxItemProps) {
	const ctx = useComboboxContext();
	const touch = Mode.useSheet();
	const selected = value !== undefined && value === ctx.value;
	return (
		<CommandPrimitive.Item
			data-slot="combobox-item"
			data-selected={selected || undefined}
			value={value}
			onSelect={(picked) => {
				ctx.onValueChange(picked);
				ctx.setOpen(false);
				onSelect?.(picked);
			}}
			// A sheet row rests unlit (cmdk marks the first match): the pick is the check.
			className={cn(menuItemVariants({ size: touch ? "sheet" : "list" }), className)}
			{...props}
		>
			{children}
			{selected && <Check className="ml-auto size-4 text-accent-text!" />}
		</CommandPrimitive.Item>
	);
}

export {
	Combobox,
	ComboboxContent,
	ComboboxEmpty,
	ComboboxGroup,
	ComboboxInput,
	ComboboxItem,
	ComboboxList,
	ComboboxTrigger,
};
