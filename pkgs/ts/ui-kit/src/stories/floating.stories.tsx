// Floating content at the window's edges (../lib/floating.ts): every
// surface here is too big for the room it opens into. Each should flip or
// shift to stay 8px inside the window, then cap its height and scroll, its
// head (a search field, the picker's tabs) staying put. Resize the window
// small to see the caps.

import type { Meta, StoryObj } from "@storybook/react-vite";
import { useState } from "react";
import { Button } from "../components/actions/button";
import {
	Combobox,
	ComboboxContent,
	ComboboxInput,
	ComboboxItem,
	ComboboxList,
	ComboboxTrigger,
} from "../components/choice/combobox";
import {
	Select,
	SelectContent,
	SelectItem,
	SelectTrigger,
	SelectValue,
} from "../components/choice/select";
import {
	ContextMenu,
	ContextMenuContent,
	ContextMenuItem,
	ContextMenuSub,
	ContextMenuSubContent,
	ContextMenuSubTrigger,
	ContextMenuTrigger,
} from "../components/overlays/context-menu";
import {
	DropdownMenu,
	DropdownMenuContent,
	DropdownMenuItem,
	DropdownMenuSub,
	DropdownMenuSubContent,
	DropdownMenuSubTrigger,
	DropdownMenuTrigger,
} from "../components/overlays/dropdown-menu";
import { Popover, PopoverContent, PopoverTrigger } from "../components/overlays/popover";
import {
	Tooltip,
	TooltipContent,
	TooltipProvider,
	TooltipTrigger,
} from "../components/overlays/tooltip";
import { IconPickerContent } from "../components/pickers/icon-picker";

const ROWS = Array.from({ length: 48 }, (_, i) => `Item ${i + 1}`);
const LONG =
	"A popover body far taller than the room it opens into. It keeps 8px clear of the window, then scrolls. ".repeat(
		24,
	);

type Spot =
	| "top-left"
	| "top"
	| "top-right"
	| "left"
	| "right"
	| "bottom-left"
	| "bottom"
	| "bottom-right";

const SPOT: Record<Spot, string> = {
	"top-left": "top-2 left-2",
	top: "top-2 left-1/2 -translate-x-1/2",
	"top-right": "top-2 right-2",
	left: "top-1/2 left-2 -translate-y-1/2",
	right: "top-1/2 right-2 -translate-y-1/2",
	"bottom-left": "bottom-2 left-2",
	bottom: "bottom-2 left-1/2 -translate-x-1/2",
	"bottom-right": "bottom-2 right-2",
};

function At({ spot, children }: { spot: Spot; children: React.ReactNode }) {
	return <div className={`absolute ${SPOT[spot]}`}>{children}</div>;
}

function LongMenu({ label }: { label: string }) {
	return (
		<DropdownMenu>
			<DropdownMenuTrigger asChild>
				<Button variant="secondary">{label}</Button>
			</DropdownMenuTrigger>
			<DropdownMenuContent className="w-56">
				<DropdownMenuSub>
					<DropdownMenuSubTrigger>Long submenu</DropdownMenuSubTrigger>
					<DropdownMenuSubContent className="w-48">
						{ROWS.map((r) => (
							<DropdownMenuItem key={r}>Sub {r}</DropdownMenuItem>
						))}
					</DropdownMenuSubContent>
				</DropdownMenuSub>
				{ROWS.map((r) => (
					<DropdownMenuItem key={r}>{r}</DropdownMenuItem>
				))}
			</DropdownMenuContent>
		</DropdownMenu>
	);
}

function LongPopover({
	label,
	side,
}: {
	label: string;
	side?: "top" | "right" | "bottom" | "left";
}) {
	return (
		<Popover>
			<PopoverTrigger asChild>
				<Button variant="secondary">{label}</Button>
			</PopoverTrigger>
			<PopoverContent side={side} className="w-96">
				<p className="text-sm text-text-secondary">{LONG}</p>
			</PopoverContent>
		</Popover>
	);
}

function LongSelect() {
	return (
		<Select defaultValue="Item 1">
			<SelectTrigger className="w-40">
				<SelectValue />
			</SelectTrigger>
			<SelectContent>
				{ROWS.map((r) => (
					<SelectItem key={r} value={r}>
						{r}
					</SelectItem>
				))}
			</SelectContent>
		</Select>
	);
}

function LongCombobox() {
	const [value, setValue] = useState("");
	return (
		<Combobox value={value} onValueChange={setValue}>
			<ComboboxTrigger className="w-48">
				<span>{value || "Combobox"}</span>
			</ComboboxTrigger>
			<ComboboxContent className="w-64">
				<ComboboxInput placeholder="Search..." />
				<ComboboxList className="max-h-[40rem]">
					{ROWS.map((r) => (
						<ComboboxItem key={r} value={r}>
							{r}
						</ComboboxItem>
					))}
				</ComboboxList>
			</ComboboxContent>
		</Combobox>
	);
}

function LongIconPicker() {
	const [icon, setIcon] = useState("");
	return (
		<Popover>
			<PopoverTrigger asChild>
				<Button variant="secondary">Icon picker {icon}</Button>
			</PopoverTrigger>
			<IconPickerContent value={icon} onPick={setIcon} />
		</Popover>
	);
}

function LongTooltip() {
	return (
		<Tooltip>
			<TooltipTrigger asChild>
				<Button variant="ghost">Long tooltip</Button>
			</TooltipTrigger>
			<TooltipContent side="right">{LONG.slice(0, 600)}</TooltipContent>
		</Tooltip>
	);
}

/** One surface at each edge and corner, each too big for its room. */
export const Edges: StoryObj = {
	render: () => (
		<TooltipProvider>
			<div className="relative h-dvh w-full overflow-hidden">
				<At spot="top-left">
					<LongMenu label="Menu (top left)" />
				</At>
				<At spot="top">
					<LongCombobox />
				</At>
				<At spot="top-right">
					<LongPopover label="Popover (top right)" />
				</At>
				<At spot="left">
					<LongTooltip />
				</At>
				<At spot="right">
					<LongPopover label="Popover, side right" side="right" />
				</At>
				<At spot="bottom-left">
					<LongSelect />
				</At>
				<At spot="bottom">
					<LongIconPicker />
				</At>
				<At spot="bottom-right">
					<LongMenu label="Menu (bottom right)" />
				</At>
				<ContextMenu>
					<ContextMenuTrigger className="absolute inset-x-1/4 inset-y-1/3 flex items-center justify-center rounded-lg border border-dashed border-border-default text-sm text-text-muted">
						Right click anywhere here, near an edge too
					</ContextMenuTrigger>
					<ContextMenuContent className="w-52">
						<ContextMenuSub>
							<ContextMenuSubTrigger>Long submenu</ContextMenuSubTrigger>
							<ContextMenuSubContent className="w-48">
								{ROWS.map((r) => (
									<ContextMenuItem key={r}>Sub {r}</ContextMenuItem>
								))}
							</ContextMenuSubContent>
						</ContextMenuSub>
						{ROWS.map((r) => (
							<ContextMenuItem key={r}>{r}</ContextMenuItem>
						))}
					</ContextMenuContent>
				</ContextMenu>
			</div>
		</TooltipProvider>
	),
};

const meta: Meta = {
	title: "Docs/Floating",
	parameters: { layout: "fullscreen" },
};

export default meta;
