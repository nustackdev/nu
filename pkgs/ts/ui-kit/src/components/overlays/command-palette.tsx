// CommandPalette primitive: global cmd+k command runner.
// Design refs:
//   primitives.md    §CommandPalette (parts, motion, mod+k contract)
//   palette.md       backgrounds, bg-hover (highlight)
//   space-radius.md  input row 44, item row 32
//   motion.md        §3 CommandPalette (`duration-base` fade+scale on dialog)
//   a11y.md          §3 CommandPalette (Esc close, arrows navigate)
//
// Composition: a Radix Dialog + `cmdk` <Command.*> parts. The dialog handles
// focus trap + backdrop + Esc; cmdk handles filter, item roving, typeahead.
// Consumer wires the mod+k hotkey via the exported `useCommandPaletteHotkey`
// helper (a11y.md keeps global shortcuts consumer-owned).
//
// In touch mode (../../lib/touch.ts) the palette is the bottom sheet
// (../touch/bottom-sheet.tsx) opened at its 90% max height: the search field
// on top, the list filling the rest and scrolling under it. It still floats
// over the page (the page peeks above it), drags down or taps away to close,
// never a new screen. The rows are the sheet's rows (44px, 16px text, which
// also keeps a phone from zooming into the field). Shortcut hints stay:
// showing them is the app's call. The rows, labels and separators are the
// shared menu parts (./parts/menu.tsx), the scrim the shared surface part.

import { Command as CommandPrimitive } from "cmdk";
import { Search } from "lucide-react";
import { Dialog as DialogPrimitive } from "radix-ui";
import * as React from "react";
import { usePortalContainer } from "../../lib/portal";
import { field } from "../../lib/recipes";
import { useTouch } from "../../lib/touch";
import { cn } from "../../lib/utils";
import { BottomSheet, BottomSheetContent } from "../touch/bottom-sheet";
import { createTouchMode, touchLabel } from "./parts/behavior";
import {
	menuGroupHeadingClasses,
	menuItemVariants,
	menuSeparatorVariants,
	Shortcut,
} from "./parts/menu";
import * as Surface from "./parts/surface";

/**
 * The palette's panel: raised surface, border, shadow. Placement is the
 * caller's. Exported for a list that wears the palette's look without being
 * one: driven by an input it does not own (a slash menu typed into an editor
 * line), so neither the dialog nor cmdk fit. Its rows take `menuItemVariants`
 * (size `command`, also exported from the root) and light on
 * `data-selected=true`.
 */
const commandSurfaceClasses =
	"bg-bg-elevated text-text-primary border border-border-default rounded-lg shadow-modal overflow-hidden";

const Mode = createTouchMode();

interface CommandPaletteProps extends React.ComponentProps<typeof CommandPrimitive> {
	open: boolean;
	onOpenChange: (open: boolean) => void;
	// Accessible label read by screen readers; not shown visually.
	label?: string;
	// Where focus goes on close. The dialog hands it back to whatever held it
	// before opening; preventDefault keeps it where the pick put it.
	onCloseAutoFocus?: (e: Event) => void;
	/** Portal into this element rather than the body (or a full screen surface). */
	container?: HTMLElement | null;
}

function CommandPalette({
	open,
	onOpenChange,
	label,
	onCloseAutoFocus,
	container,
	className,
	children,
	...props
}: CommandPaletteProps) {
	const touch = useTouch();
	const portal = usePortalContainer(container);
	const name = touchLabel("commands", label);
	const command = (
		<CommandPrimitive
			data-slot="command-palette"
			className={cn("flex h-full min-h-0 w-full flex-col", menuGroupHeadingClasses, className)}
			{...props}
		>
			{children}
		</CommandPrimitive>
	);
	if (touch) {
		return (
			<Mode.Provider value={true}>
				<BottomSheet open={open} onOpenChange={onOpenChange}>
					<BottomSheetContent
						container={portal}
						label={name}
						onCloseAutoFocus={onCloseAutoFocus}
						// Opened at the sheet's cap, not its content's height: the list
						// grows and shrinks as the query filters it, the sheet stays put.
						className="h-[90dvh]"
						bodyClassName="flex flex-col overflow-hidden px-0 pb-0"
					>
						{command}
					</BottomSheetContent>
				</BottomSheet>
			</Mode.Provider>
		);
	}
	return (
		<Mode.Provider value={false}>
			<DialogPrimitive.Root open={open} onOpenChange={onOpenChange}>
				<DialogPrimitive.Portal container={portal}>
					<Surface.Scrim slot="command-palette-overlay" speed="base" />
					<DialogPrimitive.Content
						data-slot="command-palette-content"
						onCloseAutoFocus={onCloseAutoFocus}
						className={cn(
							"fixed left-1/2 top-[20%] z-50 w-full -translate-x-1/2",
							// Inside the window, as every floating surface
							// (../../lib/floating.ts): 8px clear of the sides and
							// the bottom, the list giving up height to the input.
							"max-w-[min(32rem,calc(100vw-1rem))] flex max-h-[calc(80dvh-0.5rem)] flex-col",
							commandSurfaceClasses,
							"data-[state=open]:zoom-in-95 data-[state=closed]:zoom-out-95",
							"data-[state=open]:animate-in data-[state=closed]:animate-out",
							"data-[state=open]:fade-in-0 data-[state=closed]:fade-out-0",
							"data-[state=open]:duration-base data-[state=closed]:duration-base",
							"data-[state=open]:ease-out data-[state=closed]:ease-in",
						)}
					>
						<DialogPrimitive.Title className="sr-only">{name}</DialogPrimitive.Title>
						<DialogPrimitive.Description className="sr-only">
							Type to search commands.
						</DialogPrimitive.Description>
						{command}
					</DialogPrimitive.Content>
				</DialogPrimitive.Portal>
			</DialogPrimitive.Root>
		</Mode.Provider>
	);
}

function CommandInput({
	className,
	...props
}: React.ComponentProps<typeof CommandPrimitive.Input>) {
	return (
		<div
			data-slot="command-palette-input-wrapper"
			className={cn(
				"flex shrink-0 items-center gap-2 border-b border-border-subtle",
				field.height.lg,
				field.padX.lg,
			)}
		>
			<Search className="size-4 shrink-0 text-text-secondary" />
			<CommandPrimitive.Input
				data-slot="command-palette-input"
				className={cn(
					"flex w-full rounded-md bg-transparent text-text-primary outline-hidden",
					field.height.lg,
					field.text.lg,
					"placeholder:text-text-muted",
					"disabled:cursor-not-allowed disabled:opacity-50",
					className,
				)}
				{...props}
			/>
		</div>
	);
}

function CommandList({ className, ...props }: React.ComponentProps<typeof CommandPrimitive.List>) {
	// On a sheet the list takes all the height below the input.
	const sheet = Mode.useSheet();
	return (
		<CommandPrimitive.List
			data-slot="command-palette-list"
			className={cn(
				"overflow-y-auto overflow-x-hidden",
				sheet
					? "min-h-0 flex-1 overscroll-contain px-4 pb-4"
					: "max-h-80 min-h-0 p-1 scrollbar-thin",
				className,
			)}
			{...props}
		/>
	);
}

function CommandEmpty({
	className,
	...props
}: React.ComponentProps<typeof CommandPrimitive.Empty>) {
	return (
		<CommandPrimitive.Empty
			data-slot="command-palette-empty"
			className={cn("py-6 text-center text-sm text-text-muted", className)}
			{...props}
		/>
	);
}

function CommandGroup({
	className,
	...props
}: React.ComponentProps<typeof CommandPrimitive.Group>) {
	const sheet = Mode.useSheet();
	return (
		<CommandPrimitive.Group
			data-slot="command-palette-group"
			className={cn("overflow-hidden text-text-primary", !sheet && "p-1", className)}
			{...props}
		/>
	);
}

function CommandSeparator({
	className,
	...props
}: React.ComponentProps<typeof CommandPrimitive.Separator>) {
	return (
		<CommandPrimitive.Separator
			data-slot="command-palette-separator"
			className={cn(menuSeparatorVariants({ sheet: Mode.useSheet() }), className)}
			{...props}
		/>
	);
}

interface CommandItemProps extends React.ComponentProps<typeof CommandPrimitive.Item> {
	variant?: "default" | "danger";
}

function CommandItem({ className, variant = "default", ...props }: CommandItemProps) {
	const sheet = Mode.useSheet();
	return (
		<CommandPrimitive.Item
			data-slot="command-palette-item"
			data-variant={variant}
			className={cn(menuItemVariants({ size: sheet ? "sheet" : "command", variant }), className)}
			{...props}
		/>
	);
}

function CommandShortcut(
	props: React.HTMLAttributes<HTMLSpanElement> & {
		/** Key names, drawn as muted text (see `Shortcut`). Text children otherwise. */
		keys?: readonly string[];
	},
) {
	return <Shortcut slot="command-palette-shortcut" {...props} />;
}

// Consumer wires mod+k -> setOpen(o => !o). Runs on window keydown, cleans up
// on unmount. Not automatic: multiple palettes / test envs shouldn't fight
// for the same combo. See a11y.md §3 (global shortcut ownership rule).
function useCommandPaletteHotkey(setOpen: React.Dispatch<React.SetStateAction<boolean>>) {
	React.useEffect(() => {
		function handler(event: KeyboardEvent) {
			if (event.key === "k" && (event.metaKey || event.ctrlKey)) {
				event.preventDefault();
				setOpen((o) => !o);
			}
		}
		window.addEventListener("keydown", handler);
		return () => window.removeEventListener("keydown", handler);
	}, [setOpen]);
}

export {
	CommandEmpty,
	CommandGroup,
	CommandInput,
	CommandItem,
	CommandList,
	CommandPalette,
	CommandSeparator,
	CommandShortcut,
	commandSurfaceClasses,
	useCommandPaletteHotkey,
};
