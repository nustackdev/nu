// CommandPalette primitive: global cmd+k command runner.
// Design refs:
//   primitives.md    §CommandPalette (parts, motion, mod+k contract)
//   palette.md       backgrounds, bg-hover (highlight)
//   space-radius.md  input row 44, item row 32
//   motion.md        §3 CommandPalette (`duration-base` fade+scale on dialog)
//   a11y.md          §3 CommandPalette (Esc close, arrows navigate)
//
// Composition: kit Dialog wrapper + `cmdk` <Command.*> parts. Dialog handles
// focus trap + backdrop + Esc; cmdk handles filter, item roving, typeahead.
// Consumer wires the mod+k hotkey via the exported `useCommandPaletteHotkey`
// helper (a11y.md keeps global shortcuts consumer-owned).
//
// In touch mode (../../lib/touch.ts) the palette is a full screen: the
// visible height (dvh), clear of the notch and the home indicator, the list
// filling what the input leaves. With no Esc key, the input row carries a
// Cancel. The screen is a kit-owned surface, so its input and rows are sized
// for the thumb for real (44px, 16px text, which also keeps a phone from
// zooming into the field). Shortcut hints stay: showing them is the app's call.

import { Command as CommandPrimitive } from "cmdk";
import { Dialog as DialogPrimitive } from "radix-ui";
import { Search } from "lucide-react";
import * as React from "react";

import { useTouch } from "../../lib/touch";
import { controlSize, field } from "../../lib/recipes";
import { cn } from "../../lib/utils";
import { Button } from "./button";
import { Shortcut } from "./shortcut";

// The palette's recipes, exported for a list that wears them without being
// one: driven by an input it does not own (a slash menu typed into an editor
// line), so neither the dialog nor cmdk fit. Rows light on `data-selected`.

/** The panel: raised surface, border, shadow. Placement is the caller's. */
const commandSurfaceClasses =
	"bg-bg-elevated text-text-primary border border-border-default rounded-lg shadow-modal overflow-hidden";

/** A group's heading row. */
const commandHeadingClasses = "px-3 py-1 text-xs font-medium text-text-secondary";

const commandItemClasses = [
	"relative flex cursor-default select-none items-center gap-2 rounded-sm px-2 py-2",
	"text-sm text-text-primary outline-hidden",
	"data-[selected=true]:bg-bg-hover",
	"data-[disabled=true]:pointer-events-none data-[disabled=true]:opacity-50",
	"[&_svg]:pointer-events-none [&_svg]:shrink-0 [&_svg]:size-4 [&_svg]:text-text-secondary",
	"data-[selected=true]:[&_svg]:text-text-primary",
].join(" ");

// Set inside a palette, so its input knows there is a dialog to cancel.
const PaletteContext = React.createContext(false);

interface CommandPaletteProps
	extends React.ComponentProps<typeof CommandPrimitive> {
	open: boolean;
	onOpenChange: (open: boolean) => void;
	// Accessible label read by screen readers; not shown visually.
	label?: string;
	// Where focus goes on close. The dialog hands it back to whatever held it
	// before opening; preventDefault keeps it where the pick put it.
	onCloseAutoFocus?: (e: Event) => void;
}

function CommandPalette({
	open,
	onOpenChange,
	label = "Command palette",
	onCloseAutoFocus,
	className,
	children,
	...props
}: CommandPaletteProps) {
	const touch = useTouch();
	return (
		<DialogPrimitive.Root open={open} onOpenChange={onOpenChange}>
			<DialogPrimitive.Portal>
				<DialogPrimitive.Overlay
					data-slot="command-palette-overlay"
					className={cn(
						"fixed inset-0 z-50 bg-bg-overlay",
						"data-[state=open]:animate-in data-[state=closed]:animate-out",
						"data-[state=open]:fade-in-0 data-[state=closed]:fade-out-0",
						"data-[state=open]:duration-base data-[state=closed]:duration-base",
						"data-[state=open]:ease-out data-[state=closed]:ease-in",
					)}
				/>
				<DialogPrimitive.Content
					data-slot="command-palette-content"
					onCloseAutoFocus={onCloseAutoFocus}
					className={cn(
						touch
							? [
									"fixed inset-x-0 top-0 z-50 flex h-dvh flex-col",
									"bg-bg-elevated text-text-primary overflow-hidden",
									"pt-[env(safe-area-inset-top)] pb-[env(safe-area-inset-bottom)]",
								]
							: [
									"fixed left-1/2 top-[20%] z-50 w-full -translate-x-1/2",
									// Inside the window, as every floating surface
									// (../../lib/floating.ts): 8px clear of the sides and
									// the bottom, the list giving up height to the input.
									"max-w-[min(32rem,calc(100vw-1rem))] flex max-h-[calc(80dvh-0.5rem)] flex-col",
									commandSurfaceClasses,
									"data-[state=open]:zoom-in-95 data-[state=closed]:zoom-out-95",
								],
						"data-[state=open]:animate-in data-[state=closed]:animate-out",
						"data-[state=open]:fade-in-0 data-[state=closed]:fade-out-0",
						"data-[state=open]:duration-base data-[state=closed]:duration-base",
						"data-[state=open]:ease-out data-[state=closed]:ease-in",
					)}
				>
					<DialogPrimitive.Title className="sr-only">
						{label}
					</DialogPrimitive.Title>
					<DialogPrimitive.Description className="sr-only">
						Type to search commands.
					</DialogPrimitive.Description>
					<CommandPrimitive
						data-slot="command-palette"
						className={cn(
							"flex h-full min-h-0 w-full flex-col",
							"[&_[cmdk-group-heading]]:px-3 [&_[cmdk-group-heading]]:py-1 [&_[cmdk-group-heading]]:text-xs [&_[cmdk-group-heading]]:font-medium [&_[cmdk-group-heading]]:text-text-secondary",
							className,
						)}
						{...props}
					>
						<PaletteContext.Provider value={true}>{children}</PaletteContext.Provider>
					</CommandPrimitive>
				</DialogPrimitive.Content>
			</DialogPrimitive.Portal>
		</DialogPrimitive.Root>
	);
}

function CommandInput({
	className,
	...props
}: React.ComponentProps<typeof CommandPrimitive.Input>) {
	const touch = useTouch();
	const inPalette = React.useContext(PaletteContext);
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
			{touch && inPalette && (
				<DialogPrimitive.Close asChild>
					<Button variant="ghost" size="sm" className="shrink-0">
						Cancel
					</Button>
				</DialogPrimitive.Close>
			)}
		</div>
	);
}

function CommandList({
	className,
	...props
}: React.ComponentProps<typeof CommandPrimitive.List>) {
	// Full screen in touch mode: the list takes all the height below the input.
	const touch = useTouch();
	return (
		<CommandPrimitive.List
			data-slot="command-palette-list"
			className={cn(
				"overflow-y-auto overflow-x-hidden p-1",
				touch ? "min-h-0 flex-1 overscroll-contain" : "max-h-80 min-h-0 scrollbar-thin",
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
			className={cn(
				"py-6 text-center text-sm text-text-muted",
				className,
			)}
			{...props}
		/>
	);
}

function CommandGroup({
	className,
	...props
}: React.ComponentProps<typeof CommandPrimitive.Group>) {
	return (
		<CommandPrimitive.Group
			data-slot="command-palette-group"
			className={cn(
				"overflow-hidden p-1 text-text-primary",
				className,
			)}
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
			className={cn("-mx-1 my-1 h-px bg-border-default", className)}
			{...props}
		/>
	);
}

interface CommandItemProps
	extends React.ComponentProps<typeof CommandPrimitive.Item> {
	variant?: "default" | "danger";
}

function CommandItem({
	className,
	variant = "default",
	...props
}: CommandItemProps) {
	const touch = useTouch();
	return (
		<CommandPrimitive.Item
			data-slot="command-palette-item"
			data-variant={variant}
			className={cn(
				commandItemClasses,
				touch && [controlSize.minHeight.lg, field.text.lg, "[&_svg]:size-5"],
				variant === "danger" && [
					"text-status-danger",
					"data-[selected=true]:bg-status-danger-wash data-[selected=true]:text-status-danger",
					"[&_svg]:text-status-danger",
					"data-[selected=true]:[&_svg]:text-status-danger",
				].join(" "),
				className,
			)}
			{...props}
		/>
	);
}

function CommandShortcut({
	className,
	keys,
	children,
	...props
}: React.HTMLAttributes<HTMLSpanElement> & {
	/** Key names, drawn as muted text (see `Shortcut`). Text children otherwise. */
	keys?: readonly string[];
}) {
	return (
		<span data-slot="command-palette-shortcut" className={cn("ml-auto pl-4 text-xs tracking-wide text-text-muted", className)} {...props}>
			{keys ? <Shortcut keys={keys} variant="ghost" /> : children}
		</span>
	);
}

// Consumer wires mod+k -> setOpen(o => !o). Runs on window keydown, cleans up
// on unmount. Not automatic: multiple palettes / test envs shouldn't fight
// for the same combo. See a11y.md §3 (global shortcut ownership rule).
function useCommandPaletteHotkey(
	setOpen: React.Dispatch<React.SetStateAction<boolean>>,
) {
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
	CommandPalette,
	CommandInput,
	CommandList,
	CommandEmpty,
	CommandGroup,
	CommandItem,
	CommandSeparator,
	CommandShortcut,
	useCommandPaletteHotkey,
	commandSurfaceClasses,
	commandHeadingClasses,
	commandItemClasses,
};
